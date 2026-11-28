# Print Check v0.1.2 UI 证据

服务：`http://127.0.0.1:8023`，真实上传 `static/samples/print-sample.pdf`，记录 `5d07ef6d6584`。
浏览器：Chrome，Playwright，headless；截图均整页。

| 文件 | 尺寸 | 说明 |
|---|---|---|
| `assets/shots/print-check-landing-1280.png` | 1280×980 | 落地页：样例报告 5 页 2 通过 / 3 有问题，逐页结论可见 |
| `assets/shots/print-check-workbench-1280.png` | 1280×1255 | 工作台 1280：PDF 已选、规格四项、右侧读取顺序与最近记录 |
| `assets/shots/print-check-workbench-768.png` | 768×1786 | 工作台 768：侧栏落到主卡下方，操作按钮横排 |
| `assets/shots/print-check-workbench-390.png` | 390×2176 | 工作台 390：规格 2 列，按钮单列，字段无截断 |
| `assets/shots/print-check-workbench-360.png` | 360×2176 | 工作台 360：与 390 相同结构，无横向滚动 |
| `assets/shots/print-check-result-1280.png` | 1280×1300 | 报告 1280：4 指标、逐页表、字体表、下载与问题定位 |
| `assets/shots/print-check-result-768.png` | 768×2047 | 报告 768：表格保留列，侧栏下移 |
| `assets/shots/print-check-result-390.png` | 390×3192 | 报告 390：逐页表和字体表转纵向卡片，每行带数据标签 |
| `assets/shots/print-check-result-360.png` | 360×3192 | 报告 360：无横向滚动，问题句完整换行 |
| `assets/shots/print-check-blocked-1280.png` | 1280×1314 | 异常：加密 PDF 被拒绝，顶部红框提示，未生成记录 |
| `assets/shots/print-check-settings-390.png` | 390×920 | 模型设置 390：Base URL/模型/Key 输入完整可见 |

## 页面状态

- 工作台：PDF 选择控件显示真实文件名；成品宽/高、出血、字体嵌入四项与产品规格一致。
- 报告：状态徽标“需处理”；4 个指标；逐页表第 1/5 页“通过”，第 2/3/4 页“有问题”；字体表第 4 页 `/Helvetica /Type1` 标“否”。
- 异常：`alert` 在表单最前，提示“加密 PDF 不能读取页框；请先解密”；表单保留已选规格。
- 移动端：逐页表和字体表在 390/360 下为纵向卡片，`data-label` 显示“成品尺寸 / 出血 / 嵌入/字体 / 框来源 / 结论”，不依赖横向滚动。

## 视觉检查

- 无文字被裁切；`ArialMT`、`/Helvetica`、`Type1`、`297.0×210.0 mm` 在 360 宽完整显示。
- 4 指标在 1280 为 4 列，768/390/360 为 2 列。
- 页面只用真实报告数据与真实样例 PDF，无占位图。
