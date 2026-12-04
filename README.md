# 员工签到台接口（S3-MINI-061）

活动现场员工用的三个接口：查当天活动、看签到名单并筛选搜索、给没带手机或设备故障的会员手动补签。技术栈 Python 3.11+ / FastAPI / SQLAlchemy 2 / Alembic / PostgreSQL 16。全部为虚构数据，不含客户名称、真实个人信息或密钥。

## 接口契约

三个接口都要求 `event_staff` 或 `site_admin` 角色，其他角色 403 `FORBIDDEN_ROLE`，未登录 401；跨 site 的活动统一 404，不暴露存在性。

### ① 当日活动

`GET /api/mini/staff/events?date=YYYY-MM-DD`

- `date` 按站点时区（`SITE_TIMEZONE`，默认 Asia/Shanghai）取 `[00:00, 次日 00:00)`，只返回 `start_at` 落在当天、属于当前 site、未软删除的活动。
- 返回 `id`、`title`、`start_at`、`end_at`、`confirmed_count`（已确认报名数）、`checked_in_count`（去重后的签到人数）。

### ② 签到名单

`GET /api/mini/staff/events/{id}/attendees?status=all|checked_in|not_checked_in&q=&cursor=`

- 每页固定 30 条，游标分页（keyset），`cursor` 为服务端返回的不透明字符串；无效游标 422 `INVALID_CURSOR`。
- 只列 `confirmed` 报名，候补（waitlisted）与待审核（pending_review）不出现。
- `q` 对姓名、企业名、票号后 4 位做 `ILIKE '%q%'`；长度超过 50 返回 422 `QUERY_TOO_LONG`。完整票号不参与匹配。
- 每行返回 `signup_id`、`name`、`company`、`ticket_last4`、`checked_in_at`、`method`。
- `summary` 始终按整场活动计算，不受 `status`/`q` 影响：`expected`（应到=confirmed 数）、`checked_in`（已到=去重签到数）、`rate = 已到/应到*100 四舍五入保留 1 位小数`，应到为 0 时返回 `0.0`。

### ③ 手动补签

`POST /api/mini/staff/events/{id}/manual-checkins`

```json
{"signup_id": "<uuid>", "reason": "forgot_phone|device_issue|other", "reason_note": "可选，≤50 字"}
```

- `reason=other` 必须带 `reason_note`（非空、≤50 字），否则 422 `REASON_NOTE_REQUIRED`；`reason_note` 超过 50 字由请求模型直接 422。
- 报名不存在、不属于该活动或不是 confirmed → 404 `SIGNUP_NOT_FOUND`。
- 已有签到记录 → 409 `ALREADY_CHECKED_IN`，不覆盖首次记录。
- 成功写入 `event_checkins`（`method=manual`、`operator_id=当前员工`、原因）并写审计日志，返回 `signup_id`、`checked_in_at`、`method`。

## 关键实现

**分页稳定性**：游标是 `(created_at, id)` 的 base64url 编码，SQL 用行值比较 `(created_at, id) > (?, ?)`，翻页期间有人新增报名也不会重复或漏行；不使用 OFFSET。

**筛选**：左连接签到表后判空（等价于 `EXISTS` / `NOT EXISTS` 语义：`EventCheckin.id IS [NOT] NULL`），两者与 `all` 共用同一份 confirmed 基础集。

**统计口径**：`checked_in_count` 与 `summary.checked_in` 都用 `COUNT(DISTINCT signup_id)`，同一报名不会因重复数据被算两次。

**幂等**：`event_checkins` 对 `signup_id` 建部分唯一索引（`WHERE deleted_at IS NULL`）；补签写入用 `INSERT ... ON CONFLICT DO NOTHING RETURNING id`，返回空行即 409，避免并发双写。

**隐私**：所有响应模型都是 `extra="forbid"` 的白名单，没有手机号、邮箱、微信号字段；票号只返回后 4 位。测试对三类响应做递归键检查。

**审计**：成功补签与重复补签各写一条 `audit_logs`，含员工、活动、结果码与报名 ID。

## 目录结构

```text
app/
  api/mini/staff_events.py   # 三个接口
  api/deps.py                # db / viewer / clock 依赖
  core/config.py             # 环境变量配置
  db/base.py                 # Base + 七字段审计列
  models/event.py            # events / event_signups / event_checkins / audit_logs
  schemas/staff.py           # 请求与白名单响应模型
  services/attendees.py      # 当日活动、keyset 分页、筛选、搜索、汇总
  services/manual.py         # 手动补签与 409
  services/audit.py          # 独立事务审计
  iam/stub.py                # S2-IAM 本地桩（生产替换点）
migrations/versions/0001_staff_console.py
tests/                       # 6 个测试文件
```

## 快速开始

前置条件：Python 3.11+、PostgreSQL 16、可创建数据库的本地账号。

```bash
python -m venv .venv && . .venv/Scripts/activate    # Windows
pip install -r requirements.txt

export DATABASE_URL="postgresql+psycopg://postgres@127.0.0.1:5432/demo2235"
createdb -h 127.0.0.1 -U postgres demo2235
alembic upgrade head
python scripts/seed_demo.py        # 建一场演示活动、35 条报名、12 条签到
uvicorn app.main:app --port 8000
```

```bash
curl -sS "http://127.0.0.1:8000/api/mini/staff/events?date=$(date +%F)" \
  -H "Authorization: Bearer demo-staff-token"
curl -sS "http://127.0.0.1:8000/api/mini/staff/events/<id>/attendees?status=checked_in" \
  -H "Authorization: Bearer demo-staff-token"
```

`demo-staff-token` / `demo-admin-token` / `demo-member-token` 是本地桩令牌，生产环境不生效。

## 测试

测试连接真实 PostgreSQL 16；`tests/conftest.py` 自动创建 `TEST_DATABASE_URL` 指定的测试库（默认 `demo2235_test`，库名必须含 `test`），先跑 Alembic 迁移再逐用例清表。

```bash
export TEST_DATABASE_URL="postgresql+psycopg://postgres@127.0.0.1:5432/demo2235_test"
python -m pytest
```

预期：`35 passed`。

| 文件 | 对应验收标准 |
|---|---|
| `tests/test_attendees.py` | 标准 1：翻页无重复无遗漏、三种 status、姓名/企业/票号后 4 位搜索、完整票号不命中、q 超长 422、汇总口径 |
| `tests/test_manual_checkin.py` | 标准 2：缺 reason / 非法 reason / other 缺说明 / 说明超长 422，重复补签 409，成功补签写审计且签到数 +1 |
| `tests/test_permissions.py` | 标准 3：会员访问三个接口均 403，管理员 200 |
| `tests/test_privacy.py` | 标准 4：名单、补签、活动列表响应递归无联系方式键 |
| `tests/test_events.py` | 当日活动计数、空日期、跨 site 404 |
| `tests/test_hardening.py` | 复验回归：极端日期与 NUL 入参 422、`%`/`_` 按字面搜索、活动卡片与名单 summary 的「已到」口径一致、跨零点活动两天均可见、签到率四舍五入 |

## 依赖与对接点

- **S2-IAM（身份、角色与数据范围）**：按约定使用 `app/iam/stub.py`，`viewer_from_request` 解析 `Viewer{user_id, org_id, site_id, roles}`。生产替换该函数即可，路由与查询逻辑不变；角色只来自 IAM。
- **活动/报名/签到表**：本单消费 `events`、`event_signups`、`event_checkins`。签到记录的唯一约束由本单迁移创建；若客户主库已有该表，以主库迁移为准，本仓库迁移仅作可运行基线。
- **工作台**：会员联系方式只在工作台展示，本单不提供查询入口。

## 验收对照

| 客户验收原文 | 实现/测试 |
|---|---|
| 1. 名单分页、三种 status 筛选与 q 搜索各有测试且通过 | `tests/test_attendees.py`（分页、三种筛选、三类搜索） |
| 2. 手动补签缺少 reason 返回 422，重复补签返回 409，成功补签写入审计日志（有测试） | `tests/test_manual_checkin.py` |
| 3. 非员工账号访问 3 个接口均返回 403（有测试） | `tests/test_permissions.py` |
| 4. 名单响应 JSON 递归检查不含 phone、email、wechat 键（有测试） | `tests/test_privacy.py` |

## 不包含

扫码签到接口（见同模块 S3-MINI-059）、小程序签到页与样式、离线签到同步、导出报表、会员联系方式展示。

## 已知边界

- `date` 超出时区换算范围（如 `0001-01-01`）返回 422 `INVALID_DATE`；`q` 含 NUL 返回 422 `INVALID_QUERY`。
- `q` 中的 `%` 与 `_` 按普通字符匹配，不再作为通配符。

- 数据库层用 PostgreSQL 16 实测；测试依赖本机实例，不依赖云服务或出境网络。
- 当日活动按「活动区间与当天有交集」判断：跨零点活动在开始日与结束日都会出现在当日列表中。
- 名单页大小固定 30；若后续要做可配置页大小，只需改 `ATTENDEES_PAGE_SIZE`，契约不变。
