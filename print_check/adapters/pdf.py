"""真实 PDF 页框与字体资源读取：只返回文件里实际声明的内容。"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, cast

import pypdfium2 as pdfium
from pypdf import PdfReader
from pypdf.generic import IndirectObject

MM_PER_POINT = 25.4 / 72
SUBSET_PREFIX = re.compile(r"^[A-Z]{6}\+")


class PdfError(ValueError):
    """用户可纠正的 PDF 读取错误。"""


def _rect(value: Any) -> list[float] | None:
    if value is None:
        return None
    try:
        obj = cast(Any, value.get_object() if isinstance(value, IndirectObject) else value)
        coords = [float(v) for v in obj]
    except (TypeError, ValueError):
        return None
    if len(coords) != 4:
        return None
    x1, y1, x2, y2 = coords
    return [min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)]


def _box(page: Any, key: str) -> tuple[list[float] | None, str]:
    raw = page.get_inherited(key)
    rect = _rect(raw)
    if rect:
        return rect, key[1:]
    if key == "/TrimBox":
        for fallback in ("/CropBox", "/MediaBox"):
            rect = _rect(page.get_inherited(fallback))
            if rect:
                return rect, fallback[1:]
    return None, ""


def _descriptor(font: dict[str, Any]) -> Any:
    if font.get("/FontDescriptor") is not None:
        return font["/FontDescriptor"].get_object()
    descendants = font.get("/DescendantFonts")
    if descendants:
        try:
            child = descendants[0].get_object()
            if child.get("/FontDescriptor") is not None:
                return child["/FontDescriptor"].get_object()
        except (AttributeError, IndexError, TypeError):
            pass
    return None


def _font_entry(name: str, font: Any) -> dict[str, Any]:
    base = str(font.get("/BaseFont") or font.get("/Name") or name)
    base = SUBSET_PREFIX.sub("", base)
    subtype = str(font.get("/Subtype") or "未知")
    descriptor = _descriptor(font)
    embedded = any(k in descriptor for k in ("/FontFile", "/FontFile2", "/FontFile3")) if descriptor else False
    return {
        "key": name,
        "name": base,
        "subtype": subtype,
        "embedded": embedded,
        "descriptor": bool(descriptor),
    }


def _collect_fonts(resources: Any, depth: int = 0, seen: set[int] | None = None) -> list[dict[str, Any]]:
    if resources is None or depth > 3:
        return []
    resources = resources.get_object() if isinstance(resources, IndirectObject) else resources
    if not hasattr(resources, "get"):
        return []
    seen = seen if seen is not None else set()
    if id(resources) in seen:
        return []
    seen.add(id(resources))
    found: list[dict[str, Any]] = []
    font_dict: Any = resources.get("/Font")
    if font_dict is not None:
        font_dict = font_dict.get_object() if isinstance(font_dict, IndirectObject) else font_dict
        for name, ref in font_dict.items():
            try:
                font = cast(Any, ref.get_object() if isinstance(ref, IndirectObject) else ref)
                if hasattr(font, "get"):
                    found.append(_font_entry(str(name), font))
            except (AttributeError, TypeError):
                continue
    xobjects: Any = resources.get("/XObject")
    if xobjects is not None:
        xobjects = xobjects.get_object() if isinstance(xobjects, IndirectObject) else xobjects
        for _, ref in xobjects.items():
            try:
                xobj = cast(Any, ref.get_object() if isinstance(ref, IndirectObject) else ref)
                if xobj.get("/Subtype") == "/Form":
                    found.extend(_collect_fonts(xobj.get("/Resources"), depth + 1, seen))
            except (AttributeError, TypeError):
                continue
    return found


def _width_height(rect: list[float], user_unit: float) -> tuple[float, float]:
    return (round((rect[2] - rect[0]) * MM_PER_POINT * user_unit, 1),
            round((rect[3] - rect[1]) * MM_PER_POINT * user_unit, 1))


def _bleed_mm(trim: list[float], bleed: list[float] | None, user_unit: float) -> float:
    if not bleed:
        return 0.0
    gaps = [trim[0] - bleed[0], trim[1] - bleed[1], bleed[2] - trim[2], bleed[3] - trim[3]]
    return round(max(0.0, min(gaps)) * MM_PER_POINT * user_unit, 1)


def _display_box(rect: list[float], media: list[float], rotation: int) -> dict[str, float]:
    """把 PDF 用户坐标的框换算成渲染图上的百分比位置。"""
    width = media[2] - media[0]
    height = media[3] - media[1]
    corners = [(rect[0], rect[1]), (rect[0], rect[3]), (rect[2], rect[1]), (rect[2], rect[3])]
    if rotation == 90:
        points = [(y - media[1], media[2] - x) for x, y in corners]
        view_w, view_h = height, width
    elif rotation == 180:
        points = [(media[2] - x, media[3] - y) for x, y in corners]
        view_w, view_h = width, height
    elif rotation == 270:
        points = [(media[3] - y, x - media[0]) for x, y in corners]
        view_w, view_h = height, width
    else:
        points = [(x - media[0], y - media[1]) for x, y in corners]
        view_w, view_h = width, height
    if view_w <= 0 or view_h <= 0:
        return {"left": 0.0, "top": 0.0, "width": 100.0, "height": 100.0}
    left = min(p[0] for p in points) / view_w * 100
    right = max(p[0] for p in points) / view_w * 100
    top = (view_h - max(p[1] for p in points)) / view_h * 100
    bottom = (view_h - min(p[1] for p in points)) / view_h * 100
    return {
        "left": round(max(0.0, min(100.0, left)), 2),
        "top": round(max(0.0, min(100.0, top)), 2),
        "width": round(max(0.0, min(100.0, right - left)), 2),
        "height": round(max(0.0, min(100.0, bottom - top)), 2),
    }


def _user_unit(page: Any) -> float:
    raw: Any = page.get_inherited("/UserUnit", 1) or 1
    try:
        raw = raw.get_object() if isinstance(raw, IndirectObject) else raw
        value = float(str(raw))
    except (TypeError, ValueError):
        return 1.0
    return value if 0 < value <= 75000 else 1.0


def read_pdf(path: str | Path) -> dict[str, Any]:
    path = Path(path)
    if path.suffix.lower() != ".pdf":
        raise PdfError("只接受 .pdf 文件")
    try:
        reader = PdfReader(str(path), strict=False)
    except Exception as exc:  # pypdf 的损坏文件异常类型不稳定
        raise PdfError("PDF 无法打开或文件损坏") from exc
    if reader.is_encrypted:
        raise PdfError("加密 PDF 不能读取页框；请先解密")
    if not reader.pages:
        raise PdfError("PDF 没有页面")
    if len(reader.pages) > 100:
        raise PdfError("PDF 超过 100 页限制")

    pages: list[dict[str, Any]] = []
    for index, page in enumerate(reader.pages, start=1):
        media, _ = _box(page, "/MediaBox")
        crop, _ = _box(page, "/CropBox")
        trim, trim_source = _box(page, "/TrimBox")
        bleed, _ = _box(page, "/BleedBox")
        if not trim:
            raise PdfError(f"第 {index} 页缺少可用页面框")
        unit = _user_unit(page)
        width, height = _width_height(trim, unit)
        rotation_raw = int(page.get_inherited("/Rotate", 0) or 0)
        rotation = rotation_raw % 360
        if rotation == 90 or rotation == 270:
            width, height = height, width
        orientation = "横版" if width > height else "竖版" if width < height else "方形"
        fonts = _collect_fonts(page.get_inherited("/Resources"))
        pages.append({
            "page": index,
            "media": media,
            "crop": crop,
            "trim": trim,
            "bleed": bleed,
            "trim_source": trim_source or "未知",
            "width_mm": width,
            "height_mm": height,
            "orientation": orientation,
            "bleed_mm": _bleed_mm(trim, bleed, unit),
            "rotation": rotation,
            "rotation_raw": rotation_raw,
            "user_unit": round(unit, 4),
            "fonts": fonts,
            "boxes": {"media": bool(media), "crop": bool(crop), "trim": trim_source == "TrimBox", "bleed": bool(bleed)},
        })
    return {"page_count": len(pages), "pages": pages, "bytes": path.stat().st_size,
            "encrypted": False}


def render_pages(path: str | Path, pages: list[dict[str, Any]], out_dir: str | Path,
                 scale: float = 1.5) -> list[dict[str, Any]]:
    """把实际 PDF 页渲染成 PNG，并算好裁切框在图片上的百分比位置。"""
    path = Path(path)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        document = pdfium.PdfDocument(str(path))
    except Exception as exc:
        raise PdfError("PDF 页面预览生成失败") from exc
    rendered: list[dict[str, Any]] = []
    try:
        for page in pages:
            index = int(page["page"]) - 1
            image = document[index].render(scale=scale).to_pil()
            filename = f"page-{page['page']}.png"
            image.save(out_dir / filename, format="PNG", optimize=True)
            media = cast(list[float], page.get("media") or page["trim"])
            box = _display_box(page["trim"], media, int(page.get("rotation", 0)))
            rendered.append({
                **page,
                "preview_url": f"/previews/{out_dir.name}/{filename}",
                "preview_width": image.width,
                "preview_height": image.height,
                "box_pct": box,
            })
    except Exception as exc:
        raise PdfError("PDF 页面预览生成失败") from exc
    finally:
        document.close()
    return rendered


__all__ = ["PdfError", "read_pdf", "render_pages"]
