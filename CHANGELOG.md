# Changelog

## [Unreleased]

## [0.2.0] - 2026-04-08

### Added
- `README.md` — 项目入口文档，包含效果预览、安装、使用方式、工作流、项目结构及临时文件说明
- `code-report-toolkit/skills/code-analysis/scripts/analysis_progress.py` — 检查 analysis.md 章节完成状态
- `code-report-toolkit/skills/code-analysis/scripts/prepare_report_bundle.py` — 生成 report_bundle.json
- `code-report-toolkit/skills/code-analysis/scripts/resolve_source.py` — 解析本地路径或 clone GitHub 仓库

### Changed
- 项目结构重构：所有 skill 文件从根目录 `skills/` 迁移至 `code-report-toolkit/skills/`
- `SKILL.md` 从根目录移至 `code-report-toolkit/SKILL.md`

### Migration
- 若有引用 `skills/code-analysis/` 或 `skills/diagram-renderer/` 路径，需更新为 `code-report-toolkit/skills/code-analysis/` 和 `code-report-toolkit/skills/diagram-renderer/`

## [0.1.0] - 2026-04-04

### Added
- 初始项目：code-analysis 与 diagram-renderer 两个 sub-skill
- 支持本地路径和 GitHub URL 作为输入
- 生成 11 页产品级解构 PDF 报告
