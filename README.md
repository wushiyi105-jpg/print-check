# Print Check

**印前检查。直接读 PDF 的真实页框与字体对象，按成品尺寸、出血和嵌字要求逐页出问题；问题落到具体页。**

Print Check 只解决一个明确时刻：送印厂前，先把会退回来的页挑出来。 输入是用户手里的真实 PDF，输出是一份能带走、能复核的逐页问题单。

## 真实样例

工作台带一份 5 页真实 PDF：第 1/5 页通过，第 2 页出血 0 mm，第 3 页横版 297×210 mm，第 4 页 Helvetica 未嵌入。结果为 `5 页中 2 页通过，3 页有问题`。

落地页、工作台和导出文件使用同一份 `audit()` 返回值；页框来自 PDF 字典，不做 OCR 或截图识别。

## 跑起来

```powershell
uv sync --locked
uv run python -m print_check demo
uv run python -m print_check web --port 8000
```

打开 `http://127.0.0.1:8000`。数据库默认 `data/print-check.db`，上传文件在 `data/uploads/`，均不提交。

## 主流程

1. 上传 PDF，填成品宽、成品高、要求出血和是否要求嵌字
2. 逐页读 MediaBox / CropBox / TrimBox / BleedBox，以及字体资源
3. 在报告页核对问题页，导出 CSV / Markdown

加密 PDF、非 PDF、损坏文件、超过 100 页会直接拒绝并说明原因；字段缺值或非法会回到表单。


## 跑起来

```powershell
uv sync --locked
uv run python -m print_check demo
uv run python -m print_check web --port 8000
```

打开 `http://127.0.0.1:8000`。数据库默认 `data/print-check.db`，可用 `PRINT_CHECK_DB` 覆盖。

## 主流程

1. 选印厂配置
2. 逐页检查
3. 导出问题单

字段要求见工作台内占位提示；提交后会检查缺列、重复、负数、非法日期或关系断点，错误回到表单并指出具体项。

## 页面

| 页面 | 路径 | 用途 |
| --- | --- | --- |
| 落地页 | `/` | 用途、真实结果、开始入口 |
| 工作台 | `/app` | 输入、样例、最近处理 |
| 记录列表 | `/app/records` | 历史结果 |
| 结果详情 | `/app/records/{id}` | 逐页表、字体表、问题定位、原始 PDF |
| CSV / Markdown | `/app/records/{id}.csv`、`.md` | 可复核导出 |
| 原始 PDF | `/app/records/{id}/source.pdf` | 回查上传文件 |
| AI 助手 | `/app/assistant` | 文本 → 字段草稿，用户确认 |
| 个人主页 | `/app/me` | 本机身份与偏好 |
| 设置 | `/app/settings` | 显示名、默认单位、模型配置 |
| 帮助 | `/help` | 数据位置、失败恢复 |

## AI 边界

助手通过 OpenAI 兼容的 `/chat/completions` 提取字段候选，每条标“待确认”；保存仍走原表单校验。未配置、鉴权失败、限流、超时或 JSON 不合法时保留原文，用户可手填继续；不再用本地规则假装 AI。模型设置页 `/app/settings/ai` 支持保存、替换、删除 Key 和主动测试连接；Key 以 Fernet 密文本机保存，页面只显示末四位。真实模型连接待用户用自己的 Key 验证，CI 不调用第三方模型。

## 工程

FastAPI + Jinja + SQLite + SQLAlchemy + Alembic + Pydantic + Typer，Python ≥3.10。PDF 读取在 `adapters/pdf.py`（`pypdf`），判定在 `domain/engine.py`，真实上传与记录在 `app/service.py`；Web 主路径走 `check()`，旧 `execute()` 只保留文本兼容。

```powershell
uv run ruff check .
uv run pytest
uv run alembic upgrade head
```

## 已知边界

- 本地单机版，无多用户登录；身份与偏好存 `data/settings.json`。
- 真实上传文件保存在 `data/uploads/`，数据库记录保存路径；删除记录不会自动清理文件。
- 样例只覆盖一条主流程；真实用户试用与收费假设尚未验证。
- 页框取自 PDF 字典，不替代印厂的拼版/陷印/色彩检查。

## 许可

MIT。作者署名 shiyi。

## 界面证据

以下为本机实跑、Playwright + Chrome 无头截图的真实页面，不是效果图：

![工作台 1280](assets/shots/print-check-workbench-1280.png)

![结果 390](assets/shots/print-check-result-390.png)

![工作台 360](assets/shots/print-check-workbench-360.png)

- 桌面工作台 1280、平板 768、手机 390 / 360 均已跑主流程。
- 结果页、设置页各有一张手机截图，导出与设置保存由测试覆盖。
- 全部截图见 `assets/shots/`。
