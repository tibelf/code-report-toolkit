---
name: code-report-toolkit
description: Generate a PDF code analysis report from a project's source code, combining code analysis with architecture diagrams. Use when the user wants to understand a codebase, generate a code report, analyze project architecture, or learn from a project. Triggers on: "analyze this project", "generate code report", "帮我分析这个项目", "生成代码分析报告", "分析项目架构".
---

# 源码产品级解构报告

为任意项目生成 **产品级解构 PDF 报告**（11 页），包含文字分析 + 架构图表。

## 输入约定

- 输入既可以是 **本地项目路径**，也可以是 **GitHub URL**。
- 如果输入是 GitHub URL，必须先用
  `code-report-toolkit/skills/code-analysis/scripts/resolve_source.py`
  将其 clone/解析为本地目录，再继续后续流程。
- 禁止直接把 GitHub 网页内容当作源码分析输入；报告必须基于本地代码目录。

## 工作流（5 步）

### Step 1：准备源码目录

```bash
cd ~/Github/code-report-toolkit
python3 ./code-report-toolkit/skills/code-analysis/scripts/resolve_source.py "<项目路径或 GitHub URL>" --output /tmp/prepared_source.json
```

读取 `/tmp/prepared_source.json` 中的：
- `project_dir`
- `project_name`
- `source_kind`

后续所有步骤都必须使用 `project_dir`，不得继续使用原始 URL。

### Step 2：代码分析

调用 `code-analysis` sub-skill，输出 `/tmp/analysis.md`：

```
请使用 code-analysis skill 分析 /tmp/prepared_source.json 中的 project_dir，生成 /tmp/analysis.md
```

### Step 3：导出报告 bundle

分析完成后，立刻把图表任务和最终 PDF 输入落盘，不要继续在主会话里携带整份 `analysis.md` 的图表描述。

```bash
cd ~/Github/code-report-toolkit/code-report-toolkit/skills/code-analysis/scripts
python3 prepare_report_bundle.py \
  --scan /tmp/scan_result.json \
  --analysis /tmp/analysis.md \
  --output /tmp/report_bundle.json \
  --png-dir /tmp/diagrams
```

`/tmp/report_bundle.json` 会保存：
- `scan_path`
- `analysis_path`
- `png_dir`
- `output_pdf_path`
- `diagram_tasks[]`：每张图的 `id`、`title`、`description`、`output_png`

### Step 4：生成图表 PNG

创建或复用 `/tmp/diagrams/`。后续图表阶段只读取 `/tmp/report_bundle.json`，不要重新把整份 `analysis.md` 装入当前上下文。

对每个图表，调用 `diagram-renderer` sub-skill（`code-report-toolkit/skills/diagram-renderer/SKILL.md`），只传单张图的 `description` 和 `output_png`。

示例：
```
请使用 diagram-renderer skill，根据 /tmp/report_bundle.json 中 id=user_loop 的 description 生成图表，
保存为该任务的 output_png。
```

### Step 5：校验并生成 PDF

```bash
cd ~/Github/code-report-toolkit/code-report-toolkit/skills/code-analysis/scripts
/tmp/code-report-toolkit-venv/bin/python build_pdf_html.py \
  --bundle /tmp/report_bundle.json
```

推荐的新链路是 `analysis.md -> HTML/CSS -> PDF`，更接近高质量文档排版。

如需继续使用旧的 ReportLab 管线，仍可调用 `generate_report.py`。

## 执行约束

- `analysis.md` 不允许一次性从空白生成完整 11 页；必须遵循 `code-analysis` sub-skill 中的分章节写入与断点续跑规则。
- 图表阶段和 PDF 阶段优先消费 `/tmp/report_bundle.json`，不要把完整图表描述和 PDF 输入继续保留在主会话上下文里。
- 如果模型在生成 `analysis.md` 时遇到 API 500、超时或上下文不足：
  - 先运行 `analysis_progress.py` 检查已完成章节；
  - 只补写缺失章节；
  - 不重做已完成章节和图表。
- 如果图表生成失败，只重试当前图表，最多重试 2 次；不要回退文字分析阶段。

---

## 依赖

```bash
pip install reportlab playwright pillow pyyaml
playwright install chromium
```
