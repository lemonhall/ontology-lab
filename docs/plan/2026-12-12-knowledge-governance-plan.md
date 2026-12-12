# 知识治理补课计划：证据、时间、Owner、候选区

> 依据：润和软件《本体：让 AI 真正读懂业务》白皮书（2026，徐立扬）。
> 本文只列差距与做法，不重复白皮书的论证。
> 引用页码为 PDF 页码（正文页码见页脚）。

---

## 0. 差距从哪来

白皮书里有四处，正好对应我们现在的四个空白：

| 缺口 | 白皮书的说法 | 出处 |
|---|---|---|
| 证据链 | 七类内容里专列“证据”；规则登记要写“证据要求”；评价指标含“证据链完整率” | P12、P24、P34 |
| 时间有效性 | 定义、关系、规则至少区分“有效时间”和“记录时间”；历史任务用当时的规则 | P14、P24、P26 |
| 概念 Owner | 规则登记必须有 Owner；"概念没有主人"列为十个误区之一 | P24、P36 |
| 候选/认证区 | 候选区、认证区、任务临时区分开；自动化的产物只是候选 | P26、P36 |

我们现在的状态：

- finding 只有规则和对象，没有“依据哪条原文”；
- 规则有 `effective_from`，但没有 `effective_to`，也没有 as-of 查询；
- 术语有 `owner` 字符串，但不是真实用户，也没有状态；
- 规则一建就是“已发布”，没有候选区，`run` 不检查状态。

---

## 1. 目标（本轮）

1. **证据链**：finding 能挂证据行，证据指向具体来源（合同条款、发票、收货单），带定位与摘录。
2. **时间有效性**：规则有生效区间；`run` 只跑“已发布且在有效期内”的规则；支持 `as_of` 查看历史。
3. **Owner**：术语和规则挂真实用户；页面上能看到谁负责。
4. **候选/认证区**：规则/术语有 `draft / published / retired`；草稿不能被执行。

---

## 2. 设计

### 2.1 证据

新增 `meta.evidence`：

| 字段 | 含义 |
|---|---|
| subject_type / subject_id | 证据支持谁（finding / term / rule） |
| source_type / source_id | 来源类型与主键（contract.clause、sales.invoice…） |
| locator | 定位（"第 2 条"、"发票号 SI-…"） |
| excerpt | 原文摘录 |
| confidence | 置信度 0-100 |

合同规则命中时，`evaluate()` 顺带返回条款证据；`run_rule` 写 finding 时一并写 evidence。

### 2.2 时间

- `meta.rule` 增加 `effective_to`；
- `meta.term` 增加 `effective_from / effective_to`；
- `run_rule` 校验：`status == published` 且 `effective_from <= today <= effective_to`；
- `/reasoning?as_of=YYYY-MM-DD` 只显示该日期有效的规则。

### 2.3 Owner

- `meta.term` 增加 `owner_id`（ref auth.user），保留 `owner` 字符串做展示兼容；
- `meta.rule` 已有 severity/enabled，增加 `owner_id`；
- 种子把 Owner 指到 admin。

### 2.4 候选/认证

- `meta.term` 增加 `status`（复用 `rule_status`）；
- `run_rule` 拒绝 draft/retired；
- 页面显示状态徽章；"运行全部"只跑 published。

---

## 3. 实施顺序

### P0（本轮）

1. 实体与迁移：`meta.evidence`、rule/term 新字段。
2. `reason.evaluate` 返回证据；`run_rule` 写证据。
3. `run_rule` 状态与有效期校验。
4. `/reasoning` 支持 `as_of`；`/semantics` 显示 owner/status。
5. 测试：证据落库、草稿拒绝、过期拒绝、as-of 过滤。

### P1（下一轮）

- 术语/规则的变更申请与审批（复用 `wf.approval`）；
- 证据在页面上的查看与人工补录；
- 业务对象（合同、发票）的双时间字段。

### P2

- 评价指标：证据覆盖率、规则冲突数、finding 关闭率；
- 任务临时区：Agent 的临时推断不写正式 finding。

---

## 4. 验收标准

- 合同体检产生的 3 条 finding，每条至少 1 条 evidence，含条款号与摘录；
- 状态为 draft 的规则调用 `run` 返回 400；
- `effective_from` 在未来的规则不被执行；
- `/reasoning?as_of=2026-01-01` 不显示 2026-12 才生效的规则；
- 全部测试通过（当前 104 项，本轮预计 +4）。

---

## 5. 实施记录（2026-12-12）

已落地：

- `meta.evidence`（7 字段）+ 合同规则自动挂证据（条款/义务/权利）；
- `meta.rule.effective_to`、`meta.term.effective_from/to`；
- `run` 校验 `status=published` 与有效期；
- `/reasoning?as_of=` 过滤；
- 术语/规则 `owner_id`、术语 `status`；
- 测试 `tests/test_governance.py` 4 项。

## 6. 风险

- 证据只对合同规则做了自动挂载，其他规则暂时为空；这是有意的，先证明链路；
- `as_of` 只作用于规则，不作用于业务对象；业务对象的双时间留到 P1；
- Owner 只做展示与责任归属，不做审批流；审批留到 P1。
