# 本体优先：这份 ERP 的建模方式

> 本文记录 `apps/erp` 的建模决定，以及它为后续本体论实验留下的接口与缺口。

## 1. 一句话

业务系统不手写"销售订单"的增删改查；它先声明**销售订单是什么**，再由通用引擎生成表、表单、API、校验、审计与导出。

## 2. 元模型

全部声明在 `src/erp/onto/model.py`，只有六个概念：

| 概念 | 表达 | 作用 |
|---|---|---|
| `Entity` | key、名称、表名、字段、展示字段、编号规则 | 一个业务类 |
| `Field` | 名称、类型、必填、唯一、枚举、引用、公式、约束 | 一个属性 |
| `EnumDef` | 键、名称、取值表 | 受控词表 |
| `State` | 键、名称、语义色 | 一个状态 |
| `Transition` | 事件、源状态、目标状态、处理器名 | 状态迁移 |
| `constraints` | 布尔表达式，如 `qty > 0` | 行级不变量 |

类型只有 15 种：`str / text / int / decimal / money / qty / bool / date / datetime / time / email / url / json / enum / ref`。
其中 `ref` 是唯一的对象属性（外键），其余都是数据属性。**关系没有独立的表**——一条 `ref` 字段就是一条边。

派生字段用 `formula` 表达（如 `qty * unit_price`），由受限 AST 求值器计算，不落库。
这样"金额"这件事在模型里是可见的，而不是藏在模板或触发器里。

## 3. 三个层次

```
onto/modules/*.py   声明层：实体、字段、枚举、状态机、约束
       │
engine/*           生成层：SQLAlchemy 模型、校验、编号、审计、公式求值
       │
web/* + flows/*    运行层：通用 CRUD 页面、REST API、跨单据过账
```

规则：

- **声明层不含逻辑**。模块文件里只有数据。
- **生成层不认识业务**。它只认识 `Entity` / `Field`。
- **运行层只处理"跨单据"的事**：库存移动、会计凭证、状态联动。它们按名字注册（`handler="sales.delivery_post"`），由状态机调用。

## 4. 为什么这样对实验有用

本体论实验要回答的问题通常长这样：

1. 这个企业的"库存"到底是什么？→ 移动流水的和，不是一个可变字段。
2. "已发货"这个状态由谁产生？→ 由发货单过账这个事件产生，不是人手改的。
3. 哪些概念是同一个东西的不同名字？→ 销售行与采购行同构；发票与账单同构。
4. 一条业务规则能不能被机器读懂？→ 约束、公式、状态机都是显式数据。

因此本 ERP 提供三样可直接消费的东西：

- `GET /ontology.json`：完整的类、属性、关系、状态机、约束。
- `GET /ontology.ttl`：OWL/Turtle 版本，可喂给 RDF 推理器。
- `GET /api/*`：与界面同源的 JSON 数据接口，可喂给 LLM 做 grounding。

## 5. 已经形式化了什么

- **类与属性**：95 个类（含 4 个抽象上位类）、793 个属性、135 条对象属性。
- **受控词表**：66 个枚举，跨模块共用（`doc_status`、`item_type`…）。
- **状态机**：26 个，含源状态、目标状态、事件名、处理器名；另有 `external_states` 标注"由别的单据推动"的状态。
- **不变量**：`qty > 0`、`qty_planned > 0`、`qty != 0`。
- **派生规则**：行金额、盘点差异、工资实发。
- **动作（Action）**：24 个已声明的可执行动作（重算金额、整单折扣、承诺交期、供应商风险评估、生产顺延、断供重算、补单、批次冻结、质量追溯、质量围堵、活动完成、客户建议、生成线索、创建跟进、工单分诊、采纳分诊），带参数、状态前置、审计。
- **过账规则**：以代码实现（`flows/*.py`），尚未声明化——这是下一阶段最明显的候选。

## 6. 已知的形式化缺口

这些缺口不是 bug，是实验的入口：

1. **多态引用**。质量检验、审批单用 `(ref_type, ref_id)` 指向任意单据，类型系统看不见这条边。
2. **跨单据状态**。销售订单的"已发货"由发货单驱动，`external_states` 只是标注，没有形式化的因果链。
3. **金额与精度**。SQLite 用浮点存 `Numeric`，模型层声明了小数位，数据库层没有强约束。
4. **时间语义**。业务日期、过账日期、系统时间三者没有区分；没有期间关闭。
5. **权限**。角色只在模块级，且模型里没有把"谁可以做什么"表达成数据。
6. **单位与量纲**。物料带计量单位，但没有任何换算或量纲检查。
7. **负库存**。出库前校验可用量，但没有把"库存不可为负"写成全局不变量。

## 7. 后续实验的接口建议

- 把 `flows/*.py` 的过账规则抽成声明式规则（前件：单据+状态+行；后件：库存移动+凭证），再让引擎解释执行。
- 用 `ontology.ttl` + 实际数据导出 RDF，跑一次 SPARQL 一致性检查（例如"每张已过账发票必有一张平衡凭证"）。
- 把 `(ref_type, ref_id)` 多态边改写成显式的 `DocumentLink` 类，观察图查询的表达力变化。
- 用 `/api/*` 做 LLM grounding：让模型回答"SO-2026-0005 为什么是已开票"，要求它引用具体单据与凭证号。

## 8. Action 层（2026-12-11 加入）

Transition 只能改状态。Action 是更宽的写入口：带参数、带前置状态、有副作用、可被发现、会写审计。

声明示例（`sales.order`）：

```python
Action(
    "apply_discount", "整单折扣", handler="sales.order_apply_discount",
    description="按百分比下调所有明细单价，然后重算总额。",
    sources=("draft", "confirmed"),
    params=(
        ActionParam("pct", "折扣比例(%)", type="decimal", required=True, min=0, max=50),
    ),
)
```

三件事：

1. **发现**：`GET /api/actions/sales.order` 返回全部动作定义（含参数 schema）；
   `GET /api/actions/sales.order/{id}` 返回这个对象当前的动作，带 `enabled` 与不可用原因。
2. **执行**：`POST /api/actions/sales.order/{id}/apply_discount`，body `{"pct": 10}`。
   参数按 `ActionParam` 校验（必填、枚举、范围），状态按 `sources` 校验。
3. **审计**：写 `action:apply_discount`，附参数与返回值。

分工原则：**要改状态就用 Transition；不改状态、带参数、要回值就用 Action。**

界面自动渲染「其他操作」面板：参数按类型出控件（数字/下拉/日期/勾选），执行后回到详情页。
两个端点同源：`/api/actions/*` 与页面共用 `service.apply_action`，不存在第二套写路径。

## 9. Agent 表面：MCP + 聊天（2026-12-11 加入）

同一份工具注册表（`src/erp/agent_tools.py`）同时服务三个调用方：

| 调用方 | 入口 | 说明 |
|---|---|---|
| MCP server | `python -m erp.mcp_server` | stdio JSON-RPC，给 Claude Desktop / DSH 等客户端 |
| 聊天界面 | `/chat` | OpenAI 兼容模型 + function calling |
| 工具台 | `/chat` 右栏 | 绕过模型直接调工具，用于调试与演示 |

七个工具：`list_entities`、`ontology_summary`、`describe_entity`、`search_objects`、
`get_object`、`list_actions`、`run_action`。

关键约束：工具调用最终落到 `service.apply_action`，所以**权限、状态机、参数校验、审计**
与人类点按钮完全一致。agent 只能执行 `list_actions` 里 `enabled=true` 的动作。

MCP 客户端配置示例：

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

聊天模型配置（二选一）：

- 环境变量 `ERP_LLM_API_KEY`（或 `DEEPSEEK_API_KEY`）、`ERP_LLM_BASE_URL`（默认 `https://api.deepseek.com/v1`）、`ERP_LLM_MODEL`（默认 `deepseek-chat`）
- `apps/erp/data/llm.json`：`{"api_key": "...", "base_url": "...", "model": "..."}`（`data/` 已被 gitignore，密钥不会进库）

写入 `data/llm.json` 时用不落 shell 历史的方式：

```powershell
cd apps/erp
$secure = Read-Host -AsSecureString "API Key"
$ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
$key = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr)
[Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr)
@{ api_key = $key; base_url = "https://api.deepseek.com/v1"; model = "deepseek-chat" } |
  ConvertTo-Json | Set-Content data\llm.json -Encoding utf8
Remove-Variable key, secure
```

配置每次请求重新读取，不需要重启服务。仓库另有 `scripts/check_secrets.py` 与
`.git/hooks/pre-commit`，提交前扫描疑似密钥。

没有配置模型时，聊天页显示提示，工具台仍然可用。

## 10. 断供事件：一次真实的影响级联（2026-12-11 加入）

Palantir 演示里最常见的一幕：供应商说某物料断货，系统沿 BOM、在途、生产、销售逐层算出影响，再给出补救。
这里做了同一件事的最小版本。

- **事件**：`scm.disruption`（供应商、物料、短缺数量、原承诺日、延迟天数、严重度）。
- **影响**：`scm.impact`，五类明细：`stock` / `in_transit` / `production` / `sales` / `summary`。

两个动作：

| 动作 | 类型 | 作用 |
|---|---|---|
| `assess` | Transition（open → assessed） | 重算影响明细 |
| `reassess` | Action | 不改状态，清空重算 |
| `expedite` | Action（参数：供应商编码、数量、单价） | 为短缺物料创建**草稿**采购订单，不自动下单 |

`supply.position()` 的算法：

```
现有库存 + 在途采购 − 生产组件需求 − 销售承诺需求 − 安全库存 = 净缺口
```

销售需求会沿 BOM 展开：客户订单买的是成品，短缺的是组件，按用量折算。

agent 侧只需要三个工具：`inventory_position`（供需平衡与候选供应商）、
`get_object(include_children=true)`（读影响明细）、`run_action`（评估 / 补单）。

实测对话（截图见 [断供事件](img/supply-disruption.png) 与 [对话](img/chat-cascade.png)）：

> 供应商 S-002 说轴承断货 400 件、延迟 10 天，帮我评估影响并给方案。

→ 查供需（库存 290、安全库存 100、销售需求 12、净额 178）
→ 评估事件（写入 3 行影响明细）
→ 读明细
→ 向 S-004 补 50 件
→ 生成草稿采购订单 `PO-2026-0004`，并在回答里注明“仍需人工确认”。

## 11. 教学演示模式 `/demo`（2026-12-11 加入）

给第一次接触这套东西的人看的脚本化演示。**五个场景**，每步说明「Agent 调了什么工具、
落在哪个本体概念上、数据变成了什么样」。

| 场景 | 路由 | 步数 | 讲什么 |
|---|---|---|---|
| 断供 | `/demo/supply` | 7 | 供应商缺料 → 影响级联 → 补单 |
| 急单承诺 | `/demo/atp` | 5 | 可用量、BOM 齐套、产能 → 写回承诺交期 |
| 供应商风险 | `/demo/supplier` | 5 | 准时率、合格率 → 评分与风险等级 |
| 质量客诉 | `/demo/quality` | 5 | 批次追溯 → 同批影响 → 冻结库存 |
| CRM 转化 | `/demo/crm` | 5 | 线索 → 查重 → 客户 + 商机 → 阶段推进 |
| 知识治理 | `/demo/governance` | 5 | 证据 → as-of → Owner → 候选区 → 发布 |
| 数据建模 | `/demo/model` | 5 | 模型 → 标注/落标 → 血缘 → 版本 → 质量 |

共同点：

- **不写真实库**：每次进入某一步，先把 `data/erp.db` 用 SQLite backup 复制到
  `data/_demo/demo.db`，所有写操作都跑在副本上；真实库逐字节不变。
- **可回退、可重放**：点上一步/下一步都会重置副本并从第一步重放，结果确定。
- **自动播放**：每 3.5 秒前进一步，适合投屏讲解。
- **每步的元信息**：工具名与参数、本体映射（Entity / Action / Function）、审计操作人
  `demo-agent`。

截图：[演示入口](img/demo-index.png) · [急单承诺](img/demo-atp.png) · [供应商风险](img/demo-supplier.png) · [质量客诉](img/demo-quality.png)。

## 12. 批次追溯（2026-12-11 加入）

质量客诉要能回答「这批货用了什么料、还发给了谁」，前提是每条库存移动都带批次。

- 成品、半成品、轴承、铸件都开了批次管理（`mdm.item.lot_controlled`）。
- 生产领料按先进先出分配组件批次，并把 `lot_id` 写进 `inv.move`。
- 生产完工时创建产出批次，写回 `prod.order.output_lot_id`。
- 销售发货按先进先出分配成品批次，`sales.delivery_line.lot_id` 记录主批次。
- 追溯函数 `traceability.trace_lot()` 沿这些引用拼出：
  `成品批次 → 生产订单 → 组件批次 → 收货单 → 供应商`，以及同批已发客户与在库剩余。
- 质量动作：`qm.ncr.trace`（只读追溯）、`qm.ncr.contain`（冻结批次）、`inv.lot.block`（单独冻结）。

没有新建追溯表：链路就是库存移动上的 `lot_id` + 生产订单的 `output_lot_id`。

## 13. CRM 模块（2026-12-12 加入）

CRM 没有另起一个 app，而是加进同一份企业本体。理由很简单：线索转化为客户、商机赢单转报价单，
都跨 CRM 与 ERP；拆库会让同一客户出现两次。

五个实体：

| 实体 | 作用 |
|---|---|
| `crm.lead` 线索 | 来源、评级、预估金额、负责人；可转化 |
| `crm.contact` 联系人 | 挂在 `mdm.customer` 上 |
| `crm.opportunity` 商机 | 金额、阶段、赢率、预计成交日 |
| `crm.activity` 活动 | 电话/拜访/会议/任务 |
| `crm.ticket` 服务工单 | 严重度、SLA、解决方案 |

关键动作：

- **`crm.lead.convert`**：先按公司名查重，再创建客户（或复用），创建商机，回写转化关系。
  一次 Action 写两个模块。
- **商机阶段**：`prospecting → qualification → proposal → negotiation → won`，逐级推进，跳级被拒绝；每级写赢率。
- **`crm.ticket.resolve`**：必须填解决方案才能解决，写 `resolved_at`。

看板：`/crm` 按阶段展示管道、加权金额、赢单、待处理工单。
演示：`/demo/crm`（线索 → 查重 → 转化 → 推进 → 赢单）。

### 13.1 客户 360

`/crm/customer/<id>` 把订单、发票与应收、商机、工单、活动合成一页；时间线按日期合并。
数据全部来自同一份本体，没有额外 ETL。

### 13.2 下一步建议（规则，不调模型）

`mdm.customer.suggest` 只读客户自己的对象，按固定规则给出建议：

| 信号 | 建议 |
|---|---|
| 有逾期应收 | 催收 |
| 高优工单未闭环 | 跟进工单 |
| 无在谈商机且 180 天无订单 | 复购回访 |
| 90 天无活动 | 安排拜访 |
| 谈判商机 30 天未更新 | 推进商机 |

建议可以一键落成：`create_lead` 生成线索，`create_activity` 创建跟进活动。
两条都走 Action，留审计。规则是确定性的，模型只负责解释和执行哪一条。

### 13.3 工单分诊

`/crm/triage` 把待处理工单按建议严重度排序：

| 信号 | 影响 |
|---|---|
| 紧急关键词（停机/冒烟/漏电/人身…） | 直接 urgent |
| 高优关键词（异响/漏油/断裂…） | high |
| 咨询关键词（说明书/发票/培训…） | low |
| 重点客户 | 上调一级 |
| 90 天内 ≥2 个高优工单 | 上调一级 |
| 超过 SLA | 上调一级 |

`crm.ticket.triage` 只给建议；`apply_triage` 才写回严重度与处理人，而且**只升不降**，避免把人工调高的级别改低。

截图：[CRM 看板](img/crm.png) · [CRM 演示](img/demo-crm.png) · [客户 360](img/crm-360.png) · [工单分诊](img/crm-triage.png)。

## 14. MES 模块（2026-12-12 加入）

MES 不重复造报工：报工复用 `prod.report`，只补现场缺的两块——停机和过程检验。

| 实体 | 作用 |
|---|---|
| `mes.downtime` 停机记录 | 设备/工作中心、原因、起止时间、分钟；`close` 时自动算时长 |
| `mes.check` 过程检验 | 挂在报工单上，合格/不合格与不良数量 |

看板 `/mes`：今日良品/报废/工时、进行中停机、在制工单、停机记录、今日过程检验。
MES 只记事实，不做排程；交期调整仍由 `prod.order.delay` 完成。

演示：`/demo/mes`（停机 → 影响工单 → 关闭停机 + 顺延）。

截图：[MES 看板](img/mes.png)。

## 15. 语义层与推理机（2026-12-12 加入）

这是被 Datablau 的分享提醒后补的两块，也是 P 社“语义层”和“推理”的最小版本。

### 15.1 语义层

`meta.term` 业务术语：词、同义词、定义、映射到哪个实体的哪个字段、单位。
`meta.metric` 指标：口径说明 + 公式文本，值由 `semantics.py` 计算。

页面 `/semantics`：术语搜索、指标卡（实时算）、本体到表的映射（从注册表生成）。
这层解决的是“同一个词在需求、字段、报表里各说各话”的问题。

### 15.2 推理机

`meta.rule` 规则：主体实体 + 条件表达式 + 结论 + 严重度。
`meta.finding` 推断结果：规则命中的对象与结论，可关闭。

页面 `/reasoning`：运行全部规则、单条运行、查看命中与规则原文。

规则是数据，不是代码：

```
subject: mes.downtime
condition: status == 'open' and minutes_since(started_at) > 60
message: 停机超过 60 分钟仍未关闭
```

条件可用的字段就是实体字段，另加 `days_since()`、`minutes_since()`、`related_sum()`、`related_count()`。
命中即生成 finding，重复运行不会重复生成；finding 关闭后再次运行会重新生成。

这是前向链式推理（forward chaining），不是 OWL DL。它不能证明一致性，但能回答
“按这条规则，现在有哪些对象命中”，并把结论写成可追踪、可关闭的对象。

截图：[语义层](img/semantics.png) · [推理机](img/reasoning.png)。

## 16. 合同体检（2026-12-12 加入）

合同被拆成四类对象：合同、条款、义务、权利。三类检查各对应一条规则：

| 检查 | 规则读什么 | 结论 |
|---|---|---|
| 条款冲突 | 保密条款 + 知识产权再许可条款 | 两类条款语义相反 |
| 义务时间线 | 付款义务日 < 交付义务日 | 付款早于交付 |
| 转让权 | 对方 transfer.allowed 且无需通知 | 可不通知转让 |

动作 `contract.review` 运行三条规则，把命中写成 `meta.finding`。页面 `/contracts/<id>` 展示条款、义务、权利、风险与规则原文。

演示：`/demo/contract`。

截图：[合同体检](img/contract.png)。

## 17. 运行时加固（2026-12-12 加入）

P0：

- **preflight**：`service.preflight()` 在 `SAVEPOINT` 里跑真实写入，再回滚；`POST /api/actions/{key}/{id}/{action}/validate` 返回 before/after diff。页面 `/whatif`。
- **执行事件**：`meta.execution` 记录 entity/object/action/kind/actor/params/before/after/status/request_id/handler_version/result；`request_id` 唯一，重复请求直接回放。
- **声明校验**：加载时校验处理器是否注册、迁移事件/状态是否重复；注册表原有 ref/enum/state 校验继续生效。
- **数据录入**：表单 create/update 也走 `service.create_object` / `update_object`，记 `kind=create/update` 执行事件。
- **行级/字段级权限**：`auth.policy`（角色、实体、scope=all/own、owner_field、hidden_fields），API 列表过滤、详情掩码。
- **schema 迁移**：加载时对比模型与真实列，缺列 `ALTER TABLE ADD COLUMN`，指纹写入 `sys_setting.schema_version`。

P1：

- **待确认动作**：`Action.requires_confirmation=True` 时先落 `meta.pending_action`（10 分钟过期），`POST /api/actions/pending/{id}/confirm` 才执行。`inv.lot.block` 已启用。
- **规则版本**：`meta.rule` 增加 version/status/effective_from；finding 记录 `rule_version`。

P2：

- **What-if**：`/whatif` 选实体、对象、动作，跑 preflight 看 diff。
- **导出**：`/ontology.shacl.ttl` 生成 SHACL；`/ontology.ttl` 与 SHACL 都有 rdflib 解析测试。

截图：[What-if](img/whatif.png)。

## 18. 知识治理（2026-12-12 加入）

按润和白皮书的四处差距补齐：

- **证据**：`meta.evidence` 记录 subject_type/subject_id、来源、定位、摘录、置信度；合同规则命中时自动挂条款/义务/权利。
- **时间**：规则与术语有 `effective_from/effective_to`；`run` 校验有效期；`/reasoning?as_of=` 按日期看当时有效的规则。
- **Owner**：术语与规则有 `owner_id` 指向 `auth.user`。
- **候选/认证区**：术语与规则有 `draft/published/retired`；草稿与未生效规则不能执行。

计划文档：[plan/2026-12-12-knowledge-governance-plan.md](plan/2026-12-12-knowledge-governance-plan.md)。

补充：

- 所有规则命中都有证据（合同挂条款/义务/权利，其他规则挂对象本身与关键字段）；
- 合同列表支持 `?as_of=`，按生效日/到期日过滤；
- 规则与术语增加 `publish` / `retire` 动作，handler 校验 Owner 或管理员；
- 演示 `/demo/governance` 把四件事串成 5 步。

截图：[知识治理演示](img/demo-governance.png)。

## 19. 知识图谱（2026-12-12 加入）

- `/graph`：本体图（实体为节点、引用为边），按模块着色；
- 实例图：选实体与对象，返回该对象一跳邻居（合同 → 条款/义务/权利，或反向的引用）；
- `/graph.json`、`/graph/instance/{entity}/{id}` 提供数据；
- 前端为 canvas 力导向布局，无第三方依赖；支持缩放、平移、点选跳转。

截图：[本体图](img/graph.png) · [实例图](img/graph-instance.png)。

## 20. 数据建模与治理（2026-12-12 加入）

- `/model`：按实体浏览字段，维护业务别名、说明、标签、落标（`meta.annotation`）；
- `/model/versions`：发布 `meta.model_release` 快照，对比两版新增/删除，按字段查规则/标注/血缘；
- `/lineage`：`meta.lineage` 字段级上下游（复制/计算/汇总/引用）；
- `/quality`：`meta.quality_rule` 非空/唯一/范围/正则/枚举，运行写 `meta.quality_result`；按实体剖析空值/去重/范围。

截图：[模型工作台](img/model.png) · [血缘](img/lineage.png) · [质量](img/quality.png) · [演示](img/demo-model.png)。

## 22. 决策与回执（2026-12-13 加入）

- `meta.decision`：规则、证据、提议人、批准人、动作、状态；
- `meta.receipt`：动作的外部回执，演示环境生成本地回执；
- Action 成功后自动记录，审计链从“执行”延伸到“决定”。

## 21. 本体层（2026-12-12 加入）

- 抽象上位类：`party.business_partner`、`doc.sales_document`、`doc.procurement_document`、`doc.financial_document`；
- 关系语义：`inverse`、`transitive`、`cardinality`；
- 推理：`inference.py` 物化 subClassOf、逆向关系、BOM 传递闭包到 `meta.inference`；
- 体检：孤立实体、有类无实例、未标注字段、引用环；
- 胜任力问题：`meta.competency_question`，状态 answered/partial/missing；
- 真值维护：规则发布新版本时，旧 finding 标 `stale`。

截图：[本体总览](img/ontology-overview.png)。
