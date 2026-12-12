"""Run the paired experiment or inspect one local request."""
import argparse
import json
import sys
from pathlib import Path

from evaluate import evaluate, load, validate_date
from report import render
from search import Tokenizer, search


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("."))
    parser.add_argument("--out", type=Path, default=Path("."))
    parser.add_argument("-k", type=int, default=3)
    parser.add_argument("--threshold", type=float, default=0.55)
    parser.add_argument("--strict", action="store_true",
                        help="Exit 1 on any new error or boundary violation.")
    parser.add_argument("--query", help="One local query instead of an experiment")
    parser.add_argument("--product")
    parser.add_argument("--role")
    parser.add_argument("--as-of")
    args = parser.parse_args(argv)
    try:
        if args.query is not None:
            if args.strict or not all((args.product, args.role, args.as_of, args.query.strip())):
                parser.error("A nonempty --query requires --product, --role and --as-of; omit --strict")
            if args.k <= 0 or not 0 <= args.threshold <= 1:
                parser.error("k must be positive and threshold must be in [0, 1]")
            validate_date(args.as_of)
            docs, _, aliases = load(args.data)
            scope = dict(product=args.product, role=args.role, as_of=args.as_of, text=args.query)
            result = search(docs, scope, Tokenizer(aliases), args.k, args.threshold)
            # Do not return rejected passages, counts or candidate lists.
            citation = result["hits"][0] if result["cited"] else None
            print(json.dumps({"citation": citation}, ensure_ascii=False))
            return 0
        if any(value is not None for value in (args.product, args.role, args.as_of)):
            parser.error("Scope options require --query")
        report = evaluate(args.data, args.k, args.threshold)
        page = render(report)
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "results.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (args.out / "index.html").write_text(page, encoding="utf-8")
        for name, row in report["summary"].items():
            print(f"{name:10} Hit@{args.k} {row['hits']}/{row['answerable']}  "
                  f"cited {row['good_citations']}/{row['answerable']}  "
                  f"false {row['false_citations']}/{row['unanswerable']}  "
                  f"pairs {row['pairs_passed']}/{row['pairs']}  leaks {row['leaked_ids']}")
        print(args.out / "index.html")
        failed = any(case["change"] == "regressed" for case in report["cases"])
        leaked = any(row["leaked_ids"] for row in report["summary"].values())
        return int(args.strict and (failed or leaked))
    except (OSError, ValueError) as exc:
        print(f"scopebench: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
