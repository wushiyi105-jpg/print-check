"""印前页尺寸、裁切和字体证据检查。"""
from __future__ import annotations

from typing import Any

from ._base import DomainError, finish, list_section, rows, table_section


def run(fields: dict[str, Any]) -> dict[str, Any]:
    pages = rows(str(fields.get("pages", "")), ("page", "w", "h", "bleed", "fonts"), "页面")
    profile: dict[str, int] = {}
    for line in str(fields.get("profile", "")).splitlines():
        if "=" not in line:
            continue
        k, v = line.split("=", 1)
        try:
            profile[k.strip()] = int(v.strip())
        except ValueError:
            raise DomainError(f"配置值必须是整数：{line}")
    for k in ("w", "h", "bleed", "font_required"):
        if k not in profile:
            raise DomainError(f"配置缺少 {k}")
    out, findings = [], []
    for p in pages:
        issues = []
        if int(p["w"]) != profile["w"] or int(p["h"]) != profile["h"]:
            issues.append(f"尺寸 {p['w']}×{p['h']}，要求 {profile['w']}×{profile['h']}")
        if int(p["bleed"]) < profile["bleed"]:
            issues.append(f"裁切边 {p['bleed']}mm，要求 {profile['bleed']}mm")
        if int(p["fonts"]) < profile["font_required"]:
            issues.append(f"嵌字 {p['fonts']}，要求至少 {profile['font_required']}")
        out.append([p["page"], f"{p['w']}×{p['h']}", p["bleed"], p["fonts"], "通过" if not issues else "有问题"])
        for text in issues:
            findings.append(f"第 {p['page']} 页：{text}")
    status = "partial" if findings else "ok"
    summary = f"{len(pages) - len({f.split('：')[0] for f in findings})} 页通过，{len({f.split('：')[0] for f in findings})} 页有问题。"
    sections = [table_section("逐页检查", ["页", "尺寸", "裁切边", "嵌字", "结论"], out),
                list_section("问题清单", findings or ["全部通过。"])]
    return finish(status, "印前检查", summary,
                  [{"label": "页数", "value": str(len(pages))}, {"label": "问题", "value": str(len(findings)), "tone": "bad" if findings else "good"}],
                  sections, "印前问题.csv", ["page", "w", "h", "bleed", "fonts", "status"], out)
