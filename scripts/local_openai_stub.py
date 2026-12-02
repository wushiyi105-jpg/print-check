"""Local OpenAI-compatible test double for Print Check UI evidence only.

It is NOT a language model. It exercises the real HTTP adapter, tool planning,
judgment, explanation, memo save and revision-conflict paths without a key.
"""
from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def _review_response(system: str, payload: dict) -> dict | None:
    if "Print Check 印前复核规划" in system:
        history = payload.get("history") or []
        context = payload.get("context") or {}
        last = history[-1] if history else {}
        if last.get("tool") == "record_context":
            problems = int(((last.get("result") or {}).get("counts") or {}).get("problems", 0))
            action = "issues" if problems else "finish"
        elif last.get("tool") == "issues":
            issues = context.get("issues") or []
            if issues:
                first = issues[0]
                return {"action": "issue_context", "args": {"page": first["page"], "kind": first["kind"]},
                        "reason": "读取第一条问题"}
            action = "audit_basis"
        elif last.get("tool") == "issue_context":
            action = "audit_basis"
        else:
            action = "finish"
        return {"action": action, "args": {}, "reason": f"根据 {last.get('tool')} 的真实返回继续"}
    if "Print Check 印前影响判断" in system:
        context = payload.get("context") or {}
        counts = context.get("counts") or {}
        issues = context.get("issues") or []
        first = issues[0] if issues else None
        citations = [{"source": "metric:问题条数", "label": "问题条数"}]
        if first:
            citations.append({"source": f"issue:{first['page']}:{first['kind']}", "label": "问题"})
        return {
            "severity": "high" if counts.get("problems") else "none",
            "categories": ["尺寸", "字体"],
            "rationale": (
                f"共 {counts.get('page_count', 0)} 页，{counts.get('passed_pages', 0)} 页通过，"
                f"{counts.get('problem_pages', 0)} 页有问题，问题 {counts.get('issue_count', 0)} 条；"
                "未逐项修正并复核前，不能把文件送印。"
            ),
            "citations": citations,
            "uncertainties": ["框外视觉内容待人工目检", "未重新扫描页面像素"],
        }
    if "Print Check 印前结果解释" in system:
        context = payload.get("context") or {}
        counts = context.get("counts") or {}
        return {
            "summary": "部分页面有问题，先修正后再复核送印。",
            "points": [
                f"共 {counts.get('page_count', 0)} 页，{counts.get('passed_pages', 0)} 页通过，"
                f"{counts.get('problem_pages', 0)} 页有问题，问题 {counts.get('issue_count', 0)} 条。",
                "问题页回到设计稿修正页框、出血或字体嵌入后重新导出。",
            ],
            "citations": [{"source": "metric:页数", "label": "页数"}],
            "uncertainty": "",
        }
    if "Print Check 印前复核处置说明" in system:
        context = payload.get("context") or {}
        counts = context.get("counts") or {}
        if counts.get("problems"):
            body = (
                f"一、复核对象：{((context.get('source') or {}).get('name') or '本次印前记录')}。\n"
                f"二、结果：共 {counts.get('page_count', 0)} 页，存在 {counts.get('issue_count', 0)} 条问题。\n"
                "三、阻断：尺寸/出血/旋转/页面框/字体嵌入问题逐项修正。\n"
                "四、建议：重新导出后复核页框与字体嵌入，再送印。"
            )
        else:
            body = "一、复核对象：本次印前记录。\n二、结果：各页通过，建议抽查成品页图后再送印。"
        return {
            "title": "印前复核处置说明（草稿）",
            "body": body,
            "citations": [{"source": "metric:问题条数", "label": "问题条数"}],
        }
    return None


class Handler(BaseHTTPRequestHandler):
    server_version = "PrintCheckLocalStub/0.0"
    log_path: Path | None = None

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw.decode("utf-8"))
            messages = payload.get("messages") or []
            system = next((m.get("content", "") for m in messages if m.get("role") == "system"), "")
            user = next((m.get("content", "") for m in reversed(messages) if m.get("role") == "user"), "")
        except (json.JSONDecodeError, AttributeError):
            self.send_error(400, "bad json")
            return
        if "只回复 ok" in user:
            content = "ok"
        else:
            try:
                review = _review_response(system, json.loads(user))
            except (json.JSONDecodeError, AttributeError):
                review = None
            content = json.dumps(
                review if review is not None else {"fields": {}, "missing": [], "notes": []},
                ensure_ascii=False,
            )
        body = json.dumps({"choices": [{"message": {"content": content}}]}, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        if self.log_path:
            with self.log_path.open("a", encoding="utf-8") as out:
                out.write(json.dumps({"user": user, "returned": json.loads(content)}, ensure_ascii=False) + "\n")

    def log_message(self, format: str, *args: object) -> None:
        return


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8813)
    parser.add_argument("--log", default="")
    args = parser.parse_args()
    Handler.log_path = Path(args.log) if args.log else None
    if Handler.log_path:
        Handler.log_path.parent.mkdir(parents=True, exist_ok=True)
        Handler.log_path.write_text("", encoding="utf-8")
    ThreadingHTTPServer(("127.0.0.1", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
