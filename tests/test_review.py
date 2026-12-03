from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from print_check.app.review import build_context, run_review
from print_check.iface import web
from print_check.iface.config import PRODUCT


def _fp() -> str:
    from print_check.iface import web
    return web.review_task.config_fingerprint(web.settings_store.ai_config() or {})

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_PDF = ROOT / "static" / "samples" / "print-sample.pdf"


class FakeReviewModel:
    def plan_trace(self, context, history):
        last = history[-1]
        if last["tool"] == "record_context":
            if context["counts"]["problems"]:
                return {"action": "issues", "args": {}, "reason": "有问题项，先读清单"}
            return {"action": "finish", "args": {}, "reason": "各页通过"}
        if last["tool"] == "issues":
            if context["issues"]:
                first = context["issues"][0]
                return {
                    "action": "issue_context",
                    "args": {"page": first["page"], "kind": first["kind"]},
                    "reason": "读取第一条问题",
                }
            return {"action": "audit_basis", "args": {}, "reason": "读取印前门槛"}
        if last["tool"] == "issue_context":
            return {"action": "audit_basis", "args": {}, "reason": "读取印前门槛"}
        return {"action": "finish", "args": {}, "reason": "资料足够"}

    def judge_trace(self, context, history):
        first = context["issues"][0] if context["issues"] else None
        citations = [{"source": "metric:问题条数", "label": "问题条数"}]
        if first:
            citations.append({"source": f"issue:{first['page']}:{first['kind']}", "label": "问题"})
        return {
            "severity": "high",
            "categories": ["尺寸", "字体"],
            "rationale": "本次记录存在问题页，未逐项修正并复核前不能送印。",
            "citations": citations,
            "uncertainties": ["框外视觉内容待人工目检"],
        }

    def explain_trace(self, context, history, judgment):
        return {
            "summary": "部分页面有问题，先修正后再复核送印。",
            "points": ["问题页回到设计稿修正页框、出血或字体嵌入后重新导出。"],
            "citations": [{"source": "metric:页数", "label": "页数"}],
            "uncertainty": "",
        }

    def generate_memo(self, context, history, judgment, explanation):
        if context["counts"]["problems"]:
            body = (
                "一、复核对象：本次印前记录。\n"
                "二、结果：存在问题页，部分页未通过检查。\n"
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

    def propose_fields(self, text):
        return {"fields": {}}

    def test_connection(self):
        return None


def _issues_record() -> dict[str, Any]:
    return {
        "id": "rec-issues",
        "kind": "print-check",
        "status": "partial",
        "fields": {"pdf_name": "sample.pdf", "trim_w": "210", "trim_h": "297", "bleed": "3", "font_required": "1"},
        "result": {
            "status": "partial",
            "summary": "3 页中 0 页通过，3 页有问题；字体问题 2 页，页面框问题 2 页。",
            "issues_detail": [
                {"page": 1, "kind": "尺寸", "text": "第 1 页：成品尺寸 200×297 mm，要求 210×297 mm"},
                {"page": 2, "kind": "字体", "text": "第 2 页：字体未嵌入（SimSun）"},
            ],
            "page_details": [
                {
                    "page": 1,
                    "width_mm": 200.0,
                    "height_mm": 297.0,
                    "orientation": "纵向",
                    "rotation": 0,
                    "bleed_mm": 3.0,
                    "trim_source": "TrimBox",
                    "passed": False,
                    "issue_kinds": ["尺寸"],
                },
                {
                    "page": 2,
                    "width_mm": 210.0,
                    "height_mm": 297.0,
                    "orientation": "纵向",
                    "rotation": 0,
                    "bleed_mm": 3.0,
                    "trim_source": "TrimBox",
                    "passed": False,
                    "issue_kinds": ["字体"],
                },
            ],
            "meta": {"file": "sample.pdf", "page_count": 2, "profile": {"trim_w": 210.0, "trim_h": 297.0}},
        },
    }


def _clean_record() -> dict[str, Any]:
    return {
        "id": "rec-clean",
        "kind": "print-check",
        "status": "ok",
        "fields": {"pdf_name": "clean.pdf", "trim_w": "210", "trim_h": "297", "bleed": "3", "font_required": "1"},
        "result": {
            "status": "ok",
            "summary": "1 页中 1 页通过，0 页有问题。",
            "issues_detail": [],
            "page_details": [
                {
                    "page": 1,
                    "width_mm": 210.0,
                    "height_mm": 297.0,
                    "orientation": "纵向",
                    "rotation": 0,
                    "bleed_mm": 3.0,
                    "trim_source": "TrimBox",
                    "passed": True,
                    "issue_kinds": [],
                },
            ],
            "meta": {"file": "clean.pdf", "page_count": 1, "profile": {"trim_w": 210.0, "trim_h": 297.0}},
        },
    }


def test_build_context_counts_and_excludes_pdf_bytes():
    record = _issues_record()
    context = build_context(record)
    assert context["counts"]["problems"] == 2
    assert context["counts"]["problem_pages"] == 2
    dumped = str(context)
    assert "pdf_path" not in dumped


def test_run_review_uses_tool_results_and_injects_pending_notice():
    review = run_review(_issues_record(), FakeReviewModel(), model_label="fake")
    assert review["counts"]["problems"] == 2
    assert [step["tool"] for step in review["tool_trace"]] == [
        "record_context",
        "issues",
        "issue_context",
        "audit_basis",
        "finish",
    ]
    assert review["judgment"]["severity"] == "high"
    assert any(item["source"].startswith("issue:") for item in review["judgment"]["citations"])
    assert "待核实" in review["memo"]["body"]
    assert "核验边界" in review["memo"]["body"]


def test_clean_record_finishes_after_context_without_pending_notice():
    review = run_review(_clean_record(), FakeReviewModel(), model_label="fake")
    assert [step["tool"] for step in review["tool_trace"]] == ["record_context", "finish"]
    assert review["counts"]["problems"] == 0
    assert "待核实：" not in review["memo"]["body"]
    assert "核验边界" in review["memo"]["body"]


def test_review_page_save_conflict_and_markdown(monkeypatch):
    web.settings_store.save_ai("https://example.com/v1", "fake-model", "sk-test-1234")
    monkeypatch.setattr(web, "build_model_client", lambda config: FakeReviewModel())
    client = TestClient(web.app)

    with SAMPLE_PDF.open("rb") as fh:
        saved = client.post(
            "/app/run",
            data=PRODUCT["sample"],
            files={"pdf": ("print-sample.pdf", fh, "application/pdf")},
            follow_redirects=False,
        )
    assert saved.status_code == 303
    record_id = saved.headers["location"].rsplit("/", 1)[-1]

    consent = client.get(f"/app/records/{record_id}/review")
    assert consent.status_code == 200
    assert "复核前确认" in consent.text

    response = client.post(
        f"/app/records/{record_id}/review",
        data={"confirm_send": "1", "config_fingerprint": _fp()},
        follow_redirects=False,
    )
    assert response.status_code == 303
    review_id = response.headers["location"].rsplit("/", 1)[-1]

    page = client.get(f"/app/reviews/{review_id}")
    assert page.status_code == 200
    assert "工具轨迹" in page.text
    assert "处置说明" in page.text

    body = "人工复核：先修正问题页，再复核页框与字体嵌入后送印。"
    memo = client.post(
        f"/app/reviews/{review_id}/memo",
        data={
            "memo_body": body,
            "expected_revision": "1",
        },
        follow_redirects=False,
    )
    assert memo.status_code == 303
    page = client.get(f"/app/reviews/{review_id}?saved=1")
    assert "处置说明已保存" in page.text
    assert body in page.text

    stale = client.post(
        f"/app/reviews/{review_id}/memo",
        data={
            "memo_body": "旧页面这次编辑不能丢。",
            "expected_revision": "1",
        },
        follow_redirects=False,
    )
    assert stale.status_code == 409
    assert "旧页面这次编辑不能丢" in stale.text
    assert "可直接再次保存" in stale.text
    assert 'name="expected_revision" value="2"' in stale.text

    recovered = client.post(
        f"/app/reviews/{review_id}/memo",
        data={
            "memo_body": "旧页面这次编辑不能丢。",
            "expected_revision": "2",
        },
        follow_redirects=False,
    )
    assert recovered.status_code == 303

    exported = client.get(f"/app/reviews/{review_id}.md")
    assert exported.status_code == 200
    assert "旧页面这次编辑不能丢" in exported.text
    assert "metric:问题条数" in exported.text


class FeedbackModel(FakeReviewModel):
    """同一条记录里按上一步工具的真实返回值改选动作。"""

    def plan_trace(self, context, history):
        last = history[-1]
        if last["tool"] == "record_context":
            return {"action": "issues", "args": {}, "reason": "先读问题清单"}
        if last["tool"] == "issues":
            if last.get("error"):
                return {"action": "finish", "args": {}, "reason": "问题清单读取失败，停止并请人工确认"}
            issues = last.get("result", {}).get("issues") or []
            if issues:
                return {
                    "action": "issue_context",
                    "args": {"page": issues[0]["page"], "kind": issues[0]["kind"]},
                    "reason": "读到问题，核对第一条",
                }
            return {"action": "audit_basis", "args": {}, "reason": "工具返回无问题，改看印前依据"}
        return {"action": "finish", "args": {}, "reason": "资料足够"}


def test_same_planner_branches_on_controlled_tool_result(monkeypatch):
    import print_check.app.review as review_mod

    record = _issues_record()
    real = review_mod.execute_tool
    mode = {"value": "dirty"}

    def controlled(name, args, context):
        if name == "issues":
            if mode["value"] == "error":
                raise review_mod.ReviewError("问题清单暂时不可读")
            if mode["value"] == "clean":
                return {"issues": [], "count": 0, "pages": [], "summary": "全部页面通过，没有问题项"}
        return real(name, args, context)

    monkeypatch.setattr(review_mod, "execute_tool", controlled)
    model = FeedbackModel()

    dirty = run_review(record, model, model_label="fake-model")
    assert dirty["tool_trace"][1]["tool"] == "issues"
    assert dirty["tool_trace"][2]["tool"] == "issue_context"
    assert dirty["tool_trace"][2]["args"] == {"page": 1, "kind": "尺寸"}

    mode["value"] = "clean"
    clean = run_review(record, model, model_label="fake-model")
    assert clean["tool_trace"][1]["result"]["count"] == 0
    assert clean["tool_trace"][2]["tool"] == "audit_basis"

    mode["value"] = "error"
    failed = run_review(record, model, model_label="fake-model")
    assert "不可读" in failed["tool_trace"][1]["error"]
    assert failed["tool_trace"][2]["tool"] == "finish"
    assert "读取失败" in failed["tool_trace"][2]["summary"]
