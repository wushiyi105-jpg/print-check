"""产品配置：文案、字段、样例和主题只在这里改。"""
from typing import Any

PRODUCT: dict[str, Any] = {
  "name": "Print Check",
  "scope": "local",
  "slug": "print-check",
  "pkg": "print_check",
  "cn": "印前检查",
  "kicker": "逐页问题单与定位",
  "headline": "送印厂前，先把会退回来的页挑出来。",
  "deck": "读取 PDF 的 MediaBox / CropBox / TrimBox / BleedBox、/Rotate 与 /UserUnit，并按字体资源确认嵌入；问题落到具体页码，不靠人工登记。",
  "action": "读取 PDF 并出报告",
  "steps": [
    "上传 PDF 并填成品规格",
    "逐页读页框与字体嵌入",
    "定位问题页并导出"
  ],
  "fields": [
    {
      "name": "pdf",
      "label": "PDF 文件",
      "type": "file",
      "accept": "application/pdf,.pdf",
      "hint": "≤ 25 MB，≤ 100 页；加密 PDF 需先解密"
    },
    {
      "name": "trim_w",
      "label": "成品宽 mm",
      "type": "number",
      "default": "210",
      "step": "0.1"
    },
    {
      "name": "trim_h",
      "label": "成品高 mm",
      "type": "number",
      "default": "297",
      "step": "0.1"
    },
    {
      "name": "bleed",
      "label": "要求出血 mm",
      "type": "number",
      "default": "3",
      "step": "0.1"
    },
    {
      "name": "font_required",
      "label": "要求字体嵌入",
      "type": "checkbox",
      "default": "1"
    }
  ],
  "sample": {
    "trim_w": "210",
    "trim_h": "297",
    "bleed": "3",
    "font_required": "1"
  },
  "theme": {
    "bg": "#dfdfdc",
    "surface": "#ffffff",
    "ink": "#2d2d2d",
    "muted": "#707070",
    "line": "#c9c9c4",
    "accent": "#c23b2d",
    "accent2": "#2d5d8a",
    "radius": "3px",
    "font": "system-ui, sans-serif",
    "serif": "Georgia, serif"
  },
  "layout": "board"
}
