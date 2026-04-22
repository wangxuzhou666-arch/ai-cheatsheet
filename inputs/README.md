# inputs/

把课件放这里。目录结构：

```
inputs/
├── ESE650/
│   ├── lecture_06.pdf
│   ├── lecture_07.pdf
│   └── ...
├── Marketing/
│   ├── 08 - regression - handouts.pdf
│   └── ...
```

**整个 `inputs/` 目录被 `.gitignore` 保护**，你放进来的东西不会被 commit。

## 支持的格式

- `.pdf` — 原生支持
- `.md` — S1 阶段自动用 pandoc 转成 PDF 再进 pipeline

## 命名规范

文件名**不影响**处理顺序（S2 会读取 PDF 内的章节信息），但建议按 lecture 编号加前缀方便你自己管理。

## 配 include_lectures（可选）

如果你只想把某几讲做进 cheatsheet（比如 Marketing 考试只考 08/11/15-17/20），在 `configs/courses/<COURSE>.yaml` 里写：

```yaml
include_lectures: [08, 11, 12, 13, 14, 15, 16, 17, 20]
```

S2 会按文件名匹配这些编号，只送命中的 PDF 进 LLM。
