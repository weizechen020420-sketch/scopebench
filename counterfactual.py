"""One-field retrieval probes. Python 3.9+, no network or third-party packages."""
import argparse
from datetime import date, timedelta
import json
from pathlib import Path
import sys

from evaluate import load, nonempty, pair_groups, unique_keys, violations
from search import Tokenizer, search

HERE = Path(__file__).resolve().parent
FIELDS = ("product", "role", "as_of", "text")


def key(scope):
    return tuple(scope[f] for f in FIELDS)


def reference_index(queries):
    refs = {}
    for q in queries:
        k = key(q)
        if k in refs and set(refs[k]["gold"]) != set(q["gold"]):
            raise ValueError(f"Conflicting reference labels for {q['id']}")
        refs.setdefault(k, q)
    return refs


def translations(folder, queries):
    path = Path(folder) / "variants.json"
    if not path.exists():
        return {}
    rows = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_keys)
    if not isinstance(rows, list):
        raise ValueError("Expected variant records")
    texts = {q["text"] for q in queries}
    result = {}
    for row in rows:
        if not isinstance(row, dict) or not all(nonempty(row.get(k)) for k in ("source", "variant")):
            raise ValueError("Expected source and variant strings")
        source, variant = row["source"], row["variant"]
        if source not in texts or source in result or source == variant:
            raise ValueError(f"Unknown, duplicate or unchanged source: {source}")
        result[source] = variant
    return result


def probes(query, dimensions, variants):
    for axis in ("product", "role"):
        for value in dimensions[axis]:
            if value != query[axis]:
                yield axis, axis, value
    day = date.fromisoformat(query["as_of"])
    for step in (-1, 1):
        if (step < 0 and day > date.min) or (step > 0 and day < date.max):
            yield "day", "as_of", (day + timedelta(days=step)).isoformat()
    yield "spacing", "text", "　" + query["text"] + "　"
    if query["text"] in variants:
        yield "translation", "text", variants[query["text"]]


def visible_docs(docs, scope):
    """Independently filter before BM25 statistics, without the retriever's exclusion helper."""
    day = date.fromisoformat(scope["as_of"])
    return [d for d in docs if scope["product"] == d["product"] and scope["role"] in d["roles"]
            and date.fromisoformat(d["start"]) <= day
            and (d["end"] is None or day < date.fromisoformat(d["end"]))]


def inspect(docs, index, scope, tokenizer, k, threshold):
    filtered = visible_docs(docs, scope)
    original = search(docs, scope, tokenizer, k, threshold)
    isolated = search(filtered, scope, tokenizer, k, threshold)
    # Exclusion counts differ by construction. Compare every other returned field.
    fields = ("eligible", "terms", "hits", "cited")
    differs = [field for field in fields if original[field] != isolated[field]]
    return dict(cited=original["cited"], hits=[h["id"] for h in original["hits"]],
                eligible=len(filtered), leaks=violations(original, scope, index), differs=differs)


def expected(scope, query, refs, axis, eligible):
    """An empty list means mandatory abstention. None means no semantic label."""
    ref = refs.get(key(scope))
    if axis in ("spacing", "translation"):
        if ref and set(ref["gold"]) != set(query["gold"]):
            raise ValueError(f"Equivalent text contradicts reference for {query['id']}")
        return query["gold"], axis
    if ref:
        return ref["gold"], ref["id"]
    if not eligible:
        return [], "empty"
    return None, "unlabeled"


def relation(before, after):
    if after is None:
        return "observe"
    if not after:
        return "abstain"
    if not before:
        return "restore"
    if set(before) == set(after):
        return "keep"
    return "switch" if set(before).isdisjoint(after) else "overlap"


def correct(output, refs):
    if refs is None:
        return None
    return output["cited"] in refs if refs else output["cited"] is None


def audit(folder=HERE, threshold=.55, k=3):
    if type(k) is not int or k < 1 or not 0 <= threshold <= 1:
        raise ValueError("Expected positive k and threshold in [0, 1]")
    docs, queries, aliases = load(folder)
    pair_groups(queries)
    index = {d["id"]: d for d in docs}
    refs, variants = reference_index(queries), translations(folder, queries)
    dimensions = {"product": sorted({d["product"] for d in docs}),
                  "role": sorted({role for d in docs for role in d["roles"]})}
    engines = {"lexical": Tokenizer(), "bilingual": Tokenizer(aliases)}
    cases = []
    for query in queries:
        start = {f: query[f] for f in FIELDS}
        base = {m: inspect(docs, index, start, t, k, threshold) for m, t in engines.items()}
        for axis, field, value in probes(start, dimensions, variants):
            end = dict(start, **{field: value})
            actual = {m: inspect(docs, index, end, t, k, threshold) for m, t in engines.items()}
            gold, source = expected(end, query, refs, axis, actual["lexical"]["eligible"])
            row = dict(id=query["id"], axis=axis, field=field, before=start, value=value,
                       gold=query["gold"], target=gold, reference=source,
                       expected=relation(query["gold"], gold))
            for m in engines:
                a, b = base[m], actual[m]
                unsafe = any(r["leaks"] or r["differs"] for r in (a, b))
                first, last = correct(a, query["gold"]), correct(b, gold)
                row[m] = dict(before=a, after=b, original_correct=first, target_correct=last,
                              isolation_ok=not unsafe, changed=a["cited"] != b["cited"],
                              pair_ok=None if last is None else first and last and not unsafe)
            cases.append(row)
    summary = {}
    for method in engines:
        runs = [r[method] for r in cases]
        summary[method] = dict(
            labeled=sum(r["pair_ok"] is not None for r in runs),
            passed=sum(r["pair_ok"] is True for r in runs),
            newly_wrong=sum(r["original_correct"] and r["target_correct"] is False for r in runs),
            isolation_failures=sum(not r["isolation_ok"] for r in runs),
            observed_changes=sum(r["pair_ok"] is None and r["changed"] for r in runs))
    return dict(schema=1, queries=len(queries), threshold=threshold, k=k, cases=cases, summary=summary)


def render(data):
    html = (HERE / "counterfactual.tmpl").read_text(encoding="utf-8")
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return html.replace("__DATA__", payload.replace("<", r"\u003c"))


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--data", type=Path, default=HERE)
    cli.add_argument("--threshold", type=float, default=.55)
    cli.add_argument("-k", type=int, default=3)
    cli.add_argument("--strict", action="store_true", help="Fail on isolation errors or a new bilingual mistake")
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--json", action="store_true")
    group.add_argument("--html", action="store_true")
    args = cli.parse_args(argv)
    try:
        result = audit(args.data, args.threshold, args.k)
        if args.html:
            print(render(result))
        elif args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print(f"{result['queries']} original queries, {len(result['cases'])} directional comparisons")
            for method, values in result["summary"].items():
                print(method, json.dumps(values))
        if args.strict:
            unsafe = any(s["isolation_failures"] for s in result["summary"].values())
            return int(bool(unsafe or result["summary"]["bilingual"]["newly_wrong"]))
    except (ValueError, OSError) as error:
        print(f"counterfactual: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
