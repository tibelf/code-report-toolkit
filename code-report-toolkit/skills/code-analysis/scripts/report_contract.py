#!/usr/bin/env python3
"""
report_contract.py — analysis.md 契约解析与校验
"""

import re
from pathlib import Path

try:
    import yaml
except ImportError:
    yaml = None


SECTION_ORDER = [
    "TL;DR",
    "问题与定位",
    "核心用户闭环",
    "产品能力结构",
    "关键设计决策",
    "产品哲学",
    "主动取舍",
    "可复用设计模式",
    "启发与迁移",
    "本质总结",
]

REQUIRED_SECTIONS = set(SECTION_ORDER)

REQUIRED_DIAGRAM_SECTIONS = {
    "问题与定位",
    "核心用户闭环",
    "产品能力结构",
    "产品哲学",
    "可复用设计模式",
}

LEGACY_DIAGRAM_IDS = {
    "问题与定位": "problem_framing",
    "核心用户闭环": "user_loop",
    "产品能力结构": "capability_structure",
    "关键设计决策": "design_decisions",
    "产品哲学": "product_philosophy",
    "主动取舍": "tradeoffs",
    "可复用设计模式": "patterns",
}


def parse_analysis_md(md_path: str) -> dict:
    content = Path(md_path).read_text(encoding="utf-8")
    frontmatter = {}
    body = content
    fm_match = re.match(r"^---\n(.*?)\n---\n", content, re.DOTALL)
    if fm_match:
        frontmatter = _parse_frontmatter(fm_match.group(1))
        body = content[fm_match.end():]

    sections = {}
    current_title = None
    current_lines = []

    for line in body.splitlines():
        if line.startswith("## "):
            if current_title is not None:
                sections[current_title] = "\n".join(current_lines).strip()
            current_title = line[3:].strip()
            current_lines = []
        else:
            if current_title is not None:
                current_lines.append(line)

    if current_title is not None:
        sections[current_title] = "\n".join(current_lines).strip()

    return {
        "frontmatter": frontmatter,
        "sections": sections,
        "raw": body,
        "diagrams": extract_diagram_specs(sections),
    }


def _parse_frontmatter(text: str) -> dict:
    if yaml is not None:
        return yaml.safe_load(text) or {}

    result = {}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        key, value = line.split(":", 1)
        result[key.strip()] = value.strip().strip("'\"")
    return result


def _build_legacy_diagram_spec(section_title: str, match: re.Match) -> dict:
    desc = match.group(1).strip()
    if not desc:
        return {}
    return {
        "id": LEGACY_DIAGRAM_IDS.get(section_title, _slugify(section_title)),
        "title": section_title,
        "description": desc,
        "section": section_title,
        "source": "legacy-inline",
    }


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", value.strip().lower())
    return slug.strip("_") or "diagram"


def extract_diagram_specs(sections: dict) -> dict:
    specs = {}
    block_pattern = re.compile(
        r"\*\*图表\*\*\s*\n"
        r"(?:-|\*)\s*id\s*:\s*(.+?)\n"
        r"(?:-|\*)\s*title\s*:\s*(.+?)\n"
        r"(?:-|\*)\s*description\s*:\s*((?:.+(?:\n(?!## |\*\*图表\*\*).+)*)?)",
        re.DOTALL,
    )
    legacy_pattern = re.compile(r"\*\*图表\*\*[：:]\s*(.+)", re.DOTALL)

    for section_title, section_text in sections.items():
        match = block_pattern.search(section_text)
        spec = None
        if match:
            spec = {
                "id": match.group(1).strip(),
                "title": match.group(2).strip(),
                "description": match.group(3).strip(),
                "section": section_title,
                "source": "structured-block",
            }
        else:
            legacy_match = legacy_pattern.search(section_text)
            if legacy_match:
                spec = _build_legacy_diagram_spec(section_title, legacy_match)

        if spec:
            specs[section_title] = spec
    return specs


def strip_diagram_blocks(section_text: str) -> str:
    structured = re.sub(
        r"\n?\*\*图表\*\*\s*\n"
        r"(?:-|\*)\s*id\s*:\s*.+?\n"
        r"(?:-|\*)\s*title\s*:\s*.+?\n"
        r"(?:-|\*)\s*description\s*:\s*(?:.+(?:\n(?!## |\*\*图表\*\*).+)*)?",
        "",
        section_text,
        flags=re.DOTALL,
    )
    legacy = re.sub(r"\n?\*\*图表\*\*[：:].+", "", structured, flags=re.DOTALL)
    return legacy.strip()


def validate_analysis_contract(analysis: dict) -> list:
    errors = []
    frontmatter = analysis["frontmatter"]
    sections = analysis["sections"]
    diagrams = analysis["diagrams"]

    for field in ("project_name", "one_liner", "primary_language"):
        if not frontmatter.get(field):
            errors.append(f"frontmatter 缺少字段：{field}")

    missing_sections = [title for title in SECTION_ORDER if not sections.get(title)]
    for title in missing_sections:
        errors.append(f"缺少章节：{title}")

    for section_title in REQUIRED_DIAGRAM_SECTIONS:
        if section_title not in diagrams:
            errors.append(f"章节缺少图表定义：{section_title}")
            continue
        spec = diagrams[section_title]
        if not spec.get("id"):
            errors.append(f"图表缺少 id：{section_title}")
        if not spec.get("description"):
            errors.append(f"图表缺少 description：{section_title}")

    diagram_ids = []
    for spec in diagrams.values():
        diagram_id = spec.get("id")
        if diagram_id:
            diagram_ids.append(diagram_id)
    dup_ids = sorted({diagram_id for diagram_id in diagram_ids if diagram_ids.count(diagram_id) > 1})
    for diagram_id in dup_ids:
        errors.append(f"图表 id 重复：{diagram_id}")

    return errors
