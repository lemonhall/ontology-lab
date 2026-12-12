# Ontology Lab

本体论（ontology）实验的母项目。核心命题：**企业的运行痕迹能不能被形式化为一份可推理的本体？**

这里不研究哲学意义上的本体论，而是工程意义上的：把一家传统制造业企业的实体、关系、规则、事件，
用一份机器可读的显式模型表达出来，然后观察"业务系统"能否只作为这份本体的投影存在。

## 子项目

| 子项目 | 路径 | 状态 | 说明 |
|---|---|---|---|
| ERP | [`apps/erp`](apps/erp) | 可用 | 实验性传统制造业 ERP + CRM + MES + 语义层。16 个模块、77 个实体、26 个状态机、Action 层、批次追溯、语义层、推理机与合同体检；深度刻意做浅。 |

## 现在就能打开

```powershell
cd E:\development\ontology-lab\apps\erp
uv sync
uv run python -m erp.seed --reset
uv run uvicorn erp.main:app --host 127.0.0.1 --port 8710
```

<http://127.0.0.1:8710>

![经营概览](docs/img/dashboard.png)

![销售订单](docs/img/order-detail.png)

![本体视图](docs/img/ontology.png)

![MRP](docs/img/mrp.png)

![助手与工具台](docs/img/chat.png)

## 为什么是本体优先

每个业务实体先在本体层声明（字段、关系、枚举、状态机、约束），再由通用引擎生成数据表、表单、
列表、API、审计与权限检查。模块开发 = 写声明。

这样做不是为了少写代码，而是为了让"企业是什么"只有一份显式真相，且这份真相可以被导出：

- `GET /ontology.json` — 完整模型
- `GET /ontology.ttl` — OWL/Turtle
- `GET /api/*` — 同源数据接口

详见 [docs/ontology.md](docs/ontology.md)；模块与深度边界见 [docs/erp-scope.md](docs/erp-scope.md)；文章见 [docs/articles](docs/articles/README.md)。

## 目录约定

```
ontology-lab/
  docs/            设计与研究文档（含界面截图、文章目录）
  apps/erp/        实验性 ERP（自包含 uv 项目）
```

后续实验（推理、映射、LLM grounding、图数据库）会作为新的 `apps/*` 或 `packages/*` 加进来，
消费 `apps/erp` 导出的本体与数据。
