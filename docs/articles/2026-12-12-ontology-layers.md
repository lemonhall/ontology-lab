# 本体到底分几层：按 Palantir 的定义重写

> 状态：v2，写于 2026-12-12。
> 上一版按“语义/对象/动能/推理/Agent 五层”讲，是我自己拆的，不严谨。
> 这一版对齐 Palantir 官方文档：**两个元素 + 四个组件**，再谈 Agent 在哪。

---

## 0. 先纠错：官方不是五层

Palantir 的 Ontology 总览里，原话是：

> “...containing both the **semantic elements (objects, properties, links)** and **kinetic elements (actions, functions, dynamic security)**...”

[Ontology overview](https://www.palantir.com/docs/foundry/ontology/overview)

也就是说，官方只分两个元素：**语义**和**动能**。第三层“动态”在官方原文里写作 `dynamic security`，挂在动能元素的括号里；培训材料和社区文章常把它单列成“动态层”（仿真、场景、决策捕获）。

再往下一层，他们用的是“决策四要素”：

> “Palantir models each operational decision as comprising four components: **Data, Logic, Action, Security**.”

[Why create an Ontology?](https://www.palantir.com/docs/foundry/ontology/why-ontology/)

同一页还有一句：

> “If the data elements ... are ‘the nouns’ ... the actions can be considered ‘the verbs’.”

所以更准确的框架是：

```
Ontology = 语义（名词） + 动能（动词） + 动态（安全/仿真/决策捕获）
决策     = Data + Logic + Action + Security
Agent    = AIP / Agent SDK，不在 Ontology 层里
```

下面按这个框架，把我们这套实验重新讲一遍。

---

## 1. 语义层：对象、属性、链接

官方定义：把现有数据源映射成 **objects、properties、links**。

我们做了什么：

- 77 个实体、667 个字段、129 条引用关系；
- 实体有类型、字段有类型、外键即链接；
- 表、表单、列表、API 由声明生成，不是手写。

例子：合同不是一段 PDF，而是四类对象：

```
contract.contract  合同
contract.clause    条款（保密/知识产权/付款/交付/转让）
contract.obligation 义务（谁、做什么、什么时候）
contract.right     权利（转让/审计/终止，是否允许、是否需通知）
```

**需要澄清的一点**：我上一版把“术语表、指标口径”叫语义层，这是数据平台语境里的 semantic layer（dbt、Snowflake 语义视图那一类），不是 P 社 Ontology 的语义层。P 社的语义层就是对象/属性/链接。

所以我们的 `meta.term` / `meta.metric` 应该叫“数据语义补充”，放在语义层旁边，不占语义层的名字。

---

## 2. 动能层：Action Type 与 Function

官方定义：用 **action types** 和 **functions** 定义组织的动能。

- Action Type：受控的写操作，带表单、校验、权限、审计；
- Function：任意复杂度的业务逻辑，可以被 Action、Agent、应用调用。

我们做了什么：

- 26 个状态机，每个迁移声明源状态、目标状态、处理器；
- 18 个 Action，带参数、前置状态、审计；
- 所有写操作走 `service.apply_transition` / `apply_action`，没有第二条写路径。

“名词与动词”那句在这里最贴切：对象是名词，Action 是动词，缺动词的本体只能看不能动。

---

## 3. 动态层：安全、仿真、决策捕获

官方在 overview 里写的是 `dynamic security`；在 why-ontology 里展开成三件事：

1. **安全是动态计算的**：行级、列级、marking、purpose，运行时对每次交互算，人和 Agent 同一套。
2. **仿真以场景承载**：模拟结果放进 sandbox 场景，确认后才写回。
3. **决策被捕获**：什么时候、基于哪版数据、通过哪个应用做的决定，形成 decision lineage。

我们做了什么：

- 审计：每次动作记 `action:xxx`，有操作人、参数、结果；
- 演示沙箱：`/demo` 复制一份库，所有写入只落副本——这算“场景”的雏形；
- 决策追溯：finding 能回到规则与对象。

我们没做什么：

- 行级/列级权限（现在只有模块级）；
- 真正的仿真引擎（只有演示副本，不是可比较的多方案模拟）；
- decision lineage 的完整链路。

所以动态层是我们最薄的一层。

---

## 4. Agent 层：AIP，不属于 Ontology

Palantir 的 Agent SDK 文档写得很清楚：

> “A tool has a name, description, and argument schema... the SDK runs its execute function.”

[Agent SDK](https://www.palantir.com/docs/foundry/agent-sdk/customize-agent/)

Agent 通过工具“请求信息或执行动作”，而工具受同一套安全策略约束。它在本体之上，不在本体之内。

我们做了什么：

- 7 个工具：列实体、描述实体、搜对象、取对象、库存平衡、列动作、执行动作；
- MCP server、聊天、工具台共用同一份注册表；
- 模型没有 SQL 通道，只能走工具→Action。

这层对应的是 AIP/OSDK，不是 Ontology 的一层。上一版把它并进“五层”，是概念上的越界。

---

## 5. 四要素怎么穿过三层

| 要素 | 在语义层 | 在动能层 | 在动态层 | 我们的实现 |
|---|---|---|---|---|
| Data | 对象、属性、链接 | Action 的输入输出 | 决策数据、lineage | 对象 + 种子 + 术语 |
| Logic | 约束、派生规则 | Function、handler | 仿真、优化 | 规则引擎、handler |
| Action | —— | Action Type | 场景提交、写回 | 18 个 Action |
| Security | 对象级权限 | Action 级权限 | 运行时动态策略 | 只有审计 |

这张表比“五层”好用：它说明安全不是一层，而是穿过每一层。

---

## 6. 用合同走一遍

**语义层**：合同、条款、义务、权利四类对象，条款有类型，义务有日期和前置，权利有开关。

**逻辑**：三条规则——

```
保密条款 + 知识产权再许可条款        → 条款冲突
付款义务日 < 交付义务日              → 时间线倒置
transfer.allowed 且无需通知          → 可不通知转让
```

**动能**：`contract.review` 这个 Action 跑三条规则，把命中写成 finding。

**动态**：finding 有状态、可关闭、有审计；但没有行级权限，也没有多方案仿真。

**Agent**：模型调 `run_action` 执行 `review`，再读 findings 解释给人听。

一条链走完，五件事各就各位：名词、动词、逻辑、边界、使用者。

---

## 7. 我们和 P 社的差距，按层列

| 层 | P 社 | 我们 | 差距 |
|---|---|---|---|
| 语义 | 连接器映射 SAP/MES/CRM，几百个源 | 自己生成 schema | 没有棕地集成 |
| 动能 | Action Type 带权限、校验、写回 | 简化版 Action | 没有写回源系统 |
| 动态 | 行级/列级动态权限、仿真、lineage | 审计 + 演示副本 | 权限与仿真基本空白 |
| 逻辑 | Functions、ML、优化器 | 规则引擎 + handler | 没有模型与优化 |
| Agent | AIP/OSDK，同一套安全 | MCP + 聊天 | 工具少，无权限约束 |

结论没变：我们证明“分层成立”，没证明“工程厚度”。

---

## 8. 自测清单（按官方词汇）

拿到任何一个“本体平台”，问五个问题：

1. **语义**：对象、属性、链接能不能查？关系是不是一等公民？
2. **动能**：Action 是不是唯一写路径？有没有校验、权限、审计？
3. **动态**：权限是不是运行时算的？能不能做多方案仿真？决策能不能追溯？
4. **逻辑**：函数/规则能不能组合、能不能复现？
5. **Agent**：工具有没有 schema？是不是受同一套权限约束？

注意第 3 条：很多平台能答 1、2、5，答不了 3。动态层是分水岭。

---

## 9. 一句话

**本体是名词加动词，逻辑是判断，安全是边界，Agent 是使用者。**

别自创层数。用 P 社的词讲话，别人才知道你在讲哪一层。

---

## 附：自己跑

```powershell
cd E:\development\ontology-lab\apps\erp
uv sync
uv run python -m erp.seed --reset
uv run uvicorn erp.main:app --host 127.0.0.1 --port 8710
```

- 对象：`/ontology`
- 语义补充（术语/指标）：`/semantics`
- 推理：`/reasoning`
- 合同：`/contracts`
- Agent：`/chat`、MCP

截图：[语义层](../img/semantics.png) · [推理机](../img/reasoning.png) · [合同体检](../img/contract.png)。
