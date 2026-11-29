"""印前 PDF 页框与字体嵌入检查：问题落到具体页。"""
from __future__ import annotations

from typing import Any

from ._base import DomainError, finish, list_section, rows, table_section


def parse_profile(fields: dict[str, Any]) -> dict[str, Any]:
    """把工作台的四个配置字段变成可计算的印刷规格。"""
    out: dict[str, Any] = {}
    for name, label in (("trim_w", "成品宽"), ("trim_h", "成品高"), ("bleed", "要求出血")):
        raw = str(fields.get(name, "")).strip()
        if not raw:
            raise DomainError(f"请填写{label}")
        try:
            value = float(raw)
        except ValueError:
            raise DomainError(f"{label}必须是数字：{raw}")
        if value <= 0:
            raise DomainError(f"{label}必须大于 0")
        out[name] = round(value, 1)
    raw_font = str(fields.get("font_required", "")).strip().lower()
    out["font_required"] = raw_font in {"1", "true", "on", "yes", "是"}
    try:
        out["tolerance"] = float(str(fields.get("tolerance", "0.5")))
    except ValueError:
        out["tolerance"] = 0.5
    return out


def audit(raw: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
    pages = raw["pages"]
    table: list[list[Any]] = []
    font_rows: list[list[Any]] = []
    issues: list[str] = []
    issue_details: list[dict[str, Any]] = []
    page_details: list[dict[str, Any]] = []
    passed_pages = 0
    font_issue_pages = 0
    box_issue_pages = 0
    tol = float(profile.get("tolerance", 0.5))

    for page in pages:
        number = page["page"]
        page_issues: list[tuple[str, str]] = []
        width, height = page["width_mm"], page["height_mm"]
        rotation = int(page.get("rotation", 0))
        rotation_raw = int(page.get("rotation_raw", rotation))
        user_unit = float(page.get("user_unit", 1.0))
        trim_source = str(page.get("trim_source", "未知"))
        boxes = page.get("boxes") or {}
        if abs(width - profile["trim_w"]) > tol or abs(height - profile["trim_h"]) > tol:
            page_issues.append(("尺寸",
                f"第 {number} 页：成品尺寸 {width}×{height} mm（{page.get('orientation', '方向未知')} {rotation}°），"
                f"要求 {profile['trim_w']}×{profile['trim_h']} mm"))
        if page["bleed_mm"] + tol < profile["bleed"]:
            page_issues.append(("出血",
                f"第 {number} 页：出血 {page['bleed_mm']} mm，要求至少 {profile['bleed']} mm"
                + ("（未声明 BleedBox，按 0 mm 核）" if profile["bleed"] > 0 and not boxes.get("bleed") else "")))
        if rotation not in {0, 90, 180, 270}:
            page_issues.append(("旋转",
                f"第 {number} 页：旋转角 {rotation_raw}° 不是 90° 的倍数，页面方向无法确认"))
        if trim_source not in {"TrimBox", "文本输入"}:
            page_issues.append(("页面框", f"第 {number} 页：未声明 TrimBox，按 {trim_source} 核尺寸"))
        if not boxes.get("crop", trim_source in {"CropBox", "MediaBox", "文本输入"}):
            page_issues.append(("页面框", f"第 {number} 页：未声明 CropBox，页面边界证据不足"))
        fonts = page["fonts"]
        embedded = sum(1 for font in fonts if font["embedded"])
        non_embedded = [font["name"] for font in fonts if not font["embedded"]]
        if profile["font_required"]:
            if not fonts:
                page_issues.append(("字体", f"第 {number} 页：没有字体资源，无法确认字体嵌入"))
            elif non_embedded:
                page_issues.append(("字体", f"第 {number} 页：字体未嵌入（{', '.join(non_embedded)}）"))
        if page_issues:
            kinds = {kind for kind, _ in page_issues}
            if "字体" in kinds:
                font_issue_pages += 1
            if kinds & {"尺寸", "出血", "页面框", "旋转"}:
                box_issue_pages += 1
            for kind, text in page_issues:
                issues.append(text)
                issue_details.append({"page": number, "kind": kind, "text": text})
        else:
            passed_pages += 1
        dimension = f"{width}×{height}"
        table.append([
            number,
            dimension,
            f"{page['bleed_mm']} mm",
            f"{embedded}/{len(fonts)}",
            trim_source,
            "通过" if not page_issues else "有问题",
        ])
        page_details.append({
            "page": number,
            "width_mm": width,
            "height_mm": height,
            "orientation": page.get("orientation", "未知"),
            "rotation": rotation,
            "rotation_raw": rotation_raw,
            "user_unit": user_unit,
            "bleed_mm": page["bleed_mm"],
            "trim_source": trim_source,
            "boxes": boxes,
            "issues": [text for _, text in page_issues],
            "issue_kinds": [kind for kind, _ in page_issues],
            "passed": not page_issues,
            "fonts": fonts,
            "preview_url": page.get("preview_url", ""),
            "preview_width": page.get("preview_width", 0),
            "preview_height": page.get("preview_height", 0),
            "box_pct": page.get("box_pct", {}),
        })
        if fonts:
            for font in fonts:
                font_rows.append([number, font["name"], font["subtype"], "是" if font["embedded"] else "否"])
        else:
            font_rows.append([number, "（页面无字体资源）", "—", "—"])

    total_pages = len(pages)
    problem_pages = total_pages - passed_pages
    status = "partial" if issues else "ok"
    summary = (f"{total_pages} 页中 {passed_pages} 页通过，{problem_pages} 页有问题；"
               f"字体问题 {font_issue_pages} 页，页面框问题 {box_issue_pages} 页。")
    metrics = [
        {"label": "页数", "value": str(total_pages)},
        {"label": "问题页", "value": str(problem_pages), "tone": "bad" if problem_pages else "good"},
        {"label": "字体问题", "value": str(font_issue_pages), "tone": "bad" if font_issue_pages else "good"},
        {"label": "页面框", "value": str(box_issue_pages), "tone": "bad" if box_issue_pages else "good"},
    ]
    sections = [
        table_section("逐页检查", ["页", "成品尺寸", "出血", "嵌入/字体", "框来源", "结论"], table),
        table_section("字体资源", ["页", "字体", "类型", "嵌入"], font_rows),
        list_section("问题清单", issues or ["全部页面通过。"]),
    ]
    result = finish(status, "印前检查报告", summary, metrics, sections, "印前问题.csv",
                    ["page", "trim_w_mm", "trim_h_mm", "orientation", "rotation", "user_unit",
                     "bleed_mm", "box_source", "font_embedded", "font_total", "status", "issues"],
                    [[detail["page"], detail["width_mm"], detail["height_mm"], detail["orientation"],
                      detail["rotation"], detail["user_unit"], detail["bleed_mm"],
                      detail["trim_source"], row[3].split("/")[0], row[3].split("/")[1], row[5],
                      "；".join(detail["issues"])] for detail, row in zip(page_details, table)])
    result["issues_detail"] = issue_details
    result["page_details"] = page_details
    return result


def run(fields: dict[str, Any]) -> dict[str, Any]:
    """兼容旧的文本字段入口；真实产品走 PDF 上传。"""
    pages = rows(str(fields.get("pages", "")), ("page", "w", "h", "bleed", "fonts"), "页面")
    parsed: dict[str, float] = {}
    for line in str(fields.get("profile", "")).splitlines():
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        try:
            parsed[key.strip()] = float(value.strip())
        except ValueError:
            raise DomainError(f"配置值必须是数字：{line}")
    trim_w, trim_h = parsed.get("w"), parsed.get("h")
    if trim_w is None or trim_h is None:
        raise DomainError("配置缺少 w 或 h")
    raw_pages = []
    for p in pages:
        try:
            width, height = float(p["w"]), float(p["h"])
            bleed, fonts = float(p["bleed"]), int(p["fonts"])
        except ValueError as exc:
            raise DomainError(f"页面值必须是数字：{p}") from exc
        raw_pages.append({"page": int(p["page"]), "width_mm": width, "height_mm": height,
                          "bleed_mm": bleed, "trim_source": "文本输入",
                          "fonts": [{"name": f"字体 {fonts}", "subtype": "—", "embedded": fonts > 0}]})
    return audit({"pages": raw_pages}, {"trim_w": trim_w, "trim_h": trim_h, "bleed": parsed.get("bleed", 0),
                                         "font_required": parsed.get("font_required", 1) > 0, "tolerance": 0.5})


__all__ = ["parse_profile", "audit", "run"]
