"""Optional bilingual help-center ranker. No file access or evaluation labels."""
import math
import re

import search


# Composable lexical units, independent of article IDs, scopes and test cases.
# The supplied glossary owns any existing surface form.
LEXICON = {
    "schedule": ("schedule", "scheduled", "scheduling", "定时", "计划"),
    "inspection": ("inspection", "inspections", "inspect", "巡检"),
    "change": ("change", "changing", "modify", "edit", "更改", "修改", "编辑"),
    "settings": ("settings", "setting", "configuration", "设置", "配置"),
    "timezone": ("time zone", "time zones", "timezones"),
    "retention": ("retain", "retained", "keep", "kept", "保留", "保存期"),
    "day": ("day", "days", "天", "日"),
    "sync": ("sync", "syncing", "synchronize", "synchronization", "同步"),
    "status": ("status", "state", "状态"),
    "create": ("create", "creating", "open", "创建", "新建"),
    "incident": ("incident", "incidents", "fault", "faults", "故障"),
    "ticket": ("tickets", "工单"),
    "sharing": ("share", "shared", "分享"),
    "member": ("members", "member", "成员"),
    "limit": ("limited", "limit", "only", "仅限", "限制", "上限"),
    "rename": ("renaming", "renamed", "改名"),
    "affect": ("affect", "affects", "impact", "影响"),
    "record": ("records", "record", "记录"),
    "retire": ("retirement", "retire", "decommission", "退役"),
    "price": ("price", "prices", "价格"),
    "replace": ("replacement", "replace", "更换"),
    "email": ("email", "e-mail", "邮箱", "电子邮件"),
    "invoice": ("invoice", "invoices", "发票"),
    "billing": ("billing", "bill", "账单"),
    "cost": ("cost", "costs", "expense", "expenses", "spending", "费用"),
    "month": ("monthly", "month", "月度", "每月"),
    "group": ("groups", "grouping"),
    "export": ("exporting", "exports"),
    "transfer": ("transferring", "转移"),
    "reset": ("resetting", "重置"),
    "sensor": ("sensors",),
    "calibration": ("calibrate", "calibrating"),
    "gateway": ("gateways",),
    "alert": ("alarm", "alarms", "告警", "警报"),
    "notification": ("notify",),
    "pause": ("pausing",),
    "unsubscribe": ("unsubscribing",),
    "format": ("format", "formats", "格式"),
    "file": ("file", "files", "文件"),
    "filler": ("如何", "怎么", "怎样", "请问", "多少", "可以", "是否", "吗", "的",
               "我", "在", "为", "many", "its", "as", "into", "please", "you",
               "your", "this", "from", "which", "it", "with", "there"),
}

# A file format is a constraint. In particular JSON and JSONL are distinct.
FORMATS = ("csv", "tsv", "pdf", "json", "jsonl", "xml", "xlsx", "xls", "txt",
           "html", "zip", "yaml", "yml", "docx", "parquet", "png", "md")
FORMAT_ALIASES = {"jsonl": ("json lines", "ndjson"), "xlsx": ("excel",)}
# Functional modifiers may be paraphrased or implicit. The remaining recognized
# concepts must all be present in a cited article.
MODIFIERS = {"@change", "@settings", "@format", "@file", "@record", "@day"}


# Learn an unfamiliar extension from explicit notation in the current query.
# The same temporary mapping is used for documents and is never persisted.
EXTENSION = re.compile(r"(?:\.|\bformat\s*[:=]\s*|格式[为是: ]+)([a-z][a-z0-9]{1,11})(?![a-z0-9])")


def _tokenizer(aliases, text):
    glossary = {key: list(words) for key, words in (aliases or {}).items()}
    occupied = {search.normalize(word.strip()) for words in glossary.values() for word in words}

    def extend(key, words):
        for word in words:
            if word not in occupied:
                glossary.setdefault(key, []).append(word)
                occupied.add(word)

    for key, words in LEXICON.items():
        extend(key, words)
    for fmt in (*FORMATS, *EXTENSION.findall(search.normalize(text))):
        extend("format_" + fmt, (fmt,) + FORMAT_ALIASES.get(fmt, ()))
    tokenize = search.Tokenizer(glossary)
    return lambda text: [term for term in tokenize(text) if term != "@filler"]


def reason(result, threshold=0.55):
    """Explain the citation gate from visible evidence, without reading any labels."""
    if not result["terms"]:
        return "empty_query"
    if not result["hits"]:
        return "no_match"
    best = result["hits"][0]
    missing = set(result["terms"]) - set(best["matched"])
    if any(term.startswith("@format_") for term in missing):
        return "missing_format"
    if any(term.startswith("@") and term not in MODIFIERS for term in missing):
        return "missing_concept"
    if best["coverage"] < threshold:
        return "low_coverage"
    return "cited"


def lookup(documents, scope, aliases, k=3, threshold=0.55):
    """Filter before ranking, boost title matches, then cite only supported intents."""
    if type(k) is not int or k < 0:
        raise ValueError("k must be a non-negative integer")
    if not math.isfinite(threshold) or not 0 <= threshold <= 1:
        raise ValueError("threshold must be between zero and one")
    tokenize = _tokenizer(aliases, scope["text"])
    # Re-score all in-scope matches before cutting to k. A title can promote
    # a short article even when it was below the original retrieval cutoff.
    docs = list(documents)
    result = search.search(docs, scope, tokenize, k=len(docs), threshold=threshold)
    terms = set(result["terms"])
    for hit in result["hits"]:
        title_matches = terms.intersection(tokenize(hit["title"]))
        hit["score"] *= 1 + len(title_matches) / len(terms)
    result["hits"].sort(key=lambda hit: (-hit["score"], hit["id"]))
    result["hits"] = result["hits"][:k]
    result["cited"] = result["hits"][0]["id"] if reason(result, threshold) == "cited" else None
    return result
