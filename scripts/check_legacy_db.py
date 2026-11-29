"""把 v0.1.2 样本库升到当前迁移，并断言旧记录没有丢字段。"""
from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = Path(os.getenv("PRINT_CHECK_LEGACY_DB", str(ROOT / "tests" / "fixtures" / "print-check-v0.1.2.db")))
if not DB.is_file():
    raise SystemExit(f"missing fixture: {DB}")

env = os.environ.copy()
env["PRINT_CHECK_DB"] = str(DB)
subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=ROOT, env=env, check=True)

with sqlite3.connect(DB) as conn:
    version = conn.execute("select version_num from alembic_version").fetchone()[0]
    row = conn.execute(
        "select id, kind, status, fields, result, created_at from records where id = ?", ("legacyv01201",)
    ).fetchone()

assert version == "0001", version
assert row is not None, "legacy record missing after upgrade"
record_id, kind, status, fields_raw, result_raw, created_at = row
fields = json.loads(fields_raw)
result = json.loads(result_raw)
assert record_id == "legacyv01201"
assert kind == "print-check"
assert status == "partial"
assert fields["pdf_name"] == "print-sample-v0.1.2.pdf"
assert fields["trim_w"] == "210"
assert result["meta"]["page_count"] == 5
assert "page_details" not in result
assert result["metrics"], "metrics lost"
assert result["artifact"]["name"].endswith(".csv")
print(json.dumps({
    "db": str(DB),
    "alembic_version": version,
    "record_id": record_id,
    "status": status,
    "created_at": created_at,
    "summary": result["summary"],
}, ensure_ascii=False))
