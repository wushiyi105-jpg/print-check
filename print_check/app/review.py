"""AI 印前复核：判断、解释、处置说明，以及读取工具结果的有限规划。

模型只读应用层整理过的页框、方向、出血、字体嵌入和问题清单。尺寸/出血/旋转/
页面框/字体嵌入是否达标由领域层计算；工具不接受任意路径、网络地址或未登记动作。
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Callable, Literal

from pydantic import BaseModel, Field, ValidationError

from print_check.ports.model_client import ModelClient, ModelError

MAX_STEPS = 5
MAX_TEXT = 6000
LIMITS = "只依据本次 PDF 已计算的页框、方向、UserUnit、出血与字体嵌入检查；不重新扫描页面像素，不判断页面视觉成品是否合格，也不替代人工送印前目检。"
BOX_KINDS = {"尺寸", "出血", "页面框", "旋转"}
ALLOWED_TOOLS = {
    "record_context": "读取本次记录的来源文件、印刷规格、页数、通过/问题页和问题概况；无参数。",
    "issues": "读取问题清单（按页列出的尺寸/出血/旋转/页面框/字体问题）；无参数。",
    "issue_context": "读取一条问题的页码、类型和原文；参数只能是本次问题清单中的 page 与 kind。",
    "audit_basis": "读取印前门槛、处置依据和送印条件；无参数。",
}


class ReviewError(ValueError):
    """用户可读的复核失败；页面保留原记录并给重试/手工处理入口。"""


class Citation(BaseModel):
    source: str = Field(default="", max_length=120)
    label: str = Field(default="", max_length=160)
    value: str = Field(default="", max_length=240)


class Judgment(BaseModel):
    severity: Literal["none", "low", "medium", "high"]
    categories: list[str] = Field(default_factory=list, max_length=8)
    rationale: str = Field(min_length=1, max_length=2000)
    citations: list[Citation] = Field(default_factory=list, max_length=12)
    uncertainties: list[str] = Field(default_factory=list, max_length=8)


class Explanation(BaseModel):
    summary: str = Field(min_length=1, max_length=2000)
    points: list[str] = Field(default_factory=list, max_length=8)
    citations: list[Citation] = Field(default_factory=list, max_length=12)
    uncertainty: str = Field(default="", max_length=600)


class Memo(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    body: str = Field(min_length=1, max_length=MAX_TEXT)
    citations: list[Citation] = Field(default_factory=list, max_length=12)


class PlanDecision(BaseModel):
    action: str = Field(min_length=1, max_length=40)
    args: dict[str, Any] = Field(default_factory=dict)
    reason: str = Field(default="", max_length=600)


def _text(value: Any, limit: int = 240) -> str:
    return str(value if value is not None else "")[:limit]


def _counts(result: dict[str, Any]) -> dict[str, Any]:
    issues = result.get("issues_detail") or []
    pages = result.get("page_details") or []
    passed = sum(1 for page in pages if page.get("passed"))
    font_issue = sum(1 for page in pages if "字体" in (page.get("issue_kinds") or []))
    box_issue = sum(1 for page in pages if BOX_KINDS.intersection(page.get("issue_kinds") or []))
    return {
        "page_count": len(pages),
        "passed_pages": passed,
        "problem_pages": len(pages) - passed,
        "font_issue_pages": font_issue,
        "box_issue_pages": box_issue,
        "issue_count": len(issues),
        "problems": len(issues),
    }


def build_context(record: dict[str, Any]) -> dict[str, Any]:
    """只发送复核所需的业务字段；源 PDF 字节、Key 和设置不进模型。"""
    result = record.get("result") or {}
    fields = record.get("fields") or {}
    meta = result.get("meta") or {}
    issues = [
        {"page": int(item["page"]), "kind": _text(item.get("kind"), 40), "text": _text(item.get("text"), 300)}
        for item in (result.get("issues_detail") or [])
    ]
    pages = [
        {
            "page": int(page["page"]),
            "width_mm": page.get("width_mm"),
            "height_mm": page.get("height_mm"),
            "orientation": _text(page.get("orientation"), 40),
            "rotation": int(page.get("rotation", 0)),
            "bleed_mm": page.get("bleed_mm"),
            "trim_source": _text(page.get("trim_source"), 40),
            "passed": bool(page.get("passed")),
            "issue_kinds": [str(k) for k in (page.get("issue_kinds") or [])],
        }
        for page in (result.get("page_details") or [])
    ]
    profile = {
        "trim_w": _text(fields.get("trim_w") or meta.get("profile", {}).get("trim_w"), 20),
        "trim_h": _text(fields.get("trim_h") or meta.get("profile", {}).get("trim_h"), 20),
        "bleed": _text(fields.get("bleed") or meta.get("profile", {}).get("bleed"), 20),
        "font_required": _text(fields.get("font_required"), 20),
    }
    return {
        "record_id": _text(record.get("id"), 40),
        "source_name": _text(fields.get("pdf_name") or meta.get("file"), 240),
        "status": _text(result.get("status"), 20),
        "summary": _text(result.get("summary"), 400),
        "profile": profile,
        "issues": issues,
        "pages": pages,
        "counts": _counts(result),
        "allowed_tools": ALLOWED_TOOLS,
        "limits": LIMITS,
    }


def _tool_record_context(context: dict[str, Any]) -> dict[str, Any]:
    return {
        "source_name": context["source_name"],
        "status": context["status"],
        "profile": context["profile"],
        "counts": context["counts"],
        "quick_summary": context["summary"],
    }


def _tool_issues(context: dict[str, Any]) -> dict[str, Any]:
    return {
        "issues": context["issues"],
        "count": len(context["issues"]),
        "pages": context["pages"],
        "summary": f"{len(context['issues'])} 条问题，分布在 {context['counts']['problem_pages']} 页"
        if context["issues"]
        else "全部页面通过，没有问题项",
    }


def _tool_issue_context(context: dict[str, Any], args: dict[str, Any]) -> dict[str, Any]:
    if set(args) - {"page", "kind"}:
        raise ReviewError("issue_context 只接受 page 与 kind 参数")
    try:
        page = int(args.get("page") or 0)
    except (TypeError, ValueError):
        raise ReviewError("issue_context 的 page 必须是本次问题清单中的页码") from None
    kind = _text(args.get("kind"), 40).strip()
    if not kind:
        raise ReviewError("issue_context 需要本次问题清单中的 kind")
    issue = next(
        (item for item in context["issues"] if item["page"] == page and item["kind"] == kind),
        None,
    )
    if issue is None:
        raise ReviewError("这条问题不在本次记录中，不能读取任意页或类型")
    return {
        "page": issue["page"],
        "kind": issue["kind"],
        "text": issue["text"],
        "meaning": f"第 {issue['page']} 页「{issue['kind']}」：{issue['text']}",
        "summary": f"第 {issue['page']} 页 · {issue['kind']}",
    }


def _tool_audit_basis(context: dict[str, Any]) -> dict[str, Any]:
    counts = context["counts"]
    return {
        "conditions": [
            "每页成品尺寸与要求的宽高在公差内；出血达到要求值。",
            "旋转角是 90° 的倍数；TrimBox / CropBox 证据齐全。",
            "要求嵌入字体时，页面字体资源必须全部嵌入。",
        ],
        "safe_to_deliver": counts["problems"] == 0,
        "actions": [
            "尺寸/出血问题回到设计稿修正页面框与出血后重新导出。",
            "旋转或页面框证据不足的页，核对原始 PDF 的 CropBox / TrimBox。",
            "未嵌入字体的页，重新打包并嵌入字体后再送印。",
        ],
        "limits": LIMITS,
        "summary": (
            f"还有 {counts['issue_count']} 条问题；未逐项修正并复核前，不建议送印。"
            if counts["problems"]
            else "各页页框、出血与字体嵌入均通过；仍建议抽查成品页图后再送印。"
        ),
        "note": "页框、方向、出血与字体嵌入检查由领域层计算；模型只解释和起草建议。",
    }


def execute_tool(name: str, args: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    if name not in ALLOWED_TOOLS:
        raise ReviewError(f"未登记的工具：{name}")
    if not isinstance(args, dict):
        raise ReviewError("工具参数必须是对象")
    if name != "issue_context" and args:
        raise ReviewError(f"{name} 不接受参数")
    if name == "record_context":
        return _tool_record_context(context)
    if name == "issues":
        return _tool_issues(context)
    if name == "issue_context":
        return _tool_issue_context(context, args)
    if name == "audit_basis":
        return _tool_audit_basis(context)
    raise ReviewError(f"未登记的工具：{name}")


def _resolve_source(
    context: dict[str, Any],
    history: list[dict[str, Any]],
    source: str,
) -> tuple[str, str] | None:
    source = source.strip()
    if source == "summary":
        return "记录摘要", context["source_name"]
    if source.startswith("metric:"):
        label = source.split(":", 1)[1]
        metric_map = {
            "页数": "page_count",
            "通过页": "passed_pages",
            "问题页": "problem_pages",
            "字体问题": "font_issue_pages",
            "页面框": "box_issue_pages",
            "问题条数": "issue_count",
        }
        key = metric_map.get(label)
        if key is None:
            return None
        return f"指标 · {label}", str(context["counts"][key])
    if source.startswith("issue:"):
        rest = source.split(":", 1)[1]
        if ":" not in rest:
            return None
        page_text, kind = rest.split(":", 1)
        try:
            page = int(page_text)
        except ValueError:
            return None
        issue = next((item for item in context["issues"] if item["page"] == page and item["kind"] == kind), None)
        if issue is None:
            return None
        return f"问题 · 第{page}页 {kind}", issue["text"]
    if source.startswith("page:"):
        try:
            page = int(source.split(":", 1)[1])
        except ValueError:
            return None
        page_detail = next((item for item in context["pages"] if item["page"] == page), None)
        if page_detail is None:
            return None
        state = "通过" if page_detail["passed"] else "有问题"
        return f"第 {page} 页", f"{page_detail['width_mm']}×{page_detail['height_mm']} mm，{state}"
    if source.startswith("tool:"):
        try:
            step_no = int(source.split(":", 1)[1])
        except ValueError:
            return None
        step = next((item for item in history if int(item.get("step", 0)) == step_no), None)
        if step is None or step.get("error"):
            return None
        return f"工具 {step['tool']} 第 {step_no} 步", str(step.get("summary") or "")[:200]
    return None


def _normalize_citations(
    context: dict[str, Any],
    history: list[dict[str, Any]],
    raw: list[Citation],
) -> tuple[list[dict[str, str]], list[str]]:
    citations: list[dict[str, str]] = []
    dropped: list[str] = []
    seen: set[str] = set()
    for citation in raw:
        source = citation.source.strip()
        if not source or source in seen:
            continue
        resolved = _resolve_source(context, history, source)
        if resolved is None:
            dropped.append(source)
            continue
        label, value = resolved
        citations.append({"source": source, "label": label, "value": value})
        seen.add(source)
    return citations, dropped


SEVERITY_RANK = {"none": 0, "low": 1, "medium": 2, "high": 3}


def _parse_judgment(
    payload: dict[str, Any],
    context: dict[str, Any],
    history: list[dict[str, Any]],
) -> dict[str, Any]:
    try:
        judgment = Judgment.model_validate(payload)
    except ValidationError as exc:
        raise ReviewError(f"模型判断字段不符合约定：{exc.errors()[0].get('msg', '校验失败')}") from None
    citations, dropped = _normalize_citations(context, history, judgment.citations)
    counts = context["counts"]
    floor = "high" if counts["problems"] else "none"
    severity: str = judgment.severity
    if SEVERITY_RANK[severity] < SEVERITY_RANK[floor]:
        severity = floor
    uncertainties = [str(item)[:400] for item in judgment.uncertainties] + [f"来源未定位：{item}" for item in dropped]
    if counts["problems"]:
        note = f"本次仍有 {counts['issue_count']} 条问题，未逐项复核"
        if not any("问题" in item for item in uncertainties):
            uncertainties.append(note)
    if not any("页面像素" in item or "人工" in item for item in uncertainties):
        uncertainties.append(LIMITS)
    return {
        "severity": severity,
        "categories": [str(item)[:60] for item in judgment.categories],
        "rationale": judgment.rationale,
        "citations": citations,
        "uncertainties": uncertainties,
    }


def _parse_explanation(
    payload: dict[str, Any],
    context: dict[str, Any],
    history: list[dict[str, Any]],
) -> dict[str, Any]:
    try:
        explanation = Explanation.model_validate(payload)
    except ValidationError as exc:
        raise ReviewError(f"模型解释字段不符合约定：{exc.errors()[0].get('msg', '校验失败')}") from None
    citations, dropped = _normalize_citations(context, history, explanation.citations)
    counts = context["counts"]
    fact = (
        f"领域层结果：共 {counts['page_count']} 页，{counts['passed_pages']} 页通过，"
        f"{counts['problem_pages']} 页有问题，问题 {counts['issue_count']} 条。"
    )
    points = [fact] + [str(item)[:500] for item in explanation.points]
    uncertainty = explanation.uncertainty
    if dropped:
        uncertainty = (uncertainty + "；" if uncertainty else "") + f"来源未定位：{', '.join(dropped)}"
    if not uncertainty:
        uncertainty = LIMITS
    return {
        "summary": explanation.summary,
        "points": points,
        "citations": citations,
        "uncertainty": uncertainty,
    }


def _parse_memo(
    payload: dict[str, Any],
    context: dict[str, Any],
    history: list[dict[str, Any]],
) -> dict[str, Any]:
    try:
        memo = Memo.model_validate(payload)
    except ValidationError as exc:
        raise ReviewError(f"模型生成字段不符合约定：{exc.errors()[0].get('msg', '校验失败')}") from None
    citations, dropped = _normalize_citations(context, history, memo.citations)
    body = memo.body.strip()
    if not body:
        raise ReviewError("模型没有生成可保存的处置说明")
    counts = context["counts"]
    pending_notice = ""
    if counts["problems"]:
        pending_notice = f"待核实：本次仍有 {counts['issue_count']} 条问题；未逐项修正并复核前，不要把文件送印。"
        if pending_notice not in body:
            body = (body[: MAX_TEXT - len(pending_notice) - 2].rstrip() + "\n\n" + pending_notice).strip()
    boundary = f"核验边界：{LIMITS}"
    if boundary not in body:
        body = (body[: MAX_TEXT - len(boundary) - 2].rstrip() + "\n\n" + boundary).strip()
    return {
        "title": memo.title,
        "body": body,
        "citations": citations,
        "dropped_sources": dropped,
        "pending_notice": pending_notice,
        "saved_at": "",
        "edited_at": "",
    }


def run_review(
    record: dict[str, Any], client: ModelClient, model_label: str = "", tool_executor: Callable[..., Any] | None = None
) -> dict[str, Any]:
    tool_call = tool_executor or execute_tool

    context = build_context(record)
    first = tool_call("record_context", {}, context)
    history: list[dict[str, Any]] = [
        {
            "step": 1,
            "tool": "record_context",
            "args": {},
            "summary": first["quick_summary"],
            "result": first,
        }
    ]
    stop_reason = "step_limit"
    for step_no in range(2, MAX_STEPS + 1):
        try:
            raw = client.plan_trace(context, history)
            decision = PlanDecision.model_validate(raw)
        except ModelError:
            raise
        except ValidationError:
            stop_reason = "invalid_action"
            break
        if decision.action == "finish":
            stop_reason = "finished"
            history.append(
                {
                    "step": step_no,
                    "tool": "finish",
                    "args": {},
                    "summary": decision.reason or "模型判断资料已足够，结束规划",
                    "result": {},
                }
            )
            break
        key = (decision.action, json.dumps(decision.args, ensure_ascii=False, sort_keys=True))
        if any(
            item["tool"] == decision.action
            and json.dumps(item.get("args", {}), ensure_ascii=False, sort_keys=True) == key[1]
            for item in history
        ):
            stop_reason = "duplicate_action"
            history.append(
                {
                    "step": step_no,
                    "tool": decision.action,
                    "args": decision.args,
                    "error": "重复调用同一工具和参数，已停止",
                    "summary": "重复动作，已停止",
                }
            )
            break
        try:
            tool_result = tool_call(decision.action, decision.args, context)
        except ReviewError as exc:
            stop_reason = "tool_error"
            history.append(
                {
                    "step": step_no,
                    "tool": decision.action,
                    "args": decision.args,
                    "error": str(exc),
                    "summary": f"工具失败：{exc}",
                }
            )
            continue
        history.append(
            {
                "step": step_no,
                "tool": decision.action,
                "args": decision.args,
                "summary": str(tool_result.get("summary") or "工具返回结果"),
                "result": tool_result,
            }
        )
        stop_reason = "max_steps"
    if stop_reason == "step_limit":
        stop_reason = "max_steps"

    judgment = _parse_judgment(client.judge_trace(context, history), context, history)
    explanation = _parse_explanation(client.explain_trace(context, history, judgment), context, history)
    memo = _parse_memo(client.generate_memo(context, history, judgment, explanation), context, history)
    severity_label = {
        "none": "无风险",
        "low": "低风险",
        "medium": "中风险",
        "high": "高风险",
    }.get(judgment["severity"], judgment["severity"])
    counts = context["counts"]
    return {
        "mode": "print-review",
        "source_record_id": context["record_id"],
        "source": {"name": context["source_name"]},
        "title": f"印前复核 · {context['source_name']}",
        "status": "issues" if counts["problems"] else "clean",
        "status_label": "有问题项" if counts["problems"] else "各页通过",
        "revision": 1,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "model_label": model_label,
        "sent_scope": {
            "fields": "记录 ID、来源文件名、印刷规格、页数、通过/问题页、问题清单和工具返回",
            "excluded": "源 PDF 字节、上传文件、模型 Key、设置和原始表单",
        },
        "judgment": judgment,
        "explanation": explanation,
        "memo": memo,
        "tool_trace": history,
        "stop_reason": stop_reason,
        "severity_label": severity_label,
        "counts": counts,
        "summary": f"{severity_label} · {judgment['rationale'][:80]}",
    }


def review_markdown(review: dict[str, Any]) -> str:
    result = review.get("result") or review
    memo = result.get("memo") or {}
    judgment = result.get("judgment") or {}
    explanation = result.get("explanation") or {}
    lines = [
        f"# {memo.get('title', '印前复核处置说明')}",
        "",
        f"- 源记录：{result.get('source_record_id', '')}",
        f"- 来源文件：{(result.get('source') or {}).get('name', '')}",
        f"- 判断：{result.get('severity_label', '')}",
        f"- 复核状态：{result.get('status_label', '')}",
        "",
        "## 判断",
        "",
        str(judgment.get("rationale", "")),
        "",
    ]
    for item in judgment.get("uncertainties", []):
        lines.append(f"- 待核实：{item}")
    lines += ["", "### 判断引用", ""]
    for item in judgment.get("citations", []):
        lines.append(f"- `{item['source']}` · {item['label']}：{item['value']}")
    lines += ["", "## 解释", "", str(explanation.get("summary", "")), ""]
    for item in explanation.get("points", []):
        lines.append(f"- {item}")
    if explanation.get("uncertainty"):
        lines += ["", f"待核实：{explanation['uncertainty']}"]
    lines += ["", "## 工具轨迹", "", "| 步 | 工具 | 返回摘要 | 错误 |", "| --- | --- | --- | --- |"]
    for step in result.get("tool_trace", []):
        lines.append(
            f"| {step.get('step', '')} | `{step.get('tool', '')}` | "
            f"{str(step.get('summary', '')).replace('|', '/')} | {str(step.get('error', '') or '').replace('|', '/')} |"
        )
    lines += ["", "## 印前复核处置说明", "", str(memo.get("body", "")), ""]
    if memo.get("edited_at"):
        lines.append(f"最后编辑：{memo['edited_at']}")
    return "\n".join(lines).rstrip() + "\n"


__all__ = [
    "ALLOWED_TOOLS",
    "Citation",
    "Explanation",
    "Judgment",
    "Memo",
    "PlanDecision",
    "ReviewError",
    "build_context",
    "execute_tool",
    "review_markdown",
    "run_review",
]
