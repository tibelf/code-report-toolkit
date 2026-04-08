#!/usr/bin/env python3
"""
analysis_progress.py — 检查 analysis.md 当前进度，便于断点续写。

用法:
  python3 analysis_progress.py /tmp/analysis.md
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from report_contract import REQUIRED_DIAGRAM_SECTIONS, SECTION_ORDER, parse_analysis_md


def main() -> None:
    parser = argparse.ArgumentParser(description="检查 analysis.md 的章节与图表进度")
    parser.add_argument("analysis", help="analysis.md 路径")
    args = parser.parse_args()

    analysis_path = Path(args.analysis)
    if not analysis_path.exists():
        payload = {
            "exists": False,
            "missing_sections": SECTION_ORDER,
            "missing_diagram_sections": sorted(REQUIRED_DIAGRAM_SECTIONS),
        }
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return

    analysis = parse_analysis_md(str(analysis_path))
    sections = analysis["sections"]
    diagrams = analysis["diagrams"]

    payload = {
        "exists": True,
        "completed_sections": [title for title in SECTION_ORDER if sections.get(title)],
        "missing_sections": [title for title in SECTION_ORDER if not sections.get(title)],
        "completed_diagram_sections": [title for title in REQUIRED_DIAGRAM_SECTIONS if title in diagrams],
        "missing_diagram_sections": [title for title in REQUIRED_DIAGRAM_SECTIONS if title not in diagrams],
        "frontmatter_complete": all(
            analysis["frontmatter"].get(field)
            for field in ("project_name", "one_liner", "primary_language")
        ),
    }
    print(json.dumps(payload, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
