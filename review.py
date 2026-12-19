"""Review bilingual help-centre search without changing the default retrieval path."""
import argparse
import json
from pathlib import Path
import re
import sys

from counterfactual import translations, visible_docs
from evaluate import load, nonempty, unique_keys, validate_date
from search import search, Tokenizer

HERE = Path(__file__).resolve().parent
LANGUAGES = ('en', 'zh')
ARMS = ('base', 'candidate')
GROUPS = {'known': ('Q', 30), 'unseen': ('H', 24), 'challenge': ('X', 2)}
LINK = 'https://weizechen020420-sketch.github.io/scopebench/review.html'


def read_json(name):
    return json.loads((HERE / name).read_text(encoding='utf-8'),
                      object_pairs_hook=unique_keys)


def prepare(queries, docs):
    paired = translations(HERE, queries)
    known = []
    for q in queries:
        left, right = q['text'], paired[q['text']]
        if re.search(r'[\u3400-\u9fff]', left):
            left, right = right, left
        known.append(dict(id=q['id'], en=left, zh=right, gold=q['gold'],
                          product=q['product'], role=q['role'], as_of=q['as_of'],
                          why=('Use the referenced procedure in this scope.' if q['gold']
                               else 'No eligible article answers the full question.')))
    return validate({'known': known, 'unseen': read_json('unseen.json'),
                     'challenge': read_json('challenge.json')}, docs)


def validate(groups, docs):
    result = []
    seen = set()
    for group, (prefix, size) in GROUPS.items():
        samples = groups[group]
        expected = {f'{prefix}{i:02d}' for i in range(1, size + 1)}
        if len(samples) != size or {q['id'] for q in samples} != expected:
            raise ValueError(f'Incomplete or duplicate {group} IDs')
        for q in samples:
            if not all(nonempty(q[k]) for k in ('en', 'zh', 'why', 'product', 'role')):
                raise ValueError(f"Missing text for {q['id']}")
            if not re.search(r'[a-zA-Z]', q['en']) or not re.search(r'[\u3400-\u9fff]', q['zh']):
                raise ValueError(f"Missing language for {q['id']}")
            validate_date(q['as_of'])
            refs = q['gold']
            allowed = {d['id'] for d in visible_docs(docs, q)}
            if (not isinstance(refs, list) or len(set(refs)) != len(refs)
                    or not set(refs).issubset(allowed)):
                raise ValueError(f"Invalid or out-of-scope references for {q['id']}")
            identity = tuple(q[k] for k in ('product', 'role', 'as_of', 'en', 'zh'))
            if identity in seen:
                raise ValueError('Duplicate bilingual pair')
            seen.add(identity)
            result.append(dict(q, group=group))
    return result


def cite(engine, docs, scope):
    """Check the ranked results and repeat with disallowed documents removed."""
    visible = visible_docs(docs, scope)
    eligible = {doc['id'] for doc in visible}
    result = engine(docs, scope)
    isolated = engine(visible, scope)
    if any(result[k] != isolated[k] for k in ('hits', 'terms', 'eligible', 'cited')):
        raise ValueError('Out-of-scope material influenced the search')
    ids = [h['id'] for h in result['hits']]
    if (result['eligible'] != len(eligible) or not set(ids) <= eligible
            or len(ids) != len(set(ids)) or (result['cited'] is not None
            and (not ids or result['cited'] != ids[0]))):
        raise ValueError('Invalid result scope or unsupported first citation')
    return result['cited']


def correct(value, gold):
    return value in gold if gold else value is None


def score(row):
    gold = row['gold']
    passed = {a: [correct(row[a][l], gold) for l in LANGUAGES] for a in ARMS}
    old, new = passed['base'], passed['candidate']
    return {
        'before': all(old), 'after': all(new),
        'fixed': not all(old) and all(new),
        'regressed': any(p and not q for p, q in zip(old, new)),
        'wrong_citation': any(row['candidate'][l] is not None and not new[i]
                              for i, l in enumerate(LANGUAGES)),
        'miss': any(gold and row['candidate'][l] is None for l in LANGUAGES),
    }


def summary(rows):
    totals = {}
    for group in GROUPS:
        selected = [r for r in rows if r['group'] == group]
        if not selected:
            raise ValueError(f'No evaluation coverage in {group}')
        flags = [score(r) for r in selected]
        totals[group] = dict(pairs=len(flags), **{k: sum(f[k] for f in flags) for k in flags[0]})
    return totals


def decide(rows):
    # An incorrect citation, a newly wrong language, or a lower per-set
    # pass count blocks promotion. Missed citations remain visible as misses.
    stats = summary(rows)
    return 'HOLD' if any(s['wrong_citation'] or s['regressed'] or s['after'] < s['before']
                         for s in stats.values()) else 'READY'


def build():
    from candidate import lookup
    docs, queries, aliases = load(HERE)
    glosses = read_json('glosses.json')
    if set(glosses) != {d['id'] for d in docs} or not all(map(nonempty, glosses.values())):
        raise ValueError('Every article requires an English reading aid')
    token = Tokenizer(aliases)
    routes = {'base': lambda ds, s: search(ds, s, token),
              'candidate': lambda ds, s: lookup(ds, s, aliases)}
    rows = prepare(queries, docs)
    for r in rows:
        for name, engine in routes.items():
            r[name] = {}
            for lang in LANGUAGES:
                scope = {k: r[k] for k in ('product', 'role', 'as_of')}
                scope['text'] = r[lang]
                r[name][lang] = cite(engine, docs, scope)
    return dict(decision=decide(rows), summary=summary(rows), rows=rows,
                docs={d['id']: dict(d, english=glosses[d['id']]) for d in docs})


def markdown(data):
    s = data['summary']
    lines = ['# Search release review', '', f"**{data['decision']}** · bilingual help centre",
             '', 'This decision applies to the candidate ranking policy. The default search stays in place.',
             '', '| Pair set | Baseline | Candidate | Fixed | New errors | Wrong citations |',
             '| --- | ---: | ---: | ---: | ---: | ---: |']
    for group, v in s.items():
        lines.append(f"| {group} | {v['before']}/{v['pairs']} | {v['after']}/{v['pairs']} | "
                     f"{v['fixed']} | {v['regressed']} | {v['wrong_citation']} |")
    lines += ['', 'Both languages must be correct for a pair to pass. A new error counts any pair '
              'where one language went from correct to incorrect. Wrong citations count candidate pairs '
              'with at least one unsupported article. These columns may overlap.',
              '', '## Next reviewer', '',
              '1. Start with the linked regressions and incorrect citations below. Check the original article, '
              'role, product and effective date before proposing a change.',
              '2. Run `python3 -B review.py --check` to verify the snapshot, then `python3 -B review.py --gate` '
              'to evaluate promotion separately. An exit code of 1 in the second command means hold.',
              '3. Keep the current search policy until the gate clears. Add a regression case for each corrected '
              'intent and collect fresh examples before making a general quality claim.',
              '', '## Evidence queue', '',
              '| Case | Product and role | Expected | Candidate EN / ZH | Action |',
              '| --- | --- | --- | --- | --- |']
    for r in data['rows']:
        f = score(r)
        if f['after']:
            continue
        action = 'Check new error' if f['regressed'] else 'Check citation' if f['wrong_citation'] else 'Check abstention'
        expected = ', '.join(r['gold']) or 'Abstain'
        actual = ' / '.join(r['candidate'][l] or '—' for l in LANGUAGES)
        lines.append(f"| [{r['id']}]({LINK}#{r['id']}) | {r['product']} · {r['role']} | {expected} | "
                     f"{actual} | {action} |")
    return '\n'.join(lines) + '\n'


def artifacts(data):
    raw = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + '\n'
    tmpl = (HERE / 'review.tmpl').read_text(encoding='utf-8')
    if tmpl.count('__REVIEW__') != 1:
        raise ValueError('Expected one review placeholder')
    return {'review.json': raw, 'review.html': tmpl.replace('__REVIEW__', raw.replace('<', r'\u003c')),
            'DECISION.md': markdown(data)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--check', action='store_true')
    mode.add_argument('--gate', action='store_true')
    mode.add_argument('--out', type=Path, help='create a fresh directory with all review outputs')
    args = parser.parse_args()
    try:
        data = build()
        if args.check or args.out:
            files = artifacts(data)
            if args.out:
                args.out.mkdir(parents=True, exist_ok=False)
            for name, content in files.items():
                if args.check:
                    if (HERE / name).read_bytes() != content.encode('utf-8'):
                        raise ValueError(f'Snapshot mismatch for {name}')
                else:
                    (args.out / name).write_bytes(content.encode('utf-8'))
        print(json.dumps({key: data[key] for key in ('decision', 'summary')}, indent=2))
        return int(args.gate and data['decision'] != 'READY')
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f'Review failed: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
