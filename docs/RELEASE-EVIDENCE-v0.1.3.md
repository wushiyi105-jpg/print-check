# Print Check v0.1.3 发布证据

日期：2026-11-30。仓库：`wushiyi105-jpg/print-check`。Release：`462531701`，tag `v0.1.3`。

## 版本对象

- annotated tag object：`090785d3f98763357f5ed9ce0c0abdf4c427fedf`
- tag target：`54d86e41f8cf823ec7ff70e8095c2b76512fc763`
- 代码提交：`a49aca32290bd91616b1397bb83d08fe3bc9d22a`
- 证据/文档提交：`54d86e4`（24 files：16 张截图、录屏、CSV/MD/source、UI JSON、CHANGELOG、UI 证据、v0.1.3 自检）
- `v0.1.2` tag/Release 未移动；`v0.1.3` 是新增版本

## 同提交门禁

| 项 | 结果 |
| --- | --- |
| tag CI | run `46289767531`，job `141430479019`，success，17:28:22–17:28:53 |
| 测试 | 27/27 passed，0 failed / 0 errors / 0 skipped |
| coverage | 887 statements / 669 covered / 75.42% |
| 静态检查 | `ruff check .` 全过；`mypy print_check` 20 source files 0 issue |
| 旧库 | v0.1.2 样本库 24576 bytes 升级到 `0001`，`legacyv01201` 保留，status `partial`，摘要「5 页中 2 页通过，3 页有问题；字体问题 1 页，页面框问题 2 页。」 |
| 代码 CI | run `46289170881` / job `141428585888`，success（head `a49aca3`） |
| 文档 CI | run `46289755086`，success（master，head `54d86e4`） |

tag CI artifact `pytest-report` ID `15321990044`，5137 bytes，SHA-256 `73f72a9d0fcf7add8e0fffbd60d76804ef1e9bb59abc56661dbba6cbb991e45d`。tag 日志 `print-check-tag-ci.log` 35603 bytes；其中 `collected=27 passed=27 failed=0 errors=0 skipped=0`，artifact 成功上传。

## Release 附件（14 个）

| 资产 | bytes | SHA-256 | GitHub asset id |
| --- | ---: | --- | --- |
| `print-check-shots-v0.1.3.zip` | 1526641 | `98cac9d184c696763acfd91b7cb56c245e7dafc3b8baf98f887f68cc594bd8d7` | 809240599 |
| `print-check-ui-evidence-v0.1.3.json` | 15559 | `31ae69dd5eb44ad1236de44a56b3ebb11f55a74a220e7c1cf53260b1cbbbb555` | 809240746 |
| `print-check-report-v0.1.3.csv` | 556 | `a95226fc09ec264e0251d66ad89d2d98d29d47946314e1f23a1f9db659ad1309` | 809240821 |
| `print-check-report-v0.1.3.md` | 1074 | `1b8d32ec4feb58ee1f1d2121dd75e01ea2220602a5aed1e71d220e81603177ac` | 809240902 |
| `print-check-sample-v0.1.3.pdf` | 166931 | `744e5afe01d128d76a0ba8f18c325600891a377ac59f21e15756d13b5f23294a` | 809240981 |
| `print-check-flow-390-v0.1.3.webm` | 742365 | `51da60a841903e6c20cd67f7eb0dcb54e8aedf475af4dd4c3fc5b659bbf0ebb6` | 809241037 |
| `print-check-junit-v0.1.3.xml` | 2957 | `f4b1c73b5fcfb30c5f64f705c5d605f7f2faadfa1529bc64d9b0611ae44d93e0` | 809241114 |
| `print-check-coverage-v0.1.3.xml` | 35669 | `1f567f70d98653d4b5fb2bf53a385d8cca7cc118fc661bd1227a9a1b773b4b4c` | 809241169 |
| `print-check-tag-ci.log` | 35603 | `3b14d24c27fbb8c4d6149c7e29a934f9b80cf35625f20762069f1e233686cd60` | 809241258 |
| `print-check-tag-ci-artifact.zip` | 5137 | `73f72a9d0fcf7add8e0fffbd60d76804ef1e9bb59abc56661dbba6cbb991e45d` | 809241332 |
| `print-check-legacy-v012-upgraded.db` | 24576 | `6a6f6ad00f78d0297735ddb3d78f36e7ee2c25ffcdb79455971e1ed503a62a84` | 809241396 |
| `print-check-legacy-check.txt` | 310 | `6e6a5bef1741d9c955c0aee020ee3280fe01db0593f14696e3ee7a68f4c3daac` | 809241501 |
| `print-check-verification-v0.1.3.md` | 7219 | `4c61a8bc64d8f958c59d30f9085a754e04f9edfba8cf3779e48a76d779b9a371` | 809241546 |
| `SHA256SUMS.txt` | 1274 | `47b330e300a14610ab477aaab4620ac68af4a6c09b14a2b0f676b50f1873a45e` | 809241610 |

## 下载复验

- 14 个附件全部从 Release `browser_download_url` 下载，逐一复算 SHA-256；14/14 与 staging、GitHub API `digest` 一致，合计 2565871 bytes。
- 截图 ZIP 打开后 16 个条目，覆盖 1280/390/360；与仓内 `assets/shots/print-check-v0.1.3-*.png` 逐字节一致。
- JUnit XML：27 tests / 0 failures / 0 errors / 0 skipped。
- coverage XML：`line-rate=0.7542`，`lines-valid=887`，`lines-covered=669`。
- 旧库检查文本与升级 DB 均从 Release 下载；DB 24576 bytes，`alembic_version=0001`，`legacyv01201` 为 `partial`。
- `SHA256SUMS.txt` 1274 bytes，13 条业务/证据文件摘要与逐一复算一致；自身 SHA-256 为 `47b330e300a14610ab477aaab4620ac68af4a6c09b14a2b0f676b50f1873a45e`。

## 边界

- 真实用户 0、真实模型 Key 0；手机/键盘/弱网为 Playwright + Edge + CDP 模拟，不是真机人工试用或真实运营商网络。
- 本机无 Docker；本仓本轮不新增 Docker 声明。
- 不宣称 UI 24/30 或 85/100 已签收。
- `v0.1.2` tag/Release 未移动；`v0.1.3` tag object 与 Release 为新增。
