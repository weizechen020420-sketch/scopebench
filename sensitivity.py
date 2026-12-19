"""Audit how citation decisions change while keeping each ranking fixed."""
import argparse
import json
from fractions import Fraction
from pathlib import Path

from evaluate import evaluate, pair_groups


def checkpoints(cases, method):
    """Use shared reference points and observed cutoffs, without reading gold."""
    points = {Fraction(x) for x in ("0", "0.55", "0.75", "0.8", "1")}
    for case in cases:
        run = case[method]
        if run["hits"]:
            points.add(Fraction(len(run["hits"][0]["matched"]), len(run["terms"])))
    return sorted(points)


def decisions(cases, method, threshold):
    """No candidate means no citation, even at zero. Equality is accepted."""
    selected = {}
    for case in cases:
        hits = case[method]["hits"]
        selected[case["query"]["id"]] = (
            hits[0]["id"] if hits and hits[0]["coverage"] >= threshold else None
        )
    return selected


def audit(report):
    cases = report["cases"]
    queries = [case["query"] for case in cases]
    groups = pair_groups(queries)
    positives = sum(bool(q["gold"]) for q in queries)
    out = dict(answerable=positives, unsupported=len(queries) - positives,
               pairs=len(groups), k=report["k"], methods={})
    methods = ("lexical", "bilingual")
    grid = sorted(set().union(*(checkpoints(cases, name) for name in methods)))
    for name in methods:
        rows = []
        previous = {}
        leaks = {c["query"]["id"] for c in cases if c[name]["violations"]}
        for point in grid:
            chosen = decisions(cases, name, float(point))
            good, wrong, false, declined = [], [], [], []
            passed = set()
            for q in queries:
                key, gold = q["id"], q["gold"]
                cited = chosen[key]
                if gold:
                    if cited in gold:
                        good.append(key)
                    elif cited is None:
                        declined.append(key)
                    else:
                        wrong.append(key)
                elif cited is not None:
                    false.append(key)
                if key not in leaks and (cited in gold if gold else cited is None):
                    passed.add(key)
            failed = sorted(pair for pair, ids in groups.items()
                            if any(queries[i]["id"] not in passed for i in ids))
            rows.append(dict(
                cutoff=str(point), threshold=float(point), correct_citations=len(good),
                wrong_documents=wrong, unsupported_citations=false, declined=declined,
                failed_pairs=failed,
                withdrawn=[key for key in previous if previous[key] and not chosen[key]],
            ))
            previous = chosen
        out["methods"][name] = dict(unsafe_queries=sorted(leaks), rows=rows)
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("."))
    parser.add_argument("--json", action="store_true", help="Print the complete ID-level audit")
    args = parser.parse_args(argv)
    try:
        data = audit(evaluate(args.data))
    except (OSError, ValueError) as exc:
        parser.exit(2, f"sensitivity: {exc}\n")
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return
    print("Fixed rankings. Descriptive replay only. No threshold selected.")
    print(f"Answerable {data['answerable']} | Unsupported {data['unsupported']} | Pairs {data['pairs']}")
    for name, value in data["methods"].items():
        print(f"\n{name} | Unsafe queries {len(value['unsafe_queries'])}")
        print("Cutoff   Good  Wrong  False  Declined  Pairs OK  Withdrawn since preceding row")
        for r in value["rows"]:
            print(f"{r['cutoff']:<8} {r['correct_citations']:>4} "
                  f"{len(r['wrong_documents']):>6} {len(r['unsupported_citations']):>6} "
                  f"{len(r['declined']):>9} {data['pairs'] - len(r['failed_pairs']):>9}  "
                  f"{', '.join(r['withdrawn']) or '-'}")


if __name__ == "__main__":
    main()
