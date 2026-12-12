# 六个开源本体项目精读复盘

> 方法：6 个子智能体各精读一个仓库（只读、不改代码），我逐条抽查关键结论。
> 仓库克隆在 `refs/`（已 gitignore），本文只记录判断，不搬运代码。
> 结论是个人判断，不构成对项目的评价或采购建议。

---

## 0. 一句话

**六个项目里，只有两个真正写了 Action 写路径，三个是骨架或愿景，一个是纯前端建模器。** 和商业侧一样：语义多、动能少。

---

## 1. 逐个项目

| 项目 | 实际范围 | 值得学 | 硬伤 |
|---|---|---|---|
| **operational-ontology** | 1.6k 行 TS，4 张表，7 个 Action，内存 SQLite | preflight 用真写入 + 回滚；审计表只插不改；逐字段 ownership | 无 RBAC、无幂等、无持久化、单写者 |
| **foundry-ontology-open** | 90KB Python，8 模块 | 声明期 `validate_ontology()`；OWL/SHACL 导出；MCP 7 工具 | governance 只在 tests 里引用；权限不传即放行；规则用 `eval` |
| **OpenFoundry** | 36.6k 行 Rust，21 服务 | action 的 plan/preview 两段式；axum + sqlx 结构 | 1057 个文件里 322 个是 0 字节；无测试、无审计、权限字段不查 |
| **openplanter** | 一个能跑的 coding agent + 一份愿景文档 | `action.executed` 事件；证据链分级 + 可重放日志 | 本体平台代码量为零；三种身份自述不一致 |
| **ontology-builder** | 6.6k 行 React，40 对象 demo | 画布拖线即建关系；属性编辑器；判别联合的规则配置 | 无后端、无执行、无实例；0 处 `fetch` |
| **fuyuxiang-ontology** | 35k 行后端 + 32k 前端，277 测试 | 模拟/确认 + pending action；版本快照；写完回读 | `preconditions_json` 是死字段；`POST /objects` 绕过 Action |

我抽查过的关键事实：

- OpenFoundry 0 字节文件：**322 个**（确认）。
- foundry-ontology-open 的 `governance`：只在 `tests/` 出现（确认）。
- ontology-builder 的 `fetch(`：**0 处**（确认）。
- fuyuxiang 的 `models/action.py`：**没有 precondition 列**（确认）。
- openplanter 的 `agent/*.py`：`ontology` 命中 **0 次**（确认）。
- operational-ontology 的 `#preflight` 与 `Rollback`：在 `core.ts` 第 733、356 行（确认）。

---

## 2. 五个可复用的模式

### 2.1 preflight = 真执行 + 回滚

operational-ontology 的做法：dry-run 不写第二套校验，而是在事务里跑**同一套** `#applyEdits`，跑完抛 `Rollback` 回滚。

好处：校验器与真实写入永远不会漂移。我们的 `apply_action` 现在是“先校验参数、再执行 handler”，两段逻辑天然会分叉。

### 2.2 plan / execute 两段式

OpenFoundry 的 `plan_action` 与 `plan_preview` 共用同一个 planner，预览返回“将要发生的 before/after diff”。

这比“返回一句成功”有用得多：调用方（人或 Agent）可以先看 diff 再决定。

### 2.3 `action.executed` 当一等事件

openplanter 的愿景里，`action.executed` 同时供审计、索引、webhook、Agent 触发使用。

fuyuxiang 已经有 `action_executions` 幂等台账。我们只有 `audit` 文本，没有结构化事件。

### 2.4 声明期校验

foundry-ontology-open 的 `validate_ontology()` 在加载时检查引用完整性，CLI 复用同一函数。

我们的 `registry.validate()` 还停留在“有状态实体必须有 status”这一层；引用目标、枚举值、迁移源状态、Action 参数类型，都要到建表或点按钮才炸。

### 2.5 模拟 / 确认 / pending

fuyuxiang 的做法：Agent 默认 `simulation`；确认模式下写 `AgentPendingAction`（10 分钟过期、绑 `config_hash`），由登录用户确认后才真正执行。

对不可逆动作（过账、扣库存、开发票），这比“直接执行 + 事后审计”稳。

---

## 3. 三个反模式

1. **骨架平台**：目录完整、架构图漂亮，但 30% 文件是空的，0 个测试。OpenFoundry 是典型。
2. **假权限**：权限字段存了但不查；不传角色就放行。foundry-ontology-open 的 `executed_by_roles` 就是这样。
3. **死字段/死配置**：`preconditions_json` 有 schema 没有列；`governance` 包只在测试里被 import；`ActionRule` 有 `delete_link` 类型却没有添加入口。

这三样比“功能少”更危险，因为它们让评审者以为能力存在。

---

## 4. 对 ontology-lab 的改造清单

### P0（先做这三件）

1. **`apply_action` 加 dry-run**
   - 在 `session.begin_nested()`（SAVEPOINT）里跑完整 handler，拿到 before/after，再 `rollback()`；
   - 新增 `POST /api/actions/{entity}/{id}/{action}:validate`，返回 diff；
   - 通过后才 commit。

2. **`action_executed` 事件表**
   - 字段：actor、entity、object_id、action、params、before/after、handler_version、request_id、idempotency_key、status、error；
   - `unique(request_id)` 做幂等；
   - 审计、索引、webhook、Agent 触发共用这一个流。

3. **补齐 `registry.validate()`**
   - ref 目标实体存在；
   - enum 名存在；
   - transition 的 sources/target 状态存在；
   - action 的 handler 已注册；
   - ActionParam 的 enum/ref 合法。

### P1

4. **字段级 ownership + overlay 表**：仿 operational-ontology，按 `(entity, pk, patch JSON)` 存本体自有字段，seed 重放时合并。
5. **不可逆动作加 pending 确认**：参数快照 + config_hash + 过期时间，确认后才执行。
6. **规则版本化**：`meta.rule` 加 version/status/effective_from；finding 记录 rule_version，历史结论可复现。

### P2

7. **把 `/demo` 升级成 what-if**：现有 SQLite 副本天然是沙箱，跑 Action 出 diff，正好补仿真。
8. **OWL/SHACL 导出 + round-trip 测试**：导出后 `Graph.parse` + pyshacl 断言语义等价。

---

## 5. 结论

我们这套项目的“动能层”其实已经比多数开源项目完整：有状态机、有 Action、有审计、有 Agent 工具面。

缺的不是概念，是三个工程件：**preflight、结构化事件、声明期校验**。这三件做完，才配得上“运行时”三个字。

---

## 附录：仓库

`refs/` 下：operational-ontology、foundry-ontology-open、OpenFoundry、openplanter、ontology-builder、fuyuxiang-ontology。
均为公开仓库的浅克隆，仅用于阅读，不随本仓库分发。
