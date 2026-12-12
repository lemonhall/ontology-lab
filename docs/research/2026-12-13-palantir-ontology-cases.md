# Palantir 本体案例集（公开材料）

> 整理日期：2026-12-13。
> 来源分三级：A=客户/官方公开材料，B=Palantir 博客/财报，C=媒体或论文转述。
> 数字均按来源原样引用，未做独立核实。

---

## 1. 制造与航空航天

### Airbus / Skywise（A/B）

- 做法：把排产、班次、零件、交付、缺陷整合进 Foundry，做统一界面指导 A350 生产；后续扩展到维护等 20+ 场景。
- 结果：A350 交付加速 **33%**；Skywise 日活 **5 万+** 用户（2026 Q1 财报）。
- 本体用法：飞机、零件、工单、缺陷、供应商作为对象；排产与缺件判断作为关系与规则。
- 来源：[Airbus 合作概览 PDF](https://www.palantir.com/assets/xrfr7uokpv1b/7uEHPTEM0MkKtBFcx2zh63/9d75da5b76439717ac95135b5012479e/Palantir-Airbus-Partnership_Overview.pdf)、[Palantir Q1 2026 业务更新](https://investors.palantir.com/files/Palantir%20-%20Q1%202026%20Business%20Update.pdf)

### Ursa Major（B）

- 做法：用 AIP + Warp Speed 把 PDF 工程图、作业指导、合规流程转成可交互的制造工作流；本体连接设计、工艺、质量、供应链。
- 结果：预计每年节省 **1–1.5 万小时**工程时间；工程师改作业指导从“几周”变“几小时”。
- 本体用法：零件、工序、签核、变更作为对象；“跳到后续工序”是带权限的动作。
- 来源：[Palantir AIPCon 8 复盘](https://blog.palantir.com/inside-the-aipcon-8-demos-transforming-manufacturing-insurance-and-construction-2ef01d53ea96)

### Epirus（B）

- 做法：MRPspeed 把工程与供应链数据合并成统一本体，跑需求场景，直接给出“最该做的一件事”。
- 结果：测试工程流程 **10x** 提升；采购与计划之间不再靠表格交接。
- 本体用法：物料、需求、供应、工单；动作是“改优先级/下单”，写回后对采购可见。
- 来源：同上。

### 美国海军 ShipOS（C）

- 做法：Foundry + Ontology + AIP 用于造船与维修，统一供应链、工程变更、合同审查。
- 结果（财报电话会口径）：制造审批 **200 小时 → 15 秒**；合同审查提速 **57%–73%**；月度物料计划时间 **-94%**。
- 来源：[AIM Media 转述财报](https://aimmediahouse.com/manufacturing/as-ai-gets-cheaper-palantir-is-getting-bigger)

### Panasonic Energy / Atom（C）

- 做法：AIP 读取 **100 万+** 历史维修工单，按难度总结维修步骤，新人照着做，修完回写经验。
- 结果：新人上手从 **3–6 个月**缩到**几周**。
- 本体用法：设备、故障码、工单、维修步骤；动作是“执行维修并回写”。
- 来源：[钛媒体](https://m.tmtpost.com/7610586.html)、[凤凰科技转载](https://tech.ifeng.com/c/8ka1PVMEMR7)

---

## 2. 医疗

### NHS Federated Data Platform（A/B）

- 做法：每个 Trust 独立租户，共享一套 **Canonical Data Model**（统一对象、逻辑、动作、安全策略）。
- 结果（截至 2025-12）：额外 **110,078** 台手术；**797,728** 人移出等待名单；**297,943** 人安全出院；出院延迟 **-15%**；疑似癌症 28 天内答复 **+6.8%**。
- 本体用法：患者、转诊、床位、手术室、出院路径；动作是“安排/出院/升级”，权限按用途。
- 来源：[Palantir NHS FDP 博客](https://blog.palantir.com/ready-set-build-with-the-nhs-federated-data-platform-41405fa4c226)

### Tampa General Hospital（A）

- 做法：用 Palantir 连接护理协调，重做 Care Coordination Center。
- 结果：患者安置时间 **-83%**；PACU 滞留 **-28%**；脓毒症住院时长 **-30%**。
- 本体用法：患者、本次住院、床位、病区；动作是“为这次住院安排床位”。
- 来源：[TGH 新闻稿](https://www.tgh.org/news/tgh-press-releases/2025/september/tampa-general-hospital-honored-healthcare-innovation-award-by-joint-commission)

### Cleveland Clinic / Mount Sinai（A）

- Cleveland Clinic：床位分配、出院管理、人员调配、手术室 block time。
- Mount Sinai：用现有本体自动生成拒付申诉信，**45–60 分钟 → 8 分钟**。
- 来源：[Palantir for Hospitals](https://www.palantir.com/offerings/palantir-for-hospitals/)

---

## 3. 保险与金融

### Acrisure（B）

- 做法：邮件/门户进来的投保请求 → 本体里的申请对象；补缺失字段、查 FAA/飞机登记、多承运商比价、自动绑定。
- 结果：从“几天”缩到“几分钟”；资深经纪的判断被做成 agent。
- 本体用法：申请、飞机、飞行员、承运商、保单；动作是“比价/绑定”。
- 来源：[AIPCon 8 复盘](https://blog.palantir.com/inside-the-aipcon-8-demos-transforming-manufacturing-insurance-and-construction-2ef01d53ea96)

### Freedom Mortgage（C）

- 做法：把投资者规则与内部政策编码进本体，自动核贷。
- 来源：[boerse-social 转述](https://boerse-social.com/page/newsflow/palantir_aktie_hypotheken_ki_militar_finanztrends)

### Fannie Mae / Citi / Lear（C）

- 二手材料称本体把“几天”的流程压到“几秒”；Lear 设有“Enterprise Ontology Leader”岗位，多年投资 Foundry/AIP。
- 来源：[Cloud Wars](https://cloudwars.com/search/ai/page/32)、[Lear 招聘](https://www.theladders.com/job/aip-innovation-engineer-idea-by-lear-lear-southfield-mi_86425825)

---

## 4. 能源、基础设施与建筑

### BP（C）

- 做法：2021 年上 Foundry ERP Suite，统一多套 ERP 的库存、供应商、客户数据；做油气生产数字孪生。
- 结果（论文转述）：两周释放约 **5000 万美元**营运资金；单位产量成本 **-57%**。
- 来源：[Uni Portugal 论文](https://repositorium.uminho.pt/server/api/core/bitstreams/b1b60535-d060-4c90-8ad9-d7fc8d4dbde3/content)

### Kinder Morgan（C）

- 做法：整合 SCADA、泵站遥测、市场电价、天气，做 Texas 能源市场的决策支持。
- 来源：同上论文。

### Jacobs / 水务（A）

- 做法：Intelligent O&M 在 **80+** 污水场景部署，覆盖工单排程、泵站预警、AI 计划。
- 来源：[Jacobs 15 use cases PDF](https://intelligentoandm.jacobs.com/wp-content/uploads/2025/04/15-Use-Cases_IntelligentOandM_by_Jacobs.pdf)

### Thomas Cavanagh Construction（B）

- 做法：Foundry 当“公司操作系统”，OSDK 做员工 App（1000+ 人），设备调度与预测维护。
- 来源：[AIPCon 8 复盘](https://blog.palantir.com/inside-the-aipcon-8-demos-transforming-manufacturing-insurance-and-construction-2ef01d53ea96)

---

## 5. 国防与公共部门

### 美国陆军 TITAN（B/C）

- 做法：把地形、建筑、道路、民用设施、通信基础设施统一成空间本体；自动评估射击限制区、敏感目标、冲突区。
- 来源：[Uni Padova 论文](https://thesis.unipd.it/retrieve/be5ee0b5-c8da-460a-ac2e-7d0fb7076bad/Filipozzi_Anna.pdf)、[韩国学术论文](https://dspace.hansung.ac.kr/bitstream/2024.oak/10644/2/TH_K1A2A2_AI%ea%b8%b0%eb%b0%98%20%ed%99%94%eb%a0%a5%ec%9a%b4%ec%9a%a9%ed%86%b5%ec%a0%9c%ec%b2%b4%ea%b3%84%20%eb%b0%9c%ec%a0%84%eb%b0%a9%ec%95%88%20%ec%97%b0%ea%b5%ac%20.pdf)

### 乌克兰（C）

- 做法：传感器、无人机、卫星、情报汇入统一态势，目标评估到打击请求在同一个界面完成。
- 来源：[El Confidencial](https://www.elconfidencial.com/mundo/2026-05-31/palantir-inteligencia-artificial-defensa-occidente-1hms_4358512/)

---

## 6. 共性：这些案例到底在用什么

1. **统一语义层**：不是搬数据，是把多系统的对象、关系、动作、权限定义成一套（NHS 叫 CDM）。
2. **动作写回**：本体不只读，Action 改状态并回执（Acrisure 绑定、Ursa Major 跳工序、TGH 安排床位）。
3. **AI 锚定在对象与动作上**：Agent 能建议，但执行走本体定义的动作与权限（Acrisure、Panasonic）。
4. **单场景起步，再扩**：Airbus 从 A350 扩到 20+ 场景；NHS 从出院/等待名单扩到 25 个原型。
5. **度量是运营指标**：交付天数、安置时间、出院延迟、维修工时，不是模型准确率。
6. **人的角色被显式建模**：签核、审批、权限、责任，和对象一样是一等公民。

---

## 7. 对我们项目的映射

| Palantir 案例里的东西 | 我们已有的 | 差距 |
|---|---|---|
| 统一对象/关系 | 93 实体、134 关系、抽象上位类 | 没有跨系统连接器 |
| Action 写回 | 25 个 Action、preflight/幂等/确认 | 没有真实外部系统回执 |
| 权限与责任 | 行级/字段级、Owner、审计 | 没有组织级审批流 |
| 时间与证据 | 规则有效期、证据链 | 业务对象没有双时间 |
| AI 锚定 | MCP/聊天只能走 Action | 没有 AIP 式 agent 评测与回放 |
| 规模化 | 10 个演示、单机 SQLite | 多租户、连接器、部署 |

---

## 8. 容易误读的地方

- **本体不是护城河**：Palantir 的交付靠 forward deployed engineers、连接器、权限与部署体系；本体是组织这些能力的骨架。
- **案例数字多来自厂商或客户公关**：签约背景、基线口径、统计周期常不完整，不能直接当基准。
- **失败案例几乎不公开**：能看到的多是成功项目，幸存者偏差明显。
- **“Ontology”一词被泛化**：有的是对象模型，有的是知识图谱，有的是语义层；比较前先看它到底管不管动作与权限。

---

## 9. 参考链接

- [Airbus 合作概览](https://www.palantir.com/assets/xrfr7uokpv1b/7uEHPTEM0MkKtBFcx2zh63/9d75da5b76439717ac95135b5012479e/Palantir-Airbus-Partnership_Overview.pdf)
- [Palantir Q1 2026 业务更新](https://investors.palantir.com/files/Palantir%20-%20Q1%202026%20Business%20Update.pdf)
- [AIPCon 8 制造/保险/建筑复盘](https://blog.palantir.com/inside-the-aipcon-8-demos-transforming-manufacturing-insurance-and-construction-2ef01d53ea96)
- [NHS FDP](https://blog.palantir.com/ready-set-build-with-the-nhs-federated-data-platform-41405fa4c226)
- [Tampa General 新闻稿](https://www.tgh.org/news/tgh-press-releases/2025/september/tampa-general-hospital-honored-healthcare-innovation-award-by-joint-commission)
- [Palantir for Hospitals](https://www.palantir.com/offerings/palantir-for-hospitals/)
- [Jacobs 水务 15 用例](https://intelligentoandm.jacobs.com/wp-content/uploads/2025/04/15-Use-Cases_IntelligentOandM_by_Jacobs.pdf)
- [AIM Media：ShipOS 数字](https://aimmediahouse.com/manufacturing/as-ai-gets-cheaper-palantir-is-getting-bigger)
- [钛媒体：Panasonic Atom](https://m.tmtpost.com/7610586.html)
- [El Confidencial：乌克兰](https://www.elconfidencial.com/mundo/2026-05-31/palantir-inteligencia-artificial-defensa-occidente-1hms_4358512/)
