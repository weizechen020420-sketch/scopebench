"""Export answer-free requests or score two independent sets of article choices."""
import argparse
import json
from pathlib import Path
import sys

from review import HERE, LANGUAGES, correct, load, prepare, read_json, visible_docs


def requests():
    docs, queries, _ = load(HERE)
    rows = [q for q in prepare(queries, docs) if q['group'] != 'known']
    return docs, rows


def packet(docs, rows, lang):
    catalog = {d['id']: d['title'] + ' — ' + d['body'] for d in docs}
    return {'catalog': catalog, 'requests': [
        {'id': r['id'], 'text': r[lang],
         'articles': [d['id'] for d in visible_docs(docs, r)]}
        for r in rows]}


def score(docs, rows, answers):
    ids = {q['id'] for q in rows}
    if not isinstance(answers, dict) or set(answers) != set(LANGUAGES):
        raise ValueError('Expected separate en and zh answer objects')
    for lang, choices in answers.items():
        if not isinstance(choices, dict) or set(choices) != ids:
            raise ValueError(f'{lang} must cover every request exactly once')
        if any(v is not None and (not isinstance(v, str) or not v.strip())
               for v in choices.values()):
            raise ValueError(f'{lang} requires an article ID or explicit null')

    errors = []
    groups = {}
    for q in rows:
        key = q['id']
        allowed = {d['id'] for d in visible_docs(docs, q)}
        stats = groups.setdefault(q['group'], dict(pairs=0, en=0, zh=0,
                                  both=0, unsupported=0, declined_both=0))
        stats['pairs'] += 1
        stats['unsupported'] += int(not q['gold'])
        passed = True
        for lang in LANGUAGES:
            chosen = answers[lang][key]
            if correct(chosen, q['gold']):
                stats[lang] += 1
                continue
            passed = False
            kind = ('miss' if chosen is None else
                    'ineligible_or_unknown' if chosen not in allowed else 'wrong_citation')
            errors.append(dict(id=key, language=lang, choice=chosen, issue=kind))
        stats['both'] += int(passed)
        stats['declined_both'] += int(passed and not q['gold'])
    return {'groups': groups, 'errors': errors}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--input', choices=LANGUAGES, help='print a single language prompt packet')
    mode.add_argument('--answers', type=Path, default=HERE / 'reviewer_answers.json')
    args = parser.parse_args()
    try:
        docs, rows = requests()
        if args.input:
            print(json.dumps(packet(docs, rows, args.input), ensure_ascii=False))
            return 0
        report = score(docs, rows, read_json(args.answers.resolve()))
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return int(bool(report['errors']))
    except (OSError, KeyError, ValueError, TypeError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    sys.exit(main())
