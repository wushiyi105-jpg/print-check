# Print Check UI 与异常证据

## v0.1.4 重试幂等（2026-12-01）

用 Playwright 1.65 驱动 Microsoft Edge 158（headless，`channel=msedge`），在 `127.0.0.1:8045` 起本地转发代理，把第一次 `POST /app/run` 完整转给后端 `127.0.0.1:8044`；后端返回 303 并落库后，代理直接断开浏览器连接，模拟「服务端已落库、响应丢失」。随后同一页面、同一表单直接再点一次，浏览器仍带原 `request_id`。

- 代码提交：`b23979c159405efd97b96752ad3390addef564b7`（采集时是同一份 v0.1.4 工作树，提交后回填）。
- 交互记录：`assets/evidence/print-check-v0.1.4-idempotency.json`，4524 bytes，SHA-256 `fb81fbe3617b5cfa33638e6aecf3799c0e9dc6c3b4014784f78a38ab71ecc69b`。
- 输入：仓内真实 5 页 PDF `static/samples/print-sample.pdf`，166931 bytes，SHA-256 `744e5afe01d128d76a0ba8f18c325600891a377ac59f21e15756d13b5f23294a`。
- 数据库：`data/print-check-v014-evidence.db`；采集结束只有 2 条记录，分别对应桌面和手机两个新的 `request_id`。

| 文件 | 像素 | 状态 |
|---|---:|---|
| `assets/shots/print-check-v0.1.4-desktop-1280-response-lost.png` | 1280×1294 | 桌面第一次 POST 已落库但响应被断开；表单保留 PDF/规格，显示「网络中断」 |
| `assets/shots/print-check-v0.1.4-desktop-1280-reused.png` | 1280×900 | 同页重试命中同一记录；蓝色提示「没有新增重复记录」，报告可打开 |
| `assets/shots/print-check-v0.1.4-mobile-390-response-lost.png` | 390×2341 | 手机 390 响应丢失态，表单与文件仍在 |
| `assets/shots/print-check-v0.1.4-mobile-390-reused.png` | 390×844 | 手机同页重试命中已生成报告，提示单列可见 |
| `assets/shots/print-check-v0.1.4-records-once.png` | 1280×900 | 记录列表：两个请求标识对应 2 条记录；每个标识各重试一次，没有多出记录 |

实测值：

- 桌面 `request_id=46ef8504e196ff08159afeadce980797`，`record_id=5343d580513b`；记录数 `0 → 1 → 1`（首次落库后 / 同页重试后），首次后端响应 303，重试返回 `?reused=1`。
- 手机 `request_id=14935e146336c23b696891af715dadbd`，`record_id=c036cde77055`；记录数 `1 → 2 → 2`，首次后端响应 303，重试返回 `?reused=1`。
- 两次重试的页图均返回 200、PNG 魔数 `89504e470d0a1a0a`，page-1.png 15696 bytes。
- 桌面/手机在错误态和复用态 `clientWidth == scrollWidth`（1280/1280、390/390），没有横向溢出。
- 提示原文：「这次提交命中了同一份上传的稳定请求标识，已直接复用第一次生成的报告和页图，没有新增重复记录。」

v0.1.3 曾出现「首次离线请求已落库、恢复网络后重试又建一条」的 3 条记录；本版用稳定 `request_id` 修掉这条路径，`assets/evidence/print-check-v0.1.4-idempotency.json` 的 `counts` 和 `checks` 是复算依据。

## v0.1.3 历史证据（2026-11-30）

本仓 v0.1.3 的 16 张截图、1 段 390 宽流程录屏和 1 份交互 JSON，全部由 Playwright 1.65 驱动 Microsoft Edge 158.0.4370.45（headless，`channel=msedge`），对本机 `python -m print_check web --port 8043` 实跑取得。输入是仓内真实 5 页 PDF `static/samples/print-sample.pdf`，不是静态样张。

- 代码提交：`a49aca32290bd91616b1397bb83d08fe3bc9d22a`；采集时 `git status --porcelain --untracked-files=no` 为空。
- 交互记录：`assets/evidence/print-check-v0.1.3-ui.json`，15559 bytes，SHA-256 `31ae69dd5eb44ad1236de44a56b3ebb11f55a74a220e7c1cf53260b1cbbbb555`。
- 采集时间：2026-11-30 01:22（Asia/Shanghai）；服务 `http://127.0.0.1:8043`，库 `data/evidence-v0.1.3.db`。
- 截图视口：桌面 1280×980，手机 390×844，窄屏 360×740；整页截图的像素高度见下表。

## 截图

| 文件 | 像素 | 页面 / 状态 |
|---|---:|---|
| `assets/shots/print-check-v0.1.3-landing-1280.png` | 1280×980 | 落地页：真实样例报告，5 页 2 通过 / 3 有问题 |
| `assets/shots/print-check-v0.1.3-workbench-1280.png` | 1280×1196 | 工作台：真实 PDF 已选、成品规格、读取顺序和最近记录；侧栏单列 |
| `assets/shots/print-check-v0.1.3-result-1280.png` | 1280×2553 | 报告首屏：核验范围、问题定位、页标签、P2 实际页图与 TrimBox、几何/字体表 |
| `assets/shots/print-check-v0.1.3-issue-p3-1280.png` | 1280×2119 | 点问题「P3 · 尺寸」后切到第 3 页横版页图，问题句与页标签同步高亮 |
| `assets/shots/print-check-v0.1.3-settings-1280.png` | 1280×980 | 本机设置：`.shell`、双栏卡片、默认单位与模型连接入口 |
| `assets/shots/print-check-v0.1.3-invalid-pdf-1280.png` | 1280×1326 | 上传 `v013-not-a-pdf.txt`：400 后表单仍在，顶部提示只接受 `.pdf` |
| `assets/shots/print-check-v0.1.3-workbench-390.png` | 390×2208 | 手机工作台：规格两列、按钮单列，无横向滚动 |
| `assets/shots/print-check-v0.1.3-busy-slow-390.png` | 390×844 | CDP 900ms 延迟下提交，按钮禁用并显示「正在读取 PDF…」 |
| `assets/shots/print-check-v0.1.3-retry-error-390.png` | 390×2276 | 首次 POST 切离线：提示网络中断、PDF 和规格仍在表单 |
| `assets/shots/print-check-v0.1.3-retry-success-390.png` | 390×3648 | 恢复网络后点同一按钮重试，进入完整报告 |
| `assets/shots/print-check-v0.1.3-result-390.png` | 390×3648 | 手机完整报告：问题导航、页标签横向滚动、页图、字体卡片 |
| `assets/shots/print-check-v0.1.3-issue-p3-view-390.png` | 390×844 | 点问题「P3 · 尺寸」后的当前视口：页图与页码说明在屏内 |
| `assets/shots/print-check-v0.1.3-issue-p3-390.png` | 390×3438 | 同上，整页：P3 横版页图、问题高亮、几何和字体卡片 |
| `assets/shots/print-check-v0.1.3-tab-p4-390.png` | 390×844 | 点 P4 页标签后的视口：切到竖版第 4 页，页标签高亮 |
| `assets/shots/print-check-v0.1.3-focus-390.png` | 390×2389（视口 390×520） | 键盘展开：上传区 3px 实线焦点框；`visualViewport=520`、`scale=1` |
| `assets/shots/print-check-v0.1.3-workbench-360.png` | 360×2389 | 360 最窄工作台：`docWidth=360`、表单宽 330，无横向滚动 |

录屏：`assets/print-check-v0.1.3-flow-390.webm`，390×844，VP9，742365 bytes，SHA-256 `51da60a841903e6c20cd67f7eb0dcb54e8aedf475af4dd4c3fc5b659bbf0ebb6`；包含手机上传、CDP 900ms 忙态、断网失败、同按钮重试成功、报告和问题跳页。

## 页面状态与量值

- 桌面记录 `ad9a7487becb`、手机记录 `2281dcd1f4f4`，均为真实上传样例 PDF 生成。报告摘要：`5 页中 2 页通过，3 页有问题；字体问题 1 页，页面框问题 2 页。`
- 第 2 页：竖版 0°、210×297 mm、出血 0.0 mm，TrimBox 即整页，`box_pct={left:0,top:0,width:100,height:100}`；实际页图 893×1263。
- 第 3 页：横版 0°、297×210 mm，页图 1289×919，TrimBox 叠加约 `left 0.99% / top 1.39% / width 98.02% / height 97.22%`。
- 页标签：桌面 5 个，条宽 778 client / 778 scroll；手机 5 个，324 client / 408 scroll，可横向滚动。
- 导出按钮：桌面 237×48，手机 319×48；三个按钮均指向当前记录。
- 首屏不自动调用 `scrollIntoView`，手机打开先看到摘要与问题导航；点问题、页标签、上一页/下一页后才切页。
- 390×520 焦点：`activeElement=pdf`、`visualViewport.height=520`、`scale=1`、上传区 `outline-style=solid`、`outline-width=3px`。
- 360 宽：`document.documentElement.clientWidth=360`、`scrollWidth=360`、表单宽 330。

## 异常与慢网

- 忙态：CDP `Network.emulateNetworkConditions` 设 900ms 延迟；按钮文案「正在读取 PDF…」并禁用，`finally` 恢复。
- 断网：首次 POST 切离线，提示「网络中断，PDF 和规格仍在表单里；恢复网络后直接点同一按钮重试。」；恢复网络后同按钮重试成功。
- 非 PDF：上传 `data/v013-not-a-pdf.txt` 返回 400，提示「只接受 .pdf 文件；PDF 和规格仍在表单里，可直接重试。」，表单保留已选文件与规格。
- 证据库实际有 3 条记录：桌面 `ad9a7487becb`、手机重试成功 `2281dcd1f4f4`，以及手机离线首请求已在服务端落库、但浏览器未收到响应的 `5f7b1191ff20`。第三条是断网重试的副产物，截图与 JSON 未引用；不把它当作独立用户流程。

## 导出件

- CSV：`assets/print-check-v0.1.3-report.csv`，556 bytes，SHA-256 `a95226fc09ec264e0251d66ad89d2d98d29d47946314e1f23a1f9db659ad1309`；逐页含方向、旋转、UserUnit、出血、框来源和问题句。
- Markdown：`assets/print-check-v0.1.3-report.md`，1074 bytes，SHA-256 `1b8d32ec4feb58ee1f1d2121dd75e01ea2220602a5aed1e71d220e81603177ac`。
- 原始 PDF：`assets/print-check-v0.1.3-source.pdf`，166931 bytes，SHA-256 `744e5afe01d128d76a0ba8f18c325600891a377ac59f21e15756d13b5f23294a`，与仓内样例逐字节一致。

## 视觉检查

- 桌面结果侧栏已从被全局三列 grid 覆盖的状态改回单列；导出按钮、文件信息、逐页明细不再一字一行。
- 手机字体表转为卡片，`data-label` 显示「字体 / 类型 / 嵌入」，360/390 宽无横向滚动。
- 页图标注明确写明「实际 PDF 的本机渲染；彩色框是按 MediaBox 与 TrimBox 的坐标叠加，不是另画的示意图」。

## 边界

- 手机、键盘和弱网均为 Playwright + Edge + CDP 模拟，不是真机人工试用或真实运营商网络。
- 真实用户 0、真实模型 Key 0；不宣称 UI 24/30 或 85/100 已签收。
- 本机无 Docker；本仓本轮不新增 Docker 声明。

## 真实路由截图（D5）

- 截图不是离线模板渲染：同提交启动 uvicorn，SQLite 中创建真实暂停任务，Playwright 访问 `/app/review-tasks/{task_id}`。
- 宽度：1280 / 768 / 390 / 360；证据 JSON 同时记录取消 POST、恢复 POST 与完成态页面检查。
