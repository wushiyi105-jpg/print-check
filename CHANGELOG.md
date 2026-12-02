# 变更记录

## 0.1.5 · 2026-12-02

- 新增 AI 复核台：在检查记录上提供判断、解释、生成处置说明和工具反馈规划四项能力；模型只读印刷规格、页数、通过/问题页、问题清单和工具返回，不读源 PDF 字节、Key 和设置。
- 四个受限工具 `record_context`、`issues`、`issue_context`、`audit_basis`，最多 5 步；有问题项风险下限 high，重复动作/工具失败/非法动作写入轨迹与停止原因。
- 处置说明可编辑保存，`expected_revision` 乐观锁，旧页面 409 保留本次编辑并回填版本；支持导出 Markdown（判断、解释、引用、工具轨迹、正文）。
- 新增四提示词 `prompts/print-check_{plan,judge,explain,generate}.md`、复核服务 `app/review.py`、模型端口四方法、`tests/test_review.py`（4 例）、本地桩 `scripts/local_openai_stub.py` 与证据脚本 `scripts/capture_review_v015.py`。
- 版本升至 `0.1.5`；未移动 v0.1.4 及更早的 tag/Release。本机 34 tests、75.64% coverage、ruff、mypy 全过；UI 证据见 `docs/V0.1.5-VERIFICATION.md`。

## 0.1.4 · 2026-12-01

- 修复「首次请求已落库、响应丢失后重试又生成一条记录」：工作台为每次新建检查生成稳定请求标识，提交时随表单发送；服务端用该标识派生记录 ID，同一标识的重试直接复用已有记录、页图和原始 PDF。
- 同一标识携带不同 PDF 或成品规格时返回 409，不覆盖第一次报告；回到 `/app` 或点「再跑一单」会生成新标识，仍可正常新建。
- 报告页在重试命中时显示「已复用第一次生成的报告和页图，没有新增重复记录」；工作台说明同一页面重试与新建的差别。
- 新增 Web 回归：同标识重试只留一条记录且预览可打开；不同标识生成两条；同标识换规格返回 409；测试 27 → 30。
- 本机 Edge 走「首次请求提交后中断响应、同页重试」轨迹；桌面和手机各重试一次后，证据库最终只有 2 条记录，分别对应两个新请求标识，没有因为重试多出记录。截图与 JSON 见 `docs/UI-EVIDENCE.md`。

## 0.1.3 · 2026-11-30

- 报告页改为「核验范围 + 问题定位 + 实际页图」：问题、页标签、上一页/下一页都可切页，TrimBox 按 MediaBox 坐标叠加并高亮；桌面默认页图 + 问题导航，手机保留跳页和快速导出。
- PDF 读取补 `/Rotate` 与 `/UserUnit`：90°/270° 交换显示宽高，尺寸和出血按真实单位换算；缺 TrimBox / CropBox 时明确提示证据不足，并在几何表里列出方向、旋转、单位和框来源。
- 用 `pypdfium2` 渲染实际页 PNG，存 `data/previews/<记录 ID>/page-N.png`；预览生成失败清理本次上传与预览目录。
- 新增 `tests/test_edges.py`：90°/270° 旋转、UserUnit、缺 TrimBox/CropBox、PNG 预览；新增改规格后旧记录仍保留旧值的 Web 用例。
- 提交改为 fetch 忙态；网络中断保留 PDF/规格，同一按钮可重试；非 PDF、加密 PDF、超限回到表单。
- CI 增加 `mypy`、覆盖率门槛 70%、空库升级、v0.1.2 样本库升级和 `legacyv01201` 旧记录核对；migrations 支持 `PRINT_CHECK_DB`。
- 升级 `pyproject` 后同步 `uv.lock` 的包版本；artifact 上传移到旧库检查之后，`coverage.xml` 和 `legacy-check.log` 同包。
- 本机 27 条测试全过；16 张桌面/手机截图、390 流程录屏和交互 JSON 作为同提交证据。

## 0.1.2 · 2026-11-29

- 工作台改为真实 PDF 上传：直接读 `MediaBox` / `CropBox` / `TrimBox` / `BleedBox`，按成品宽高、出血和字体嵌入要求逐页判定；问题句带页码。
- 字体检查读取 `FontDescriptor` 下的 `FontFile` / `FontFile2` / `FontFile3`，Type0 查 `DescendantFonts`；无字体资源的页面单列。
- 新增 5 页真实样例 PDF：2 页通过，3 页分别复现出血不足、成品尺寸不符、Helvetica 未嵌入。
- 报告页展示逐页尺寸/出血/框来源/字体数量，字体表给出每页实际字体；CSV/Markdown 可直接导给印厂；原始 PDF 可回查。
- 修复出血计算方向写反导致全部页面报 0 mm 的问题；加密 PDF、非 PDF、损坏文件、超过 100 页均拒绝。
- 测试 21 条，覆盖真实页框、字体嵌入、出血、坏文件、上传、导出与 404。

## 0.1.1 · 2026-11-29

- 新增独立模型设置页 `/app/settings/ai`：OpenAI 兼容 Base URL、模型名、Key；Key 以 Fernet 密文本机保存，页面只显示末四位。
- 保存配置不请求模型；测试连接才发一次最小请求，失败码进页面。
- AI 助手改为真实模型适配器：只提出字段候选，每条标“待确认”；无模型/超时/JSON 错误保留原文，不再用本地规则假装 AI。
- 工作台顶部显示最近处理摘要，并加入“让 AI 帮我填”入口。
- CI 使用 `set -o pipefail`，pytest 失败码不被 `tee` 吞掉；同提交 JUnit 写入 job summary 和公开日志。
- 边界：真实模型连接与真实用户试用仍需你用自己的 Key/真实任务验证；不以开发者 Key 代验。

## 0.1.0 · 2026-11-28

- 首个可运行版本：印前检查主流程、Web 工作台、CLI、SQLite 持久化与导出。
- 样例：3 页有问题。
