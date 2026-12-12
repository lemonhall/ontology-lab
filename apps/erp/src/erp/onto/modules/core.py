"""Core: organisation, users and authorisation.

This module is deliberately small. It defines *who* and *where*, not *what* —
the accounting and production entities live in their own modules.
"""

from __future__ import annotations

from ..model import B, DT, D, E, Entity, I, M, R, S, T, State, Transition

MODULE_KEY = "core"


def register(reg) -> None:
    reg.module("core", "组织与权限", "⚙", "公司、部门、成本中心、用户与角色")

    company = Entity(
        key="org.company",
        name="公司",
        module=MODULE_KEY,
        table="org_company",
        icon="🏢",
        display="short_name",
        description="法人主体。多公司时，所有单据都带公司维度。",
        fields=(
            S("code", "公司编码", required=True, unique=True, max_len=20, searchable=True),
            S("name", "公司全称", required=True, max_len=120, searchable=True),
            S("short_name", "简称", max_len=40),
            S("tax_id", "纳税人识别号", max_len=40),
            T("address", "地址"),
            S("phone", "电话", max_len=40),
            S("email", "邮箱", type="email", max_len=80),
            E("currency", "记账币种", "currency", default="CNY"),
            I("fiscal_month", "会计年度起始月", default=1, help="1-12"),
            T("note", "备注"),
        ),
    )
    reg.add(company)

    department = Entity(
        key="org.department",
        name="部门",
        module=MODULE_KEY,
        table="org_department",
        icon="🗂",
        display="name",
        fields=(
            S("code", "部门编码", required=True, unique=True, max_len=20, searchable=True),
            S("name", "部门名称", required=True, max_len=60, searchable=True),
            R("company_id", "公司", "org.company", required=True),
            R("parent_id", "上级部门", "org.department"),
            R("manager_id", "负责人", "hr.employee"),
            T("note", "备注"),
        ),
    )
    reg.add(department)

    cost_center = Entity(
        key="org.cost_center",
        name="成本中心",
        module=MODULE_KEY,
        table="org_cost_center",
        icon="🎯",
        display="name",
        fields=(
            S("code", "编码", required=True, unique=True, max_len=20, searchable=True),
            S("name", "名称", required=True, max_len=60, searchable=True),
            R("department_id", "部门", "org.department"),
            E("kind", "类型", choices=(
                ("production", "生产"), ("service", "服务"), ("admin", "管理"),
                ("sales", "销售"), ("rnd", "研发"),
            ), default="production"),
            B("active", "启用", default=True),
        ),
    )
    reg.add(cost_center)

    role = Entity(
        key="auth.role",
        name="角色",
        module=MODULE_KEY,
        table="auth_role",
        icon="🔑",
        display="name",
        fields=(
            S("code", "角色编码", required=True, unique=True, max_len=20),
            S("name", "角色名称", required=True, max_len=40),
            T("permissions", "权限", help="逗号分隔的模块 key，* 表示全部"),
            T("note", "说明"),
        ),
    )
    reg.add(role)

    user = Entity(
        key="auth.user",
        name="用户",
        module=MODULE_KEY,
        table="auth_user",
        icon="👤",
        display="display_name",
        fields=(
            S("username", "登录名", required=True, unique=True, max_len=40, searchable=True),
            S("display_name", "姓名", required=True, max_len=40, searchable=True),
            R("role_id", "角色", "auth.role"),
            S("email", "邮箱", type="email", max_len=80),
            S("phone", "电话", max_len=30),
            E("status", "状态", "active", default="active"),
            DT("last_login_at", "最后登录", readonly=True),
        ),
    )
    reg.add(user)

    reg.add(Entity(
        key="auth.policy", name="数据策略", module=MODULE_KEY, table="auth_policy",
        icon="🛡", display="entity_key",
        description="按角色限定可见行（own）与隐藏字段。",
        fields=(
            R("role_id", "角色", "auth.role", required=True),
            S("entity_key", "实体", required=True, max_len=60),
            E("scope", "范围", "policy_scope", default="all"),
            S("owner_field", "归属字段", max_len=40,
              help="scope=own 时用来和用户名比对，如 salesperson、owner"),
            S("hidden_fields", "隐藏字段", max_len=200, help="逗号分隔"),
            T("note", "备注"),
        ),
    ))
