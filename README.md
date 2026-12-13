# 拜访纪要决策人匹配与联系人确认（S5-SAI-031）

本仓库实现拜访纪要中「决策人称呼 → CRM 联系人」的服务端匹配，以及复核页所需的
联系人确认、改选、新建能力。匹配全程是确定性数据库查询，**不调用任何模型**。

## 1. 依赖与运行环境

- Python 3.11+（开发与验证使用 3.11.9）
- PostgreSQL 16（验证环境为 16.16，启用 pgvector 0.8.7；本模块本身不依赖向量扩展）
- 运行时依赖：FastAPI、Uvicorn、SQLAlchemy 2、psycopg 3、Alembic、Pydantic 2
- 测试依赖：pytest、httpx（Starlette TestClient）
- 不需要任何外部账号、模型 API key 或第三方 SaaS；仓库内无向境外发送数据的 SDK

演示数据全部为虚构：业务员一律「业务员 A/B」，企业为「示例企业甲/乙」，
联系人为示例姓名，不包含任何客户或真实个人信息。

## 2. 安装

```powershell
# 在仓库根目录执行；将依赖缓存指向本机共享池可避免重复下载
$env:UV_CACHE_DIR = Join-Path $env:LOCALAPPDATA 'uv-cache'
uv sync --dev
```

或者使用 pip：

```powershell
python -m venv .venv
.venv\Scripts\pip install -e ".[dev]"
```

预期输出：依赖安装完成，退出码 0。

## 3. 配置

服务只从环境变量读取配置，仓库内不含任何连接串或口令：

| 变量 | 必填 | 说明 |
| --- | --- | --- |
| `SAI_DATABASE_URL` | 是 | PostgreSQL 16 的 SQLAlchemy URL，形如 `postgresql+psycopg://USER@HOST:PORT/DBNAME（口令由 libpq 环境或 .pgpass 提供）` |
| `SAI_DB_SCHEMA` | 否 | 表所在 schema，默认 `sai_2601`；本单只操作自己的 schema |

```powershell
$env:SAI_DATABASE_URL = "postgresql+psycopg://USER@HOST:PORT/DBNAME"
$env:SAI_DB_SCHEMA = "sai_2601"
```

> 口令只在运行时环境变量里使用，不写入仓库、README、脚本或日志。

## 4. 建表（Alembic）

```powershell
alembic upgrade head
```

迁移会创建 schema（若不存在）以及 9 张表：企业、联系人、线索、线索-企业关联、
线索联系人角色、拜访、纪要、纪要版本、脱敏称呼映射。
预期输出：`Running upgrade  -> 0001, initial minute review schema`，退出码 0。

验证：

```powershell
alembic current
```

预期输出包含 `0001 (head)`。

## 5. 启动服务

```powershell
uvicorn sai.main:app
```

默认监听本机 8000 端口（端口仅在此说明，命令中不写地址）。健康检查：

```powershell
curl "$BASE/healthz"
```

预期输出：`{"status":"ok"}`。所有业务接口都需要请求头 `X-Org-Id`，
缺失或不是合法 UUID 时返回 401。

## 6. 接口

| 方法与路径 | 作用 |
| --- | --- |
| `POST /api/sai/visits/{visit_id}/minutes/{task_id}/match-contacts` | 按三级规则匹配决策人，返回 matched / ambiguous / not_found 与候选 |
| `POST /api/sai/visits/{visit_id}/minutes/{task_id}/contact-bindings` | 确认或改选联系人，写入纪要新版本的 contact_bindings |
| `GET /api/sai/visits/{visit_id}/minutes/{task_id}/review` | 复核页数据：每个决策人的绑定状态与未绑定列表 |
| `POST /api/sai/visits/{visit_id}/minutes/{task_id}/write-back` | 按绑定回写线索联系人角色，未绑定者跳过并列在 unbound_person_refs |
| `POST /api/sai/contacts` | 新建联系人（仅业务员手填字段），创建前查重 |

### 三级匹配规则

1. **姓名 + 职务**：还原后的姓名与职务同时命中；
2. **职务唯一**：仅职务命中且同职务候选唯一；
3. **称呼别名**：还原后的姓名或别名与该联系人的别名/姓名相交。

规则按顺序短路：前一级有命中就不再进入下一级。命中 1 人为 `matched`，
多人为 `ambiguous`（候选带职务与所属企业），无命中为 `not_found`。
候选范围仅限本 org、未软删、且属于该线索或其关联企业的联系人。

### 新建联系人的字段来源

姓名、职务、联系方式只来自请求体；接口使用 `extra="forbid"`，任何
`ai_*`、`suggested_*` 等额外字段都会 422，缺字段同样 422。
服务端先调用 CRM 查重接口，疑似重复返回 409 与 `possible_duplicates`，
业务员确认后可带 `confirm_duplicate=true` 再建。

## 7. 测试

测试连真实 PostgreSQL 16，使用独立 schema，跑完自动删除自己的 schema。

```powershell
$env:SAI_DATABASE_URL = "postgresql+psycopg://USER@HOST:PORT/DBNAME"
.venv\Scripts\python.exe -m pytest -q
```

预期输出：`30 passed`，退出码 0。用例分布：

| 文件 | 用例数 | 覆盖 |
| --- | --- | --- |
| `tests/test_match_status.py` | 10 | 三条规则、优先级、候选范围、404/401/422 |
| `tests/test_no_ai_fields.py` | 5 | 手填字段白名单、AI 字段 422、查重先后 |
| `tests/test_unbound_skip.py` | 3 | 未绑定跳过、零 CRM 调用、预览一致 |
| `tests/test_zero_llm.py` | 6 | 三条路径 FakeLLM 计数为 0、静态依赖链扫描 |
| `tests/test_bindings.py` | 6 | 新版本写入、覆盖、越权联系人、回写角色 |

真实运行记录见 `docs/evidence/pytest.log`；另在只含仓库文件的干净副本里复跑一遍（30 passed，退出码 0，日志 `docs/evidence/pytest-clean-copy.log`），健康检查输出见 `docs/evidence/healthz.log`，机器可读状态见 `docs/checks/ac-states.log`。

## 8. 验收标准对照

| AC | 实现 | 证据 |
| --- | --- | --- |
| AC1 三级规则匹配与 match_status | `sai/minutes/rules.py`、`sai/minutes/match.py`、`sai/minutes/context.py` | `tests/test_match_status.py`、`docs/evidence/pytest.log` |
| AC2 复核确认/改选/新建，字段仅手填 | `sai/minutes/bindings.py`、`sai/minutes/contacts.py` | `tests/test_no_ai_fields.py`、`tests/test_bindings.py` |
| AC3 新版本 contact_bindings 与未绑定跳过 | `sai/minutes/bindings.py`、`sai/models.py` | `tests/test_unbound_skip.py`、`tests/test_bindings.py` |
| AC4 匹配过程零模型调用 | 依赖注入仅数据库；静态扫描禁止模型客户端 | `tests/test_zero_llm.py` |

## 9. 数据与清理

测试使用 `sai_2601` schema，fixture 在每个用例前 TRUNCATE 自己 schema 内的表，
整个会话结束时 DROP SCHEMA，不触碰同库其他对象。

## 10. 目录结构

```
sai/minutes/match.py       匹配接口与三级规则编排
sai/minutes/rules.py       纯函数规则：姓名+职务 / 职务唯一 / 别名
sai/minutes/bindings.py    contact_bindings 结构与新版本写入、回写
sai/minutes/contacts.py    新建联系人：手填字段白名单 + 查重
sai/crm_port.py            CRM 端口协议（查重、建联系人、更新角色）
sai/models.py              ORM 模型（含 MinuteVersion.contact_bindings）
alembic/versions/          迁移
tests/                     真库集成测试
docs/checks/ac-states.log  机器可读验收状态
docs/evidence/             真实运行日志
```
