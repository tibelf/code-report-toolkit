#!/usr/bin/env python3
"""
render_to_png.py — Excalidraw 图表渲染器
将 excalidraw elements（简化格式或完整格式）渲染为 PNG 图片

用法（CLI）:
  python render_to_png.py --input elements.json --output out.png
  python render_to_png.py --input diagram.excalidraw --output out.png --save-excalidraw kept.excalidraw

依赖:
  pip install pillow numpy playwright
  playwright install chromium
  npm install -g excalidraw-cli
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile


def _estimate_label_size(text, font_size=14):
    """估算文本标签所需尺寸（像素），支持中文全角字符。"""
    lines = text.split("\n")
    max_w = 0
    for line in lines:
        width = 0
        for ch in line:
            if "\u4e00" <= ch <= "\u9fff" or "\u3000" <= ch <= "\u303f" or "\uff00" <= ch <= "\uffef":
                width += font_size
            else:
                width += font_size * 0.62
        max_w = max(max_w, width)
    height = len(lines) * font_size * 1.5
    return max_w, height


def expand_labels(elements):
    """
    将简化格式的 label: {text} 展开为 excalidraw 需要的 shape + boundText。
    """
    result = []
    extra_texts = []
    for el in elements:
        bound_elements = el.get("boundElements") or []
        label = el.get("label")
        if label and isinstance(label, dict) and label.get("text"):
            el = dict(el)
            text_id = el["id"] + "_lbl"
            label_text = label["text"]
            el.pop("label")

            if el.get("type") in ("rectangle", "diamond", "ellipse"):
                txt_w, txt_h = _estimate_label_size(label_text, font_size=14)
                needed_w = txt_w + 32
                needed_h = txt_h + 24
                el["width"] = max(el.get("width", 160), needed_w)
                el["height"] = max(el.get("height", 60), needed_h)
                el["boundElements"] = bound_elements + [{"id": text_id, "type": "text"}]
                text_el = {
                    "type": "text",
                    "id": text_id,
                    "x": el["x"],
                    "y": el["y"] + el.get("height", 60) * 0.25,
                    "width": el.get("width", 160),
                    "height": el.get("height", 60) * 0.5,
                    "text": label_text,
                    "originalText": label_text,
                    "fontSize": 14,
                    "fontFamily": 5,
                    "textAlign": "center",
                    "verticalAlign": "middle",
                    "containerId": el["id"],
                    "strokeColor": el.get("strokeColor", "#000000"),
                    "fillStyle": "solid",
                    "strokeWidth": 1,
                    "roughness": 1,
                    "opacity": 100,
                }
            elif el.get("type") == "arrow":
                points = el.get("points", [[0, 0], [0, 60]])
                mid_x = el["x"] + (points[0][0] + points[-1][0]) / 2
                mid_y = el["y"] + (points[0][1] + points[-1][1]) / 2
                el["boundElements"] = bound_elements + [{"id": text_id, "type": "text"}]
                text_el = {
                    "type": "text",
                    "id": text_id,
                    "x": mid_x - 40,
                    "y": mid_y - 12,
                    "width": 80,
                    "height": 24,
                    "text": label_text,
                    "originalText": label_text,
                    "fontSize": 12,
                    "fontFamily": 5,
                    "textAlign": "center",
                    "verticalAlign": "middle",
                    "containerId": el["id"],
                    "strokeColor": "#495057",
                    "fillStyle": "solid",
                    "strokeWidth": 1,
                    "roughness": 1,
                    "opacity": 100,
                }
            else:
                text_el = None

            if text_el:
                extra_texts.append(text_el)
        result.append(el)
    return result + extra_texts


EXCALIDRAW_TEMPLATE = {
    "type": "excalidraw",
    "version": 2,
    "source": "https://excalidraw.com",
    "elements": [],
    "appState": {"gridSize": None, "viewBackgroundColor": "#ffffff"},
    "files": {},
}


def _autocrop_whitespace(src, dst, padding=24):
    """自动裁剪 PNG 图片的白边，保留 padding 像素边距。"""
    try:
        from PIL import Image as PILImage
        import numpy as np

        img = PILImage.open(src).convert("RGBA")
        bg = PILImage.new("RGBA", img.size, (255, 255, 255, 255))
        bg.paste(img, mask=img.split()[3])
        rgb = bg.convert("RGB")
        arr = np.array(rgb)
        mask = (arr < 240).any(axis=2)
        rows = mask.any(axis=1)
        cols = mask.any(axis=0)
        if rows.any() and cols.any():
            rmin, rmax = np.where(rows)[0][[0, -1]]
            cmin, cmax = np.where(cols)[0][[0, -1]]
            height, width = arr.shape[:2]
            rmin = max(0, rmin - padding)
            rmax = min(height, rmax + padding)
            cmin = max(0, cmin - padding)
            cmax = min(width, cmax + padding)
            cropped = img.crop((cmin, rmin, cmax, rmax))
        else:
            cropped = img
        result = PILImage.new("RGB", cropped.size, (255, 255, 255))
        result.paste(cropped, mask=cropped.split()[3] if cropped.mode == "RGBA" else None)
        result.save(dst, "PNG")
    except ImportError:
        shutil.copy(src, dst)
    except Exception as exc:
        print(f"  裁剪失败（{exc}），使用原图")
        shutil.copy(src, dst)


def render_excalidraw_to_png(elements, output_png, save_excalidraw=None):
    """将 elements 渲染为 PNG。"""
    with tempfile.TemporaryDirectory() as tmpdir:
        excalidraw_path = os.path.join(tmpdir, "diagram.excalidraw")
        doc = dict(EXCALIDRAW_TEMPLATE)
        doc["elements"] = expand_labels(elements)
        with open(excalidraw_path, "w", encoding="utf-8") as handle:
            json.dump(doc, handle, ensure_ascii=False)

        if save_excalidraw:
            shutil.copy(excalidraw_path, save_excalidraw)

        try:
            result = subprocess.run(
                ["excalidraw", "export", excalidraw_path],
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            output = result.stdout.strip()
            url = None
            for line in output.splitlines():
                line = line.strip()
                if line.startswith("https://excalidraw.com"):
                    url = line
                    break
                if "URL:" in line:
                    candidate = line.split("URL:", 1)[1].strip()
                    if candidate.startswith("https://"):
                        url = candidate
                        break
            if not url:
                print(f"  警告：excalidraw export 未返回 URL，输出：{output[:200]}")
                return False
        except subprocess.TimeoutExpired:
            print("  警告：excalidraw export 超时")
            return False
        except FileNotFoundError:
            print("  警告：excalidraw-cli 未安装，请运行：npm install -g excalidraw-cli")
            return False

        try:
            from playwright.sync_api import sync_playwright

            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=True)
                page = browser.new_page(viewport={"width": 1400, "height": 900})
                page.goto(url, wait_until="networkidle", timeout=30000)
                page.wait_for_selector("canvas", timeout=15000)
                page.wait_for_timeout(2000)
                page.evaluate(
                    """() => {
                        const selectors = [
                            '.App-menu', '.App-toolbar', '.layer-ui__wrapper',
                            '.undo-redo-buttons', '.zoom-actions', '.app-menu'
                        ];
                        selectors.forEach((selector) => {
                            document.querySelectorAll(selector).forEach((el) => el.remove());
                        });
                    }"""
                )
                page.wait_for_timeout(500)
                canvas = page.query_selector("canvas")
                tmp_png = output_png + ".raw.png"
                if canvas:
                    canvas.screenshot(path=tmp_png)
                else:
                    page.screenshot(path=tmp_png, full_page=False)
                browser.close()
            _autocrop_whitespace(tmp_png, output_png, padding=24)
            os.remove(tmp_png)
            return True
        except Exception as exc:
            print(f"  警告：Playwright 截图失败：{exc}")
            return False


def render_excalidraw_file_to_png(excalidraw_path, output_png, save_excalidraw=None):
    """直接从 .excalidraw 文件或 elements 数组 JSON 渲染为 PNG。"""
    with open(excalidraw_path, encoding="utf-8") as handle:
        data = json.load(handle)

    if isinstance(data, list):
        elements = data
    elif isinstance(data, dict) and "elements" in data:
        elements = data["elements"]
    else:
        print(f"  错误：无法识别的 JSON 格式：{list(data.keys())[:5]}")
        return False

    return render_excalidraw_to_png(elements, output_png, save_excalidraw=save_excalidraw)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Render excalidraw elements to PNG")
    parser.add_argument("--input", required=True, help="输入文件：elements JSON 数组 或 完整 .excalidraw 文件")
    parser.add_argument("--output", required=True, help="输出 PNG 文件路径")
    parser.add_argument("--save-excalidraw", help="保存中间 .excalidraw 文件到此路径（可选）")
    args = parser.parse_args()

    ok = render_excalidraw_file_to_png(args.input, args.output, save_excalidraw=args.save_excalidraw)
    if ok:
        print(f"✓ PNG 已生成：{args.output}")
    else:
        print("✗ 渲染失败")
        sys.exit(1)
