# Architecture

## Pipeline 6 阶段

```
S1 md→pdf       本地   pandoc      inputs/*.md → inputs/*.pdf
S2 parse        本地   PyMuPDF     *.pdf → cache/chunks.jsonl + figures/*.png
S3 extract      API    Haiku 4.5   chunks → cache/extracted.json（带 tier 标签）
S4 condense     API    Sonnet 4.6  extracted → cache/cheatsheet.md（6 页预算）
S5 format       API    Haiku 4.5   .md → cache/cheatsheet.tex（few-shot 保证质量）
S6 render       本地   tectonic    .tex → outputs/cheatsheet.pdf
S7 qa           本地   OpenCV      .pdf → outputs/qa_report.json
```

## 关键架构决策

### 为什么用 LaTeX 而不是 Typst

- 用户参考 PDF 本身是 XeLaTeX 出的，复刻视觉一致性优先
- LLM 训练数据里 LaTeX 远多于 Typst，Formatter 一次生成成功率更高
- `tectonic` 跨平台无副作用（不需要装完整 TeX Live）

### 为什么三 Agent 串联而不是单轮

单轮 long prompt 的痛点：
- Extractor 要对全量课件做"覆盖分析"（找齐考点）
- Condenser 要对有限预算做"取舍决策"（哪些砍掉）
- Formatter 要严格遵守 LaTeX 语法

三个任务的**最优 system prompt 结构不同**，合成一个 prompt 互相掣肘。分开后：
- 单点失败可局部重试（比如 LaTeX 编译失败只重跑 S5）
- 各 Agent 用最便宜够用的模型（Haiku/Sonnet 混用省 5x）

### 为什么 Formatter 用 Haiku 不用 Sonnet

Formatter 的任务是**机械转换**（md → tex），质量上限由 few-shot example 托底：

- `prompts/fewshot/ese650_input.md` + `ese650_output.tex` 是人类确认过的 good pair
- Haiku 4.5 做这种 pattern-following 任务质量稳定，比 Sonnet 便宜 3x

### Prompt caching 策略

```
system block:
  [base instructions]                 ← 短，不 cache
  [cache_control: ephemeral] ← 这里切
  [few-shot examples]                 ← 长，cache
  [整份 chunks.jsonl]                  ← 最长，cache
```

首次调用写入 cache（1.25× 价格），后续 24h 内读取 0.1× 价格。同一门课 Extractor + Condenser + Formatter 三阶段复用同一份 cache，命中率 ~95%。

### 成本熔断

`lib/cost_tracker.py` 在每次 API 响应后累加实际 usage，超过 `max_cost_usd` 立即 raise `BudgetExceeded`。

```
dry-run → 估算 token → 打印预计 cost → 用户 y/n 确认
real run → 每次调用后核对 → 接近 70% 警告 → 100% 熔断
```

## 跨平台

| | 主要差异 | 解决 |
|---|---|---|
| 中文字体 | Win: Microsoft YaHei / Mac: PingFang SC | `configs/default.yaml` 平台映射 |
| 路径分隔符 | `\` vs `/` | 全程 `pathlib.Path` |
| LaTeX 引擎 | 两边都装 tectonic | `make doctor` 检查 |

## 安全 / 合规

- 课件不进 git（`.gitignore`）
- 成品 PDF 不进 git（避免版权二次分发）
- API key 在 `.env`（`.gitignore`）
- S2 后跑 prompt injection 扫描（防教授 slides 内嵌对抗指令）
- Public repo 只放代码 + `tests/fake_course/` 合成 sample
