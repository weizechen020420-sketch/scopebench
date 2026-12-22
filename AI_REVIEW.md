# Can a reviewer tell when the article only looks relevant?

[H23](https://weizechen020420-sketch.github.io/scopebench/review.html#H23) asks which currencies are available on a downloaded invoice. D21 says where to download the invoice. A reader still needs the answer about currencies. Both AI review sessions declined the citation. The candidate search returned D21 in English.

## Recorded run

| Requests | English correct | Chinese correct | Both correct | Correctly declined in both languages |
| --- | ---: | ---: | ---: | ---: |
| New wording | 24/24 | 24/24 | 24/24 | 8/8 |
| Design challenges | 2/2 | 2/2 | 2/2 | 2/2 |

These are article selections. A correct selection says nothing about the quality of a generated customer reply. The two AI sessions each received a single batch in one language, the same synthetic catalog, and a per-request list of eligible IDs. Neither packet contained the labels, the other language's requests, or either search policy's predictions. The two sets of selections happened to match on every ID. No live traffic or customer content was used.

**Limits.** The model may favor patterns already present in the synthetic examples, so these results may overstate performance on independent data. One batch per language, a small catalog visible in full and short articles make this a relatively easy reading task. Eligibility is supplied to the reviewer. The catalog includes articles outside a particular request's scope, so use this format only with synthetic or fully shareable content. The model snapshot, seed and sampling parameters were not pinned. Re-scoring is deterministic. New generations may differ. The [search release decision](DECISION.md) depends only on the two search policies.

## Run a second review

Run these commands from the repository root. Only the Python standard library is needed.

```sh
python3 -B model_eval.py
python3 -B model_eval.py --input en > english.json
python3 -B model_eval.py --input zh > chinese.json
```

The first command scores the [recorded selections](reviewer_answers.json). Compare the output against [ai_scores.json](ai_scores.json). For a new trial, give each file to a separate reviewer without access to this repository or the other packet. Use the following selection instruction.

> For each request, choose at most one article ID from that request's articles list. Choose an article only if its text supports an answer to the entire question. Otherwise return null. Do not use outside knowledge. Return a JSON object mapping request id to the selected article ID or null, covering all requests. No explanations.

Save the two response objects under `en` and `zh` in a new JSON file, matching the recorded file's structure. Run `python3 -B model_eval.py --answers new.json`. Exit 0 means all selections match, 1 reports individual misses, wrong citations and ineligible IDs, and 2 indicates an invalid submission. Missing IDs, duplicated keys and empty strings are invalid. An explicit `null` is a decision to decline.

**Try breaking the check.** In a copy of the recorded file, change only English H23 to `"D21"`. Re-score it. English and paired passes in the new set fall to 23 while Chinese stays at 24. See [the tests](test_model_eval.py) for the same failure in the other language.
