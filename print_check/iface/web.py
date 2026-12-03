"""FastAPI + Jinja 页面装配。"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import secrets
import shutil
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.exc import IntegrityError

from print_check.adapters.db import init_db, store
from print_check.adapters.model_api import OpenAICompatibleClient
from print_check.app import review_task, service
from print_check.app.assistant import generate_draft
from print_check.app.review import MAX_TEXT, ReviewError, review_markdown
from print_check.domain.reconcile import DomainError
from print_check.iface.config import PRODUCT
from print_check.iface.settings_store import SettingsError, SettingsStore
from print_check.ports.model_client import ModelClient, ModelError
from print_check.ports.store import RevisionConflict

ROOT = Path(__file__).resolve().parents[2]
SETTINGS_PATH = ROOT / "data" / "settings.json"
SLUG = PRODUCT.get("slug") or PRODUCT.get("repo") or "print-check"
KIND = PRODUCT.get("kind") or SLUG
UPLOAD_DIR = ROOT / "data" / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
settings_store = SettingsStore(SETTINGS_PATH)
TEMPLATES = Jinja2Templates(directory=str(ROOT / "templates"))
TEMPLATES.env.globals["config_fingerprint"] = (
    lambda: review_task.config_fingerprint(settings_store.ai_config() or {})
)
TEMPLATES.env.globals["current_destination"] = lambda: review_task.destination_label(settings_store.ai_config() or {})
TEMPLATES.env.globals["current_model"] = lambda: (settings_store.ai_config() or {}).get("model", "")
TEMPLATES.env.globals["p"] = PRODUCT
try:
    _dist_version = __import__("importlib.metadata", fromlist=["version"]).version
    PRODUCT["version"] = _dist_version(PRODUCT.get("slug") or PRODUCT["name"].lower())
except Exception:
    pass
MAX_PDF = 25 * 1024 * 1024
REQUEST_ID_RE = re.compile(r"^[0-9a-f]{32}$")
# 本地单机只有一个 uvicorn 进程；锁把同一请求的检查、落库串起来，跨进程再由主键唯一约束兜底。
RUN_LOCK = threading.Lock()

app = FastAPI(title=PRODUCT["name"])
app.mount("/static", StaticFiles(directory=str(ROOT / "static")), name="static")
init_db()


def load_settings() -> dict[str, Any]:
    return settings_store.read()


def save_settings(display_name: str, unit: str) -> None:
    settings_store.save_profile(display_name, unit)


def _get_record(record_id: str) -> dict[str, Any] | None:
    return store.get(record_id)


def _review_view(
    request: Request, record: dict[str, Any] | None, review: dict[str, Any] | None,
    error: str = "", saved: bool = False, status_code: int = 200,
) -> HTMLResponse:
    return TEMPLATES.TemplateResponse(request, "review.html", {
        "rec": record, "review": review, "ai": settings_store.ai_view(),
        "error": error, "saved": saved,
    }, status_code=status_code)


def build_model_client(config: dict[str, str]) -> ModelClient:
    return OpenAICompatibleClient(
        config["base_url"],
        config["model"],
        config["api_key"],
        ROOT / "prompts" / f"{SLUG}_extract.md",
    )


def _save_draft(text: str) -> dict[str, Any]:
    config = settings_store.ai_config()
    if config is None:
        raise SettingsError("尚未保存完整的 Base URL、模型名和 Key")
    draft = generate_draft(text, build_model_client(config), PRODUCT["fields"], config["model"])
    draft_id = uuid4().hex[:12]
    store.save("assistant-draft", "draft", draft["fields"], draft, draft_id)
    draft["draft_id"] = draft_id
    return draft


@app.get("/", response_class=HTMLResponse)
def landing(request: Request):
    sample = service.sample_result()
    return TEMPLATES.TemplateResponse(request, "landing.html", {"sample": sample})


@app.get("/app", response_class=HTMLResponse)
def workbench(request: Request):
    vals = {f["name"]: str(f.get("default", "")) for f in PRODUCT["fields"] if f.get("type") != "file"}
    draft = None
    draft_id = request.query_params.get("draft")
    if draft_id:
        rec = store.get(draft_id)
        if rec and rec["kind"] == "assistant-draft":
            draft = rec
            vals.update(rec["fields"])
    return TEMPLATES.TemplateResponse(request, "index.html", {
        "values": vals, "records": store.list("print-check", 6), "draft": draft, "error": None,
        "request_id": secrets.token_hex(16),
    })


async def _read_pdf(upload: UploadFile | None) -> tuple[bytes, str]:
    if upload is None or not getattr(upload, "filename", ""):
        raise DomainError("请上传 PDF 文件")
    name = Path(upload.filename or "file.pdf").name
    if not name.lower().endswith(".pdf"):
        raise DomainError("只接受 .pdf 文件")
    raw = await upload.read()
    if len(raw) > MAX_PDF:
        raise DomainError("PDF 超过 25 MB 限制")
    if raw[:4] != b"%PDF":
        raise DomainError("文件头不是 PDF")
    return raw, name


def _record_id(request_id: str) -> str:
    """同一次页面提交得到同一个记录 ID；回到工作台会拿到新的 token。"""
    return hashlib.sha256(f"print-check:{request_id}".encode()).hexdigest()[:12]


def _request_fingerprint(raw: bytes, values: dict[str, str]) -> str:
    payload = json.dumps(values, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw + b"\0" + payload).hexdigest()


def _record_fingerprint(rec: dict[str, Any]) -> str:
    return str((rec.get("result", {}).get("meta") or {}).get("request_fingerprint", ""))


def _form_error(request: Request, values: dict[str, str], message: str, request_id: str,
                status_code: int = 400) -> HTMLResponse:
    return TEMPLATES.TemplateResponse(request, "index.html", {
        "values": values, "records": store.list("print-check", 6), "draft": None,
        "error": message, "request_id": request_id,
    }, status_code=status_code)


def _cleanup(record_id: str, path: Path | None) -> None:
    if path is not None:
        path.unlink(missing_ok=True)
    shutil.rmtree(service.PREVIEW_ROOT / record_id, ignore_errors=True)


@app.post("/app/run")
async def run_product(request: Request,
                      pdf: UploadFile | None = File(None, alias="pdf"),
                      trim_w: str = Form("210"),
                      trim_h: str = Form("297"),
                      bleed: str = Form("3"),
                      font_required: str = Form(""),
                      request_id: str = Form("")):
    values = {"trim_w": trim_w, "trim_h": trim_h, "bleed": bleed, "font_required": font_required}
    token = request_id if REQUEST_ID_RE.fullmatch(request_id) else secrets.token_hex(16)
    record_id = _record_id(token)
    path: Path | None = None
    try:
        raw, name = await _read_pdf(pdf)
        fingerprint = _request_fingerprint(raw, values)
        with RUN_LOCK:
            existing = store.get(record_id)
            if existing is not None:
                if _record_fingerprint(existing) == fingerprint:
                    return RedirectResponse(f"/app/records/{record_id}?reused=1", status_code=303)
                return _form_error(
                    request, values,
                    "这次提交的标识已经用于另一份文件或规格；请回到工作台重新开始，不会覆盖旧报告。",
                    secrets.token_hex(16), status_code=409,
                )
            path = UPLOAD_DIR / f"{record_id}.pdf"
            path.write_bytes(raw)
            data = service.check(path, values, name, record_id=record_id)
            data["result"].setdefault("meta", {})["request_id"] = token
            data["result"]["meta"]["request_fingerprint"] = fingerprint
            try:
                store.save("print-check", data["status"], data["fields"], data["result"], data["id"])
            except IntegrityError:
                # 跨进程同时提交同一 token：另一个进程已经落库，直接复用它。
                existing = store.get(record_id)
                if existing is not None and _record_fingerprint(existing) == fingerprint:
                    return RedirectResponse(f"/app/records/{record_id}?reused=1", status_code=303)
                _cleanup(record_id, path)
                return _form_error(
                    request, values,
                    "这次提交的标识已经用于另一份文件或规格；请回到工作台重新开始。",
                    secrets.token_hex(16), status_code=409,
                )
    except (DomainError, service.PdfError) as exc:
        if path and path.exists():
            path.unlink(missing_ok=True)
        return _form_error(request, values, str(exc), token)
    return RedirectResponse(f"/app/records/{data['id']}", status_code=303)


@app.get("/app/records", response_class=HTMLResponse)
def record_list(request: Request):
    return TEMPLATES.TemplateResponse(request, "list.html", {"records": store.list("print-check", 40)})


@app.get("/app/records/{record_id}.md", response_class=PlainTextResponse)
def export_md(record_id: str):
    rec = store.get(record_id)
    if rec is None:
        return PlainTextResponse("记录不存在", status_code=404)
    return PlainTextResponse(_markdown(rec), media_type="text/markdown; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="{record_id}.md"'})


@app.get("/app/records/{record_id}.csv", response_class=PlainTextResponse)
def export_csv(record_id: str):
    rec = store.get(record_id)
    if rec is None:
        return PlainTextResponse("记录不存在", status_code=404)
    content = rec["result"].get("artifact", {}).get("content", "")
    if not content:
        rows = [{"label": m["label"], "value": m["value"]} for m in rec["result"].get("metrics", [])]
        out = io.StringIO()
        w = csv.DictWriter(out, fieldnames=["label", "value"])
        w.writeheader()
        w.writerows(rows)
        content = out.getvalue()
    return PlainTextResponse(content, media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="{record_id}.csv"'})


@app.get("/app/records/{record_id}/source.pdf")
def source_pdf(record_id: str):
    rec = store.get(record_id)
    if rec is None:
        return PlainTextResponse("记录不存在", status_code=404)
    path = Path(rec["fields"].get("pdf_path", ""))
    if not path.is_file():
        return PlainTextResponse("原始 PDF 已丢失", status_code=404)
    return FileResponse(path, media_type="application/pdf", filename=rec["fields"].get("pdf_name", "source.pdf"))


@app.get("/previews/{record_id}/{filename}")
def preview_page(record_id: str, filename: str):
    if not filename.startswith("page-") or not filename.endswith(".png"):
        return PlainTextResponse("预览不存在", status_code=404)
    number = filename[5:-4]
    if not number.isdigit():
        return PlainTextResponse("预览不存在", status_code=404)
    target = (service.PREVIEW_ROOT / record_id / filename).resolve()
    base = service.PREVIEW_ROOT.resolve()
    if not target.is_relative_to(base) or not target.is_file():
        return PlainTextResponse("预览不存在", status_code=404)
    return FileResponse(target, media_type="image/png")


@app.get("/files/{path:path}")
def serve_file(path: str):
    base = (ROOT / "data").resolve()
    target = (base / path).resolve()
    if not target.is_relative_to(base) or not target.is_file():
        return PlainTextResponse("文件不存在", status_code=404)
    return FileResponse(target)


@app.get("/app/records/{record_id}", response_class=HTMLResponse)
def record_detail(request: Request, record_id: str):
    rec = store.get(record_id)
    if rec is None:
        return PlainTextResponse("记录不存在", status_code=404)
    template = "print_record.html" if rec["result"].get("meta") else "record.html"
    return TEMPLATES.TemplateResponse(request, template, {
        "rec": rec,
        "reused": request.query_params.get("reused") == "1",
    })


@app.get("/app/records/{record_id}/review", response_class=HTMLResponse)
def review_page(request: Request, record_id: str):
    rec = _get_record(record_id)
    if rec is None:
        return PlainTextResponse("记录不存在", status_code=404)
    return _review_view(request, rec, None)


@app.post("/app/records/{record_id}/review")
def review_record(request: Request, record_id: str, confirm_send: str = Form(""), config_fingerprint: str = Form("")):
    rec = _get_record(record_id)
    if rec is None:
        return PlainTextResponse("记录不存在", status_code=404)
    if confirm_send != "1":
        return _review_view(request, rec, None, error="请先勾选确认发送范围，再让模型复核。", status_code=400)
    config = settings_store.ai_config()
    if config is None or config_fingerprint != review_task.config_fingerprint(config):
        return PlainTextResponse("确认页已过期；请重新打开确认页后再发送。", status_code=409)
    if config is None:
        return _review_view(
            request, rec, None,
            error="尚未保存完整的 Base URL、模型名和 Key；请先到模型设置，或继续手工核对。",
        )
    try:
        token = str(rec.get("created_at") or record_id)
        state = review_task.new_task(rec, config, f"review:{record_id}:{token}", token)
        state, _created = review_task.create_task(state)
        if state["status"] != "done":
            state = _drive_task(state, rec, config)
        if state["status"] != "done":
            return RedirectResponse(f"/app/review-tasks/{state['task_id']}", status_code=303)
        return RedirectResponse(f"/app/reviews/{_save_completed_review(state)}", status_code=303)
    except (ModelError, ReviewError, SettingsError) as exc:
        message = exc.message if isinstance(exc, ModelError) else str(exc)
        return _review_view(request, rec, None, error=message, status_code=400)


def _drive_task(state: dict[str, Any], rec: dict[str, Any], config: dict[str, str]) -> dict[str, Any]:
    def save(st: dict[str, Any], expected: int) -> None:
        review_task.save_task(st, expected)

    state = review_task.drive(state, rec, build_model_client(config), config, save)
    if state["status"] == "done" and not state.get("review_id"):
        _save_completed_review(state)
        return state
    expected = int(state["version"])
    state["version"] = expected + 1
    review_task.save_task(state, expected)
    return state


def _save_completed_review(state: dict[str, Any]) -> str:
    if state.get("review_id"):
        return str(state["review_id"])
    review = dict(state.get("result") or {})
    review_id = f"review-{state['task_id']}"
    store.save(
        "print-review", "draft",
        {"source_record_id": state["run_id"], "revision": 1},
        review, review_id,
    )
    expected = int(state["version"])
    state["version"] = expected + 1
    state["review_id"] = review_id
    review_task.save_task(state, expected)
    return review_id


@app.get("/app/review-tasks/{task_id}", response_class=HTMLResponse)
def review_task_page(request: Request, task_id: str):
    state = review_task.get_task(task_id)
    if state is None:
        return PlainTextResponse("复核任务不存在", status_code=404)
    return TEMPLATES.TemplateResponse(request, "review_task.html", {"task": state})


@app.post("/app/review-tasks/{task_id}/advance")
def review_task_advance(task_id: str):
    state = review_task.get_task(task_id)
    if state is None:
        return RedirectResponse("/app/records", status_code=303)
    rec = _get_record(str(state["run_id"]))
    config = settings_store.ai_config()
    if rec is None or config is None:
        return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)
    if state["status"] == "done":
        return RedirectResponse(f"/app/reviews/{_save_completed_review(state)}", status_code=303)
    if state["status"] in ("paused", "failed"):
        try:
            review_task.resume_task(state)
        except review_task.TaskConflict:
            pass
        state = review_task.get_task(task_id) or state
    try:
        state = _drive_task(state, rec, config)
    except review_task.TaskConflict:
        state = review_task.get_task(task_id) or state
    if state["status"] == "done":
        return RedirectResponse(f"/app/reviews/{_save_completed_review(state)}", status_code=303)
    return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)


@app.post("/app/review-tasks/{task_id}/cancel")
def review_task_cancel(task_id: str):
    state = review_task.get_task(task_id)
    if state is not None and state["status"] in ("running", "paused", "failed"):
        try:
            review_task.cancel_task(state, int(state["version"]))
        except review_task.TaskConflict:
            pass
    return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)


@app.post("/app/review-tasks/{task_id}/reconfirm")
def review_task_reconfirm(task_id: str, config_fingerprint: str = Form("")):
    state = review_task.get_task(task_id)
    if state is None:
        return RedirectResponse("/app/records", status_code=303)
    config = settings_store.ai_config()
    if config is None:
        return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)
    if state["status"] != "config_changed":
        return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)
    if config_fingerprint != review_task.config_fingerprint(config):
        return PlainTextResponse("确认页已过期；请重新打开任务页后再确认。", status_code=409)
    expected = int(state["version"])
    state["version"] = expected + 1
    state["status"] = "running"
    state["config_fingerprint"] = review_task.config_fingerprint(config)
    state["destination"] = review_task.destination_label(config)
    state["model_label"] = config["model"]
    state["deadline_at"] = (datetime.now(timezone.utc) + review_task.TASK_TTL).isoformat()
    state["last_error"] = ""
    review_task.save_task(state, expected)
    return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)


@app.post("/app/review-tasks/{task_id}/resume")
def review_task_resume(task_id: str):
    state = review_task.get_task(task_id)
    if state is not None:
        try:
            review_task.resume_task(state)
        except review_task.TaskConflict:
            pass
    return review_task_advance(task_id)


@app.get("/app/reviews/{review_id}.md", response_class=PlainTextResponse)
def review_export_md(review_id: str):
    review = store.get(review_id)
    if review is None or review["kind"] != "print-review":
        return PlainTextResponse("AI 复核记录不存在", status_code=404)
    return PlainTextResponse(
        review_markdown(review),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{review_id}.md"'},
    )


@app.get("/app/reviews/{review_id}", response_class=HTMLResponse)
def review_detail(request: Request, review_id: str, saved: int = 0):
    review = store.get(review_id)
    if review is None or review["kind"] != "print-review":
        return PlainTextResponse("找不到这份 AI 复核。", status_code=404)
    rec = _get_record(str(review["result"].get("source_record_id", "")))
    if rec is None:
        return PlainTextResponse("原记录不存在。", status_code=404)
    return _review_view(request, rec, review, saved=bool(saved))


@app.post("/app/reviews/{review_id}/memo")
def review_save_memo(
    request: Request, review_id: str, memo_body: str = Form(""), expected_revision: int = Form(...),
):
    review = store.get(review_id)
    if review is None or review["kind"] != "print-review":
        return PlainTextResponse("找不到这份 AI 复核。", status_code=404)
    body = memo_body.strip()
    if not body:
        return _review_view(request, None, review, error="处置说明不能为空。", status_code=400)
    result = review["result"]
    result["memo"]["body"] = body[:MAX_TEXT]
    result["memo"]["edited_at"] = datetime.now(timezone.utc).isoformat()
    result["revision"] = int(result.get("revision", 1)) + 1
    try:
        store.update_review(review_id, expected_revision, review["fields"], result)
    except RevisionConflict as exc:
        current = store.get(review_id)
        if current is None:
            return PlainTextResponse("找不到这份 AI 复核。", status_code=404)
        rec = _get_record(str(current["result"].get("source_record_id", "")))
        current["result"]["memo"]["body"] = body[:MAX_TEXT]
        return _review_view(
            request, rec, current,
            error=f"{exc}；你刚才的编辑已保留，可直接再次保存。",
            status_code=409,
        )
    return RedirectResponse(f"/app/reviews/{review_id}?saved=1", status_code=303)


def _markdown(rec: dict[str, Any]) -> str:
    lines = [f"# {rec['result']['title']}", "", rec["result"]["summary"], ""]
    for m in rec["result"].get("metrics", []):
        lines.append(f"- **{m['label']}**：{m['value']}")
    for section in rec["result"].get("sections", []):
        lines += ["", f"## {section['heading']}"]
        if section.get("type") == "table":
            lines.append("| " + " | ".join(section["columns"]) + " |")
            lines.append("| " + " | ".join("---" for _ in section["columns"]) + " |")
            for row in section["rows"]:
                lines.append("| " + " | ".join(str(v) for v in row) + " |")
        elif section.get("type") == "list":
            for item in section.get("items", []):
                lines.append(f"- {item}")
        else:
            lines.append(section.get("text", ""))
    return "\n".join(lines) + "\n"


@app.get("/app/assistant")
def assistant_page(request: Request):
    return TEMPLATES.TemplateResponse(request, "assistant.html", {"p": PRODUCT, "ai": settings_store.ai_view(), "text": "", "proposal": None, "draft_id": "", "error": ""})


@app.post("/app/assistant")
def assistant_run(request: Request, text: str = Form("")):
    ai = settings_store.ai_view()
    try:
        draft = _save_draft(text)
    except SettingsError as exc:
        return TEMPLATES.TemplateResponse(request, "assistant.html", {"p": PRODUCT, "ai": ai, "text": text, "proposal": None, "draft_id": "", "error": str(exc)})
    except ModelError as exc:
        return TEMPLATES.TemplateResponse(request, "assistant.html", {"p": PRODUCT, "ai": ai, "text": text, "proposal": None, "draft_id": "", "error": exc.message})
    return TEMPLATES.TemplateResponse(request, "assistant.html", {"p": PRODUCT, "ai": ai, "text": text, "proposal": draft, "draft_id": draft["draft_id"], "error": ""})


@app.get("/app/me", response_class=HTMLResponse)
def me(request: Request):
    return TEMPLATES.TemplateResponse(request, "me.html", {"settings": load_settings()})


@app.get("/app/settings")
def settings_page(request: Request):
    return TEMPLATES.TemplateResponse(request, "settings.html", {"p": PRODUCT, "settings": load_settings(), "ai": settings_store.ai_view()})


@app.post("/app/settings")
def save_profile(display_name: str = Form("本机用户"), unit: str = Form("件")):
    save_settings(display_name, unit)
    return RedirectResponse("/app/settings", status_code=303)


@app.get("/app/settings/ai")
def ai_settings_page(request: Request, saved: int = 0):
    return TEMPLATES.TemplateResponse(request, "settings_ai.html", {"p": PRODUCT, "ai": settings_store.ai_view(), "error": "", "saved": bool(saved)})


@app.post("/app/settings/ai")
def save_ai(base_url: str = Form(""), model: str = Form(""), api_key: str = Form("")):
    settings_store.save_ai(base_url, model, api_key)
    return RedirectResponse("/app/settings/ai?saved=1", status_code=303)


@app.post("/app/settings/ai/test")
def test_ai(request: Request):
    config = settings_store.ai_config()
    if config is None:
        return TEMPLATES.TemplateResponse(request, "settings_ai.html", {"p": PRODUCT, "ai": settings_store.ai_view(), "error": "先保存 Base URL、模型名和 Key，再测试", "saved": False})
    try:
        build_model_client(config).test_connection()
    except (ModelError, SettingsError) as exc:
        message = exc.message if isinstance(exc, ModelError) else str(exc)
        settings_store.mark_test(False, message)
        return TEMPLATES.TemplateResponse(request, "settings_ai.html", {"p": PRODUCT, "ai": settings_store.ai_view(), "error": message, "saved": False})
    settings_store.mark_test(True)
    return RedirectResponse("/app/settings/ai?saved=1", status_code=303)


@app.post("/app/settings/ai/delete-key")
def delete_ai_key():
    settings_store.delete_key()
    return RedirectResponse("/app/settings/ai?saved=1", status_code=303)


@app.get("/help", response_class=HTMLResponse)
def help_page(request: Request):
    return TEMPLATES.TemplateResponse(request, "help.html", {})




