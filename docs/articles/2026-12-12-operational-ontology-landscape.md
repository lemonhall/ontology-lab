# 操作本体的商业与开源现状：谁做到了，谁还差哪层

> **免责声明（请先读）**
>
> 本文是个人学习笔记，**仅代表作者个人观点**，与文中提到的任何公司、项目没有雇佣、合作、投资或利益关系。
> 信息来自公开官网、公开文档、公开演示材料、GitHub 仓库和作者自己的代码；**没有做商业尽调，也没有实测任何厂商产品**。
> 文中判断基于公开材料，可能不完整、可能过时，**不构成采购建议、投资建议或法律意见**。
> 公司名、产品名、商标归各自所有者；提及仅为比较说明，不含贬损意图。若有事实错误，欢迎指正。

---

## 0. 先定标准

“操作本体”我用 Palantir 的公开定义做尺子：

- 语义：对象、属性、链接；
- 动能：Action、Function；
- 动态：权限、仿真、决策捕获；
- 决策四要素：Data、Logic、Action、Security。

落成五个问题：

1. 对象、属性、链接能不能查？关系是不是一等公民？
2. Action 是不是唯一写路径？有没有校验、审计？
3. 权限是不是运行时算的？能不能仿真、追溯？
4. 规则/函数能不能组合、可复现？
5. Agent 的工具是不是受同一套权限约束？

下面按这把尺子看商业和开源。

---

## 1. 商业：一家标杆，四种路径

### 1.1 标杆

**Palantir Foundry / AIP**：四要素全满，连接器、权限、Apollo 交付、FDE 模式都是护城河。它卖的不是模型图，是“把异构系统缝成可操作语义层”的工程能力。

### 1.2 国内：四种路径

| 公司/产品 | 路径 | 公开材料里的强项 | 明显短板 |
|---|---|---|---|
| **用友 YonBIP 6 / YonOnto** | 业务软件向上长 | ERP 对象齐全；本体含对象、关系、指标、规则、事件、动作；YonWork 智能体 | 绑用友生态，棕地异构弱 |
| **海致科技 Atlas** | 知识图谱 + 智能体 | 公安/金融图谱，430+ 客户，已上市；2026 H1 营收 2.96 亿、智能体收入 1.15 亿 | 偏分析与智能体，不是通用 Action 平台 |
| **三维天地 SW-Foundry** | 对标新玩家 | 2026-01 发布，五层架构，明确对标 Palantir | 新，成熟度待验证 |
| **海乂知 OntoOS**（零点有数控股） | 对标新玩家 | 2026-05 发布，讲“可执行本体 + 规则推理 + 智能体 + 低代码” | 新，规模小 |
| **明略科技** | 知识图谱 | 图谱平台深，行业 Know-how，100+ 客户 | 动作与写回弱 |
| **星环科技** | 数据平台 | 多模型、Knowledge Hub、AI Infra | 业务对象与动作层弱 |
| **远行 AI-PaaS** | 集成商向上长 | 2004 年成立，电信 SOA/iPaaS 出身；Harness、FDE 交付 | 按公开材料，MCP 发布与应用交付在建，外部回写未闭环 |
| **Datablau DOM** | 数据治理向上长 | ER/数据模型→本体、OWL/DL 推理、300+ 客户 | 公开证据停在案例叙述，Action 运行时缺实证 |

### 1.3 四种路径的共同点

- **都是从自己熟悉的层往上长**：用友从 ERP 长，海致从图谱长，Datablau 从数据治理长，远行从集成长。
- **都缺最后一公里**：连接器、Action 运行时、权限、FDE 规模，四样里总缺一两样。
- **都在讲“本体 + Agent”**：但多数停在“查得准、推得出”，没到“改得对”。

---

## 2. 开源：骨架有了，肉还没长

| 项目 | 形态 | 覆盖到哪 | 评价 |
|---|---|---|---|
| [gura105/operational-ontology](https://github.com/gura105/operational-ontology) | TypeScript，最小参考实现 | 对象/链接、Action 写路径、前置校验、审计、写回 system of record | 概念最接近，代码小到能一口气读完 |
| [cloudbadal007/foundry-ontology-open](https://github.com/cloudbadal007/foundry-ontology-open) | Python 库 | 三层本体 + OWL/SHACL 导出 + MCP | 适合本体建模与标准导出，不是完整平台 |
| [OpenFoundry](https://github.com/u485349-coder/OpenFoundry) | Rust + Svelte，自托管 | 数据源、本体、管道、看板、AI 决策 | 平台形态最完整，但早期 |
| [OpenPlanter](https://github.com/EliabLemus/openplanter/blob/main/VISION.md) | 愿景文档 | 把开源积木拼成 Palantir 级平台 | 只有蓝图，没有实现 |
| [fuyuxiang/ontology](https://relatedrepos.com/gh/Albertsun6/ontology-builder) | 中文项目 | 可运行本体 + MCP/SDK | 方向对，规模小 |
| [Helix Foundry](https://valliance.ai/compass/2026-10-19-helix-vs-palantir-foundry-uk-ai-policy) | Apache 2.0，单机 | 自动建议本体、自然语言问答 | 无权限、无审计、无 Action，不能当生产 |

### 2.1 拼装清单

如果自己搭，业界的开源积木大致是：

| 层 | 可选件 |
|---|---|
| 语义/本体 | Apache Jena、RDF4J、Protégé、LinkML |
| 推理 | HermiT、ELK、Pellet |
| 对象存储 | PostgreSQL、Neo4j、Memgraph |
| 动作/流程 | Camunda、Temporal、Hasura Actions |
| 权限 | OPA、Cedar |
| 数据接入 | Airbyte、Debezium |
| 目录/血缘 | DataHub、OpenMetadata、OpenLineage |
| Agent | LangGraph、MCP |
| 审计 | OpenTelemetry + 事件表 |

拼得出来，但拼出来的东西离“能上线”还有距离。

---

## 3. 共同缺口

无论商业还是开源，缺的都是同四样：

1. **连接器**：SAP、MES、Salesforce 的深度接入，不是“支持 JDBC”；
2. **Action 运行时**：状态机、参数校验、权限、审计、幂等、失败补偿；
3. **动态层**：行级/列级权限、仿真、决策 lineage；
4. **工程厚度**：灰度、回滚、多租户、气隙部署、现场交付。

这四样，才是 Palantir 真正的壁垒；本体图本身不是。

---

## 4. 怎么选

| 你的处境 | 建议先看 |
|---|---|
| 已有 ERP，想让 Agent 安全操作业务 | 用友 YonOnto（同生态）；跨系统则考虑 P 社或自建 |
| 公安/金融，图谱与智能体为主 | 海致 |
| 数据治理、指标口径、合同推理 | Datablau、星环 |
| 项目交付型，需求快速变应用 | 远行 |
| 想学习/做原型 | `operational-ontology`、`foundry-ontology-open` |
| 想自建平台 | `OpenFoundry` + 上面的拼装清单 |

---

## 5. 四张图测试

不管商业还是开源，让对方证明四件事：

1. Action 的定义界面（参数、前置状态、权限）；
2. 一次 Action 执行的成功与失败日志；
3. 失败重试与幂等的证据；
4. 规则的版本、发布、回滚。

四张图出来，才从“叙事”升到“产品”。

---

## 6. 结语

**商业上，国内有一批“半个 P 社”；开源上，有一批“骨架级 P 社”。**

真正稀缺的不是本体建模，是“让本体安全地改变世界”的那一层工程。

---

## 附录：资料来源

- Palantir Ontology overview、Why create an Ontology、Agent SDK 文档（访问于 2026-12-12）
- 用友 BIP 6 / YonOnto 公开文章（2026-09、2026-10）
- 海致科技 2026 年半年报公开报道
- 三维天地 SW-Foundry 发布报道（2026-01）
- 零点有数 / 海乂知 OntoOS 发布报道（2026-05）
- 远行科技官网、2025 年年度报告
- Datablau 官网、公开演示材料（2026-03、2026-05、2026-10）
- 上述 GitHub 仓库与 Valliance 对 Helix Foundry 的评测
- 六个仓库的精读复盘：[../reviews/2026-12-12-open-source-refs-review.md](../reviews/2026-12-12-open-source-refs-review.md)

再次说明：以上均为公开信息与个人理解，不构成任何建议。
