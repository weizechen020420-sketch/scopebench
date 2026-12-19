# Search release review

**HOLD** · bilingual help centre

This decision applies to the candidate ranking policy. The default search stays in place.

| Pair set | Baseline | Candidate | Fixed | New errors | Wrong citations |
| --- | ---: | ---: | ---: | ---: | ---: |
| known | 22/30 | 30/30 | 8 | 0 | 0 |
| unseen | 8/24 | 7/24 | 0 | 1 | 1 |
| challenge | 1/2 | 0/2 | 0 | 2 | 2 |

Both languages must be correct for a pair to pass. A new error counts any pair where one language went from correct to incorrect. Wrong citations count candidate pairs with at least one unsupported article. These columns may overlap.

## Next reviewer

1. Start with the linked regressions and incorrect citations below. Check the original article, role, product and effective date before proposing a change.
2. Run `python3 -B review.py --check` to verify the snapshot, then `python3 -B review.py --gate` to evaluate promotion separately. An exit code of 1 in the second command means hold.
3. Keep the current search policy until the gate clears. Add a regression case for each corrected intent and collect fresh examples before making a general quality claim.

## Evidence queue

| Case | Product and role | Expected | Candidate EN / ZH | Action |
| --- | --- | --- | --- | --- |
| [H01](https://weizechen020420-sketch.github.io/scopebench/review.html#H01) | Drift · viewer | D01 | — / — | Check abstention |
| [H02](https://weizechen020420-sketch.github.io/scopebench/review.html#H02) | Drift · owner | D22 | — / D22 | Check abstention |
| [H04](https://weizechen020420-sketch.github.io/scopebench/review.html#H04) | Loom · viewer | L02 | — / — | Check abstention |
| [H05](https://weizechen020420-sketch.github.io/scopebench/review.html#H05) | Drift · owner | D12 | — / — | Check abstention |
| [H07](https://weizechen020420-sketch.github.io/scopebench/review.html#H07) | Drift · viewer | D08 | — / — | Check abstention |
| [H09](https://weizechen020420-sketch.github.io/scopebench/review.html#H09) | Drift · owner | D02 | — / — | Check abstention |
| [H10](https://weizechen020420-sketch.github.io/scopebench/review.html#H10) | Drift · viewer | D10 | D10 / — | Check abstention |
| [H11](https://weizechen020420-sketch.github.io/scopebench/review.html#H11) | Drift · owner | D11 | — / — | Check abstention |
| [H13](https://weizechen020420-sketch.github.io/scopebench/review.html#H13) | Drift · viewer | D18 | — / — | Check abstention |
| [H15](https://weizechen020420-sketch.github.io/scopebench/review.html#H15) | Drift · viewer | D09 | — / — | Check abstention |
| [H16](https://weizechen020420-sketch.github.io/scopebench/review.html#H16) | Drift · owner | D20 | — / — | Check abstention |
| [H18](https://weizechen020420-sketch.github.io/scopebench/review.html#H18) | Loom · owner | L01 | — / — | Check abstention |
| [H19](https://weizechen020420-sketch.github.io/scopebench/review.html#H19) | Drift · viewer | D05 | — / — | Check abstention |
| [H21](https://weizechen020420-sketch.github.io/scopebench/review.html#H21) | Drift · owner | D17 | — / — | Check abstention |
| [H22](https://weizechen020420-sketch.github.io/scopebench/review.html#H22) | Drift · owner | D03 | — / — | Check abstention |
| [H23](https://weizechen020420-sketch.github.io/scopebench/review.html#H23) | Drift · owner | Abstain | D21 / — | Check new error |
| [H24](https://weizechen020420-sketch.github.io/scopebench/review.html#H24) | Drift · viewer | D06 | — / — | Check abstention |
| [X01](https://weizechen020420-sketch.github.io/scopebench/review.html#X01) | Drift · viewer | Abstain | D12 / — | Check new error |
| [X02](https://weizechen020420-sketch.github.io/scopebench/review.html#X02) | Drift · viewer | Abstain | D18 / D18 | Check new error |
