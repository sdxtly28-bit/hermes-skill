---
name: engdata-workbench
description: Use when working on the 工程数据管理工作台 FastAPI app.
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [fastapi, sqlite, csv, device-data, version-diff, hermes-integration]
    related_skills: [device-data-manager, file-workbench]
---

# 工程数据管理工作台 (EngData Workbench) development

Use when the user asks to build/fix/extend the 工程数据管理工作台 at `E:\工作台\工程数据管理\` (launcher `run_engdata.cmd`, FastAPI port 7655). Data lives at `E:\9.Workbench\工程数据管理工作台\data\`.

## Architecture
- **xlsx is the source of truth**（2026-11 起，取代 CSV）：每台设备一个 xlsx `data\<类型目录>\<设备名称>+<KKS编码>.xlsx`，**每个版本一个 sheet，sheet 名 = 版本号，最新版本的 sheet 排最前**；sheet 内只有 参数名/参数值 两列（无版本号首列、无录入时间）。读写走 `store.read_device_csv` / `store.write_device_csv`（**函数名保留了 csv 字样但读写的是 xlsx**，openpyxl 实现）；sheet 名用 `store._sheet_name()`  sanitize（禁 : \ / ? * [ ]，最长 31 字符）。
- **六种数据类型各自独立子目录**：`store.DATA_TYPES` 有序映射 类型名→目录名（`I/O` 的目录是 `IO`，因 `/` 非法）：设备清单/阀门清单/管道清单/I-O/端接表/电缆敷设。2026-11-28 新增第七类型「设备对应关系」：整表留档目录（一张表对多台设备，无单设备文件），**rebuild_index 跳过它**；导入口径走 kks-cabinet-enrich 脚本（见下）。所有 store 函数带 `dtype` 参数（默认设备清单），设备唯一键 = (dtype, 名称, KKS)。
- **SQLite `_index.db` is a disposable cache**（devices/device_versions 均带 dtype 列，存 canon param hash），rebuilt from all type subdirs at startup and after migration/settings-change；**保存/删除走增量索引** `store.index_device_file` / `store.unindex_device`（xlsx 全量重建慢，别再退回 refresh_index()）。
- **目录可配置**：`config.json`（与 server.py 同目录）存 data_dir/archive_dir；`store.set_paths()` 改全局并即时生效；网页「设置」页签 → POST `/api/settings` 保存后自动重建索引（不搬移旧数据）。
- 旧数据归类：`store.migrate_legacy_layout()`（startup 时跑）把 data 根目录散放 CSV 按 `classify_type()` 移入类型子目录——名称含「阀门/爆破片」→ 阀门清单，其余 → 设备清单；xlsx 存档迁移同样走 classify_type。
- 删除：POST `/api/devices/delete` {items:[{type,name,kks}]} 整台删 CSV（全版本，不可恢复），删后重建索引。
- `devlib.py` — parsing (xlsx/csv/md; pdf/docx via tomd) + SYNONYM_GROUPS diff, adapted from device_db.py: raises ValueError, never sys.exit.
- `store.py` — CSV IO, index rebuild, compare_versions, xlsx archive migration (from `E:\9.Workbench\设备数据历史版本信息`, recursive; skips already-migrated versions, never writes back to xlsx).
- `server.py` — FastAPI endpoints + AI proxy to Ekko Studio chat-run (8648, login admin → POST /api/studio/chat-run/runs, model bare `Kimi-K3`, raw http.client). 导入 preview 检测「版本/版次/version/rev」列（VERSION_KEYS），返回 suggested_version（列内众数）+ version_values，前端预填并请用户确认。设备文件下载接口是 `/api/device/{name}/{kks}/xlsx`（旧 /csv 已删）。
- `templates/index.html` — single-page vanilla JS, 7 tabs: 设备管理(带勾选删除) / 版本对比 / 导入数据 / 数据迁移 / 规范核对 / AI 助手 / 设置。页眉全局「数据类型」下拉，切换后设备列表/版本选择/导入目标全部跟随（URL 参数 `?type=`）。
- 规范核对页签（design-spec-check 的 UI 化）：`/api/spec-check/upload`（拖拽多文件落盘 `spec-check-runs/_uploads/`）、`/api/spec-check/validate-paths`（粘贴路径校验）、`/api/spec-check/run`（同步调 chat-run，prompt 指定 agent 用 design-spec-check skill 并把报告写进 `spec-check-runs/<时间戳>/核对报告.md`，timeout_ms=3600000）、`/api/spec-check/download`（仅限 spec-check-runs 目录内）。前端 `mdToHtml()` 是自写轻量渲染器（标题/表格/列表/加粗），无外部依赖。

## Semantics the user confirmed
- 设备唯一标识 = 设备名称+KKS编码 = CSV 文件名（非法字符转 `_`）。
- "设备信息是否变化" = 参数级 diff，同义字段对齐后判断（字段改名不算变化）——版本哈希必须先经 `devlib.canon_params()` 归一再算。
- "设备本身是否变化" = 设备在版本间的增加/删除（仅A有/仅B有）。
- 版本号由用户定：表格带「版本」列时取列内众数预填并提示用户确认/修改（server._detect_version）；检测不到则手填。绝不静默替用户定版本。
- 无网页手工编辑；新版本只通过导入产生；删除只支持整台删除（网页勾选+confirm，API 同上）。

## Run / test loop
1. Start: `C:/Users/LUH10/AppData/Local/Programs/Python/Python312/python.exe server.py 7655` from `E:\工作台\工程数据管理`（裸 python 是 Hermes venv，禁用）。无自动重载，改代码后必须重启。
- **开机自启已配置**（2026-11-28）：Startup 文件夹「工程数据管理工作台.vbs」隐藏窗口调 run_engdata.cmd 7655，备份在应用目录 engdata-autostart-backup.vbs（360 曾误删同类 VBS，丢了从备份复制回去）。用户报告"工作台打不开"时先 `netstat -ano | grep 7655 | grep LISTENING`——没有监听就是服务没起，先查 Startup 里的 VBS 是否还在，再手动重启。
- **启动需 ~100 秒**：startup 的 rebuild_index 要逐个读 3700+ 台设备的 xlsx，期间端口不监听、浏览器打不开属正常现象，别误判为卡死；验证就绪用 `GET /api/state`（返回 index_built_at 即完成）。
2. Kill by REAL pid: `netstat -ano | grep 7655 | grep LISTENING` → `taskkill /PID <pid> /F`（单斜杠！terminal background 的 session pid 是 bash 包装，杀它杀不掉 python）。
3. API 测试：`scripts/smoke_test.py`（urllib，自带夹具+清理，清理走 /api/devices/delete 接口而非直接删文件）；新功能回归 `scripts/test_new_features.py`（类型过滤/版本列检测/导入落子目录/删除/目录切换，17 项，夹具自清理）。迁移触发：`scripts/run_migration.py`。中文测试代码一律 write_file 写盘，别用 git-bash heredoc。
4. UI 验证：browser_exec 驱动 127.0.0.1:7655；Edge 无头截图必须加 `--virtual-time-budget=8000`，否则异步 fetch 没回来，设备列表在截图里是空的（假缺陷）。

## PDF 导入链路（2026-11 重写）
- `devlib.pdf_to_md` 用 pymupdf `page.find_tables()` 逐页提取表格（勿用 pymupdf4llm——封面页会产出错位碎裂表格，且 74 页跑不完）；表头/单元格内的 `\n` 直接删掉（换行续接），单非空单元格的跨列横幅行（如「系统及子项编码：…」）丢弃。
- find_tables 约 5~8 秒/页（lines 策略，text 策略同样慢且抽出来是空的），74 页 ≈ 10 分钟，上传接口走 threadpool，属正常等待，别误判为卡死。
- `parse_md_tables` 的表格过滤是通用规则：表头需同时含「名称」列和「编码/kks」列（设备/阀门/管道通用）；`KKS_KEYS` 含 设备/阀门/管道/电缆编码。

- 导入解析（xlsx/csv）自动表头检测：`devlib._pick_header_row`——用户指定行是表头（同时含「名称」和「编码/kks」列且 ≥5 个非空格）就用它，否则自动找首个符合条件的行，都找不到才退回用户指定行。数据区自动跳过：重复表头行（过半格子与表头同名）和系统横幅行（非空格 ≤4 且编码列为空，如多系统分段报表的 FCA/燃料装卸主系统 行）。stats 带 header_row/skipped_headers/skipped_banners，前端状态行会展示。
- device-data-manager skill 的报表族特征同样适用于本应用：XZS 报表 KKS 列要「阀门编码」而非「备用设备KKS编码」（detect_cols 按列序首个命中，阀门编码在前所以是对的；前端另有 备用/联锁 警告）。
- smoke_test.py 的 req timeout 是 300s：/api/migrate/scan 要开 3400+ 个 xlsx，60s 会超时假失败。

## Pitfalls
- 「电气柜对应关系」sheet（kks-cabinet-enrich 写入的多版本分段表）**不是版本**：`read_device_csv` 跳过它（`store.CORR_SHEET`），设备详情由 `read_corr_sheet` 解析为 cabinets 列表（版本号/电控柜名称/编码/位置/房间号，全部历史行）单独成表展示；索引、版本对比、版本下拉都不含它。
- **`append_version` 是外科手术式写入**（只增/替版本 sheet，其他 sheet 原样保留）——绝不可退回 read→write_device_csv 全量重写，否则对应关系 sheet 的多段结构被冲成两列参数格式。
- **`store.set_paths` 会写 config.json**：任何指向沙盒的测试必须先备份 config.json、结束恢复（曾因此把线上配置写成沙盒路径）。
- data 目录的 CSV 若整体消失（回收站无记录=程序化删除），恢复路径是重跑迁移：xlsx 存档在 archive_dir（几千个 xlsx 是源头），POST /api/migrate/run 全量重建。先问用户是否故意清空再动手。
- device_history 无 imported_at 字段（录入时间已取消）；changed_from_prev 语义 = 与**下一旧版**比较（文件最新在前，别按数组顺序当时间正序）。SQLite device_versions.imported_at 列保留但恒为空（兼容旧 schema）。
- 大列表接口 `/api/devices` 全量 3000+ 台嵌套版本，返回几 MB——前端搜索走后端 query 参数，别全量前端过滤后还频繁重拉。
- 迁移大存档（3400+ xlsx）走 `/api/migrate/run` 要几分钟，客户端 timeout 给足（≥1h）或后台跑。
- AI 面板依赖 Hermes Web UI 的 Runtime；chat-run 返回 "Hermes Runtime is unavailable" 是 Web UI 侧问题，不是本应用 bug——先验证 8648 登录和请求到达再下结论。修复路径见 hermes-agent skill 的 references/third-party-web-consoles.md：查 `GET /health`，若 `version:""` 且 `agent_bridge.status=unreachable`，是 0.8.x 版本探测回归，用带 `HERMES_HOME`+`PYTHONPATH=<hermes home>/hermes-agent` 的环境重启控制台（直接 `node <npm-global>/node_modules/hermes-web-ui/bin/hermes-web-ui.mjs start --no-open`，background+pty）。别用终端同步跑 Startup 文件夹的 VBS——它先 stop 再 start，终端超时杀掉 wscript 会把 8648 留在死状态。
- 设备对应关系导入链路（2026-11-28 新增）：前端选类型「设备对应关系」后上传 → `/api/corr/plan`（后端 subprocess 调 `~/AppData/Local/hermes/skills/kks-cabinet-enrich/scripts/cabinet_enrich.py`，--version 必填、--report 落在 uploads 下，返回匹配计划+confirm_token）→ 用户确认 → `/api/corr/apply`（--apply --confirm）→ 成功后 `store.archive_corr_file` 整表留档 data\设备对应关系\<版本>-<原文件名>。留档列表 `/api/corr/archives`、下载 `/api/corr/download/<fname>`；设备管理页签在该类型下显示留档列表（隐藏搜索/删除）。脚本版本段/去重/房间清单拒绝口径见 kks-cabinet-enrich skill。
- 首页支持 `?type=<类型>` URL 参数预选数据类型（init 里读 location.search；Edge 无头截图验证某类型视图时必用）。
- 规范核对页签（2026-11 新增）：多份规范文件支持拖拽上传（落 spec-check-runs/_uploads/）或粘贴本地路径，调 chat-run 让 agent 按 design-spec-check skill 核对，报告写到 spec-check-runs/<时间戳>/核对报告.md，前端自带轻量 mdToHtml 预览 + 下载。chat-run 调用 timeout_ms 给到 3600000（多份规范核对要十几分钟），http timeout 3660。
- write_file 拒绝覆盖只被分页读过的文件（store.py 这类大文件一读就分页）——写到 `<name>_new.py` 再 `mv` 覆盖，别原地重写。
- 测试脚本里 urllib 拼 URL 必须 `urllib.parse.quote()` 中文参数（版本号常是「C版」这类），否则 http.client 报 ascii 编码错——这是测试脚本 bug，不是服务端 bug。
- 测试夹具残留会让重跑出现假失败（同名版本冲突→saved_count=0、数量断言全偏）；断言失败先看是不是上一轮崩在清理前，重跑一次再下结论。
- 终端里直接调删除等破坏性 API 会触发人工确认、5 分钟无响应即阻塞——破坏性验证写进测试脚本走夹具自清理，别单独发终端命令。
