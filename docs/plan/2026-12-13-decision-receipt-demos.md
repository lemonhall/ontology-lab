# 决策、回执与演示升级计划

> 2026-12-13。目标：把“能跑的本体”升级成“能解释一次决策”的本体。
> 原则：每个演示以“事件 → 判断 → 动作 → 回执 → KPI”收尾；图必须带真实数字。

---

## 1. 决策与回执层

### meta.decision

| 字段 | 含义 |
|---|---|
| number | 决策编号（DC-） |
| subject_type / subject_id | 对谁做的决定 |
| kind | assess / approve / execute / reject |
| rule_id | 依据哪条规则 |
| evidence | 依据哪些证据（逗号分隔证据 id 或条款号） |
| action_key | 执行了哪个 Action |
| actor / approver | 谁提议、谁批准 |
| status | proposed / approved / rejected / executed |
| decided_at | 决策时间 |
| note | 说明 |

### meta.receipt

| 字段 | 含义 |
|---|---|
| action | 动作（如 expedite / contain） |
| entity_key / object_id | 作用对象 |
| external_ref | 外部单号（演示里用生成号） |
| status | pending / confirmed / failed |
| received_at | 回执时间 |
| note | 说明 |

### 接入点

- `service.apply_action` 成功后写一条 decision（kind=execute）；
- 需要外部回执的动作（expedite、contain、review、publish）由 handler 写 receipt；
- preflight 不写 decision/receipt。

---

## 2. 十个演示统一收尾

在演示页顶部（数据图下方）加一条“结果条”：

- 左：本次产生的回执（动作、外部单号、状态）；
- 右：KPI（缺口、影响客户数、证据数、耗时等）。

由 `demo_outcomes.py` 按场景计算，不写死。

---

## 3. 跨模块主线演示

新增 `/demo/spine`，7 步：

1. 客户下单
2. 订单确认
3. 发货
4. 开票
5. 收款
6. 凭证
7. 决策与回执汇总

主线对象：同一客户、同一订单，贯穿销售、库存、财务。

---

## 4. 合同：Agent 提议 + 人批准

合同演示从 5 步扩到 6 步：

- 第 5 步：规则体检（已有）
- 第 6 步：Agent 提议“拒绝该条款”，生成 decision（proposed）→ 人批准（approved/executed）→ 回执

页面上显示提议、依据、批准人。

---

## 验收

- `meta.decision` / `meta.receipt` 可查，有测试；
- 10 个演示末步显示回执 + KPI；
- `/demo/spine` 可完整播放；
- 合同第 6 步能批准并写 decision；
- 全部测试通过，文档更新，提交推送。


## 实施记录

- 决策/回执实体与自动记录已落地；
- 十个演示加 outcome 条（回执 + KPI）；
- `/demo/spine` 上线；
- 合同第 6 步 Agent 提议 + 人批准（demo 会话内保存）；
- 测试 `test_decision.py`。
