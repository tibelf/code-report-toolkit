---
name: code-analysis
description: Analyze a project's source code and generate a structured analysis.md file. Output only — does not generate diagrams or PDF. Use as part of code-report-toolkit workflow.
---

# 代码分析 Sub-Skill

分析项目源码，生成结构化的 `analysis.md` 报告文件。

**职责范围：** 仅负责代码理解和文字分析，输出 Markdown 文件。图表渲染和 PDF 生成不在此 skill 范围内。
本 skill 结束后，应把后续阶段交给持久化产物，而不是继续在同一上下文里携带整份报告内容。

格式规范和写作质量要求见 `REFERENCE.md`。

## 输入约定

- 输入既可以是 **本地项目路径**，也可以是 **`/tmp/prepared_source.json`**。
- 如果拿到的是 GitHub URL，必须先调用
  `scripts/resolve_source.py` 生成 `/tmp/prepared_source.json`，然后读取其中的 `project_dir`。
- 禁止直接根据 GitHub 网页、README 页面或仓库摘要生成报告；必须基于本地源码目录和 `scan_result.json`。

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

## 工作流（4 步）

### Step 1：准备输入目录

如果输入是 `/tmp/prepared_source.json`，先读取其中的 `project_dir` 和 `project_name`。

如果输入是本地项目路径，可直接作为 `project_dir`。

本步骤结束时，必须明确：
- `project_dir`
- `project_name`
- `/tmp/analysis.md` 是否已存在

### Step 2：扫描项目

```bash
cd ./code-report-toolkit/skills/code-analysis/scripts
python3 scan_project.py <project_dir> --output /tmp/scan_result.json
```

说明：脚本当前要求 Python 3.10+ 语法能力；在本仓库常见环境里，`python` 可能仍指向 3.9，因此应显式使用 `python3`。

### Step 3：读源码

读取 `scan_result.json` 中的 `key_files`，重点关注：
- 入口文件（main/index/app）
- 核心模块的主要文件
- 接口/抽象定义文件

兼容字段说明：
- 项目名优先读取 `name`，兼容旧字段 `project_name`
- 模块列表优先读取 `module_summary`，兼容旧字段 `modules`
- 关键文件原因优先读取 `reason`，兼容旧字段 `importance`

目标：理解**产品价值、用户闭环、架构决策背后的原因**。

### Step 4：分段生成 analysis.md

按照 `REFERENCE.md` 中的格式规范，生成 `/tmp/analysis.md`。

#### 强制生成规则

- 不允许从空白状态一次性生成完整 11 页长文。
- 必须按以下顺序分段写入文件：
  1. frontmatter + `TL;DR`
  2. `问题与定位` + `核心用户闭环`
  3. `产品能力结构` + `关键设计决策`
  4. `产品哲学` + `主动取舍`
  5. `可复用设计模式` + `启发与迁移` + `本质总结`
- 每一段完成后，立即写入 `/tmp/analysis.md`，然后再继续下一段。
- 开始写入前，如果 `/tmp/analysis.md` 已存在，必须先运行：

```bash
cd ./code-report-toolkit/skills/code-analysis/scripts
python3 analysis_progress.py /tmp/analysis.md
```

- 如果文件已存在，只补写缺失章节，不重写已完成章节。
- 如果单次生成遇到 API 500、超时或上下文不足，最多重试当前分段 2 次；若仍失败，保留现有 `/tmp/analysis.md`，停止在当前分段，不得清空重来。
- 每次生成时，只引用必要的关键文件证据，避免再次通读所有已读文件。

必须包含：
- 真实的中文分析（不是占位符）
- 每个有图的章节优先使用结构化图表块：
  `**图表**`
  `- id: 图表唯一ID`
  `- title: 图表标题`
  `- description: 图表描述`
- 兼容旧格式：`**图表**：图表的描述`
- 有实质内容的设计决策（每条必须有具体 tradeoff）和模式（每条必须有适用场景）

#### 推荐执行方式

- 先写一个最小可用骨架，再逐段补全内容。
- 每完成一个分段，重新读取 `/tmp/analysis.md` 的当前内容，仅验证新增章节是否存在。
- 只有在 10 个章节全部完成后，才进入图表和 PDF 阶段。
- 10 个章节完成后，主会话应尽快停止继续携带整份 `analysis.md` 内容；后续图表与 PDF 阶段应通过 `prepare_report_bundle.py` 生成的 bundle 文件衔接。
