# 给 MVC 小白讲清楚：这次到底改了什么，值在哪

> 状态：v1，写于 2026-12-12。
> 这篇假设你只熟悉 MVC：Controller 收请求、Service 写业务、Model 存数据、数据库有事务。
> 不假设你懂本体、懂 Agent、懂 Palantir。

---

## 0. 先说结论

这次不是加功能，是给“写路径”加保险。

原来的系统：能跑，但只有一条大路，路上没有测速、没有行车记录、没有二次确认。
改完之后：**每个动作可以先试跑、执行有结构化记录、重复请求不会做两次、危险动作要人确认、规则有版本。**

一句话：从“能跑”到“敢跑”。

---

## 1. 你熟悉的 MVC，问题在哪

你写一个下单接口，大概是：

```python
@app.post("/orders/{id}/confirm")
def confirm(id):
    order = db.get(Order, id)
    if order.status != "draft":
        raise HTTPException(400, "状态不对")
    order.status = "confirmed"
    db.commit()
```

这段代码有三个隐含假设：

1. 校验和执行是同一套逻辑（其实经常不是，校验在 Controller，执行在 Service，两边会漂移）；
2. 出问题能回滚（数据库事务能，但跨系统的副作用不能）；
3. 出问题能查（日志里有，但日志是文本，不是结构化数据）。

我们这次改的，就是把这三个假设变成真的。

---

## 2. 改动一：preflight，先试跑再真跑

### 它是什么

`service.preflight()` 会：

1. 在一层 `SAVEPOINT`（事务里的小事务）里，调用**真实的** `apply_action`；
2. 拿到执行前后的字段快照，算出 diff；
3. 抛一个回滚，把这一层小事务撤掉；
4. 返回 diff，不落库。

### 为什么不用“第二套校验”

你可能会想：再写一个 `validate_only()` 不就行了？

不行。因为校验逻辑和执行逻辑会漂移：今天校验说可以，明天执行改了规则，校验没改；或者反过来。
试跑用同一套代码，**执行是什么样，试跑就是什么样**。

### MVC 类比

就像你在 SQL 里写：

```sql
BEGIN;
UPDATE orders SET status='confirmed' WHERE id=1;
-- 看一眼结果
ROLLBACK;
```

你看的是真 SQL 的效果，不是另写一条 `SELECT` 猜。

### 怎么用

```bash
curl -X POST http://127.0.0.1:8710/api/actions/mes.downtime/<id>/close/validate
```

返回：

```json
{
  "ok": true,
  "diff": {
    "status": {"before": "open", "after": "closed"},
    "minutes": {"before": 0, "after": 90}
  }
}
```

页面在 `/whatif`，选实体、填对象 id、填动作，点“试跑”。

![What-if](../img/whatif.png)

---

## 3. 改动二：执行事件，不再只有一行文本日志

### 它是什么

新增 `meta.execution` 表。每次 Action 或 Transition 执行，写一条：

- 谁（actor）
- 对哪个实体、哪个对象（entity_key、object_id）
- 做了什么（action、kind）
- 参数（params）
- 执行前、执行后（before、after，JSON）
- 成功还是失败（status、error）
- 处理器版本（handler_version）
- 请求号（request_id）
- 结果（result）

### 为什么不是普通日志

普通日志是给人看的字符串，程序没法拿它做判断。
结构化事件能回答：

- 这个对象上一次被谁改了什么？
- 同一个请求号为什么被执行了两次？
- 这次执行用的是哪版 handler？

### 幂等键：像支付的 request_id

你调支付接口时，会带一个 `request_id`。重复提交同一个 id，支付不会扣两次。

我们的 `meta.execution.request_id` 是唯一索引。同一个 request_id 再来，直接返回上次的结果，并在响应里标 `"replay": true`。

```bash
curl -X POST .../close -d '{"_request_id": "req-1"}'
# 第一次：真正执行
curl -X POST .../close -d '{"_request_id": "req-1"}'
# 第二次：{"replay": true, ...}
```

### handler_version 是什么

把 handler 函数的源码做 SHA1，取前 12 位。
它回答的是：这条记录是哪个版本的代码跑的。以后改了 handler，历史记录不会“看起来一样、其实逻辑变了”。

### MVC 类比

你在 Service 里写 `log.info("confirm order %s", id)`，那是给运维看的。
`meta.execution` 是给程序、审计、Agent 看的一张表。

---

## 4. 改动三：启动时就查声明，不要等点按钮才炸

### 原来的问题

实体声明里写错一个引用目标：

```python
R("customer_id", "客户", "mdm.customr")  # 拼错了
```

原来要到建表、或者点到这个字段时才报错。
现在，加载本体时就报：

```
mdm.order.customer_id: unknown ref target mdm.customr
```

### 还查了什么

- 有状态实体必须有 `status` 字段；
- 迁移的源状态、目标状态必须存在；
- 同一个事件不能声明两次；
- Action 的 handler 必须已注册；
- Action 参数里的 ref/enum 必须存在。

### MVC 类比

这就是“编译期错误”和“运行时 500”的区别。
能提前发现的，不要留到用户点按钮。

---

## 5. 改动四：不可逆动作，先落“待确认”

### 它是什么

`Action` 新增 `requires_confirmation`。打开后：

1. 第一次调用不执行，只写一条 `meta.pending_action`；
2. 返回 `pending_id`、单号、过期时间（10 分钟）；
3. 人确认后，调 `POST /api/actions/pending/{id}/confirm` 才真正执行。

我们已经给“冻结批次”打开了这个开关，因为冻结会影响发货。

### 为什么不是前端弹窗

前端弹窗只能防误点，防不了脚本、Agent、重复请求。
服务端 pending 表能防：参数被冻结、有有效期、确认人留痕。

### MVC 类比

就像订单的“提交审批”：先落草稿，主管点了同意才生效。
区别是，这里的审批对象是一个具体动作，不是整张单。

---

## 6. 改动五：规则有版本，历史结论可复现

### 它是什么

`meta.rule` 加了三个字段：

- `version`：第几版；
- `status`：草稿 / 已发布 / 已停用；
- `effective_from`：从哪天生效。

`meta.finding` 加了 `rule_version`：这条推断是用哪版规则算出来的。

### 为什么重要

法务改了“付款早于交付”的判定口径，历史合同的风险结论不能跟着变。
有了版本，旧 finding 永远能回答：当时用的是哪版规则。

### MVC 类比

你的配置表如果有 `effective_date`，就不会出现“改了配置，去年的报表全变了”。
规则也一样。

---

## 7. 改动六：What-if 页面

`/whatif` 把 preflight 做成了页面：

1. 选实体（比如 `mes.downtime`）；
2. 填对象 id；
3. 填动作（比如 `close`）；
4. 填参数 JSON；
5. 点“试跑”。

下面会显示：

- 可执行 / 会被拒绝；
- 变更字段的 before / after；
- 最近 10 条执行记录。

这是给业务人员和 Agent 用的：先看会发生什么，再决定要不要真做。

---

## 8. 改动七：把本体导出成 SHACL

`/ontology.ttl` 是 OWL 本体，`/ontology.shacl.ttl` 是 SHACL 形状：

- 每个实体一个 `NodeShape`；
- 每个字段一个 `PropertyShape`；
- 必填变 `sh:minCount 1`；
- 枚举变 `sh:in (...)`；
- 引用变 `sh:class`。

### 为什么重要

外部工具（比如数据质量平台、别的三元组库）不需要读你的 Python 代码，读 SHACL 就知道数据长什么样。

### 怎么验证不是“假导出”

测试里用 `rdflib` 把两个 TTL 都解析了一遍。解析不过，测试就红。

---

## 9. 数据录入也走同一个服务

### 原来的问题

表单新建、编辑走的是 `repo.create` / `repo.update`，绕过了执行记录。
也就是说：业务动作有记录，手工改单没有。

### 现在

`crud.py` 改成调 `service.create_object` / `update_object`：

- 新建记 `kind=create`；
- 编辑记 `kind=update`，带 before/after；
- 操作人、参数、时间都进 `meta.execution`。

### 为什么不硬收进 Action

“新建一张草稿单”本来就不是业务动作，它没有前置状态、没有业务规则。
硬套 Action 会造出一堆空壳动作。

现在的划分是：

- **业务动作**（确认、过账、冻结）走 Action，有规则；
- **数据录入**（建草稿、改字段）走 service，有记录、无业务规则。

两者都留痕，区别在“有没有规则”。

### MVC 类比

Controller 里不再直接 `repo.create`，而是调 Service；Service 统一写日志。
你本来就应该这么写。

---

## 10. 行级/字段级权限

### 它是什么

新增 `auth.policy`：

| 字段 | 作用 |
|---|---|
| role_id | 哪个角色 |
| entity_key | 哪个实体 |
| scope | all / own |
| owner_field | own 时按哪个字段比对 |
| hidden_fields | 要隐藏的字段 |

再写一个 `permissions.py`：

- `can_read` / `can_write`：判断这一行能不能看/改；
- `filter_rows`：列表按行过滤；
- `hidden_fields`：详情里把字段摘掉。

### 现在的效果

销售角色（sales02，姓名王强）：

- 销售订单列表：0 条（订单的 salesperson 都是李明）；
- 客户详情：能看，但没有 `credit_limit`。

管理员：全部可见。

### MVC 类比

你以前在 Controller 里写：

```python
if order.owner != current_user.name:
    raise HTTPException(403)
```

现在这段判断被抽成策略数据，不用每个 Controller 写一遍。

### 边界

目前只接在 JSON API 上；网页列表/详情还没接。
这是有意的：先把 Agent 和外部调用的口子守住。

---

## 11. schema 版本与迁移

### 原来的问题

改了实体声明（加一个字段），旧数据库不会自动加列。
只能 `--reset`，数据全丢。

### 现在

`engine/migrate.py` 在 `create_all` 时做三件事：

1. 建缺失的表（SQLAlchemy 本来就会）；
2. 对比模型和真实列，缺列就 `ALTER TABLE ... ADD COLUMN`；
3. 把 schema 指纹写进 `sys_setting.schema_version`。

### 边界

只做加法：

- 加表、加列可以；
- 改类型、删列、重命名不做（SQLite 不支持安全地做）。

这不是 Alembic，但足够让“加字段不用重建库”。

### MVC 类比

你以前改 Model 加字段，要手工写 migration。
现在至少“加字段”这件事自动了；复杂变更还是要人写。

---

## 12. 有一件没做：字段级 ownership / overlay

开源项目 `operational-ontology` 有一个很妙的设计：每个字段声明“归谁所有”（业务系统还是本体），写的时候混写直接拒。

我们**没有做**，原因很实在：

- 我们这套系统没有“外部 system of record”，所有字段都是自己拥有的；
- 现在做 overlay，只能做出一张没人用的表，正好是我们批评的“死字段”。

等真的接了 SAP/MES，字段有了外部主人，再做这一层才有意义。

---

## 13. 一张表总结

| 改动 | 解决什么 | MVC 类比 |
|---|---|---|
| preflight | 校验与执行漂移 | `BEGIN ... ROLLBACK` 试跑 |
| 执行事件 | 日志不可查询 | 结构化操作日志表 |
| request_id | 重复提交 | 支付幂等键 |
| 声明校验 | 运行时才炸 | 编译期检查 |
| 待确认动作 | 误操作不可逆 | 提交审批 |
| 规则版本 | 历史结论漂移 | 配置生效日期 |
| 数据录入走 service | 手工改单没记录 | Controller 调 Service |
| 行级/字段级权限 | 谁都能看全部 | Controller 里的 owner 判断 |
| schema 迁移 | 加字段要重建库 | 自动加列 |
| What-if | 不敢试 | 试运行页面 |
| SHACL 导出 | 外部工具读不懂 | 给外部看的 schema |

---

## 14. 怎么自己验证

```powershell
cd E:\development\ontology-lab\apps\erp
uv run pytest -q          # 104 项
uv run python -m erp.seed --reset
uv run uvicorn erp.main:app --host 127.0.0.1 --port 8710
```

打开：

- `/whatif`：试跑
- `/m/meta.execution`：执行记录
- `/m/meta.pending_action`：待确认动作
- `/ontology.shacl.ttl`：SHACL

---

## 15. 最后一句

MVC 教会我们“请求进来、业务处理、数据落地”。
这次加的是第四件事：**在落地之前，先证明它该落地、落地后能查、重复落地不会做两次。**

这就是“运行时”和“一段能跑的代码”的区别。
