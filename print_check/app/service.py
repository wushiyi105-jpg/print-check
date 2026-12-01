"""应用用例：读取真实 PDF，生成逐页印前问题报告。"""
from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from print_check.adapters.pdf import PdfError, read_pdf, render_pages
from print_check.domain.engine import audit, parse_profile, run

ROOT = Path(__file__).resolve().parents[2]
SAMPLE_PDF = ROOT / "static" / "samples" / "print-sample.pdf"
PREVIEW_ROOT = ROOT / "data" / "previews"
DEFAULT_PROFILE = {"trim_w": "210", "trim_h": "297", "bleed": "3", "font_required": "1"}


def _now() -> str:
    return datetime.now().astimezone().isoformat()


def sample_result() -> dict[str, Any]:
    raw = read_pdf(SAMPLE_PDF)
    return audit(raw, parse_profile(DEFAULT_PROFILE))


def check(pdf_path: Path, profile_fields: dict[str, Any], source_name: str,
          record_id: str | None = None) -> dict[str, Any]:
    profile = parse_profile(profile_fields)
    raw = read_pdf(pdf_path)
    record_id = record_id or uuid4().hex[:12]
    preview_dir = PREVIEW_ROOT / record_id
    try:
        rendered = render_pages(pdf_path, raw["pages"], preview_dir)
        result = audit({"pages": rendered}, profile)
    except Exception:
        shutil.rmtree(preview_dir, ignore_errors=True)
        raise
    result["meta"] = {
        "file": source_name,
        "bytes": raw["bytes"],
        "page_count": raw["page_count"],
        "profile": profile,
        "path": str(pdf_path.resolve()),
        "preview_root": f"/previews/{record_id}",
    }
    return {
        "id": record_id,
        "kind": "print-check",
        "status": result["status"],
        "created_at": _now(),
        "fields": {"pdf_path": str(pdf_path.resolve()), "pdf_name": source_name, **profile},
        "result": result,
        "summary": result["summary"],
    }


def execute(fields: dict[str, Any]) -> dict[str, Any]:
    """旧的文本入口保留给兼容调用；真实产品走 check()。"""
    result = run(fields)
    return {"id": uuid4().hex[:12], "kind": "print-check", "status": result.get("status", "ok"),
            "created_at": _now(), "fields": fields, "result": result, "summary": result.get("summary", "")}


__all__ = ["check", "sample_result", "execute", "PdfError", "SAMPLE_PDF", "DEFAULT_PROFILE"]
