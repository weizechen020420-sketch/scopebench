# Support handoff · Two misleading help citations

These synthetic cases use **Drift**, the **viewer** role and a lookup date of **2026-06-01**. The replies below are proposed support copy. ScopeBench tests which document gets cited.

## Suggested replies

**Q12 · Change the workspace time zone**

> You can find the time zone setting in Workspace settings. Files you’ve already exported keep their original timestamps.

**Q28 · Export logs as a PDF**

> I couldn’t verify a way to export logs as a PDF in the current Drift documentation. Is PDF required? If so, I can ask the product team to confirm whether that format is available.

## Engineering handoff

| Case | Observed at the default threshold of 0.55 | Acceptance check |
| --- | --- | --- |
| Q12 | English cites D12. Chinese cites D04, which explains how scheduled inspections use the workspace time zone. | Both languages cite D12, which explains where to change the setting. |
| Q28 | Both languages cite D02. The match covers export and logs but misses PDF. | Both return `{"citation": null}` until eligible evidence covers PDF. |

D04 and D12 have been visible to Drift viewers since 2025-01-01. D02 took effect on 2026-04-01 and documents JSONL. D01 expired that day and describes CSV. Neither document supports a PDF procedure. Keep the request open for product confirmation if the format matters.

### Reproduce from the repository root

Run with Python 3.9 or later. Each command prints one citation or `null` and leaves the saved reports untouched.

```sh
python3 -B scopebench.py --query "Change timezone settings" --product Drift --role viewer --as-of 2026-06-01
python3 -B scopebench.py --query "更改时区设置" --product Drift --role viewer --as-of 2026-06-01
python3 -B scopebench.py --query "export logs PDF" --product Drift --role viewer --as-of 2026-06-01
python3 -B scopebench.py --query "导出 PDF 日志" --product Drift --role viewer --as-of 2026-06-01
```

### Next shift

- **Support** can use the reviewed D12 wording for Q12 and withhold the unsupported PDF citation for Q28. Keep any unverified workaround out of the reply.
- **Search engineering** should test how the ranker handles a request to *change* a setting and whether it checks the requested format before citing an article. Both incorrect matches covered two of three terms.
- **Release reviewer** should rerun all four queries and the [broader regression checks](README.md). Adding `--threshold 0.75` to each command suppresses the PDF citations but leaves Chinese Q12 unanswered. If a candidate loses a valid answer or introduces a new false citation, revert that change and keep these cases under manual review.

[Original articles](documents.json) · [English glosses by ID](glosses.json) · [Reference questions](queries.json) · [Language variants](variants.json)
