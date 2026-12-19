# ScopeBench · Bilingual search release review

[**Review the invoice failure**](https://weizechen020420-sketch.github.io/scopebench/review.html#H23) · [Release decision](DECISION.md) · [Support handoff](SUPPORT.md) · [AI review](AI_REVIEW.md)

**Would you ship a search change that passed every development case?** The candidate fixed eight pairs on the original set. On new wording it lost one. A customer asked which currencies were available, and the English result pointed to an article about where to download an invoice.

| English / Chinese question pairs | Current search | Candidate |
| --- | ---: | ---: |
| Development cases | 22/30 | 30/30 |
| Independently written cases | 8/24 | 7/24 |
| Extra challenges about price and limits | 1/2 | 0/2 |

**Decision · HOLD.** The [candidate](candidate.py) expands bilingual terms, gives titles extra weight and checks requested file formats. It runs alongside the original code during evaluation. The default search is unchanged. It also has known failures, including an unsupported PDF result. The [support note](SUPPORT.md) shows how to handle those cases.

## Investigate a failure

1. Compare [Q12](https://weizechen020420-sketch.github.io/scopebench/review.html#Q12) with [H23](https://weizechen020420-sketch.github.io/scopebench/review.html#H23). Read the original article or its English gloss. Check what the customer actually asked.
2. Change the set or filter for new errors. Export a case as Markdown to hand it to the next reviewer.
3. Rebuild the evidence locally with Python 3.9+ and the standard library. The [interactive report](review.html) also works offline after download.

```sh
python3 -B -m unittest discover
python3 -B review.py --check
python3 -B model_eval.py
python3 -B review.py --gate
```

The last command exits **1** for the current hold. The preceding checks should pass. A matching snapshot confirms that the results can be reproduced. The promotion gate blocks an unsupported citation, a newly wrong answer in either language, or fewer passing pairs in any set. Invalid input exits 2. Use `python3 -B review.py --out new-run` to generate a fresh report directory.

## What counts as evidence?

A pair passes only when both languages cite an accepted article or both correctly abstain. For each query the evaluator removes ineligible documents and repeats the search to check that product, role and date filters isolate the results. [Review JSON](review.json) contains the cases, article text and predictions.

The examples are synthetic. A separate AI-assisted author wrote the [24 additional pairs](unseen.json) from the document collection without access to the candidate implementation. The [two challenges](challenge.json) came from design work and are counted separately. Future tuning on these public examples calls for a fresh evaluation set. The [additional AI reading exercise](AI_REVIEW.md) uses stored selections and has no effect on the release gate.

## 中文导读

先看 [H23 发票币种](https://weizechen020420-sketch.github.io/scopebench/review.html#H23)，再看 [Q12 时区设置](https://weizechen020420-sketch.github.io/scopebench/review.html#Q12)。前者展示新版如何答非所问，后者展示新版修好的问题。下面是原有基线实验，比较普通检索和双语检索。上面的新版实验用双语检索作为起点。

[在线评测报告](https://weizechen020420-sketch.github.io/scopebench/) · [单因素检索对照](https://weizechen020420-sketch.github.io/scopebench/counterfactual.html) · [下载源码](https://github.com/weizechen020420-sketch/scopebench/archive/refs/heads/main.zip)

**给中英文帮助中心加一份能拦住错误引用的回归测试。**

ScopeBench compares plain and bilingual BM25 under the same product, role and date constraints. It audits every returned document ID, checks paired boundary cases and writes a self-contained HTML report. Python 3.9+ with no third-party dependencies.

![双语词表对照结果，正确引用从 11/20 增至 20/20，误引从 0/10 增至 1/10](comparison.svg)

一个运维人员搜索 `export logs PDF`。双语词表把前两个词映射到了“导出日志”，结果第一名是讲 JSONL 的新版文档。召回改进了，引用却错了。这个例子保留在 [Q28](queries.json) 中，可以用来检查发布流程能否发现少量新增错误。

## 换个问法，引用还对吗？

[交互式对照页](counterfactual.html)默认展示 Q12。输入 `Change timezone settings` 时，双语检索正确引用 D12。换成“更改时区设置”后，第一名变成了讲定时巡检的 D04。选择“新增错误”还能看到另外 6 道换语言后漏答的题。切换检索方法、点击条形图或搜索编号可以缩小范围，也可以把当前记录导出为 JSON。

[对照工具](counterfactual.py)从同一批 30 道题出发，每次只改一个字段。使用默认门槛 0.55 和前三名候选，结果如下。

| 改动 | 对照数 | 有明确预期 | 原词组通过 | 双语组通过 |
| --- | ---: | ---: | ---: | ---: |
| 换产品 | 30 | 2 | 2 | 2 |
| 换角色 | 30 | 4 | 2 | 4 |
| 日期前移或后移一天 | 60 | 6 | 2 | 6 |
| 首尾加全角空格 | 30 | 30 | 21 | 29 |
| 中英互译 | 30 | 30 | 9 | 22 |
| 合计 | 180 | 72 | 36 | 63 |

同一对题反向测试单独计数。180 组对照共享原题，不能当作 180 个独立样本。只有原题与变体都引用正确或按要求拒答，且两端都通过隔离检查，才记为通过。Q28 在添加空格前后都答错，仍算失败。

- 产品、角色或日期改变后，按问题文本、产品、角色和日期精确查找已有参考题。例如 Q01 后移一天匹配 Q02，应从 D01 切换到 D02。没有参考题且范围内没有文档时必须拒答。其他没有参考题的情况只观察变化，108 组均不计入分母。
- 文本改写沿用原题标签。[24 组译文](variants.json)覆盖 30 道题，其中同文问题共用译文。互译后语义等价是测试假设，可以逐条复核。自建数据集可选配同格式的 `variants.json`，每项填写原题 `source` 和译文 `variant`。缺少该文件时跳过互译。
- 每次检查返回候选和引用编号，再独立删除不可见文档重跑检索，对比可见数量、词项、候选顺序与分数、最终引用。两种方法在本样例中都未出现隔离异常，仍需用实际数据另行验证。

在源码目录运行以下命令。网页自带数据，可离线打开。

```sh
python3 -B counterfactual.py
python3 -B counterfactual.py --html > local.html
python3 -B counterfactual.py --json > audit.json
python3 -B counterfactual.py --strict
```

此工具的严格模式检查同一种方法在改动条件前后的表现。任一方法出现隔离异常，或双语组从答对变成答错时返回 1。默认样例有 7 个新增错误，故最后一条命令应返回 1。正常完成返回 0，输入或参数错误返回 2。可用 `--data my-set`、`-k 5`、`--threshold 0.75` 更换数据与设置。

## 快速复现 / Quick start

为便于跨版本核对，BM25 分数按已排序的词项逐项相加。旧版在 Python 3.9 与 3.13 上有三个分数的末位不同，排序与引用相同，但整份报告的校验值会变。保留原有相加顺序后，两版重建的示例报告逐字节一致。

下载源码并解压，在包含 `scopebench.py` 的目录中运行以下命令。运行时无需联网或配置密钥。

```sh
# Compare both retrievers and write index.html plus results.json
python3 -B scopebench.py

# Run all unit and integration tests
python3 -B -m unittest -v

# Inspect one scoped request
python3 -B scopebench.py --query "How do I export logs?" --product Drift --role viewer --as-of 2026-04-01
```

双击本地的 [index.html](index.html)，或直接查看上方的在线评测报告。点击“新增错误”查看 Q28 的词项与原文。搜索 `version` 对比版本切换前后两条结果。无需本地服务器。也可以直接检查 [机器报告](results.json)。

单题模式只返回首条通过门槛的证据。把示例日期改成 `2026-03-31`，引用会从 D02 的 JSONL 切回 D01 的 CSV。试试下面两条命令，观察同一句话在不同角色下的结果。

```sh
python3 -B scopebench.py --query "transfer workspace" --product Drift --role viewer --as-of 2026-06-01
python3 -B scopebench.py --query "transfer workspace" --product Drift --role owner --as-of 2026-06-01
```

第一条只返回 `{"citation": null}`，第二条引用 D03。命令行角色由调用者指定，只用于本地模拟。接入服务时应从受信会话取得角色与产品范围。完整报告包含多个角色各自可见的原文，只适合内部审查。

## 同一批题，改动一个变量

24 篇合成文档、31 组中英文词义、20 道有依据题与 10 道无依据题。两组运行都先按产品、角色和日期过滤，使用同样的排序与引用门槛。唯一变化是是否对文档和查询同时应用双语词表。

| 指标 | 原词 BM25 | 双语 BM25 |
| --- | ---: | ---: |
| 有依据题 Hit@3 | 11 / 20 | 20 / 20 |
| 有依据题 MRR@3 | 0.55 | 1.00 |
| 有依据题正确引用 | 11 / 20 | 20 / 20 |
| 无依据题误引 | 0 / 10 | 1 / 10 |
| 边界配对通过 | 3 / 6 | 6 / 6 |
| 命中越界文档的查询 | 0 / 30 | 0 / 30 |
| 正确引用或正确拒答 | 21 / 30 | 29 / 30 |

两组之间有 9 条修复、1 条新增错误。只看总分会错过那条新增错误。以下命令即使写出了完整报告，也会因 Q28 返回退出码 1。

```sh
# Fail on newly introduced errors or any scope violation
python3 -B scopebench.py --strict
```

| 退出码 | 含义 |
| --- | --- |
| 0 | 实验正常完成，或开启严格模式且未触发拦截 |
| 1 | 严格模式发现任一组越界，或原本正确的题在双语组变错 |
| 2 | 参数、数据校验或文件读写失败 |

严格模式允许两组都答错的旧问题继续存在，报告将其单列为“持续错误”。自动化流程可进一步按 `summary.bilingual.false_citations` 设置绝对上限。

### 门槛调高就行吗？

[门槛敏感性分析](sensitivity.py)固定两组排序，在同一组门槛下重放引用决策。对照点包括默认值 0.55、0.75、0.80、两个端点，以及任一组第一名实际出现过的全部词项覆盖率。同一项达到门槛时仍然允许引用，完全没有候选的题即使门槛为零也拒答。

```sh
python3 -B sensitivity.py
python3 -B sensitivity.py --json > sensitivity-report.json
python3 -B sensitivity.py --data my-set
```

下表节选双语组的结果。程序会打印两个检索器的全部对照点。最后一列列出相对上一行撤回引用的题号。

| 门槛 | 正确引用 / 20 | 无依据误引 / 10 | 边界配对通过 / 6 | 撤回引用 |
| --- | ---: | ---: | ---: | --- |
| 0 | 20 | 4 | 5 | 无 |
| 1/2 | 20 | 3 | 5 | Q29 |
| 0.55 | 20 | 1 | 6 | Q21、Q26 |
| 2/3 | 20 | 1 | 6 | 无 |
| 3/4 | 20 | 0 | 6 | Q28 |
| 4/5 | 18 | 0 | 6 | Q14、Q17 |
| 1 | 17 | 0 | 6 | Q19 |

**撤回一次引用可能修复误引，也可能漏掉有效证据。** Q28 的覆盖率正好是 2/3，设为 2/3 仍会错引。Q14 和 Q17 的覆盖率都是 3/4，超过这个值就会同时漏答。JSON 输出分列答错文档、无依据误引、漏答、失败配对和越界题号。即使最终拒答，越界候选也会让对应配对失败。

门槛列表和引用决策都不使用答案标签，评分时才对照标签。[回归测试](test_sensitivity.py)把每个对照点的逐题引用与原检索器独立重跑的结果核对。分析脚本只输出诊断结果，不推荐门槛，也不改写原报告。应先在单独的开发集选定配置，再用未参与选择的留出集估计效果。

如需查看两次完整网页报告，可以分别输出到新目录。

```sh
python3 -B scopebench.py --threshold 0.75 --out trial-075
python3 -B scopebench.py --threshold 1 --out trial-100
```

Q28 只匹配 3 个词项中的 2 个。门槛从默认的 0.55 提高到 0.75 后，这条误引消失。提高到 1.0 后，双语组的正确引用也从 20 条降到 17 条，遗漏了 Q14、Q17、Q19。标题中的相邻汉字与用户输入略有不同，就可能少匹配一个二元词组。

这是在同一份人工构造的小样本上做的敏感性检查。词表和题目共享场景，短查询较多，分数不能外推到真实客服流量。上线前应冻结词表和门槛，用独立的时间切分测试集验证，还应单独检查格式、单位等关键限制词。工具评估检索与证据选择，不测最终回答的语言质量。

## 边界与评分

1. **范围过滤**。产品相同、角色在允许列表中且日期落在 `[start, end)` 才能参与检索。排除原因按产品、角色、未生效、已到期依次记录。文档频率和平均长度也只用可见文档计算。
2. **分词**。统一 Unicode NFKC 与大小写。英文按字母数字切词，中文用相邻两字，单字片段保留。双语组先按最长匹配把词表里的短语映射为统一词项，例如“日志”和 logs 都成为 `@log`。
3. **排序**。标题与正文合并，使用 BM25，取 `k1=1.2`、`b=0.75`，每个不同查询词只计一次。逆文档频率为 `ln(1 + (N - df + 0.5)/(df + 0.5))`。同分按文档 ID 升序排列，零匹配文档不入榜。
4. **引用**。仅在首名覆盖的不同查询词比例达到门槛时引用它。即便拒答也保留内部候选，便于区分检索失败与门槛过高。Hit@K 检查前 K 是否有任一正确文档，MRR@K 取首个正确排名的倒数均值，未命中记零。两项分母都只含有依据题。
5. **独立复核**。用原始元数据重查前 K 和最终引用的全部文档 ID。越界率按出现过越界结果的查询数除以总查询数计算。配对题要求相同问题只改变产品、时间或角色中的一项，且两端的预期不同。两端均答对且无越界才算通过。

[检索实现](search.py) 不读取标签。[实验驱动](evaluate.py) 仅把问题文本、产品、日期和角色送入检索，再用标签对结果打分。实现优先便于审计，每道题重新遍历可见文档，适合小型回归集。

## 接入自己的数据

复制下表中的三个 UTF-8 JSON 文件，在新目录中替换内容。运行 `python3 -B scopebench.py --data my-set --out my-report -k 5`。输出目录下同名报告会被覆盖。

| 文件 | 最小结构与约定 |
| --- | --- |
| [documents.json](documents.json) | 对象数组，每篇有唯一 `id`、`product`、`title`、`body`、角色数组 `roles`、生效日 `start` 和失效日 `end`。长期有效用 `null`。 |
| [queries.json](queries.json) | 对象数组，字段为唯一 `id`、`text`、`role`、`as_of`、`product`、可接受文档 ID 数组 `gold`。空数组表示应拒答。可选 `pair` 把两条题绑定。 |
| [aliases.json](aliases.json) | 词义名映射到非空短语数组。词义名以小写字母开头，可含小写字母、数字和下划线。归一化后的别名必须唯一。 |

日期统一用 `YYYY-MM-DD`。错误引用标签、重复 ID、重复 JSON 键、无效日期区间和残缺配对会终止实验。单题模式也会读取该目录的三个文件以执行一致的数据校验。
