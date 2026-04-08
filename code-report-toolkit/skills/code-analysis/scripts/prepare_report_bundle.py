#!/usr/bin/env python3
"""
prepare_report_bundle.py — 从 scan_result.json 和 analysis.md 生成可断点续跑的报告任务清单。
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from report_contract import parse_analysis_md, validate_analysis_contract


def _slugify(value: str) -> str:
    slug = re.sub(r"[^0-9a-zA-Z\u4e00-\u9fff]+", "_", value.strip().lower())
    return slug.strip("_") or "report"


def _build_bundle(scan_path: str, analysis_path: str, png_dir: str, output_pdf_path: str) -> dict:
    analysis = parse_analysis_md(analysis_path)
    errors = validate_analysis_contract(analysis)
    if errors:
        raise ValueError("analysis.md 校验失败：\n- " + "\n- ".join(errors))

    diagram_tasks = []
    for section_title, spec in analysis["diagrams"].items():
        diagram_tasks.append(
            {
                "section": section_title,
                "id": spec["id"],
                "title": spec.get("title") or section_title,
                "description": spec.get("description", ""),
                "output_png": str((Path(png_dir) / f"{spec['id']}.png").resolve()),
            }
        )

    return {
        "scan_path": str(Path(scan_path).resolve()),
        "analysis_path": str(Path(analysis_path).resolve()),
        "png_dir": str(Path(png_dir).resolve()),
        "output_pdf_path": str(Path(output_pdf_path).resolve()),
        "diagram_tasks": diagram_tasks,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="生成报告 bundle，供图表和 PDF 子任务复用")
    parser.add_argument("--scan", "-s", required=True, help="scan_result.json 路径")
    parser.add_argument("--analysis", "-a", required=True, help="analysis.md 路径")
    parser.add_argument("--png-dir", "-p", default="/tmp/diagrams", help="图表 PNG 输出目录")
    parser.add_argument("--output", "-o", default="/tmp/report_bundle.json", help="bundle 输出路径")
    parser.add_argument("--pdf-output", help="最终 PDF 输出路径，默认根据项目名推导")
    args = parser.parse_args()

    scan_path = Path(args.scan)
    analysis_path = Path(args.analysis)
    for path in [scan_path, analysis_path]:
        if not path.exists():
            raise SystemExit(f"错误：文件不存在：{path}")

    analysis = parse_analysis_md(str(analysis_path))
    project_name = analysis["frontmatter"].get("project_name", "report")
    default_pdf_output = f"/tmp/{_slugify(project_name)}_解构报告.pdf"
    output_pdf_path = args.pdf_output or default_pdf_output

    Path(args.png_dir).mkdir(parents=True, exist_ok=True)
    bundle = _build_bundle(str(scan_path), str(analysis_path), args.png_dir, output_pdf_path)

    output_path = Path(args.output)
    output_path.write_text(json.dumps(bundle, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"✓ bundle 已生成：{output_path}")


if __name__ == "__main__":
    main()
