"""生成上一发布版（v0.1.2）样本库，供 CI 验证旧记录在升级后仍可读。

用法：uv run python scripts/make_legacy_fixture.py
产物：tests/fixtures/print-check-v0.1.2.db
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tests" / "fixtures" / "print-check-v0.1.2.db"

OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.unlink(missing_ok=True)
os.environ["PRINT_CHECK_DB"] = str(OUT)
env = os.environ.copy()
subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=ROOT, env=env, check=True)

from print_check.adapters.db import store  # noqa: E402  (必须在设置环境变量后导入)
from print_check.app.service import SAMPLE_PDF, sample_result  # noqa: E402

result = sample_result()
result.pop("page_details", None)
result.pop("issues_detail", None)
result["meta"] = {
    "file": "print-sample-v0.1.2.pdf",
    "bytes": SAMPLE_PDF.stat().st_size,
    "page_count": 5,
    "profile": {"trim_w": 210.0, "trim_h": 297.0, "bleed": 3.0, "font_required": True},
    "path": str(SAMPLE_PDF),
}
fields = {
    "pdf_path": str(SAMPLE_PDF),
    "pdf_name": "print-sample-v0.1.2.pdf",
    "trim_w": "210",
    "trim_h": "297",
    "bleed": "3",
    "font_required": "1",
}
store.save("print-check", "partial", fields, result, "legacyv01201")
print(f"fixture: {OUT} ({OUT.stat().st_size} bytes)")
