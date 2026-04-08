#!/usr/bin/env python3
"""
build_pdf_html.py — analysis.md -> HTML/CSS -> PDF
使用 Markdown 渲染和浏览器打印生成更自然的文档型 PDF。
"""

import argparse
import html
import json
import sys
import tempfile
from pathlib import Path

from report_contract import parse_analysis_md, strip_diagram_blocks, validate_analysis_contract

try:
    import markdown
except ImportError:
    print("缺少依赖，请运行：/tmp/code-report-toolkit-venv/bin/pip install markdown")
    sys.exit(1)

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    print("缺少依赖，请运行：/tmp/code-report-toolkit-venv/bin/pip install playwright")
    sys.exit(1)

try:
    from PIL import Image, ImageChops
except ImportError:
    print("缺少依赖，请运行：/tmp/code-report-toolkit-venv/bin/pip install pillow")
    sys.exit(1)


SECTION_TITLES = [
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

SECTION_CLASSES = {
    "TL;DR": "text-heavy",
    "问题与定位": "text-heavy",
    "核心用户闭环": "visual-heavy",
    "产品能力结构": "visual-heavy",
    "关键设计决策": "text-heavy",
    "产品哲学": "balanced",
    "主动取舍": "text-heavy",
    "可复用设计模式": "visual-heavy",
    "启发与迁移": "text-heavy",
    "本质总结": "summary",
}

SECTION_LABELS = {
    "TL;DR": "速览 / TL;DR",
    "问题与定位": "问题与定位",
    "核心用户闭环": "核心用户闭环",
    "产品能力结构": "产品能力结构",
    "关键设计决策": "关键设计决策",
    "产品哲学": "产品哲学",
    "主动取舍": "主动取舍",
    "可复用设计模式": "可复用设计模式",
    "启发与迁移": "启发与迁移",
    "本质总结": "本质总结",
}


def _read_css() -> str:
    css_path = Path(__file__).resolve().parent / "templates" / "report.css"
    return css_path.read_text(encoding="utf-8")


def _load_scan(scan_path: str) -> dict:
    with open(scan_path, encoding="utf-8") as handle:
        return json.load(handle)


def _load_bundle(bundle_path: str) -> dict:
    with open(bundle_path, encoding="utf-8") as handle:
        return json.load(handle)


def _render_markdown(text: str) -> str:
    if not text.strip():
        return ""
    return markdown.markdown(
        text,
        extensions=["extra", "sane_lists", "nl2br"],
        output_format="html5",
    )


def _build_cover(scan: dict, analysis: dict) -> str:
    fm = analysis["frontmatter"]
    project_name = html.escape(fm.get("project_name") or scan.get("name", "项目"))
    one_liner = html.escape(fm.get("one_liner", ""))
    primary_language = html.escape(fm.get("primary_language") or scan.get("primary_language", ""))
    total_files = scan.get("total_files", "-")
    total_loc = scan.get("total_loc", "-")

    return f"""
    <section class="cover">
      <div class="cover-inner">
        <p class="eyebrow">Product Code Teardown</p>
        <h1>{project_name}</h1>
        <p class="one-liner">{one_liner}</p>
        <div class="meta-grid">
          <div><span>语言</span><strong>{primary_language}</strong></div>
          <div><span>文件数</span><strong>{total_files}</strong></div>
          <div><span>代码行数</span><strong>{total_loc}</strong></div>
        </div>
      </div>
    </section>
    """


def _trim_diagram_image(source_path: Path, output_dir: Path) -> Path:
    """裁掉 PNG 四周的纯白留白，保留一个很小的安全边距。"""
    target_path = output_dir / source_path.name

    with Image.open(source_path) as img:
        rgb = img.convert("RGB")
        bg = Image.new("RGB", rgb.size, (255, 255, 255))
        diff = ImageChops.difference(rgb, bg)
        bbox = diff.getbbox()

        if bbox is None:
            rgb.save(target_path)
            return target_path

        left, top, right, bottom = bbox
        padding = 12
        crop_box = (
            max(0, left - padding),
            max(0, top - padding),
            min(rgb.width, right + padding),
            min(rgb.height, bottom + padding),
        )
        rgb.crop(crop_box).save(target_path)

    return target_path


def _build_section_html(title: str, analysis: dict, png_dir: str | None, prepared_png_dir: str | None) -> str:
    raw_text = analysis["sections"].get(title, "")
    body_text = strip_diagram_blocks(raw_text)
    body_html = _render_markdown(body_text)
    diagram_html = ""
    section_classes = ["report-section", SECTION_CLASSES.get(title, "text-heavy")]
    diagram = analysis["diagrams"].get(title)
    if diagram and prepared_png_dir:
        png_path = Path(prepared_png_dir) / f"{diagram['id']}.png"
        if png_path.exists():
            section_classes.append("has-diagram")
            diagram_html = f"""
            <div class="section-diagram">
              <figure class="diagram">
                <img src="{png_path.resolve().as_uri()}" alt="{html.escape(diagram.get('title') or title)}" />
              </figure>
            </div>
            """

    return f"""
    <section class="{' '.join(section_classes)}">
      <div class="section-header">
        <p class="section-kicker">{html.escape(title)}</p>
        <h2>{html.escape(SECTION_LABELS.get(title, title))}</h2>
      </div>
      <div class="section-body">
        <div class="section-copy">
          {body_html}
        </div>
        {diagram_html}
      </div>
    </section>
    """


def _prepare_diagram_assets(analysis: dict, png_dir: str | None, output_dir: Path) -> str | None:
    if not png_dir:
        return None

    source_dir = Path(png_dir)
    prepared_dir = output_dir / "prepared_diagrams"
    prepared_dir.mkdir(parents=True, exist_ok=True)

    for spec in analysis["diagrams"].values():
        source_path = source_dir / f"{spec['id']}.png"
        if source_path.exists():
            _trim_diagram_image(source_path, prepared_dir)

    return str(prepared_dir)


def _build_html(scan: dict, analysis: dict, png_dir: str | None, prepared_png_dir: str | None) -> str:
    css = _read_css()
    sections_html = [_build_cover(scan, analysis)]
    for title in SECTION_TITLES:
        if analysis["sections"].get(title):
            sections_html.append(_build_section_html(title, analysis, png_dir, prepared_png_dir))

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{html.escape(analysis['frontmatter'].get('project_name', 'Report'))}</title>
  <style>
  {css}
  </style>
</head>
<body>
  <main class="report">
    {''.join(sections_html)}
  </main>
</body>
</html>
"""


def build_pdf(scan_path: str, analysis_path: str, png_dir: str | None, output_path: str) -> None:
    scan = _load_scan(scan_path)
    analysis = parse_analysis_md(analysis_path)
    contract_errors = validate_analysis_contract(analysis)
    if contract_errors:
        raise ValueError("analysis.md 校验失败：\n- " + "\n- ".join(contract_errors))

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        prepared_png_dir = _prepare_diagram_assets(analysis, png_dir, tmp_path)
        html_doc = _build_html(scan, analysis, png_dir, prepared_png_dir)
        html_path = tmp_path / "report.html"
        html_path.write_text(html_doc, encoding="utf-8")

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto(html_path.resolve().as_uri(), wait_until="networkidle")
            page.pdf(
                path=output_path,
                format="A4",
                print_background=True,
                margin={"top": "14mm", "right": "14mm", "bottom": "16mm", "left": "14mm"},
            )
            browser.close()


def _resolve_inputs(args: argparse.Namespace) -> tuple[str, str, str | None, str]:
    if args.bundle:
        bundle = _load_bundle(args.bundle)
        scan_path = bundle.get("scan_path")
        analysis_path = bundle.get("analysis_path")
        png_dir = args.png_dir if args.png_dir is not None else bundle.get("png_dir")
        output_path = args.output if args.output is not None else bundle.get("output_pdf_path")
        missing = [name for name, value in {
            "scan_path": scan_path,
            "analysis_path": analysis_path,
            "output_pdf_path": output_path,
        }.items() if not value]
        if missing:
            raise ValueError("bundle 缺少字段：" + ", ".join(missing))
        return scan_path, analysis_path, png_dir, output_path

    if not args.scan or not args.analysis or not args.output:
        raise ValueError("未使用 --bundle 时，必须提供 --scan、--analysis、--output")
    return args.scan, args.analysis, args.png_dir, args.output


def main() -> None:
    parser = argparse.ArgumentParser(description="使用 HTML/CSS 渲染产品级解构 PDF")
    parser.add_argument("--bundle", "-b", help="report_bundle.json 路径")
    parser.add_argument("--scan", "-s", help="scan_result.json 路径")
    parser.add_argument("--analysis", "-a", help="analysis.md 路径")
    parser.add_argument("--png-dir", "-p", default=None, help="图表 PNG 目录")
    parser.add_argument("--output", "-o", help="输出 PDF 路径")
    args = parser.parse_args()

    scan_path, analysis_path, png_dir, output_path = _resolve_inputs(args)

    for path in [scan_path, analysis_path]:
        if not Path(path).exists():
            print(f"错误：文件不存在：{path}")
            sys.exit(1)

    build_pdf(scan_path, analysis_path, png_dir, output_path)
    print(f"✓ 报告已生成：{output_path}")


if __name__ == "__main__":
    main()
