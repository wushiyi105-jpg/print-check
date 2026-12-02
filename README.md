# Print Check

**印前检查：直接读 PDF 的页框、方向和字体对象，把会退回来的页挑出来，并定位到具体页。**

Print Check 面向送印厂前的那一刻：上传真实 PDF，填成品宽、高和要求出血，得到一份逐页问题单。结论来自 PDF 字典和字体资源，不靠 OCR 或截图识别；每条问题都能点回实际页，叠出 TrimBox 并高亮。

## 真实样例

内置 5 页真实 PDF（166931 字节，SHA-256 `744e5afe01d128d76a0ba8f18c325600891a377ac59f21e15756d13b5f23294a`）：

- 第 1、5 页通过；
- 第 2 页出血 0 mm，要求 3 mm；
- 第 3 页横版 297×210 mm，与配置的 210×297 mm 不符；
- 第 4 页 Helvetica 未嵌入。

结果为 `5 页中 2 页通过，3 页有问题；字体问题 1 页，页面框问题 2 页。`

## 这一版做了什么

- **问题定位到页**：结果页先列「核验范围」和「问题定位」；桌面默认显示问题导航 + 实际页图，点问题、页标签、上一页/下一页都会切页，红色框标当前问题页的 TrimBox。
- **按真实页面几何判定**：读取 MediaBox / CropBox / TrimBox / BleedBox、`/Rotate` 和 `/UserUnit`；90°/270° 交换显示宽高，尺寸和出血按 UserUnit 换算。缺 TrimBox、缺 CropBox 或只能用 MediaBox 时明确写证据不足。
- **实际页预览**：用 `pypdfium2` 把 PDF 每页渲染成 PNG，存 `data/previews/<记录 ID>/page-N.png`；页面上的框按 MediaBox 与 TrimBox 坐标换算成百分比叠加，不是另画的示意图。
- **旧记录不被新规格覆盖**：每条记录独立保存当时的规格、页图和差异；改成品尺寸后再回看旧记录，旧值仍在。
- **失败可恢复**：非 PDF、加密 PDF、超过 25 MB / 100 页会回到表单并说明原因；预览生成失败清理本次上传和预览副本；手机断网后 PDF 和规格保留，同一按钮可重试。
- **重试不重复建单**：工作台每次新建检查带一个稳定请求标识；首次已落库但响应丢失时，同一页面重试会回到同一份报告和页图，不新增记录。换文件/规格复用旧标识返回 409；回到工作台或点「再跑一单」才生成新标识。

## 页面与产物

| 页面 / 文件 | 路径 | 用途 |
| --- | --- | --- |
| 落地页 | `/` | 用途、真实样例结果、入口 |
| 印前检查台 | `/app` | 上传 PDF、成品规格、最近记录 |
| 报告列表 | `/app/records` | 历史报告回访 |
| 报告详情 | `/app/records/{id}` | 问题导航、实际页图、TrimBox、几何与字体表 |
| 问题 CSV | `/app/records/{id}.csv` | 每页尺寸、方向、旋转、UserUnit、出血、框来源、字体数量、问题 |
| 问题 Markdown | `/app/records/{id}.md` | 可直接发印厂的可读问题单 |
| 原始 PDF | `/app/records/{id}/source.pdf` | 回查上传件 |
| 页面预览 | `/previews/{id}/page-N.png` | 本地渲染的实际页图 |
| 设置 / 帮助 | `/app/settings`、`/help` | 本机偏好、数据位置、失败恢复 |

## 跑起来

```powershell
uv sync --locked
uv run python -m print_check demo
uv run python -m print_check web --port 8000
```

打开 `http://127.0.0.1:8000`。数据库默认 `data/print-check.db`，可用 `PRINT_CHECK_DB` 覆盖；上传件和预览默认不提交。

## 工程与验收

FastAPI + Jinja + SQLite + SQLAlchemy + Alembic + Typer，PDF 读取在 `print_check/adapters/pdf.py`，判定在 `print_check/domain/engine.py`，上传/预览/清理在 `print_check/app/service.py`，页面在 `print_check/iface/web.py`。

```powershell
uv run ruff check .
uv run mypy print_check
uv run pytest --cov=print_check --cov-report=term-missing --cov-fail-under=70
uv run alembic upgrade head
uv run python scripts/check_legacy_db.py
```

CI 对每次 push 跑 ruff、mypy、pytest（JUnit + coverage）、空库升级和 v0.1.2 样本库升级；旧库记录 `legacyv01201` 在升级后仍保留原规格、摘要和导出内容。当前本机 34 条测试全过，coverage 75.64%，覆盖率见 CI / `coverage.xml`。

## 已知边界

- 本地单机版，无多用户登录；身份和偏好存 `data/settings.json`。
- 单文件 ≤ 25 MB、≤ 100 页；加密 PDF 需先解密。
- 页框和字体判定不替代印厂的拼版、陷印、色彩和纸张检查。
- 真实用户试用与收费假设尚未验证；截图和录屏来自本机 Playwright + Microsoft Edge，弱网为 CDP 模拟，不是真实运营商网络。
- AI 助手只生成待确认字段草稿；未配置 Key 时不调用第三方模型。

## 界面证据

### v0.1.5 AI 复核台

复核台在检查记录上发起：模型只读印刷规格、页数、通过/问题页、问题清单和工具返回，不读源 PDF 字节、Key 与设置。有问题项分支走 `record_context → issues → issue_context → audit_basis → finish` 五步；判断风险有下限，处置说明可编辑保存（乐观锁 409 回填）并导出 Markdown。6 张 1280/390 截图、逐项检查 JSON、导出 Markdown 与本地桩轨迹在 `assets/evidence/print-check-v0.1.5-review-ui.json`、`assets/shots/print-check-v0.1.5-review-*.png`，口径见 `docs/V0.1.5-VERIFICATION.md`。

### v0.1.4 重试幂等

![桌面：响应丢失后同页重试命中已有报告](assets/shots/print-check-v0.1.4-desktop-1280-reused.png)

![手机：同一请求标识复用报告，没有新增重复记录](assets/shots/print-check-v0.1.4-mobile-390-reused.png)

![记录列表：两个新请求标识对应两条记录，单次重试不重复建单](assets/shots/print-check-v0.1.4-records-once.png)

5 张 1280 / 390 截图、交互 JSON 和真实 PDF 在 `assets/` 与 `assets/evidence/print-check-v0.1.4-idempotency.json`；逐项说明见 `docs/UI-EVIDENCE.md`，本版命令与 CI 记录见 `docs/V0.1.4-VERIFICATION.md`，v0.1.3 的 16 张历史截图保留。

## 作者

Victoria Parrett · 邮箱 VictoriaParrett@outlook.com
