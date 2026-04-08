#!/usr/bin/env python3
"""
generate_report.py — 手动调用友好的报告构建入口
"""

import argparse
import subprocess
import sys
from pathlib import Path

from report_contract import parse_analysis_md, validate_analysis_contract


def _validate_scan(path: str) -> list:
    errors = []
    if not Path(path).exists():
        errors.append(f"scan 文件不存在：{path}")
    return errors


def _validate_diagrams(diagram_dir: str, analysis: dict, strict: bool) -> list:
    errors = []
    diagram_root = Path(diagram_dir)
    if not diagram_root.exists():
        return [f"图表目录不存在：{diagram_dir}"]

    for section_title, spec in analysis["diagrams"].items():
        png_path = diagram_root / f"{spec['id']}.png"
        if not png_path.exists():
            message = f"缺少图表 PNG：{png_path.name}（章节：{section_title}）"
            if strict or section_title in {"问题与定位", "核心用户闭环", "产品能力结构", "产品哲学", "可复用设计模式"}:
                errors.append(message)
    return errors


def main():
    parser = argparse.ArgumentParser(description="校验中间产物并生成产品级解构 PDF")
    parser.add_argument("--scan", required=True, help="scan_result.json 路径")
    parser.add_argument("--analysis", required=True, help="analysis.md 路径")
    parser.add_argument("--png-dir", required=True, help="图表 PNG 目录")
    parser.add_argument("--output", required=True, help="输出 PDF 路径")
    parser.add_argument("--allow-missing-optional-diagrams", action="store_true", help="允许按需章节缺图")
    args = parser.parse_args()

    analysis = parse_analysis_md(args.analysis)
    errors = []
    errors.extend(_validate_scan(args.scan))
    errors.extend(validate_analysis_contract(analysis))
    errors.extend(_validate_diagrams(args.png_dir, analysis, strict=not args.allow_missing_optional_diagrams))

    if errors:
        print("报告构建前校验失败：")
        for item in errors:
            print(f"- {item}")
        sys.exit(1)

    script_dir = Path(__file__).resolve().parent
    build_pdf = script_dir / "build_pdf.py"
    cmd = [
        sys.executable,
        str(build_pdf),
        "--scan", args.scan,
        "--analysis", args.analysis,
        "--png-dir", args.png_dir,
        "--output", args.output,
    ]
    result = subprocess.run(cmd, check=False)
    sys.exit(result.returncode)


if __name__ == "__main__":
    main()
