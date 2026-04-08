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


PATTERN_PANEL_MIN_WIDTH = 220
PATTERN_PANEL_MIN_HEIGHT = 240
PATTERN_PANEL_HEADER_HEIGHT = 48
PATTERN_PANEL_TOP_PADDING = 22
PATTERN_PANEL_BOTTOM_PADDING = 24
PATTERN_PANEL_TITLE_FONT_SIZE = 16
LAYER_BAND_MIN_WIDTH = 320
LAYER_BAND_MAX_HEIGHT = 120
LAYER_BAND_PADDING_X = 16
LAYER_BAND_BASE_GAP = 18
LAYER_BAND_MIN_GAP = 8
LAYER_BAND_ROW_GAP = 14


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


def _get_label_text(el):
    label = el.get("label")
    if isinstance(label, dict) and label.get("text"):
        return label["text"]
    if el.get("text"):
        return str(el["text"])
    return ""


def _estimate_expanded_shape_size(el):
    el_type = el.get("type")
    if el_type not in ("rectangle", "diamond", "ellipse"):
        return el.get("width", 0), el.get("height", 0)

    label_text = _get_label_text(el)
    if not label_text:
        return el.get("width", 0), el.get("height", 0)

    txt_w, txt_h = _estimate_label_size(label_text, font_size=14)
    needed_w = txt_w + 32
    needed_h = txt_h + 24
    return max(el.get("width", 160), needed_w), max(el.get("height", 60), needed_h)


def _element_bounds(el):
    x = el.get("x", 0)
    y = el.get("y", 0)
    el_type = el.get("type")

    if el_type == "arrow":
        points = el.get("points") or [[0, 0], [0, 0]]
        xs = [x + pt[0] for pt in points]
        ys = [y + pt[1] for pt in points]
        return min(xs), min(ys), max(xs), max(ys)

    width = el.get("width", 0)
    height = el.get("height", 0)
    return x, y, x + width, y + height


def _is_pattern_panel_candidate(el):
    if el.get("type") != "rectangle":
        return False
    if el.get("width", 0) < PATTERN_PANEL_MIN_WIDTH:
        return False
    if el.get("height", 0) < PATTERN_PANEL_MIN_HEIGHT:
        return False
    label = el.get("label")
    text = ""
    if isinstance(label, dict):
        text = (label.get("text") or "").strip()
    elif el.get("text"):
        text = str(el.get("text")).strip()
    return bool(text)


def _is_layer_band_candidate(el):
    if el.get("type") != "rectangle":
        return False
    if el.get("width", 0) < LAYER_BAND_MIN_WIDTH:
        return False
    if el.get("height", 0) > LAYER_BAND_MAX_HEIGHT:
        return False
    return True


def _extract_panel_title(panel):
    label = panel.get("label")
    if isinstance(label, dict) and label.get("text"):
        title = label["text"]
        panel.pop("label", None)
        return title
    if panel.get("text"):
        title = panel["text"]
        panel.pop("text", None)
        return title
    return ""


def _make_panel_header_text(panel, title):
    return {
        "type": "text",
        "id": f"{panel['id']}_header",
        "x": panel["x"] + 16,
        "y": panel["y"] + 12,
        "width": max(panel.get("width", 240) - 32, 120),
        "height": 24,
        "text": title,
        "originalText": title,
        "fontSize": PATTERN_PANEL_TITLE_FONT_SIZE,
        "fontFamily": 5,
        "textAlign": "center",
        "verticalAlign": "middle",
        "strokeColor": panel.get("strokeColor", "#1e1e1e"),
        "fillStyle": "solid",
        "strokeWidth": 1,
        "roughness": 1,
        "opacity": 100,
        "boundElements": None,
        "updated": 1,
    }


def _normalize_pattern_structure_panels(elements):
    panel_candidates = [dict(el) for el in elements if _is_pattern_panel_candidate(el)]
    if len(panel_candidates) < 3:
        return elements

    panels = sorted(panel_candidates, key=lambda item: item.get("x", 0))
    panel_ids = {panel["id"] for panel in panels}
    normalized = []
    panel_children = {panel["id"]: [] for panel in panels}

    for el in elements:
        if el.get("id") in panel_ids:
            continue
        bounds = _element_bounds(el)
        center_x = (bounds[0] + bounds[2]) / 2
        center_y = (bounds[1] + bounds[3]) / 2
        owner_id = None
        for panel in panels:
            px1, py1, px2, py2 = _element_bounds(panel)
            if px1 <= center_x <= px2 and py1 <= center_y <= py2:
                owner_id = panel["id"]
                break
        if owner_id:
            panel_children[owner_id].append(dict(el))
        else:
            normalized.append(dict(el))

    header_texts = []
    shared_height = max(panel.get("height", PATTERN_PANEL_MIN_HEIGHT) for panel in panels)
    shifted_children = {}

    for panel in panels:
        title = _extract_panel_title(panel)
        if title:
            header_texts.append(_make_panel_header_text(panel, title))

        children = panel_children.get(panel["id"], [])
        if not children:
            shifted_children[panel["id"]] = []
            continue

        current_top = min(_element_bounds(child)[1] for child in children)
        target_top = panel["y"] + PATTERN_PANEL_HEADER_HEIGHT + PATTERN_PANEL_TOP_PADDING
        shift_y = max(0, target_top - current_top)

        moved_children = []
        for child in children:
            child = dict(child)
            child["y"] = child.get("y", 0) + shift_y
            moved_children.append(child)

        shifted_children[panel["id"]] = moved_children
        child_bottom = max(_element_bounds(child)[3] for child in moved_children)
        required_height = child_bottom - panel["y"] + PATTERN_PANEL_BOTTOM_PADDING
        shared_height = max(shared_height, required_height)

    for panel in panels:
        panel["height"] = shared_height
        normalized.append(panel)
        normalized.extend(shifted_children.get(panel["id"], []))

    normalized.extend(header_texts)
    return normalized


def _normalize_layered_band_panels(elements):
    band_candidates = [dict(el) for el in elements if _is_layer_band_candidate(el)]
    if len(band_candidates) < 2:
        return elements

    bands = sorted(band_candidates, key=lambda item: item.get("y", 0))
    band_ids = {band["id"] for band in bands}
    normalized = []
    band_children = {band["id"]: [] for band in bands}

    for el in elements:
        if el.get("id") in band_ids:
            continue
        bounds = _element_bounds(el)
        center_x = (bounds[0] + bounds[2]) / 2
        center_y = (bounds[1] + bounds[3]) / 2
        owner_id = None
        for band in bands:
            bx1, by1, bx2, by2 = _element_bounds(band)
            if bx1 <= center_x <= bx2 and by1 <= center_y <= by2:
                owner_id = band["id"]
                break
        if owner_id:
            band_children[owner_id].append(dict(el))
        else:
            normalized.append(dict(el))

    child_shape_ids = set()
    max_child_width = 0
    max_child_height = 0

    for children in band_children.values():
        for child in children:
            if child.get("type") not in ("rectangle", "diamond", "ellipse"):
                continue
            child_shape_ids.add(child["id"])
            width, height = _estimate_expanded_shape_size(child)
            max_child_width = max(max_child_width, width)
            max_child_height = max(max_child_height, height)

    if not child_shape_ids:
        return elements

    band_width = max(band.get("width", LAYER_BAND_MIN_WIDTH) for band in bands)
    for band in bands:
        shapes = [child for child in band_children[band["id"]] if child.get("id") in child_shape_ids]
        if not shapes:
            continue

        shape_count = len(shapes)
        inner_padding = LAYER_BAND_PADDING_X
        gap = LAYER_BAND_BASE_GAP
        single_row_width = shape_count * max_child_width + max(0, shape_count - 1) * gap
        min_required_width = single_row_width + inner_padding * 2
        band_width = max(band_width, min_required_width)

        available_width = band_width - inner_padding * 2
        if shape_count > 1 and single_row_width > available_width:
            gap = max(
                LAYER_BAND_MIN_GAP,
                (available_width - shape_count * max_child_width) / (shape_count - 1),
            )
        available_width = band_width - inner_padding * 2
        single_row_width = shape_count * max_child_width + max(0, shape_count - 1) * gap
        use_two_rows = single_row_width > available_width and shape_count > 1

        if use_two_rows:
            split = (shape_count + 1) // 2
            row_counts = [split, shape_count - split]
            row_widths = []
            for row_count in row_counts:
                if row_count <= 0:
                    row_widths.append(0)
                else:
                    row_widths.append(row_count * max_child_width + max(0, row_count - 1) * gap)
            band_width = max(band_width, max(row_widths) + inner_padding * 2)

    band_left = min(band.get("x", 0) for band in bands)
    band_center_x = band_left + band_width / 2

    adjusted_children = {}
    for band in bands:
        band["x"] = band_left
        band["width"] = band_width
        children = []
        shapes = []
        for child in band_children[band["id"]]:
            child = dict(child)
            if child.get("id") in child_shape_ids:
                child["width"] = max_child_width
                child["height"] = max_child_height
                shapes.append(child)
            children.append(child)

        shapes.sort(key=lambda item: item.get("x", 0))
        shape_count = len(shapes)
        inner_padding = LAYER_BAND_PADDING_X
        gap = LAYER_BAND_BASE_GAP
        available_width = band_width - inner_padding * 2
        single_row_width = shape_count * max_child_width + max(0, shape_count - 1) * gap
        if shape_count > 1 and single_row_width > available_width:
            gap = max(
                LAYER_BAND_MIN_GAP,
                (available_width - shape_count * max_child_width) / (shape_count - 1),
            )
        single_row_width = shape_count * max_child_width + max(0, shape_count - 1) * gap
        use_two_rows = single_row_width > available_width and shape_count > 1

        row_shapes = [shapes] if not use_two_rows else [shapes[: (shape_count + 1) // 2], shapes[(shape_count + 1) // 2 :]]
        row_y_positions = []
        if len(row_shapes) == 1:
            row_y_positions = [band["y"] + (band["height"] - max_child_height) / 2]
        else:
            total_rows_height = max_child_height * 2 + LAYER_BAND_ROW_GAP
            band["height"] = max(band["height"], total_rows_height + 24)
            top_y = band["y"] + (band["height"] - total_rows_height) / 2
            row_y_positions = [top_y, top_y + max_child_height + LAYER_BAND_ROW_GAP]

        moved = {}
        for row_shapes_items, row_y in zip(row_shapes, row_y_positions):
            row_count = len(row_shapes_items)
            if row_count == 0:
                continue
            row_width = row_count * max_child_width + max(0, row_count - 1) * gap
            start_x = band_center_x - row_width / 2
            for index, child in enumerate(row_shapes_items):
                child["x"] = start_x + index * (max_child_width + gap)
                child["y"] = row_y
                moved[child["id"]] = child

        adjusted = []
        for child in children:
            adjusted.append(moved.get(child["id"], child))
        adjusted_children[band["id"]] = adjusted
        normalized.append(band)
        normalized.extend(adjusted)

    for el in normalized:
        if el.get("type") != "arrow":
            continue
        points = el.get("points") or []
        if len(points) != 2:
            continue
        if abs(points[0][0] - points[1][0]) > 1:
            continue
        el["x"] = band_center_x

    return normalized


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
        normalized = _normalize_pattern_structure_panels(elements)
        normalized = _normalize_layered_band_panels(normalized)
        doc["elements"] = expand_labels(normalized)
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
                page.goto(url, wait_until="networkidle", timeout=90000)
                page.wait_for_selector("canvas", timeout=60000)
                # Wait for "Loading scene..." to disappear
                try:
                    page.wait_for_function(
                        "() => !document.body.innerText.includes('Loading scene')",
                        timeout=60000
                    )
                except Exception:
                    pass
                # Extra wait to ensure canvas has fully rendered
                page.wait_for_timeout(8000)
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
