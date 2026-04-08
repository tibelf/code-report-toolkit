#!/usr/bin/env python3
"""
build_pdf.py — 产品级解构报告生成器
读取 analysis.md + scan_result.json + 预生成的 PNG 图表，生成 11 页中文 PDF 报告

用法:
  python build_pdf.py --scan scan_result.json --analysis analysis.md --png-dir /tmp/diagrams --output report.pdf
"""

import argparse
import json
import os
import re
import sys
import tempfile
from pathlib import Path

from report_contract import parse_analysis_md, strip_diagram_blocks, validate_analysis_contract


def check_deps():
    try:
        from reportlab.lib.pagesizes import A4  # noqa: F401
    except ImportError:
        print("缺少依赖，请运行：pip install reportlab")
        sys.exit(1)

check_deps()

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import (
    BaseDocTemplate, Frame, HRFlowable, Image, PageBreak,
    PageTemplate, Paragraph, Spacer, Table, TableStyle
)
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

# ─── 中文字体注册 ────────────────────────────────────────────────────────────

FONT_PATHS = [
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/STHeiti Light.ttc",
    "/System/Library/Fonts/Supplemental/Arial Unicode MS.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
]

CJK_FONT = "PingFang"

def register_cjk_font():
    global CJK_FONT
    for path in FONT_PATHS:
        if Path(path).exists():
            try:
                pdfmetrics.registerFont(TTFont("PingFang", path))
                CJK_FONT = "PingFang"
                return
            except Exception:
                continue
    CJK_FONT = "Helvetica"
    print("警告：未找到中文字体，中文可能无法正确显示")

# ─── Markdown 解析 ──────────────────────────────────────────────────────────

def extract_bullets(text: str) -> list:
    """从文本中提取 - 或 * 开头的 bullet 列表项。"""
    items = []
    for line in text.splitlines():
        m = re.match(r"^\s*[-*]\s+\*\*(.+?)\*\*[：:]\s*(.+)", line)
        if m:
            items.append((m.group(1), m.group(2)))
            continue
        m2 = re.match(r"^\s*[-*]\s+(.+)", line)
        if m2:
            items.append((None, m2.group(1)))
    return items


def extract_bold_sections(text: str) -> list:
    """提取 **标题N：** 格式的小节列表，返回 [(title, content), ...]。"""
    result = []
    pattern = re.split(r"\n\*\*(.+?)[：:]\*\*\n", text)
    # pattern[0] 是前言，之后是 title, content 交替
    for i in range(1, len(pattern), 2):
        title = pattern[i].strip()
        content = pattern[i+1].strip() if i+1 < len(pattern) else ""
        result.append((title, content))
    return result

# ─── 图像嵌入工具 ────────────────────────────────────────────────────────────

def _embed_image(png_path, max_w, max_h):
    try:
        from PIL import Image as PILImage
        with PILImage.open(png_path) as pil_img:
            img_w, img_h = pil_img.size
    except Exception:
        img_w, img_h = 800, 500
    ratio = min(max_w / img_w, max_h / img_h)
    return Image(png_path, width=img_w * ratio, height=img_h * ratio)


def _prepare_png_for_pdf(png_path: str) -> str:
    """裁掉 PNG 四周白边，避免图在 PDF 中因留白过大而显示过小。"""
    try:
        from PIL import Image as PILImage, ImageChops
    except Exception:
        return png_path

    try:
        with PILImage.open(png_path) as img:
            rgb = img.convert("RGB")
            bg = PILImage.new("RGB", rgb.size, (255, 255, 255))
            diff = ImageChops.difference(rgb, bg)
            bbox = diff.getbbox()
            if bbox is None:
                return png_path

            left, top, right, bottom = bbox
            padding = 12
            crop_box = (
                max(0, left - padding),
                max(0, top - padding),
                min(rgb.width, right + padding),
                min(rgb.height, bottom + padding),
            )
            cropped = rgb.crop(crop_box)
            tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
            tmp.close()
            cropped.save(tmp.name)
            return tmp.name
    except Exception:
        return png_path


def _load_diagram(png_dir: str, diagram_id: str, max_h_ratio: float = 0.5):
    """从 png_dir 中加载预生成的 PNG 图表，返回 story 片段。"""
    if not png_dir:
        return []
    png_path = os.path.join(png_dir, f"{diagram_id}.png")
    if Path(png_path).exists():
        max_w = PAGE_W - 2 * MARGIN
        max_h = PAGE_H * max_h_ratio
        prepared_path = _prepare_png_for_pdf(png_path)
        return [_embed_image(prepared_path, max_w, max_h)]
    raise FileNotFoundError(f"图表 PNG 不存在：{png_path}")

# ─── PDF 页面常量与样式 ───────────────────────────────────────────────────────

PAGE_W, PAGE_H = A4
MARGIN = 2 * cm

LAYER_COLORS = [
    ("#1971c2", "#d0ebff"),
    ("#2f9e44", "#ebfbee"),
    ("#e67700", "#fff3bf"),
    ("#9c36b5", "#f3d9fa"),
]


def make_styles():
    base = dict(fontName=CJK_FONT, leading=20)
    return {
        "cover_title": ParagraphStyle("cover_title", **base,
            fontSize=32, textColor=colors.HexColor("#1971c2"),
            spaceAfter=12, alignment=1),
        "cover_sub": ParagraphStyle("cover_sub", **base,
            fontSize=16, textColor=colors.HexColor("#495057"),
            spaceAfter=8, alignment=1),
        "cover_meta": ParagraphStyle("cover_meta", **base,
            fontSize=11, textColor=colors.HexColor("#868e96"),
            spaceAfter=6, alignment=1),
        "h1": ParagraphStyle("h1", **base,
            fontSize=22, textColor=colors.HexColor("#1971c2"),
            spaceBefore=16, spaceAfter=10),
        "h2": ParagraphStyle("h2", **base,
            fontSize=16, textColor=colors.HexColor("#2f9e44"),
            spaceBefore=12, spaceAfter=8),
        "h3": ParagraphStyle("h3", **base,
            fontSize=13, textColor=colors.HexColor("#495057"),
            spaceBefore=8, spaceAfter=4),
        "body": ParagraphStyle("body", **base,
            fontSize=11, textColor=colors.HexColor("#212529"),
            spaceAfter=6, wordWrap='CJK'),
        "bullet": ParagraphStyle("bullet", **base,
            fontSize=11, textColor=colors.HexColor("#212529"),
            spaceAfter=4, leftIndent=12, wordWrap='CJK'),
        "tradeoff": ParagraphStyle("tradeoff", **base,
            fontSize=11, textColor=colors.HexColor("#e67700"),
            spaceAfter=4, wordWrap='CJK'),
        "insight": ParagraphStyle("insight", **base,
            fontSize=12, textColor=colors.HexColor("#2f9e44"),
            spaceBefore=10, spaceAfter=4),
        "pattern_title": ParagraphStyle("pattern_title", **base,
            fontSize=13, textColor=colors.HexColor("#9c36b5"),
            spaceBefore=8, spaceAfter=4),
        "summary": ParagraphStyle("summary", **base,
            fontSize=18, textColor=colors.HexColor("#1971c2"),
            alignment=1, spaceBefore=30, spaceAfter=12),
        "caption": ParagraphStyle("caption", **base,
            fontSize=10, textColor=colors.HexColor("#868e96"),
            alignment=1, spaceAfter=6),
    }

# ─── 各章节构建 ───────────────────────────────────────────────────────────────

def build_cover(scan, analysis, styles):
    fm = analysis["frontmatter"]
    story = [Spacer(1, 4 * cm)]
    name = fm.get("project_name") or scan.get("name", "项目")
    story.append(Paragraph(name, styles["cover_title"]))
    story.append(Spacer(1, 0.4 * cm))

    one_liner = fm.get("one_liner", "")
    if one_liner:
        story.append(Paragraph(one_liner, styles["cover_sub"]))
    story.append(Spacer(1, 0.3 * cm))

    lang = fm.get("primary_language") or scan.get("primary_language", "")
    if lang:
        story.append(Paragraph(f"语言：{lang}", styles["cover_meta"]))

    story.append(Spacer(1, 1 * cm))
    sh = ParagraphStyle("sh", fontName=CJK_FONT, fontSize=11, textColor=colors.white)
    sd = ParagraphStyle("sd", fontName=CJK_FONT, fontSize=13)
    stats_data = [
        [Paragraph("语言", sh), Paragraph("文件数", sh), Paragraph("代码行数", sh)],
        [Paragraph(scan.get("primary_language", "-"), sd),
         Paragraph(str(scan.get("total_files", "-")), sd),
         Paragraph(str(scan.get("total_loc", "-")), sd)],
    ]
    t = Table(stats_data, colWidths=[5*cm, 5*cm, 5*cm], hAlign="CENTER")
    t.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#1971c2")),
        ("ALIGN", (0,0), (-1,-1), "CENTER"),
        ("FONTNAME", (0,0), (-1,-1), CJK_FONT),
        ("GRID", (0,0), (-1,-1), 0.5, colors.HexColor("#74c0fc")),
        ("TOPPADDING", (0,0), (-1,-1), 8),
        ("BOTTOMPADDING", (0,0), (-1,-1), 8),
        ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.HexColor("#e7f5ff"), colors.white]),
    ]))
    story.append(t)
    story.append(Paragraph("产品级解构报告", ParagraphStyle("rt", fontName=CJK_FONT,
        fontSize=12, textColor=colors.HexColor("#868e96"), alignment=1, spaceBefore=20)))
    story.append(PageBreak())
    return story


def build_tldr(analysis, styles):
    sec = analysis["sections"].get("TL;DR", "")
    if not sec:
        return []
    story = [Paragraph("速览 / TL;DR", styles["h1"]),
             HRFlowable(width="100%", thickness=1, color=colors.HexColor("#74c0fc")),
             Spacer(1, 0.3 * cm)]

    for key, val in extract_bullets(sec):
        if key:
            row = [[
                Paragraph(key, ParagraphStyle("tk", fontName=CJK_FONT, fontSize=11,
                    textColor=colors.HexColor("#1971c2"))),
                Paragraph(val, ParagraphStyle("tv", fontName=CJK_FONT, fontSize=11,
                    textColor=colors.HexColor("#212529"), wordWrap='CJK')),
            ]]
            t = Table(row, colWidths=[3*cm, PAGE_W - 2*MARGIN - 3*cm], hAlign="LEFT")
            t.setStyle(TableStyle([
                ("TOPPADDING", (0,0), (-1,-1), 6),
                ("BOTTOMPADDING", (0,0), (-1,-1), 6),
                ("VALIGN", (0,0), (-1,-1), "TOP"),
            ]))
            story.append(t)
        else:
            story.append(Paragraph(f"▶  {val}", styles["bullet"]))

    story.append(PageBreak())
    return story


def build_section_with_diagram(title, section_text, diagram_id, png_dir, styles, max_h_ratio=0.5):
    """通用章节构建：提取图表描述前的文字内容 + 加载图表 PNG。"""
    if not section_text:
        return []
    story = [Paragraph(title, styles["h1"]),
             HRFlowable(width="100%", thickness=1, color=colors.HexColor("#74c0fc")),
             Spacer(1, 0.3 * cm)]

    body_text = strip_diagram_blocks(section_text)

    for line in body_text.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("-") or line.startswith("*"):
            story.append(Paragraph(f"▶  {line.lstrip('-* ').strip()}", styles["bullet"]))
        else:
            story.append(Paragraph(line, styles["body"]))

    if diagram_id:
        story += _load_diagram(png_dir, diagram_id, max_h_ratio)
    story.append(PageBreak())
    return story


def build_design_decisions(analysis, png_dir, styles):
    sec = analysis["sections"].get("关键设计决策", "")
    if not sec:
        return []
    story = [Paragraph("关键设计决策 — 为什么这样", styles["h1"]),
             HRFlowable(width="100%", thickness=1, color=colors.HexColor("#74c0fc")),
             Spacer(1, 0.3 * cm)]

    decisions = extract_bold_sections(strip_diagram_blocks(sec))
    for i, (title, content) in enumerate(decisions):
        story.append(Paragraph(f"{i+1}. {title}", styles["h3"]))
        for line in content.splitlines():
            line = line.strip()
            if not line:
                continue
            if "取舍" in line or "tradeoff" in line.lower():
                story.append(Paragraph(f"⚖  {line}", styles["tradeoff"]))
            elif line.startswith("-"):
                story.append(Paragraph(line.lstrip("- "), styles["body"]))
            else:
                story.append(Paragraph(line, styles["body"]))
        if i < len(decisions) - 1:
            story.append(HRFlowable(width="100%", thickness=0.5,
                color=colors.HexColor("#dee2e6"), spaceAfter=4))

    diagram = analysis["diagrams"].get("关键设计决策")
    if diagram:
        story += _load_diagram(png_dir, diagram["id"])
    story.append(PageBreak())
    return story


def build_patterns(analysis, png_dir, styles):
    sec = analysis["sections"].get("可复用设计模式", "")
    if not sec:
        return []
    story = [Paragraph("可复用设计模式 — 能复用什么", styles["h1"]),
             HRFlowable(width="100%", thickness=1, color=colors.HexColor("#74c0fc")),
             Spacer(1, 0.3 * cm)]

    patterns = extract_bold_sections(strip_diagram_blocks(sec))
    for title, content in patterns:
        story.append(Paragraph(f"▶ {title}", styles["pattern_title"]))
        for line in content.splitlines():
            line = line.strip()
            if not line:
                continue
            if line.startswith("-"):
                story.append(Paragraph(line.lstrip("- "), styles["bullet"]))
            else:
                story.append(Paragraph(line, styles["body"]))
        story.append(Spacer(1, 0.2 * cm))

    diagram = analysis["diagrams"].get("可复用设计模式")
    if diagram:
        story += _load_diagram(png_dir, diagram["id"])
    story.append(PageBreak())
    return story


def build_insights(analysis, styles):
    sec = analysis["sections"].get("启发与迁移", "")
    if not sec:
        return []
    story = [Paragraph("启发与迁移 — 让知识变成自己的", styles["h1"]),
             HRFlowable(width="100%", thickness=1, color=colors.HexColor("#74c0fc")),
             Spacer(1, 0.3 * cm)]

    for line in sec.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("-"):
            text = line.lstrip("- ").strip()
            if "可以用于" in text or "applicable" in text.lower():
                story.append(Paragraph(f"→  {text}", styles["body"]))
            else:
                story.append(Paragraph(f"★  {text}", styles["insight"]))
        else:
            story.append(Paragraph(line, styles["body"]))
        story.append(Spacer(1, 0.1 * cm))

    story.append(PageBreak())
    return story


def build_summary(analysis, styles):
    fm = analysis["frontmatter"]
    one_liner = fm.get("one_liner", "")
    sec = analysis["sections"].get("本质总结", one_liner)
    text = sec.strip() or one_liner
    story = [Paragraph("本质总结", styles["h1"]),
             HRFlowable(width="100%", thickness=1, color=colors.HexColor("#74c0fc")),
             Spacer(1, 1.5 * cm)]
    if text:
        story.append(Paragraph(text, styles["summary"]))
    story.append(HRFlowable(width="80%", thickness=2, color=colors.HexColor("#1971c2"),
        hAlign="CENTER", spaceAfter=0))
    return story

# ─── 主程序 ───────────────────────────────────────────────────────────────────

def build_pdf(scan_path, analysis_md_path, png_dir, output_path):
    register_cjk_font()

    with open(scan_path, encoding="utf-8") as f:
        scan = json.load(f)

    analysis = parse_analysis_md(analysis_md_path)
    contract_errors = validate_analysis_contract(analysis)
    if contract_errors:
        raise ValueError("analysis.md 校验失败：\n- " + "\n- ".join(contract_errors))
    secs = analysis["sections"]
    styles = make_styles()

    print("生成各章节内容...")
    story = []
    story += build_cover(scan, analysis, styles)
    story += build_tldr(analysis, styles)
    story += build_section_with_diagram(
        "问题与定位 — 为什么存在", secs.get("问题与定位", ""),
        analysis["diagrams"]["问题与定位"]["id"], png_dir, styles)
    story += build_section_with_diagram(
        "核心用户闭环 — 怎么运转", secs.get("核心用户闭环", ""),
        analysis["diagrams"]["核心用户闭环"]["id"], png_dir, styles, max_h_ratio=0.5)
    story += build_section_with_diagram(
        "产品能力结构 — 怎么组成", secs.get("产品能力结构", ""),
        analysis["diagrams"]["产品能力结构"]["id"], png_dir, styles, max_h_ratio=0.45)
    story += build_design_decisions(analysis, png_dir, styles)
    story += build_section_with_diagram(
        "产品哲学 — 偏向哪边", secs.get("产品哲学", ""),
        analysis["diagrams"]["产品哲学"]["id"], png_dir, styles)
    story += build_section_with_diagram(
        "主动取舍 — 放弃了什么", secs.get("主动取舍", ""),
        analysis["diagrams"].get("主动取舍", {}).get("id"), png_dir, styles)
    story += build_patterns(analysis, png_dir, styles)
    story += build_insights(analysis, styles)
    story += build_summary(analysis, styles)

    print(f"输出 PDF：{output_path}")
    doc = BaseDocTemplate(
        output_path,
        pagesize=A4,
        leftMargin=MARGIN, rightMargin=MARGIN,
        topMargin=MARGIN, bottomMargin=MARGIN,
    )
    frame = Frame(MARGIN, MARGIN, PAGE_W - 2*MARGIN, PAGE_H - 2*MARGIN, id="main")
    template = PageTemplate(id="main", frames=[frame])
    doc.addPageTemplates([template])
    doc.build(story)
    print(f"✓ 报告已生成：{output_path}")


def main():
    parser = argparse.ArgumentParser(description="生成产品级解构 PDF 报告")
    parser.add_argument("--scan", "-s", required=True, help="scan_result.json 路径")
    parser.add_argument("--analysis", "-a", required=True, help="analysis.md 路径")
    parser.add_argument("--png-dir", "-p", default=None, help="预生成图表 PNG 所在目录")
    parser.add_argument("--output", "-o", default="report.pdf", help="输出 PDF 路径")
    args = parser.parse_args()

    for p in [args.scan, args.analysis]:
        if not Path(p).exists():
            print(f"错误：文件不存在：{p}")
            sys.exit(1)

    build_pdf(args.scan, args.analysis, args.png_dir, args.output)


if __name__ == "__main__":
    main()
