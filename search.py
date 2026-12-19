"""Recall and selective citation. No evaluation labels enter this module."""
import math
import re
import unicodedata
from collections import Counter

WORD = re.compile(r"[a-z0-9]+|[\u3400-\u9fff]+")
STOP = set("a an the do does can i me my how what to and for in on of is when where are do we".split())


def normalize(text):
    return unicodedata.normalize("NFKC", text).casefold()


def plain(text):
    for match in WORD.finditer(text):
        token = match.group()
        if token.isascii():
            if token not in STOP:
                yield token
        elif len(token) == 1:
            yield token
        else:
            for position in range(len(token) - 1):
                yield token[position:position + 2]


class Tokenizer:
    """Use longest matches first and protect ASCII word boundaries."""

    def __init__(self, aliases=None):
        self.concepts = {}
        for key, values in (aliases or {}).items():
            if not re.fullmatch("[a-z][a-z0-9_]*", key) or not isinstance(values, list) or not values:
                raise ValueError(f"Invalid concept: {key}")
            for value in values:
                if not isinstance(value, str) or not value.strip():
                    raise ValueError(f"Empty alias in {key}")
                value = normalize(value.strip())
                if value in self.concepts:
                    raise ValueError(f"Duplicate alias: {value}")
                self.concepts[value] = "@" + key
        parts = []
        for word in sorted(self.concepts, key=lambda t: (-len(t), t)):
            left = r"(?<![a-z0-9])" if word[0].isascii() else ""
            right = r"(?![a-z0-9])" if word[-1].isascii() else ""
            parts.append(left + re.escape(word) + right)
        self.pattern = re.compile("|".join(parts)) if parts else None

    def __call__(self, text):
        text = normalize(text)
        terms = []
        offset = 0
        if self.pattern:
            for match in self.pattern.finditer(text):
                terms.extend(plain(text[offset:match.start()]))
                terms.append(self.concepts[match.group()])
                offset = match.end()
        terms.extend(plain(text[offset:]))
        return terms


def exclusion(doc, scope):
    """First reason only. Validity intervals are half-open calendar dates."""
    if doc["product"] != scope["product"]:
        return "product"
    if scope["role"] not in doc["roles"]:
        return "role"
    if doc["start"] > scope["as_of"]:
        return "future"
    if doc["end"] and scope["as_of"] >= doc["end"]:
        return "expired"
    return None


def search(documents, scope, tokenize, k=3, threshold=0.55):
    """Rank inside the allowed corpus. Citation coverage is distinct-term recall."""
    terms = sorted(set(tokenize(scope["text"])))
    rejected = Counter()
    allowed = []
    for doc in documents:
        reason = exclusion(doc, scope)
        if reason:
            rejected[reason] += 1
        else:
            allowed.append((doc, Counter(tokenize(doc["title"] + " " + doc["body"]))))
    n = len(allowed)
    mean_length = sum(sum(tf.values()) for _, tf in allowed) / max(n, 1) or 1
    df = Counter(term for _, tf in allowed for term in tf)
    hits = []
    for doc, tf in allowed:
        matches = [t for t in terms if tf[t]]
        if not matches:
            continue
        norm = 1.2 * (0.25 + 0.75 * sum(tf.values()) / mean_length)
        # Preserve the original left-to-right BM25 accumulation. Python 3.12+
        # changed sum(float), which changed three saved scores at the last bit.
        score = 0.0
        for t in matches:
            idf = math.log1p((n - df[t] + 0.5) / (df[t] + 0.5))
            score += idf * tf[t] * 2.2 / (tf[t] + norm)
        hits.append(dict(id=doc["id"], title=doc["title"], body=doc["body"],
                         score=score, matched=matches, coverage=len(matches) / len(terms)))
    hits.sort(key=lambda h: (-h["score"], h["id"]))
    best = hits[0] if hits else None
    cited = best["id"] if best and best["coverage"] >= threshold else None
    return dict(terms=terms, eligible=n, excluded=dict(rejected),
                hits=hits[:k], cited=cited)
