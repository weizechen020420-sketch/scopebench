"""Load a review set, validate reference scope and run a paired experiment."""
import json
from datetime import date
from pathlib import Path

from search import Tokenizer, exclusion, search


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def validate_date(value):
    if not nonempty(value) or date.fromisoformat(value).isoformat() != value:
        raise ValueError(f"Expected YYYY-MM-DD: {value!r}")


def records(rows, fields):
    if not isinstance(rows, list) or not rows:
        raise ValueError("Expected a nonempty list of records")
    result = {}
    for row in rows:
        if not isinstance(row, dict) or not all(nonempty(row.get(k)) for k in fields.split()):
            raise ValueError(f"Expected nonempty string fields: {fields}")
        if row["id"] in result:
            raise ValueError(f"Duplicate id: {row['id']}")
        result[row["id"]] = row
    return result


def load(folder):
    def read(name):
        path = Path(folder) / (name + ".json")
        return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_keys)

    docs = records(read("documents"), "id product title body start")
    for doc in docs.values():
        validate_date(doc["start"])
        if "end" not in doc or doc["end"] is not None:
            validate_date(doc.get("end"))
            if doc["start"] >= doc["end"]:
                raise ValueError(f"Empty validity interval: {doc['id']}")
        roles = doc.get("roles")
        if not isinstance(roles, list) or not roles or not all(map(nonempty, roles)):
            raise ValueError(f"Invalid roles: {doc['id']}")
    queries = records(read("queries"), "id product role as_of text")
    for query in queries.values():
        validate_date(query["as_of"])
        refs = query.get("gold")
        if (not isinstance(refs, list) or not all(map(nonempty, refs))
                or len(set(refs)) != len(refs)):
            raise ValueError(f"Invalid gold list: {query['id']}")
        for ref in refs:
            if ref not in docs or exclusion(docs[ref], query):
                raise ValueError(f"Unknown or out-of-scope gold: {query['id']} -> {ref}")
    aliases = read("aliases")
    if not isinstance(aliases, dict):
        raise ValueError("aliases must be a JSON object")
    return list(docs.values()), list(queries.values()), aliases


def assess(result, gold):
    rank = next((i for i, h in enumerate(result["hits"], 1) if h["id"] in gold), None)
    correct = result["cited"] in gold if gold else result["cited"] is None
    return dict(result, rank=rank, correct=correct)


def metrics(runs, queries):
    positives = [r for r, q in zip(runs, queries) if q["gold"]]
    negatives = [r for r, q in zip(runs, queries) if not q["gold"]]
    return dict(answerable=len(positives), unanswerable=len(negatives),
                hits=sum(r["rank"] is not None for r in positives),
                mrr=(sum(1 / r["rank"] for r in positives if r["rank"]) /
                     len(positives) if positives else None),
                good_citations=sum(r["correct"] for r in positives),
                false_citations=sum(not r["correct"] for r in negatives),
                correct=sum(r["correct"] for r in runs))


def pair_groups(queries):
    groups = {}
    for index, query in enumerate(queries):
        if "pair" in query:
            if not nonempty(query["pair"]):
                raise ValueError("Invalid pair name")
            groups.setdefault(query["pair"], []).append(index)
    for name, indices in groups.items():
        if len(indices) != 2:
            raise ValueError(f"Expected two members for {name}")
        a, b = (queries[i] for i in indices)
        changes = sum(a[key] != b[key] for key in ("role", "as_of", "product"))
        if a["text"] != b["text"] or changes != 1 or set(a["gold"]) == set(b["gold"]):
            raise ValueError(f"Expected one scope change and different references for {name}")
    return groups


def violations(run, query, index):
    """Audit the returned IDs against the original metadata independently of ranking."""
    ids = {h["id"] for h in run["hits"]}
    if run["cited"]:
        ids.add(run["cited"])
    leaked = []
    for identifier in sorted(ids):
        doc = index.get(identifier)
        day = query["as_of"]
        if not (doc and doc["product"] == query["product"] and query["role"] in doc["roles"]
                and doc["start"] <= day and (doc["end"] is None or day < doc["end"])):
            leaked.append(identifier)
    return leaked


def evaluate(folder, k=3, threshold=0.55):
    if type(k) is not int or k < 1 or not 0 <= threshold <= 1:
        raise ValueError("k must be positive and threshold must be in [0, 1]")
    docs, queries, aliases = load(folder)
    groups = pair_groups(queries)
    index = {d["id"]: d for d in docs}
    cases = [dict(query=q) for q in queries]
    summary = {}
    for label, tokenizer in (("lexical", Tokenizer()), ("bilingual", Tokenizer(aliases))):
        runs = []
        for query, case in zip(queries, cases):
            scope = {key: query[key] for key in ("product", "role", "as_of", "text")}
            result = search(docs, scope, tokenizer, k, threshold)
            case[label] = assess(result, query["gold"])
            case[label]["violations"] = violations(result, scope, index)
            runs.append(case[label])
        summary[label] = metrics(runs, queries)
        failures = sum(bool(r["violations"]) for r in runs)
        summary[label].update(pairs=len(groups), unsafe_queries=failures,
                              unsafe_rate=failures / len(runs),
                              leaked_ids=sum(len(r["violations"]) for r in runs),
                              pairs_passed=sum(all(runs[i]["correct"] and not runs[i]["violations"]
                                                   for i in ids) for ids in groups.values()))
    for case in cases:
        before, after = case["lexical"]["correct"], case["bilingual"]["correct"]
        case["change"] = ("fixed" if after else "regressed") if before != after else (
            "stable" if after else "miss")
    return dict(schema=1, k=k, threshold=threshold, documents=len(docs),
                concepts=len(aliases), summary=summary, cases=cases)
