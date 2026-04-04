---
name: code-report-toolkit
description: Generate a PDF code analysis report from a project's source code, combining code analysis with architecture diagrams. Use when the user wants to understand a codebase, generate a code report, analyze project architecture, or learn from a project. Triggers on: "analyze this project", "generate code report", "帮我分析这个项目", "生成代码分析报告", "分析项目架构".
---

# 源码产品级解构报告

为任意项目生成 **产品级解构 PDF 报告**（11 页），包含文字分析 + 架构图表。

## 工作流（4 步）

### Step 1：代码分析

调用 `code-analysis` sub-skill，输出 `/tmp/analysis.md`：

```
请使用 code-analysis skill 分析 <项目路径>，生成 /tmp/analysis.md
```

### Step 2：读取图表需求

读取 `/tmp/analysis.md`，找出所有 `**图表**` 块，优先读取结构化字段：
- `id`
- `title`
- `description`

旧格式 `**图表**：...` 仍可兼容，但推荐使用结构化块。

### Step 3：生成图表 PNG

创建目录 `/tmp/diagrams/`。

对每个图表，调用 `diagram-renderer` sub-skill（`skills/diagram-renderer/SKILL.md`），将 analysis.md 中的图表描述文字作为输入，PNG 保存到 `/tmp/diagrams/{图表ID}.png`。

示例：
```
请使用 diagram-renderer skill，根据以下描述内容生成适合的图形，保存为 /tmp/diagrams/user_loop.png：
[从 analysis.md 中复制该图表的描述内容]
```

### Step 4：校验并生成 PDF

```bash
cd ~/Github/code-report-toolkit/skills/code-analysis/scripts
/tmp/code-report-toolkit-venv/bin/python build_pdf_html.py \
  --scan /tmp/scan_result.json \
  --analysis /tmp/analysis.md \
  --png-dir /tmp/diagrams \
  --output /tmp/<项目名>_解构报告.pdf
```

推荐的新链路是 `analysis.md -> HTML/CSS -> PDF`，更接近高质量文档排版。

如需继续使用旧的 ReportLab 管线，仍可调用 `generate_report.py`。

---

## 依赖

```bash
pip install reportlab playwright pillow pyyaml
playwright install chromium
```
