import json

import pytest

from print_check.app.service import sample_result
from print_check.domain.engine import audit, parse_profile, run
from print_check.domain.reconcile import DomainError


def test_sample_reads_real_pdf_and_reports_three_problem_pages():
    result = sample_result()
    assert result["status"] == "partial"
    assert "5 页中 2 页通过，3 页有问题" in result["summary"]
    assert result["metrics"][1]["value"] == "3"
    assert len(result["sections"][0]["rows"]) == 5
    assert result["sections"][0]["rows"][0][5] == "通过"
    assert result["sections"][0]["rows"][1][2] == "0.0 mm"
    assert result["sections"][0]["rows"][2][1] == "297.0×210.0"
    assert result["sections"][0]["rows"][3][5] == "有问题"
    assert "字体未嵌入" in json.dumps(result, ensure_ascii=False)


def test_sample_bleed_is_computed_from_actual_boxes():
    rows = sample_result()["sections"][0]["rows"]
    assert [r[2] for r in rows] == ["3.0 mm", "0.0 mm", "3.0 mm", "3.0 mm", "3.0 mm"]


def test_profile_rejects_zero_and_non_numeric():
    with pytest.raises(DomainError, match="必须大于 0"):
        parse_profile({"trim_w": "0", "trim_h": "297", "bleed": "3"})
    with pytest.raises(DomainError, match="必须是数字"):
        parse_profile({"trim_w": "abc", "trim_h": "297", "bleed": "3"})
    with pytest.raises(DomainError, match="请填写成品高"):
        parse_profile({"trim_w": "210", "trim_h": "", "bleed": "3"})


def test_profile_parses_checkbox_and_tolerance():
    profile = parse_profile({"trim_w": "210", "trim_h": "297", "bleed": "3", "font_required": "on"})
    assert profile["font_required"] is True
    assert profile["tolerance"] == 0.5
    off = parse_profile({"trim_w": "210", "trim_h": "297", "bleed": "3", "font_required": ""})
    assert off["font_required"] is False


def test_audit_flags_missing_trimbox_and_fontless_page():
    raw = {"pages": [{
        "page": 1, "width_mm": 210.0, "height_mm": 297.0, "bleed_mm": 0.0,
        "trim_source": "MediaBox", "fonts": [],
    }]}
    result = audit(raw, {"trim_w": 210.0, "trim_h": 297.0, "bleed": 3.0, "font_required": True})
    text = json.dumps(result, ensure_ascii=False)
    assert "未声明 TrimBox" in text
    assert "没有字体资源" in text
    assert result["status"] == "partial"


def test_legacy_text_runner_still_works():
    result = run({"pages": "page,w,h,bleed,fonts\n1,210,297,3,2", "profile": "w=210\nh=297\nbleed=3"})
    assert result["sections"][0]["rows"][0][5] == "通过"
