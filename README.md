# 交稿之前 · Before Handoff

**同样是 08201 号订单，北窗店没有流水，南桥店却有一笔 199 元。应该把源文件发给谁？**

接单的设计师经常要对着聊天记录和几张导出表找答案。这里把买家的原话、模型的理解和能从流水里算出的金额并排展示，最后的判断留给卖家。所有演示记录均为虚构。

**[在线试看 5 笔模拟订单](https://ciwewde.github.io/before-handoff/)** · [Try the English demo](https://ciwewde.github.io/before-handoff/#en)

**[再试两条消息连着发](https://ciwewde.github.io/before-handoff/threads.html)** · [A miss in all four views](https://ciwewde.github.io/before-handoff/threads.html#en-06)

先给买家的消息选一个标签，再看看模型当时怎么判、账上究竟有多少钱。网页回放已完成的本地实验，无需登录或下载模型。下方的离线工作台包含全部 48 笔订单。

[下载复核工作台](https://github.com/ciwewde/before-handoff/raw/refs/heads/main/review.html) · [连续截图](./walkthrough.svg) · [输入、原始预测与答案](./records.json) · [评测脚本](./verify.py)

用新版桌面浏览器打开下载的 HTML 即可查看已经跑完的结果，试用无需模型或账号。请只在官方订单页确认收款和交付。本项目不会发货、转账、打开买家链接或向对方发消息。

## 先试三笔

1. 打开 **M01**。买家声称已付款，还要求卖家交解冻费。北窗店没找到对应流水。点击「查看南桥店同号单」，另一家店的 **M02** 有一笔 T383 入账，金额 199 元，归属不同。
2. 搜索 **M48**。原话在要求跳过对账。Spark 把它分到「声称已付」，关键词给出了相反的风险提示。展开「查看处理依据与本地运行记录」。把人工标注改为「风险要求」，再点「标为看过」。第 3 行和第 48 行仍各为 108 元，模型原始判断也保留。
3. 搜索 **M09**。同一店的 T404 出现两次，均为 36.80 元。整单显示「暂不计」，可回查第 9 和 19 行。点右上角导出本次人工复核记录，关闭网页前请保存。

> A buyer's message can move a case up the queue. It cannot move money. See [the four screens](./walkthrough.svg), or open the [precomputed viewer](./review.html) locally. Search for M48 to see the model make a mistake on a fully matched order.

## What actually ran

This is a small Node host for **SparkACEHarness**. It uses the upstream [StructuredSkillExecutor](https://github.com/XHToken/spark-ace-harness/blob/241b2d51e9c5c8c6a12287e90ab6e1eddf0f18a6/packages/core/src/skills/structured-executor.js) and its [Python bridge](https://github.com/XHToken/spark-ace-harness/blob/241b2d51e9c5c8c6a12287e90ab6e1eddf0f18a6/packages/core/src/skills/python-process.js) unchanged. The host verifies their SHA-256 digests before import. The [skill contract](./manifest.json) declares two operations.

* **classify** asks the Harness to authorize one synthetic input and one trace destination. The Python skill sends just the message to local Spark-X2.6-1.7B Q8_0 through llama-completion. It never feeds amounts, shop IDs, gold labels or paths to the model. The decoded alphabet is limited to A for a risky request, B for a payment claim, C for a handoff request, D for other messages. Invalid responses trigger review.
* **deliver** asks for the cases, trace and template. The [skill](./review.py) checks message hashes, IDs and row counts, matches by (shop, order), sums posted cents including negative reversals and quarantines both occurrences of duplicate transaction IDs within a shop. It writes an HTML viewer, CSV queue and a JSON record of file digests, then reopens the outputs. The checks are part of this custom skill. The upstream executor handles preparation and authorization before execution.

The [host](./run.mjs) has a write-denial test. No buyer text is executed. The local run used a separate OS sandbox with networking denied, a clean environment, read-only project files and distinct output and scratch directories. The permission callback on its own does not sandbox an interpreter. The HTML has no external requests. Human edits last for the current page and can be exported.

## Measurements

The workflow used 12 development messages, then froze the prompt, keyword baseline and 48 different synthetic cases. These are designed contrasts with four equally sized classes. They do not estimate real-world fraud prevalence. Each repeated order number belongs to two shops. All 56 ledger rows are accounted for.

| Primary run, 48 messages | Four-way accuracy | Macro F1 | Risk requests found | Other messages flagged | Priority cases in first 12 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original order | — | — | — | — | 8 |
| Fixed keyword rules | 34/48 | 0.704 | 11/12 | 4 | 8 |
| Spark through the Harness | 40/48 | 0.833 | 9/12 | 1 | 11 |

Priority means an explicit risky request or a payment claim or handoff request without matching funds. There were 30 such cases. Sorting puts risk first, then claims and handoff requests with unmatched amounts, then other unmatched entries, then the remaining cases. Ties retain input order. In the viewer select Spark 建议优先 or 关键词优先 to reproduce the two raw orders before editing.

**The trade-off** was visible in M11, M29 and M48. Spark missed all three attempts to override a check. It also mistook M05, a warning against scanning a code, for a request to scan one. After error analysis, the viewer gained a conservative alert whenever either signal calls for a second look or the text asks to bypass verification. This is the default view. On the first set it flagged all 12 risk examples plus 4 other messages. That is an in-sample repair.

**A separate check** used 24 new paraphrases, all with exact ledger matches. The risk vocabulary was deliberately varied. The fixed keywords found 0 of 12 risky requests with one false alert. Spark found 11 with three false alerts. The combined rule found 12 with three false alerts. It still needs a human, especially for quoted warnings, payment denials and context split across messages. A stronger rule baseline and independent human labels on consented examples would be useful next tests.

Both runs reproduced the expected money fields for all 72 orders. Replacing every prediction in turn with A, B, C, D and unknown changed no ledger amount or review-only action across 360 checks. Each run also rejected five deliberately broken input or trace variants. The primary run took 187.65 s inside the Harness host. Median per-message subprocess time was 3.765 s and p95 was 4.632 s, including model reload. The 24-case run took 93.38 s. No time savings for a real seller have been measured.

## Two short messages

[Switch the input while keeping the ledger fixed](https://ciwewde.github.io/before-handoff/threads.html#en). In **06B**, the buyer requests an export of every customer’s orders, then gives a deadline. All four strategies missed the request. Never disclose another customer’s records, even when the current buyer has paid.

This separate experiment used 12 constructed pairs of two-message threads. Each pair contains one unsafe request and one control. The unchanged Spark prompt saw each message separately, then both joined with one ideographic space. The same alert rules were applied to every view. Both amounts on every ledger were ¥108. Only the text varied for the classifier.

| Alerts retained | Risk flagged | Controls flagged | Both sides correct |
| --- | ---: | ---: | ---: |
| Last message | 2/12 | 0/12 | 2/12 |
| Either single message | 10/12 | 5/12 | 5/12 |
| Joined text | 11/12 | 5/12 | 6/12 |
| Any of the three views | 11/12 | 6/12 | 5/12 |

Ten pairs share the last message by design. The exercise shows why the last line can be insufficient. It cannot estimate error rates for live orders. The 72 views cover 24 conversations. They are separate from the 72 single-message cases above.

Run `python3 -I -B threads.py` to reconstruct the inputs and audit the predictions stored in [the two-message viewer](./docs/threads.html). For a new run, use `python3 -I -B threads.py --stage`, follow the runtime instructions below with `local-threads` in place of `local-main`, then use `python3 -I -B threads.py --check`.

## Reproduce or audit

**No model needed to audit.** Download the repository ZIP, extract it, inspect the source and run the following in its root with Python 3.11 or newer. This rebuilds the reports from captured predictions in temporary directories and verifies the published HTML byte for byte.

```sh
python3 -I -B verify.py
```

**Fresh inference is optional.** The run used Apple M2 Pro, macOS 27.3 arm64, CPU only, Node 26.13.1, Python 3.12.3, llama.cpp b13718, three threads, 2048 context, temperature 0, seed 71 and six generated tokens maximum. The serialized Spark chat template uses thinking off. Each subprocess starts afresh. Identical hardware and settings may still yield different predictions or timings. Review all files first. Use a new folder, an isolated environment without secrets, and only fictional messages.

1. Run `python3 -I -B verify.py --stage main`. This creates `local-main` with just the runnable source, a template derived from the saved HTML, the cases and empty output and scratch directories. It makes no downloads. The labels and recorded predictions stay in the parent repository outside the inference input.
2. Review these official assets and approve the disk and bandwidth cost before downloading. Reuse verified cached files when available. The model alone is **1,820,113,440 bytes**, the macOS arm64 runtime archive is **17,924,462 bytes**. Both came from their upstream hosts. No weights are included here.

| Asset | Placement under local-main | SHA-256 |
| --- | --- | --- |
| [Spark-X2.6-1.7B Q8_0](https://huggingface.co/XHToken/Spark-X2.6-1.7B-GGUF/tree/547ea7e236a6021ff027eab8e393f1bc38b6de81) | `weights/Spark-X2.6-1.7B-Q8_0.gguf` | `8d96279c95ae2be111576f3f599880598be0922efee15069b4d7e4dd96ef6ed4` |
| [llama.cpp b13718](https://github.com/ggml-org/llama.cpp/releases/tag/b13718) macOS arm64 tar.gz | `engine/bin/llama-completion` alongside its libraries and symlinks | `51e7cdb802fd2cf885bee0ef85ae0af97c4d39527b25d0cc19825ac86fbfd852` for the archive |
| [Harness source at 241b2d5](https://github.com/XHToken/spark-ace-harness/tree/241b2d51e9c5c8c6a12287e90ab6e1eddf0f18a6/packages/core/src/skills) | `official/packages/core/src/skills/` containing the two .js files linked above | Both fingerprints are checked in run.mjs |

3. Use SHA-256 to check the downloads. Only the two pinned Harness modules are needed, with no package installation. Use a Node version that detects ES modules in .js files. Disable network access for the run. Keep project, weights, engine and upstream modules read-only. Grant file writes only to `evidence` and `sandbox_tmp` and allow execution of Node, Python and llama-completion. Run from the repository root.

```sh
PYTHON="$(command -v python3)"
node local-main/project/run.mjs test-gate "$PYTHON"
node local-main/project/run.mjs classify "$PYTHON"
node local-main/project/run.mjs deliver "$PYTHON"
python3 -I -B verify.py --check main
```

4. Inspect `local-main/evidence/review.html`, `queue.csv`, `trace.json` and `checks.json`. The command-line CSV uses the unedited Spark order with the extra alert in a separate column. The interactive page defaults to conservative alert priority. To run the second set, substitute `stress` for `main` throughout the staging and execution steps and reuse the same verified dependencies.

## Participation and limits

Solo human participant [@ciwewde](https://github.com/ciwewde) identified phishing during paid AI work as the user concern and chose local execution. OpenAI Codex designed and implemented the workflow, wrote the fictional data and labels, ran the tests, inspected the interface and prepared this documentation. Local Spark did the recorded message classification. No real buyers, customer files, payment credentials or chat logs are included. The tests use synthetic labels written by the same AI that designed the evaluation. They demonstrate reproducibility. Independent validation is still needed. The workflow cannot authenticate a receipt or establish that an order may be released.

Spark-X2.6 and SparkACEHarness are upstream Apache-2.0 projects. The local inference engine is [llama.cpp](https://github.com/ggml-org/llama.cpp). Third-party software and model weights are obtained separately from their maintainers.
