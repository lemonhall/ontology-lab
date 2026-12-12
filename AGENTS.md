# AGENTS.md — ontology-lab

本文件约束在这个仓库里工作的 AI agent。人读的说明见 `README.md` 与 `docs/`。

## 项目是什么

本体论实验母项目。当前唯一子项目是 `apps/erp`：一个**实验性制造业 ERP**，
正统模块齐全、深度刻意做浅，用来给本体论实验提供真实的领域结构。

## 命令

```powershell
cd E:\development\ontology-lab\apps\erp
uv sync                                  # 安装依赖（Python 3.13）
uv run python -m erp.seed --reset        # 重建演示库（约 300 条记录）
uv run uvicorn erp.main:app --host 127.0.0.1 --port 8710
uv run python -m erp.mcp_server         # MCP server（stdio）
uv run pytest                            # 全部测试（120 项）
uv run pytest tests/test_flows.py -q     # 只跑单据流
```

- 界面 <http://127.0.0.1:8710>；API 文档 `/api/docs`。
- 数据库 `apps/erp/data/erp.db`（SQLite + WAL）。改表结构后必须 `--reset`，没有迁移。

## 架构（改代码前必读）

```
src/erp/onto/model.py        元模型：Entity / Field / State / Transition
src/erp/onto/enums.py        全局受控词表
src/erp/onto/modules/*.py    16 个模块，只写声明，不写逻辑
src/erp/engine/              生成层：动态 SQLAlchemy 模型、CRUD、校验、编号、审计、公式
src/erp/flows/               运行层：跨单据过账（库存移动、凭证、状态联动）
src/erp/supply.py            供需平衡与断供影响计算（BOM 展开）
src/erp/traceability.py      批次追溯（成品 → 生产 → 组件批次 → 供应商）
src/erp/semantics.py          语义层：业务术语、指标口径
src/erp/reason.py             规则推理：条件求值与推断结果
src/erp/permissions.py        行级/字段级数据策略
src/erp/engine/migrate.py     加法式 schema 迁移
src/erp/agent_tools.py       agent 工具注册表（MCP / 聊天 / 工具台共用）
src/erp/mcp_server.py        stdio MCP server
src/erp/chat.py              聊天 agent 循环（OpenAI 兼容）
src/erp/web/                 服务端渲染页面 + JSON API
src/erp/seed.py              演示数据，全部走真实单据流
```

分层的硬规则：

1. **业务实体只在 `onto/modules/` 声明**。不要在 `engine/` 或 `web/` 里手写某个实体的表或表单。
2. **跨单据逻辑只放 `flows/`**，通过 `@handler("实体.动作")` 注册，由状态机的 `handler=` 字段或 Action 的 `handler=` 引用。
3. **动作有两种**：改状态用 `Transition`；不改状态、带参数、要回值的用 `Action`（`Entity.actions`）。两者都走 `service.apply_transition` / `service.apply_action`，已有统一路由和 `/api/actions/*`，不要为某个动作单独写路由。
4. **路由不写业务规则**。路由只做：取表单 → 调 `repo` / `service` → 渲染或重定向。
5. **新增模块**：在 `onto/modules/` 加文件 → 在 `modules/__init__.py` 的 `MODULE_LOADERS` 注册 → 需要过账就加 `flows/` → 无需改模板、路由或数据库。

## 不变量（改完必须成立）

- `Σ借 == Σ贷`，对所有 `status=posted` 的凭证。
- 库存 = `inv.move.qty` 之和；没有"库存表"。
- 单据状态只能通过 `service.apply_transition` 改变；直接赋值 `row.status` 只允许在"由其他单据推动"的场景（并应在实体的 `external_states` 中声明）。
- 带参数的动作必须声明为 `Action`，参数类型与范围写在 `ActionParam` 里；handler 从 `ctx.param(name)` 取值，不要自己解析表单。
- 演示种子必须能 `--reset` 跑通；它同时是端到端测试。

## 已知坑

- **引用环**：`org.department.manager_id → hr.employee` 与 `hr.employee.department_id → org.department` 成环。`drop_all` 必须先 `PRAGMA foreign_keys=OFF`，已在 `db.py` 处理。
- **子实体表单**：明细行的父引用字段标记为 `inline=True`，不会出现在表单里；新建时靠隐藏字段传入。`crud._form_values` 必须遍历全部 `stored_fields`，不能只遍历 `form_fields`。
- **处理器注册**：`flows` 包必须在执行状态迁移前被导入。`service.apply_transition` 里有懒加载，别删。
- **uvicorn 不带 `--reload`**：改 Python 代码要重启；改模板会自动重载。
- **停服务要杀进程树**：`.venv\Scripts\python.exe` 会再起一个 python 子进程，只杀父进程会留下孤儿占着 8710。用 `Get-CimInstance Win32_Process | ? CommandLine -like '*erp.main*'` 找到全部再杀。
- **模型密钥**：只放环境变量或 `data/llm.json`（`data/` 已 gitignore）。不要把密钥写进代码、文档或提交。
- **演示库**：`/demo` 每次请求用 SQLite backup 把主库复制到 `data/_demo/demo.db`，所有写操作只落副本；不要改成直接写主库，也不要在 reset 里 unlink 文件（Windows 会因句柄占用失败）。
- **测试隔离**：测试用临时库（`conftest.py` 的 `demo_db`），不要指向 `data/erp.db`。

## 修改后的验收

```powershell
uv run pytest -q
uv run python -m erp.seed --reset
python scripts/check_secrets.py
```

三条都过，再声称完成。改 UI 时额外截图检查：`/`、`/m/sales.order/<id>`、`/ontology`、`/mrp`、`/chat`。
