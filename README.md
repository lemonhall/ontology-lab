# Ontology Lab

本体论（ontology）实验的母项目。核心命题：**企业的运行痕迹，能不能被形式化为一份可推理、可执行、可治理的本体？**

这里不研究哲学意义上的本体论，而是工程意义上的：把一家传统制造业企业的对象、关系、规则、事件、证据与动作，
写成一份机器可读的显式模型，然后让页面、API、MCP、聊天 Agent 都只作为这份模型的使用者存在。

> 一句话：**不是给系统配一个模型，而是让模型成为系统本身。**

---

## 现在就能打开

```powershell
cd E:\development\ontology-lab\apps\erp
uv sync
uv run python -m erp.seed --reset
uv run uvicorn erp.main:app --host 127.0.0.1 --port 8710
```

<http://127.0.0.1:8710>

![经营概览](docs/img/dashboard.png)

![本体视图](docs/img/ontology.png)

![销售订单](docs/img/order-detail.png)

![本体总览](docs/img/ontology-overview.png)

![模型工作台](docs/img/model.png)

![数据血缘](docs/img/lineage.png)

![数据质量](docs/img/quality.png)

![知识图谱](docs/img/graph.png)

![实例图](docs/img/graph-instance.png)

![What-if 试跑](docs/img/whatif.png)

![知识治理演示](docs/img/demo-governance.png)

![数据建模演示](docs/img/demo-model.png)

![跨模块主线](docs/img/demo-spine.png)

---

## 当前规模

| 指标 | 数量 |
|---|---|
| 模块 | 16 |
| 实体 | 95 |
| 字段 | 793 |
| 引用关系 | 135 |
| 状态机 | 26 |
| Action | 25 |
| 测试 | 109 |
| 引导演示 | 11 |

---

## 它现在能做什么

### 1. 声明式业务系统

业务实体只在 `onto/modules/` 里声明：字段、枚举、引用、状态机、迁移、约束、动作。
数据表、表单、列表、详情、REST API、审计、编号、公式，全部由引擎生成。

新增一个模块 = 写一个声明文件 + 注册，不需要写表、写页面、写路由。

### 2. 受控的写路径

- **状态机**：`draft → confirmed → delivered`，迁移是数据，处理器按名字注册；
- **Action**：带参数、前置状态、校验、审计的写操作；
- **preflight**：在 `SAVEPOINT` 里跑真实写入再回滚，返回 before/after diff；
- **执行事件**：每次写入记 `meta.execution`，含前后快照、参数、request_id、handler 版本；
- **幂等**：同一个 request_id 重复提交，直接回放上次结果；
- **待确认**：不可逆动作先落 `meta.pending_action`，人确认后才执行。

### 3. 决策与回执

- `meta.decision`：依据哪条规则、哪些证据、谁提议、谁批准、执行了哪个动作；
- `meta.receipt`：动作的外部回执（演示环境为本地回执）；
- 每个 Action 成功后自动落决策与回执，页面可查。

### 4. 知识治理

- **证据链**：结论挂 `meta.evidence`，指向条款/义务/权利或对象本身，带定位与摘录；
- **时间有效性**：规则与术语有生效区间，页面支持 `?as_of=`；合同列表也支持按生效日看；
- **Owner**：术语与规则挂真实用户，发布/停用校验 Owner 或管理员；
- **候选/认证区**：`draft / published / retired`，草稿不能执行，发布后才生效。

### 4. 语义层与推理机

- `/semantics`：业务术语、指标口径、本体到表的映射；
- `/reasoning`：规则即数据，前向链式求值，命中生成 finding；
- 合同体检：条款冲突、义务时间线、转让权三查。

### 5. 本体层

- **类目层次**：业务伙伴 → 客户/供应商；销售单据 → 订单/发货/发票；采购单据、财务单据同理；
- **关系语义**：逆向（客户→订单）、传递（BOM 展开）、基数；
- **物化推理**：`subClassOf`、`orders`、`dependsOn` 落到 `meta.inference`；
- **本体体检**：孤立实体、有类无实例、未标注字段、引用环；
- **胜任力问题**：问句 → 实体/规则/演示，标出能答/部分/不能。

页面 `/ontology/overview`，演示 `/demo/ontology`。

### 6. 数据建模与治理

- **模型工作台** `/model`：87 个实体的字段、类型、引用；给字段补业务别名、说明、标签、落标；
- **数据字典**：模型工作台就是字典，支持按实体浏览、搜索字段；
- **版本与影响** `/model/versions`：发布模型快照，两个版本对比新增/删除，按字段查规则/标注/血缘；
- **数据血缘** `/lineage`：字段级上下游，覆盖订单→开票、收货、凭证等链路；
- **数据质量** `/quality`：非空/唯一/范围/正则/枚举规则，跑真实行；字段剖析看空值、去重、范围。

### 7. 知识图谱

- `/graph` 本体图：81 个实体、133 条关系，按模块着色；
- 实例图：选实体和对象，看它周围的对象（合同 → 条款/义务/权利）；
- 滚轮缩放、拖拽平移、点节点跳真实单据；
- 数据来自 `/graph.json` 与 `/graph/instance/{entity}/{id}`，无第三方图库。

### 8. 行级 / 字段级权限

`auth.policy` 按角色限定实体可见范围（all / own）与隐藏字段。
API 列表按行过滤，详情按字段掩码；管理员不受限。

### 9. 同一个 Agent 工具面

MCP server、聊天、工具台共用一份工具注册表：

`list_entities`、`ontology_summary`、`describe_entity`、`search_objects`、
`get_object`、`inventory_position`、`list_actions`、`run_action`。

Agent 没有 SQL 通道，只能通过 Action 写入。

### 10. 10 个引导演示

`/demo` 下每个场景都跑在数据库副本上，可自动播放，不写真实库：

| 场景 | 路由 | 讲什么 |
|---|---|---|
| 断供 | `/demo/supply` | 缺料 → 影响级联 → 补单 |
| 急单承诺 | `/demo/atp` | ATP、BOM、产能 → 承诺交期 |
| 供应商风险 | `/demo/supplier` | 准时率、合格率 → 评分 |
| 质量客诉 | `/demo/quality` | 批次追溯 → 围堵 |
| CRM 转化 | `/demo/crm` | 线索 → 客户 + 商机 |
| MES 停机 | `/demo/mes` | 停机 → 顺延工单 |
| 合同体检 | `/demo/contract` | 条款冲突、时间线、转让权 |
| 知识治理 | `/demo/governance` | 证据、as-of、Owner、候选区 |
| 数据建模 | `/demo/model` | 模型、标注/落标、血缘、版本、质量 |
| 本体层 | `/demo/ontology` | 类目、关系语义、推理、体检、CQ |
| 跨模块主线 | `/demo/spine` | 客户→订单→发货→发票→收款→凭证 |

---

## 架构

```mermaid
flowchart TB
    subgraph 使用者
        H[人]
        AG[Agent]
    end

    subgraph 入口
        WEB[Web UI / Jinja]
        API[JSON API]
        MCP[MCP Server]
        CHAT[Chat]
    end

    subgraph 调度
        S[service<br/>apply_transition / apply_action<br/>preflight / execution / pending]
    end

    subgraph 运行
        F[flows handlers<br/>过账 / 联动 / 规则]
        P[permissions<br/>行级 / 字段级]
        R[reason<br/>规则求值]
        SEM[semantics<br/>术语 / 指标]
    end

    subgraph 声明
        ONTO[onto registry<br/>16 模块 / 81 实体]
        MOD[动态 SQLAlchemy 模型]
    end

    DB[(SQLite<br/>WAL)]

    H --> WEB
    H --> API
    AG --> MCP
    AG --> CHAT
    WEB --> S
    API --> S
    MCP --> S
    CHAT --> S
    S --> F
    S --> P
    F --> R
    F --> SEM
    S --> ONTO
    ONTO --> MOD
    MOD --> DB
```

### 分层

| 层 | 目录 | 职责 |
|---|---|---|
| 声明层 | `src/erp/onto/` | 元模型、枚举、模块声明、注册表校验 |
| 生成层 | `src/erp/engine/` | 动态模型、CRUD、校验、编号、审计、公式、迁移 |
| 运行层 | `src/erp/flows/` | 跨单据过账、状态联动、动作处理器 |
| 治理层 | `permissions.py`、`reason.py`、`semantics.py`、`migrate.py` | 权限、推理、语义、schema 迁移 |
| 界面层 | `src/erp/web/`、`mcp_server.py`、`chat.py` | 页面、API、MCP、聊天 |
| 数据层 | SQLite | 单文件、WAL、无外部依赖 |

### 一次写入的路径

```
页面/API/MCP
  → service.preflight?  （可选：SAVEPOINT 里试跑，返回 diff）
  → 状态机 / Action 校验
  → handler（写单据、动库存、记账）
  → 执行事件（before/after、request_id、handler 版本）
  → 审计
  → commit
```

---

## 和其他项目比，差别在哪

> 下表是作者基于公开材料的判断，不是厂商评测。● 强，◐ 中，○ 弱。

| 项目 | 定位 | 和我们的差别 |
|---|---|---|
| **Palantir Foundry/AIP** | 运行时操作本体 | 四要素全满、连接器与交付体系成熟；我们是同构想的玩具，缺集成与规模 |
| **用友 YonOnto** | ERP 厂商的本体平台 | 有业务对象与客户；我们开源、可测试，但只有 SQLite 单机 |
| **海致 Atlas** | 知识图谱 + 智能体 | 图谱与行业落地强；我们把 Action 运行时做得更硬 |
| **Datablau DOM** | 数据治理 → 本体 | OWL/DL 推理与治理家底强；我们补了 Action、证据、时间、候选区 |
| **远行 AI-PaaS** | 需求 → 本体 → 应用生成 | 应用生成强；我们的运行时（preflight/幂等/确认）更完整 |
| **fuyuxiang/ontology** | 开源全栈本体平台 | 功能最全（277 测试）；我们领域更深、运行时治理更严，但缺数据绑定与版本发布 |
| **operational-ontology** | 最小参考实现 | 概念最纯（preflight/ownership）；我们把它落到了真实领域与 UI |
| **foundry-ontology-open** | 三层本体库 + OWL/SHACL | 标准导出强；我们导出之外还有可运行的 Action |
| **OpenFoundry** | Rust 骨架平台 | 目录完整但大量空文件；我们代码量与测试更实 |
| **ontology-builder** | 前端建模器 | 画布/属性编辑器好；我们不做建模 UI，专注运行时 |

**一句话差异**：别人多在“把本体建出来”，我们在“让本体安全地改业务”。

---

## 参考与致谢

### 官方文档

- Palantir Ontology overview、Why create an Ontology、Agent SDK（定义与分层依据）
- W3C OWL / SHACL / PROV（导出与证据模型）

### 白皮书与厂商材料

- 润和软件《本体：让 AI 真正读懂业务》白皮书（2026，徐立扬）：
  七类内容、时间/来源/范围、候选区/认证区、五层评价、十条原则。
  我们的补课计划与页码引用见 [docs/plan/2026-12-12-knowledge-governance-plan.md](docs/plan/2026-12-12-knowledge-governance-plan.md)。
- Datablau 本体业务智能平台演示材料（2026-03、2026-05）。
- 远行 AI-PaaS 产品资料。

### 开源项目（精读复盘见 [docs/reviews](docs/reviews/2026-12-12-open-source-refs-review.md)）

- [gura105/operational-ontology](https://github.com/gura105/operational-ontology)
- [cloudbadal007/foundry-ontology-open](https://github.com/cloudbadal007/foundry-ontology-open)
- [u485349-coder/OpenFoundry](https://github.com/u485349-coder/OpenFoundry)
- [fuyuxiang/ontology](https://github.com/fuyuxiang/ontology)
- [Albertsun6/ontology-builder](https://github.com/Albertsun6/ontology-builder)
- [EliabLemus/openplanter](https://github.com/EliabLemus/openplanter)

---

## 目录结构

```
ontology-lab/
  apps/erp/
    src/erp/
      onto/            元模型、枚举、16 个模块声明、注册表
      engine/          动态模型、CRUD、校验、审计、公式、迁移
      flows/           状态迁移与 Action 的处理器
      web/             页面、API、模板、静态资源
      supply.py        供需平衡与断供影响
      traceability.py  批次追溯
      semantics.py     术语、指标、映射
      reason.py        规则求值、证据
      permissions.py   行级/字段级策略
      mcp_server.py    stdio MCP
      chat.py          OpenAI 兼容聊天
      agent_tools.py   共享工具注册表
      seed.py          演示数据（全部走真实单据流）
    tests/             109 项
  docs/
    ontology.md        设计说明（最详细）
    erp-scope.md       模块与深度边界
    articles/          对外文章
    plan/              补课计划
    reviews/           开源项目精读复盘
    img/               截图
  refs/                克隆的参考项目（gitignored）
  scripts/             密钥扫描等
```

---

## 边界与诚实说明

这不是生产系统，是一个**可运行的实验**。已经做到的：

- 声明式生成、状态机、Action、审计、权限、迁移；
- preflight、执行事件、幂等、待确认；
- 证据、as-of、Owner、候选区；
- MCP / 聊天 / 演示。

还没做到的：

- 行级权限只接了 API，网页列表/详情还没接；
- as-of 只覆盖规则与合同，其他业务对象没有双时间；
- Owner 是动作级校验，不是完整审批流；
- 没有 SAP/MES 连接器，没有多租户，没有生产级并发；
- 单机 SQLite，无集群、无备份策略。

---

## 文档与文章

- 设计说明：[docs/ontology.md](docs/ontology.md)
- 模块边界：[docs/erp-scope.md](docs/erp-scope.md)
- 文章目录：[docs/articles](docs/articles/README.md)
- 补课计划：[docs/plan](docs/plan/2026-12-12-knowledge-governance-plan.md)
- 开源复盘：[docs/reviews](docs/reviews/2026-12-12-open-source-refs-review.md)

---

## License

代码为个人实验项目，未声明开源许可证；引用与转载文章请注明出处。
