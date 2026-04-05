---
name: code-analysis
description: Analyze a project's source code and generate a structured analysis.md file. Output only — does not generate diagrams or PDF. Use as part of code-report-toolkit workflow.
---

# 代码分析 Sub-Skill

分析项目源码，生成结构化的 `analysis.md` 报告文件。

**职责范围：** 仅负责代码理解和文字分析，输出 Markdown 文件。图表渲染和 PDF 生成不在此 skill 范围内。

格式规范和写作质量要求见 `REFERENCE.md`。

---

## 报告结构（11 页）

| 页 | 标题 | 图 |
|---|------|----|
| 0 | 封面 | 按需 |
| 1 | 速览 TL;DR | — |
| 2 | 问题与定位 | ✅ |
| 3 | 核心用户闭环 ⭐ | ✅  |
| 4 | 产品能力结构 ⭐ | ✅ |
| 5 | 关键设计决策 ⭐ | 按需 |
| 6 | 产品哲学 | ✅ |
| 7 | 主动取舍 | 按需 |
| 8 | 可复用设计模式 ⭐ | ✅ |
| 9 | 启发与迁移 | 按需|
| 10 | 本质总结 | 按需 |

---

## 工作流（3 步）

### Step 1：扫描项目

```bash
cd ./skills/code-analysis/scripts
python3 scan_project.py <项目路径> --output /tmp/scan_result.json
```

说明：脚本当前要求 Python 3.10+ 语法能力；在本仓库常见环境里，`python` 可能仍指向 3.9，因此应显式使用 `python3`。

### Step 2：读源码

读取 `scan_result.json` 中的 `key_files`，重点关注：
- 入口文件（main/index/app）
- 核心模块的主要文件
- 接口/抽象定义文件

兼容字段说明：
- 项目名优先读取 `name`，兼容旧字段 `project_name`
- 模块列表优先读取 `module_summary`，兼容旧字段 `modules`
- 关键文件原因优先读取 `reason`，兼容旧字段 `importance`

目标：理解**产品价值、用户闭环、架构决策背后的原因**。

### Step 3：生成 analysis.md

按照 `REFERENCE.md` 中的格式规范，生成 `/tmp/analysis.md`。

必须包含：
- 真实的中文分析（不是占位符）
- 每个有图的章节优先使用结构化图表块：
  `**图表**`
  `- id: 图表唯一ID`
  `- title: 图表标题`
  `- description: 图表描述`
- 兼容旧格式：`**图表**：图表的描述`
- 有实质内容的设计决策（每条必须有具体 tradeoff）和模式（每条必须有适用场景）
