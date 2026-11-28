"""产品配置：文案、字段、样例和主题只在这里改。"""

PRODUCT = {
  "name": "Print Check",
  "scope": "local",
  "slug": "print-check",
  "pkg": "print_check",
  "cn": "印前检查",
  "kicker": "逐页问题单与定位",
  "headline": "送印厂前，先把会退回来的页挑出来。",
  "deck": "按印厂配置检查页面尺寸、裁切边界和嵌字证据；无法核实的项不猜，直接标人工查。",
  "action": "检查印前问题",
  "steps": [
    "选印厂配置",
    "逐页检查",
    "导出问题单"
  ],
  "fields": [
    {
      "name": "pages",
      "label": "页面（page,w,h,bleed,fonts）",
      "rows": 8
    },
    {
      "name": "profile",
      "label": "配置（w,h,bleed,font_required）",
      "rows": 3
    }
  ],
  "sample": {
    "pages": "page,w,h,bleed,fonts\n1,210,297,3,2\n2,210,297,0,2\n3,297,210,3,0\n4,210,310,0,1\n5,210,297,3,2",
    "profile": "w=210\nh=297\nbleed=3\nfont_required=1"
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
