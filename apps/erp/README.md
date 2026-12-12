# ERP（实验性）

传统制造业 ERP 的骨架实现：正统模块齐全，深度刻意做浅。它同时是本体论实验的**数据底座**
与**观测对象**。总览见根项目 [README](../../README.md)。

## 快速开始

```powershell
cd E:\development\ontology-lab\apps\erp
uv sync
uv run python -m erp.seed --reset
uv run uvicorn erp.main:app --host 127.0.0.1 --port 8710
```

打开 <http://127.0.0.1:8710> 。API 文档在 `/api/docs`。

## 它有什么

- 16 个模块：组织权限、主数据、销售、采购、库存、生产、质量、设备维护、财务、人力、审批流、供应链事件、CRM、MES、语义推理、合同
- 87 个实体、759 个字段、134 条引用关系、26 个状态机、25 个 Action
- 完整单据链：报价→订单→发货→开票→收款；请购→采购→收货→三单匹配→付款；生产下达→领料→完工
- 断供级联：供应商上报短缺 → 评估库存/在途/生产/销售影响 → 向替代供应商补单（生成草稿采购订单）
- 教学演示 `/demo`：八个场景（断供、急单承诺、供应商风险、质量客诉、CRM 转化、MES 停机、合同体检、知识治理），自动播放，跑在临时库副本上，不写真实数据
- CRM：线索、联系人、商机、活动、服务工单；`/crm` 管道看板，`/crm/customer/<id>` 客户 360，线索转化会创建客户与商机
- 下一步建议：按逾期应收、高优工单、久未下单等规则给出建议，可一键生成线索或跟进活动
- 工单分诊：按关键词、客户等级、历史工单、SLA 推断严重度与处理人，采纳后写回，只升不降
- MES：报工、停机、过程检验；`/mes` 现场看板，停机关闭自动算时长
- 语义层：业务术语、指标口径、本体到表的映射；`/semantics`
- 推理机：规则即数据，前向链式推断；`/reasoning`
- 合同体检：条款冲突、义务时间线、转让权三查；`/contracts`
- 批次追溯：成品/半成品/关键件统一批次，客诉可追到生产订单、组件批次与供应商
- 复式记账：每次过账生成平衡凭证，试算平衡可查
- 库存无"库存表"：现有量 = 移动流水之和
- 本体导出：`/ontology.json`、`/ontology.ttl`
- Action 层：带参数、带状态前置的可执行动作，`/api/actions/*` 可发现、可调用、可审计
- 运行时：preflight 试跑返回 diff、`meta.execution` 执行事件、request_id 幂等、不可逆动作待确认
- 知识治理：证据链、规则生效区间与 as-of、Owner 发布校验、draft/published 候选区
- 知识图谱：`/graph` 本体图 + 实例图，点节点跳单据
- 数据建模：`/model` 字段标注/落标、`/model/versions` 版本与影响、`/lineage` 血缘、`/quality` 质量规则与剖析
- 权限：`auth.policy` 行级范围（all/own）与字段隐藏，API 生效
- schema 迁移：加载时自动补列，指纹写 `sys_setting`
- MCP server：`python -m erp.mcp_server`，七个工具，与页面/API 共用同一套校验与审计
- 聊天界面 `/chat`：OpenAI 兼容模型 + function calling；未配置模型时右侧工具台仍可用
- JSON API：`/api/{entity}`（列表/详情/创建/修改/删除/状态迁移）

## 目录

```
src/erp/
  onto/           本体层（模型 + 16 个模块声明）
  engine/         生成层（动态模型、CRUD、校验、编号、审计、公式）
  flows/          过账层（库存移动、凭证、状态联动）
  web/            页面 + API
  seed.py         演示数据
tests/            109 项测试（本体、引擎、单据流、HTTP、运行时、治理）
data/erp.db       本地数据库（可删，用 seed 重建）
```

## 扩展一个模块

1. 在 `src/erp/onto/modules/` 新建 `yourmod.py`，用 `entity(...)` 声明实体；
2. 在 `modules/__init__.py` 的 `MODULE_LOADERS` 里注册；
3. 需要过账就写 `flows/yourmod.py`，用 `@handler("实体.动作")` 注册，并在实体的 `Transition(handler=...)` 引用；
4. `uv run python -m erp.seed --reset`，页面、表单、API、审计自动出现。

不需要改模板；加表、加列由 `engine/migrate.py` 自动处理，改类型/删列仍需 `--reset`。

## 测试

```powershell
uv run pytest -q
```

覆盖：本体完整性、编号/校验/公式/审计、销售到收款全链路、采购三单匹配、生产展开与完工、
所有实体页面可渲染、API CRUD、Action 层、MCP 协议、聊天工具循环。

## MCP / 助手

```powershell
uv run python -m erp.mcp_server
```

在 MCP 客户端里注册（stdio）：

```json
{
  "mcpServers": {
    "ontology-lab-erp": {
      "command": "E:\\development\\ontology-lab\\apps\\erp\\.venv\\Scripts\\python.exe",
      "args": ["-m", "erp.mcp_server"],
      "env": {"ERP_DB": "E:\\development\\ontology-lab\\apps\\erp\\data\\erp.db"}
    }
  }
}
```

聊天界面在 `/chat`。配置模型（二选一）：

- 环境变量：`ERP_LLM_API_KEY`（或 `DEEPSEEK_API_KEY`）、`ERP_LLM_BASE_URL`、`ERP_LLM_MODEL`
- `data/llm.json`：`{"api_key": "...", "base_url": "https://api.deepseek.com/v1", "model": "deepseek-chat"}`

不要用 `Set-Content` 或命令行参数传 key，避免进 PowerShell 历史。用下面这段（输入不回显）：

```powershell
cd E:\development\ontology-lab\apps\erp
$secure = Read-Host -AsSecureString "DeepSeek API Key"
$ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
$key = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr)
[Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr)
@{ api_key = $key; base_url = "https://api.deepseek.com/v1"; model = "deepseek-chat" } |
  ConvertTo-Json | Set-Content data\llm.json -Encoding utf8
Remove-Variable key, secure
```

`data/` 已被 gitignore，密钥不会进库；`.git/hooks/pre-commit` 会在提交前扫描密钥。
配置后**不需要重启**，刷新 `/chat` 即可（配置每次请求重新读取）。

没有密钥时聊天会提示，但工具台可用。

## 注意

- 加表/加列会自动迁移；改类型、删列、重命名仍需 `--reset`（没有 Alembic）。
- 演示数据是真实过账出来的，不是直接 INSERT。
