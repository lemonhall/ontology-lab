# 从一条销售订单出发：我第一次真正理解“本体论”

> 状态：草稿 v1，写于 2026-12-11。
> 用途：公众号初稿 + 项目复盘底稿。代码引用均来自本仓库 `ontology-lab/apps/erp`，可对照阅读。
> 说明：文中数字与截图会随项目演进变化，发表前请重新核对。

---

## 0. 缘起

我想做一个关于本体论的实验。但实验需要一块地基：一个传统制造业企业的 IT 基础设施。于是我先把地基造了出来——一个实验性质的 ERP。

要求很明确：正统 ERP 的模块都要有，采购、销售、库存、生产、质量、设备、财务、人力、审批，一个不能少；但每个模块都只做到“说得清”，不往深里做。

造完之后，我发现自己意外地补上了一课：**我第一次真正理解了“本体优先”是什么意思**，也第一次看清了它和 MVC、和充血模型、和 Palantir 那套东西的关系。

这篇笔记就是这一课的记录。它不是教程，是一次复盘。

---

## 1. 我原来理解的 MVC

写业务系统，我熟悉的是这个套路：

```python
@app.post("/orders/{id}/confirm")
def confirm_order(id):
    order = db.get(Order, id)
    if order.status != "draft":
        raise HTTPException(400, "当前状态不允许确认")
    order.total = sum(l.qty * l.price for l in order.lines)
    if credit_exceeded(order):
        raise HTTPException(400, "超出信用额度")
    order.status = "confirmed"
    db.commit()
    return redirect(f"/orders/{id}")
```

很清楚，也很顺手。但这段代码里其实混了四件事：

1. 路由（这个 URL 干什么）
2. 状态规则（只有草稿能确认）
3. 业务逻辑（重算金额、查信用额度）
4. 状态变更（改成已确认）

四件事写在一起，只有读代码的人知道规则是什么。换一个模块，同样的四件事再写一遍。

---

## 2. 换一种写法：声明 + 通用解释器

这个 ERP 里，同一件事被拆成了五段。

**第一段，声明“什么时候允许、干完变什么”**（`onto/modules/sales.py`）：

```python
Transition("confirm", "确认订单", "confirmed", ("draft",),
           handler="sales.order_confirm", primary=True,
           confirm="确认后订单将进入可发货状态，是否继续？")
```

翻译成人话：事件叫 `confirm`，按钮文字是“确认订单”，只有 `draft` 状态能做，做完变 `confirmed`，具体活交给名为 `sales.order_confirm` 的函数。

这里没有业务逻辑，只有一条数据，回答四个问题：叫什么、何时允许、变成什么、谁干活。

**第二段，按钮从哪来**（通用模板）：

```jinja
{% for t in transitions %}
<form method="post" action="/m/{{ entity.key }}/{{ row.id }}/t/{{ t.event }}">
  <button class="btn {{ 'btn-primary' if t.primary }}">{{ t.label }}</button>
</form>
{% endfor %}
```

模板不知道什么是“订单”。它只是把当前状态下可用的动作循环一遍。草稿订单显示“确认订单 / 取消订单”，已开票订单显示“关闭订单”——同一份模板，不同数据。

**第三段，一个路由服务所有实体**：

```python
@router.post("/m/{key}/{ident}/t/{event}")
def entity_transition(request, key, ident, event, ...):
    service.apply_transition(session, key, ident, event, actor)
```

`key` 是实体，`ident` 是单据 id，`event` 是动作。这个路由不认订单，它认参数。

**第四段，调度器**：

```python
def apply_transition(session, key, ident, event, actor):
    entity = REGISTRY.get(key)                    # 取出声明
    row = repo.get_or_raise(session, key, ident)  # 取出这行数据
    current = getattr(row, "status", None)
    match = next(t for t in entity.transitions
                 if t.event == event and current in t.sources)  # 查表
    if match is None:
        raise OperationError("当前状态不允许该操作")
    fn = HANDLERS.get(match.handler)              # 按名字找函数
    fn(ctx)                                       # 干活
    row.status = match.to                         # 改状态
    write_audit(...)                              # 记审计
```

查声明 → 找函数 → 改状态 → 记账。本体论在这个项目里的机械部分，就是这四步。

**第五段，业务逻辑还在，只是换了挂法**：

```python
@handler("sales.order_confirm")
def order_confirm(ctx):
    order = ctx.row
    recalc_order(ctx.session, order)
    customer = ctx.get("mdm.customer", order.customer_id)
    if customer.credit_limit > 0:
        used = _open_ar(...)
        if used + order.total_amount > customer.credit_limit:
            raise OperationError("超出客户信用额度……")
```

这段和我 MVC 里写的那段几乎一模一样。它还是普通 Python 函数，还是 `if` 和 `raise`。唯一的差别是：它不挂在 URL 上，而是被一个名字注册进字典，等调度器来取。

---

## 3. 点一下“确认订单”，机器里发生了什么

```
浏览器 POST /m/sales.order/<id>/t/confirm
  └─ 通用路由接住（只看到 key/ident/event）
      └─ 调度器取出 sales.order 的声明，找到 event=confirm 的 Transition
          ├─ 当前 status=draft 在允许列表里 → 放行
          ├─ 按 handler 名字查出函数
          ├─ 执行：重算金额 → 查信用额度（超了抛错，整笔回滚）
          ├─ status = confirmed
          └─ 写审计：transition:confirm {from: draft, to: confirmed}
  └─ 跳回详情页，页面重新渲染
      └─ 这次可用动作只剩“关闭订单 / 取消订单”
```

整个过程其实有**三道闸门**，不是一道：

1. **状态机**：现在这个状态能不能做这件事——管“时机”。
2. **字段校验与约束**：数据本身合不合法（必填、枚举、唯一、`qty > 0`）——管“形状”。
3. **handler 里的业务判断**：业务上准不准（信用额度、库存、借贷平衡）——管“事实”。

状态机挡不住“信用额度超了”，那是第三道的事。第三道也不该管“草稿能不能发货”，那是第一道的事。

---

## 4. 它其实不是充血模型

我一开始以为这是“富血模型”（充血模型）。仔细看才发现不是。

| 风格 | 行为放哪 | 典型样子 |
|---|---|---|
| 贫血 MVC / CRUD | Service 层 | `OrderService.confirm(order)` |
| 充血模型（DDD） | 实体自己的方法 | `order.confirm()` |
| 这个项目 | 声明 + 通用解释器 | 实体没有方法，行为写在元数据里 |

`sales.order` 对应的 Python 类里一个方法都没有，它是运行时动态造出来的空壳。但它的“料”在别处：

- `required / unique / constraints=("qty > 0",)` → 校验行为
- `formula="qty * unit_price"` → 计算行为（金额甚至不建列，读的时候现算）
- `states + transitions` → 状态机行为
- `handler="..."` → 跨单据过账行为

所以更准确的说法是：**贫血的实体 + 一个会读声明的解释器**。行为没有消失，而是从代码搬到了数据里。

它也不属于 MVC 的讨论范围。MVC 关心一次请求内部怎么分工；这里控制器、视图、模型都是通用的，真正的差异被抬到了更高一层：**schema 本身**。

它更像这几样东西的亲戚：元数据驱动、低代码平台内核、Odoo 的 model + XML view、Frappe/ERPNext 的 DocType。

---

## 5. 这条线索的历史

这套东西不是新发明，只是每隔十几年被重新发明一次。

- **1970 / 1976**：Codd 的关系模型、Chen 的 ER 模型，把“实体—属性—关系”变成正式记号。
- **1980s–90s**：数据字典与 CASE 工具，从模型生成建表 SQL 和表单。生成完就脱钩。
- **2001**：OMG 的 MDA，提出“模型是一等公民，代码是模型的变换结果”。理念对，工具链太重。
- **2004 前后**：Rails 的 migration、Django 的 models，把表结构写进代码库。关键转折。
- **2006 前后**：Salesforce 的 Force.com、Odoo（当年的 TinyERP），把“声明一个模型，表单/列表/API 自动生成”做成产品。
- **2003**：Evans 的 DDD 与 Fowler 的“贫血模型”批评，定下了后来的坐标。
- **2004**：OWL 让“本体”成为可推理的正式格式。
- **2010s**：低代码，以及国内的用友 BOS、金蝶苍穹——同一招，卖给业务人员。

规律很清楚：**只要实体数量一多，“每个实体手写一套 controller + 一套页面”的成本就压过来，人们就会想起数据字典。** 这次它叫 DocType，叫模型，叫本体。

---

## 6. 优缺点，诚实版

**优点**

| 优点 | 具体表现 |
|---|---|
| 一致性 | 60 个实体的校验、审计、编号、权限只有一份实现 |
| 边际成本低 | 加一个模块 = 写一个声明文件，页面和 API 自动出现 |
| 可发现 | 模型是数据，能导出、能给 agent 读、能生成文档和测试 |
| 约束集中 | `qty > 0` 写一次，所有入口生效 |
| 适合人少活多 | 一个人能维护一个“像样”的 ERP |

**缺点**

| 缺点 | 具体表现 |
|---|---|
| 表达力有天花板 | 信用额度、三单匹配这类规则还是掉回命令式代码 |
| 间接层多 | 排错要从通用引擎追到 handler，新人上手慢 |
| 迁移痛苦 | 改结构就重建库，没有 Alembic |
| 通用 UI 有上限 | 主从表批量录入、键盘流、复杂交互做不动 |
| 没有编译期类型 | 动态生成的类运行时才有，测试就是类型系统 |
| 性能一般 | 引用标签逐条查（N+1），复杂查询要手写 SQL |
| 容易“模型膨胀” | 加实体太容易，语义债积累得也快 |
| 并发弱 | 单写者、没有乐观锁版本列 |

**什么时候适合**：实体多、形状相似、以 CRUD 和单据流为主、对“模型可读”有要求——ERP、CRM、后台系统、实验平台。

**什么时候不适合**：实体少但行为极深（编译器、交易撮合）、强实时、复杂交互界面、高并发写入。

---

## 7. 前 AI 时代的本体论，和 Palantir 的本体论

本体论不是新词。语义网、知识图谱、企业架构（TOGAF/ArchiMate）、流程工业的 ISO 15926，都在这条线上。它们大多停在“描述世界”：把概念、属性、关系写清楚，供人查询或供推理机使用。

Palantir 的东西是同一族，但多了一层：**它不只描述世界，还规定怎么改世界**。

它官方把 Ontology 分成三层：

| 层 | 内容 | 回答的问题 |
|---|---|---|
| 语义 | Object Type、Property、Link Type | 这是什么 |
| 动能 | Action Type、Function | 可以做什么 |
| 动态 | 权限、实时同步、变更影响 | 谁在什么时候能做 |

和我们的模型几乎一一对应：

| 我们 | Palantir |
|---|---|
| Entity | Object Type |
| Field | Property |
| `ref` 外键 | Link Type（支持基数，边上可带属性） |
| Transition + 状态机 | Action Type（更宽：任何受控写操作） |
| handler 函数 | Function |
| 自动生成的表单/列表 | Workshop 应用 + OSDK |
| 模块级权限 | 对象级、属性级、行级权限 |

### 7.1 真正的差别：绿地与棕地

这是视频里通常不讲的一条。

**绿地**：一块没开发过的空地，从零建。**棕地**：曾经开发过、可能被污染的地，先治理再建。美国 1990 年代 EPA 有个 Brownfields Program，专门处理废弃工业用地，这个词因此进入公共政策。制造业也用：绿地工厂是新建厂，棕地工厂是老厂改造。

放到软件里：

- 我们是**绿地**：数据库是我们建的，声明生成表。
- Palantir 的客户是**棕地**：企业已经有 SAP、Salesforce、MES、传感器，Ontology 不生成这些系统，而是映射过去；Action 执行完还要回写源系统。

所以它卖的不是“建模工具”，是“把一堆异构系统缝成一个可操作语义层”的能力。概念薄，工程厚。

### 7.2 气隙与 Apollo

**气隙（air gap）**：两个网络之间物理上没有连接，中间只隔空气。起源是冷战时期的军事与情报网络隔离。后来核设施、工业控制、支付清算也这么干。特点是：没有互联网、没有包仓库、没有 SaaS 的 CI/CD，更新靠人搬介质。2010 年 Stuxnet 之后，大家又学到一个教训：气隙挡得住网络攻击，挡不住 U 盘。

**Apollo** 是 Palantir 的持续交付平台。来历很具体：要给跑在机密网络里的客户持续升级软件，那些环境不能上网、不能连中心，还分散在几千个地方。人工升级不现实，于是自建一套能在任意环境（云、本地、边缘、气隙）里自动发布、灰度、回滚、管配置的系统。2017–2018 年前后对外公开，后来独立成产品线。

类比：一个能进气隙的 Kubernetes + ArgoCD + 配置管理。

本体管“企业世界的模型”，Apollo 管“把模型和跑它的软件可靠地送到任何地方”。一个管语义，一个管交付。

### 7.3 AI 时代它加了什么

三样，都跟“让模型安全地动手”有关：

1. **Action 成为唯一写路径**。模型可以读对象、读关系、提建议，但改状态必须走 Action，而 Action 自带校验、权限、审计。这是给 LLM 的白名单 + 强类型 + 沙箱。
2. **OSDK**：从本体生成类型化 SDK，agent 代码里对象和动作是编译期有类型的。
3. **AIP Logic / Agent Studio**：把“检索对象 → 模型推理 → 调用函数 → 提交动作”编排成流程，人在环审批是流程的一部分。

一句话：**本体从“给人看的语义层”，变成了“给 agent 用的工具清单 + 权限边界”。**

### 7.4 我们缺什么

- **多态**：Interface（跨对象类型的通用契约）。我们的 `(ref_type, ref_id)` 只是穷人的替代品。
- **关系带属性**：Link 上能挂“入职日期”这种边属性，我们的外键是裸的。
- **多数据源映射与回写**：我们只有自己的库。
- **行级/属性级权限**：我们只到模块级。
- **血缘**：改一个字段，能查出哪些下游报表和应用会坏。
- **版本化与协作**：本体分支、提案、合并。

---

## 8. 我的改造方案

按“价值 / 工作量”排序，每条都对应代码里的具体位置：

| # | 升级 | 现在 | 改成 | 工作量 |
|---|---|---|---|---|
| A | Action 层 | Transition 只能改状态 | 声明式 Action：参数、前置条件、副作用、权限；可发现可调用 | 中 |
| B | MCP 工具面 | 只有 REST | 把“查对象 / 读关系 / 列动作 / 执行动作”包成 MCP server | 小 |
| C | OSDK | 手写 HTTP | 从 `/ontology.json` 生成类型化客户端 | 中 |
| D | 对象/属性/行级权限 | 只到模块级 | Policy 声明：角色 × 实体 × 条件 | 中大 |
| E | 血缘 | 无 | 记录派生态/报表/接口引用了哪些字段 | 中 |
| F | Interface | `ref_type/ref_id` | 显式 DocumentLink + Interface 声明 | 大 |
| G | 回写 / 多源 | 只有本地库 | 模拟外部 REST 源，Object 映射，Action 回写 | 大 |

先做 **A + B**。理由：这两条正好对应 Palantir 在 AI 时代讲的那句话——Action 是唯一写路径，本体是 agent 的工具清单。做完之后可以直接演示：

> 一个 LLM 通过 MCP 查到“SO-2026-0005 是已开票”，发现可用动作只有“关闭订单”，调用后被状态机放行，凭证和审计自动落库。

这比导出一份 Turtle 文件更能说明问题。C 紧跟着做，因为它从同一份 `/ontology.json` 生成，几乎白送。

---

## 9. 一点感想

回头看不难发现：这套方法论的价值不在“新”，而在**把知识从代码里搬到数据里**。

- “只有草稿能确认”原来是 `if`，现在是 `sources=("draft",)`；
- “金额等于数量乘单价”原来是模板里的一行计算，现在是 `formula`；
- “库存等于流水之和”原来是没人敢动的汇总字段，现在是一条查询。

搬完之后，机器能读它了。能读，就能查、能导出、能给 agent 用、能验证。这大概就是“本体论”在工程上最朴素的意思：**不是画一张图，而是让系统知道自己在管理世界的哪一部分。**

实验还没结束。下一步是让这台 ERP 能被一个 agent 安全地操作——不是给它数据库权限，而是给它一份动作清单。

> 后记（写完当天）：A 层（Action）已经落地——`Entity.actions` 声明、`/api/actions/*` 发现与执行接口、详情页「其他操作」面板。见 `docs/ontology.md` 第 8 节。

---

## 附：项目现状

- 11 个模块、60 个实体、513 个字段、104 条引用关系、20 个状态机
- 完整单据链：报价→订单→发货→开票→收款；请购→采购→收货→三单匹配→付款；生产下达→领料→完工
- 复式记账，任何时点 `Σ借 = Σ贷`
- 37 项测试
- 本体导出：`/ontology.json`、`/ontology.ttl`

---

## 自我回顾清单（半年后再看）

1. 我还会觉得“声明 + 解释器”比 MVC 更值得写吗？在什么规模下会反悔？
2. A+B 做完之后，agent 真的能安全地操作这套系统吗？它会在哪里犯错？
3. 如果企业是棕地（已有 SAP），这套东西还能剩下多少价值？
4. “本体论”这个词，我是在用它描述技术，还是在用它做修辞？
5. 下一个实验，应该验证什么？
