# AI Cheatsheet Generator

把一门课的课件 PDF 塞进去，5 分钟出一份 6 页 A4 cheatsheet。

> Claude API 驱动三阶段分析 + XeLaTeX 编译矢量 PDF。单门课成本 **< $1**。

![pipeline](docs/pipeline.png)

## 为什么做这个

期末复习整理 cheatsheet 是**高重复**的脑力劳动，但质量又不能打折扣（公式写错一个翻车）。

这个 repo 把流程固化成 6 阶段脚本，一个命令跑完：

- **Extractor**（Haiku 4.5 + prompt cache）扫全课件标注"必考 / 高频 / 易错"
- **Condenser**（Sonnet 4.6）压缩到指定页数，保留三段式结构（公式 / 直觉 / 场景）
- **Formatter**（Haiku 4.5 + few-shot）把 markdown 填进 LaTeX 模板
- **tectonic** 编译矢量 PDF（打印锐利，不模糊，不栅格化）

## 快速开始

### 1. 装依赖

```bash
# Python 3.11+
pip install -e .

# tectonic（跨平台 LaTeX 引擎，首次编译会自动下包）
# macOS:   brew install tectonic
# Windows: scoop install tectonic
# Linux:   cargo install tectonic

# pandoc（S1 md→pdf 要用）
# macOS:   brew install pandoc
# Windows: scoop install pandoc

# 验证环境
make doctor
```

### 2. 配 API key

```bash
cp .env.example .env
# 编辑 .env，填入 ANTHROPIC_API_KEY
```

API key 在 https://console.anthropic.com/ 注册后生成。

### 3. 放课件

```
inputs/
└── <COURSE>/
    ├── lecture_01.pdf
    ├── lecture_02.pdf
    └── ...
```

`inputs/` 整目录 `.gitignore` 保护，课件**不会**被 commit。

### 4. 跑

```bash
# 先 dry-run 估成本（不花 API 钱）
make dry-run COURSE=ESE650

# 确认成本可接受后真跑
make run COURSE=ESE650

# 输出：outputs/ESE650/cheatsheet.pdf
```

## 架构

```
inputs/*.pdf
   ↓ S1 md→pdf（如有 markdown 源）
   ↓ S2 PyMuPDF 解析 + injection 扫描
   ↓ S3 Haiku 4.5 (cached) 抽考点
   ↓ S4 Sonnet 4.6 压到 6 页预算
   ↓ S5 Haiku 4.5 (few-shot) 填 LaTeX
   ↓ S6 tectonic (XeLaTeX) 编译
   ↓ S7 OpenCV QA（字体嵌入 / 矢量 / 溢出 / 重叠）
outputs/cheatsheet.pdf
```

详见 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)。

## 成本

| 场景 | 估算 |
|---|---|
| ESE650（~60 页课件） | ~$0.15 |
| Marketing Analytics（~500 页课件） | ~$0.80 |
| 24h 内重跑（cache 命中） | ~$0.05 |

`configs/default.yaml` 里 `max_cost_usd: 1.0` 是硬熔断，超了自动 abort。

## 跨平台

Mac + Windows 同一份 repo 都能跑，字体通过 `configs/default.yaml` 的 `fonts` 映射自动切换：

- Windows → Microsoft YaHei
- macOS   → PingFang SC
- Linux   → Noto Sans CJK SC

## 自备 & 免责

- 课件版权归授课教授 / 学校所有
- `.gitignore` 已排除 `inputs/` 和 `outputs/`，真实课件和成品 PDF 都不进 git
- 本仓库**只包含** pipeline 代码和合成的假课件 sample（`tests/fake_course/`）
- 生成的 cheatsheet 仅供**自用**复习，不要分发

## License

MIT
