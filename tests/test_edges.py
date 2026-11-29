from pathlib import Path

from pypdf import PdfWriter
from pypdf.generic import NameObject, NumberObject, RectangleObject

from print_check.adapters.pdf import read_pdf, render_pages
from print_check.domain.engine import audit, parse_profile


def _box(width: float, height: float) -> RectangleObject:
    return RectangleObject([0, 0, width, height])


def _page(path: Path, *, rotate: int = 0, user_unit: float = 1.0, trim: bool = True,
          bleed_gap: bool = False) -> Path:
    writer = PdfWriter()
    media_w, media_h = (612.2835, 858.8976) if bleed_gap else (595.2756, 841.8898)
    page = writer.add_blank_page(width=media_w, height=media_h)
    page[NameObject("/CropBox")] = _box(media_w, media_h)
    if trim:
        page[NameObject("/TrimBox")] = RectangleObject(
            [8.5039, 8.5039, media_w - 8.5039, media_h - 8.5039]
        ) if bleed_gap else _box(media_w, media_h)
    page[NameObject("/BleedBox")] = _box(media_w, media_h)
    if rotate:
        page[NameObject("/Rotate")] = NumberObject(rotate)
    if user_unit != 1.0:
        page[NameObject("/UserUnit")] = NumberObject(user_unit)
    with path.open("wb") as fh:
        writer.write(fh)
    return path


def test_rotation_swaps_display_size_and_audit_passes(tmp_path):
    path = _page(tmp_path / "rotated.pdf", rotate=90, bleed_gap=True)
    raw = read_pdf(path)
    page = raw["pages"][0]
    assert page["width_mm"] == 297.0
    assert page["height_mm"] == 210.0
    assert page["orientation"] == "横版"
    assert page["rotation"] == 90
    rendered = render_pages(path, raw["pages"], tmp_path / "preview")
    result = audit({"pages": rendered}, parse_profile({
        "trim_w": "297", "trim_h": "210", "bleed": "3", "font_required": ""
    }))
    assert result["status"] == "ok"
    assert result["page_details"][0]["box_pct"]["width"] > 95


def test_rotation_270_keeps_landscape_display(tmp_path):
    path = _page(tmp_path / "rotated-270.pdf", rotate=270, bleed_gap=True)
    raw = read_pdf(path)
    page = raw["pages"][0]
    assert (page["width_mm"], page["height_mm"]) == (297.0, 210.0)
    assert page["rotation"] == 270
    rendered = render_pages(path, raw["pages"], tmp_path / "preview-270")
    result = audit({"pages": rendered}, parse_profile({
        "trim_w": "297", "trim_h": "210", "bleed": "3", "font_required": ""
    }))
    assert result["status"] == "ok"
    assert result["page_details"][0]["box_pct"]["width"] > 95


def test_user_unit_scales_physical_box(tmp_path):
    path = _page(tmp_path / "unit.pdf", user_unit=2.0)
    page = read_pdf(path)["pages"][0]
    assert page["user_unit"] == 2.0
    assert page["width_mm"] == 420.0
    assert page["height_mm"] == 594.0


def test_missing_trim_and_crop_are_flagged(tmp_path):
    path = tmp_path / "no-boxes.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=595.2756, height=841.8898)
    with path.open("wb") as fh:
        writer.write(fh)
    raw = read_pdf(path)
    page = raw["pages"][0]
    assert page["trim_source"] in {"MediaBox", "CropBox"}
    assert page["boxes"]["trim"] is False
    assert page["boxes"]["crop"] is False
    result = audit(raw, parse_profile({
        "trim_w": "210", "trim_h": "297", "bleed": "3", "font_required": ""
    }))
    assert result["status"] == "partial"
    assert any("TrimBox" in item for item in result["sections"][2]["items"])
    assert any("CropBox" in item for item in result["sections"][2]["items"])


def test_preview_png_and_trim_box_are_real(tmp_path):
    path = _page(tmp_path / "preview.pdf", rotate=0)
    raw = read_pdf(path)
    rendered = render_pages(path, raw["pages"], tmp_path / "abc123")
    item = rendered[0]
    assert (tmp_path / "abc123" / "page-1.png").is_file()
    assert item["preview_url"] == "/previews/abc123/page-1.png"
    assert item["preview_width"] > 0
    assert item["box_pct"] == {"left": 0.0, "top": 0.0, "width": 100.0, "height": 100.0}
