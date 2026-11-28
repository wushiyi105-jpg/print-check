"""真实 PDF 页框与字体资源读取：只返回文件里实际声明的内容。"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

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
        obj = value.get_object() if isinstance(value, IndirectObject) else value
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


def _font_entry(name: str, font: dict[str, Any]) -> dict[str, Any]:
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
    font_dict = resources.get("/Font")
    if font_dict is not None:
        font_dict = font_dict.get_object() if isinstance(font_dict, IndirectObject) else font_dict
        for name, ref in font_dict.items():
            try:
                font = ref.get_object() if isinstance(ref, IndirectObject) else ref
                if hasattr(font, "get"):
                    found.append(_font_entry(str(name), font))
            except (AttributeError, TypeError):
                continue
    xobjects = resources.get("/XObject")
    if xobjects is not None:
        xobjects = xobjects.get_object() if isinstance(xobjects, IndirectObject) else xobjects
        for _, ref in xobjects.items():
            try:
                xobj = ref.get_object() if isinstance(ref, IndirectObject) else ref
                if xobj.get("/Subtype") == "/Form":
                    found.extend(_collect_fonts(xobj.get("/Resources"), depth + 1, seen))
            except (AttributeError, TypeError):
                continue
    return found


def _width_height(rect: list[float]) -> tuple[float, float]:
    return round((rect[2] - rect[0]) * MM_PER_POINT, 1), round((rect[3] - rect[1]) * MM_PER_POINT, 1)


def _bleed_mm(trim: list[float], bleed: list[float] | None) -> float:
    if not bleed:
        return 0.0
    gaps = [trim[0] - bleed[0], trim[1] - bleed[1], bleed[2] - trim[2], bleed[3] - trim[3]]
    return round(max(0.0, min(gaps)) * MM_PER_POINT, 1)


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
        width, height = _width_height(trim)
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
            "bleed_mm": _bleed_mm(trim, bleed),
            "rotation": int(page.get("/Rotate", 0) or 0),
            "fonts": fonts,
        })
    return {"page_count": len(pages), "pages": pages, "bytes": path.stat().st_size,
            "encrypted": False}


__all__ = ["PdfError", "read_pdf"]
