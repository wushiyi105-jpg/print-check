"""用真实 Edge 走一次「首次已落库、响应丢失、同页重试」的 v0.1.4 证据。

浏览器先连本地转发代理：代理把第一次 POST /app/run 完整转给 8044，
拿到后端 303 后直接断开浏览器连接，模拟服务端已落库、响应丢失。
随后同一页面的同一表单再提交，验证只复用原记录。
"""
from __future__ import annotations

import hashlib
import http.client
import json
import re
import sqlite3
import subprocess
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from playwright.sync_api import Browser, Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ("127.0.0.1", 8044)
PROXY_PORT = 8045
BASE = f"http://127.0.0.1:{PROXY_PORT}"
DB = ROOT / "data" / "print-check-v014-evidence.db"
SAMPLE = ROOT / "static" / "samples" / "print-sample.pdf"
SHOTS = ROOT / "assets" / "shots"
EVIDENCE = ROOT / "assets" / "evidence"
SHOTS.mkdir(parents=True, exist_ok=True)
EVIDENCE.mkdir(parents=True, exist_ok=True)

STATE: dict[str, Any] = {"drop_next": False, "dropped": False, "first_status": None, "first_body": b""}


class Proxy(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args: Any) -> None:
        return

    def do_GET(self) -> None:
        self._forward()

    def do_POST(self) -> None:
        self._forward()

    def do_HEAD(self) -> None:
        self._forward()

    def _forward(self) -> None:
        length = int(self.headers.get("Content-Length", "0") or 0)
        body = self.rfile.read(length) if length else b""
        headers = {
            key: value for key, value in self.headers.items()
            if key.lower() not in {"host", "connection", "content-length"}
        }
        conn = http.client.HTTPConnection(*BACKEND, timeout=180)
        try:
            conn.request(self.command, self.path, body=body, headers=headers)
            response = conn.getresponse()
            payload = response.read()
            if self.command == "POST" and self.path == "/app/run" and STATE["drop_next"]:
                STATE.update(drop_next=False, dropped=True, first_status=response.status, first_body=payload[:500])
                self.close_connection = True
                return
            self.send_response(response.status, response.reason)
            for key, value in response.getheaders():
                if key.lower() in {"connection", "transfer-encoding", "content-length"}:
                    continue
                self.send_header(key, value)
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Connection", "close")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(payload)
        finally:
            conn.close()
            self.close_connection = True


def digest(path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    return {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def records() -> list[dict[str, Any]]:
    with sqlite3.connect(DB) as conn:
        rows = conn.execute(
            "select id, status, fields, result, created_at from records order by created_at, id"
        ).fetchall()
    out = []
    for record_id, status, fields_raw, result_raw, created_at in rows:
        fields = json.loads(fields_raw)
        result = json.loads(result_raw)
        meta = result.get("meta") or {}
        out.append({
            "id": record_id,
            "status": status,
            "summary": result.get("summary", ""),
            "pdf_name": fields.get("pdf_name", ""),
            "request_id": meta.get("request_id", ""),
            "request_fingerprint": meta.get("request_fingerprint", ""),
            "created_at": created_at,
        })
    return out


def count() -> int:
    with sqlite3.connect(DB) as conn:
        return int(conn.execute("select count(*) from records").fetchone()[0])


def dimensions(page: Page) -> dict[str, int]:
    return page.evaluate(
        "() => ({clientWidth: document.documentElement.clientWidth,"
        " scrollWidth: document.documentElement.scrollWidth,"
        " bodyScrollWidth: document.body.scrollWidth})"
    )


def run_flow(browser: Browser, name: str, width: int, height: int) -> dict[str, Any]:
    context = browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=1)
    page = context.new_page()
    page.goto(BASE + "/app", wait_until="networkidle")
    page.set_input_files('input[name="pdf"]', str(SAMPLE))
    token = page.input_value('input[name="request_id"]')
    before = count()
    STATE["drop_next"] = True

    page.click("#runButton")
    page.wait_for_function("document.querySelector('#formStatus')?.textContent.includes('网络中断')", timeout=30000)
    error_text = page.locator("#formStatus").inner_text()
    after_lost = count()
    page.screenshot(path=str(SHOTS / f"print-check-v0.1.4-{name}-response-lost.png"), full_page=True)
    error_dims = dimensions(page)
    dropped_status = STATE["first_status"]

    page.click("#runButton")
    page.wait_for_url(re.compile(r".*/app/records/[0-9a-f]{12}\?reused=1$"), timeout=30000)
    page.wait_for_selector(".notice.ok", timeout=10000)
    reused_text = page.locator(".notice.ok").inner_text().strip()
    after_retry = count()
    record_id = page.url.rsplit("/", 1)[-1].split("?", 1)[0]
    page.screenshot(path=str(SHOTS / f"print-check-v0.1.4-{name}-reused.png"), full_page=False)
    reused_dims = dimensions(page)
    preview = page.request.get(f"{BASE}/previews/{record_id}/page-1.png")
    result = {
        "viewport": {"width": width, "height": height},
        "request_id": token,
        "record_id": record_id,
        "first_response_status": dropped_status,
        "error_text": error_text,
        "reused_text": reused_text,
        "counts": {"before": before, "after_lost_response": after_lost, "after_retry": after_retry},
        "dimensions": {"error": error_dims, "reused": reused_dims},
        "preview": {"status": preview.status, "bytes": len(preview.body()), "png": preview.body()[:8].hex()},
        "screenshots": [
            f"assets/shots/print-check-v0.1.4-{name}-response-lost.png",
            f"assets/shots/print-check-v0.1.4-{name}-reused.png",
        ],
    }
    context.close()
    return result


def main() -> None:
    if count() != 0:
        raise SystemExit("evidence DB 不是空的；先清空再采集")
    code_sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    server = ThreadingHTTPServer(("127.0.0.1", PROXY_PORT), Proxy)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="msedge", headless=True)
            desktop = run_flow(browser, "desktop-1280", 1280, 900)
            mobile = run_flow(browser, "mobile-390", 390, 844)

            list_page = browser.new_page(viewport={"width": 1280, "height": 900})
            list_page.goto(BASE + "/app/records", wait_until="networkidle")
            list_page.screenshot(path=str(SHOTS / "print-check-v0.1.4-records-once.png"), full_page=True)
            record_links = list_page.locator('a[href^="/app/records/"]').count()
            list_dims = dimensions(list_page)
            browser.close()
    finally:
        server.shutdown()
        server.server_close()

    all_records = records()
    payload = {
        "version": "0.1.4",
        "captured_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "code_sha": code_sha,
        "base_url": BASE,
        "backend": f"http://{BACKEND[0]}:{BACKEND[1]}",
        "db": str(DB),
        "proxy": "第一次 POST /app/run 转发到后端并读取 303 后断开浏览器连接，模拟响应丢失",
        "sample": {"path": str(SAMPLE), **digest(SAMPLE)},
        "desktop": desktop,
        "mobile": mobile,
        "records": all_records,
        "record_count": len(all_records),
        "records_page": {
            "record_links": record_links,
            "has_two_records": record_links >= 2,
            "dimensions": list_dims,
            "screenshot": "assets/shots/print-check-v0.1.4-records-once.png",
        },
        "checks": {
            "desktop_one_record_after_lost_response": desktop["counts"]["after_lost_response"] == 1,
            "desktop_one_record_after_retry": desktop["counts"]["after_retry"] == 1,
            "mobile_two_records_after_lost_response": mobile["counts"]["after_lost_response"] == 2,
            "mobile_two_records_after_retry": mobile["counts"]["after_retry"] == 2,
            "total_two_records_for_two_tokens": len(all_records) == 2,
            "record_ids_distinct": desktop["record_id"] != mobile["record_id"],
            "first_responses_are_303": desktop["first_response_status"] == 303 and mobile["first_response_status"] == 303,
            "desktop_preview_png": desktop["preview"]["status"] == 200 and desktop["preview"]["png"] == "89504e470d0a1a0a",
            "mobile_preview_png": mobile["preview"]["status"] == 200 and mobile["preview"]["png"] == "89504e470d0a1a0a",
            "no_horizontal_overflow": all(
                item["clientWidth"] == item["scrollWidth"]
                for flow in (desktop, mobile)
                for item in flow["dimensions"].values()
            ),
            "reused_notice_visible": "没有新增重复记录" in desktop["reused_text"] and "没有新增重复记录" in mobile["reused_text"],
        },
    }
    out = EVIDENCE / "print-check-v0.1.4-idempotency.json"
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"evidence": str(out), "checks": payload["checks"], "records": len(all_records)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
