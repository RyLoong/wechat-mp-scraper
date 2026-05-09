# WeChat MP Scraper Backend Closed Loop V1 Design

> 文档状态：已按当前仓库实现同步。历史设计里出现过的 `accounts` 表、`account_repo.py`、`.env` 方案和未使用依赖，均不再是当前代码结构的一部分。

## Goal

在当前 CLI 项目的基础上，补齐一个可持续运行的后端闭环：

- 管理单公众号定时任务
- 按 cron 串行执行抓取
- 增量保存文章列表
- 发现新文章时发送统一通知
- 登录态失效时发送通知并自动暂停任务

V1 明确不包含正文抓取、Markdown/TXT 转换、Web 页面、多平台同时通知、Redis、Docker 编排。

## Scope

### In Scope

- 扫码登录并复用现有 session
- 通过 `fakeid` 绑定公众号任务
- 使用 cron 表达式调度任务
- 串行执行任务
- 文章列表增量入库
- 任务执行日志记录
- 新文章汇总通知
- 登录失效通知和任务自动暂停

### Out of Scope

- 文章正文抓取和内容解析
- Web 管理端
- 分布式调度
- Redis / 队列
- Docker 镜像和编排文件
- 多任务并发抓取
- 多平台广播通知

## Key Decisions

### 1. 一个任务绑定一个公众号

任务模型和公众号模型分离。每个 `scheduled_task` 只绑定一个 `fakeid`，避免多公众号任务带来的状态聚合、失败归因和通知复杂度。

### 2. 登录失效时自动暂停任务

如果任务执行时检测到登录态失效：

- 当前执行记录标记为 `failed`
- 发送高优先级通知
- 自动将任务置为禁用
- 写入稳定暂停原因 `session_expired`

系统不在失效状态下持续重试，等待人工重新登录后恢复。

### 3. 新文章使用单条汇总通知

单次任务执行结束后，如果存在新增文章，仅发送 1 条通知。通知内容包含：

- 任务名
- 公众号名
- 新增数量
- 前几篇新文章的标题与链接

V1 不做“一篇一条通知”，避免通知风暴。

### 4. V1 只抓文章列表元数据

V1 只保存以下内容：

- 标题
- URL
- 发布时间
- 摘要
- 封面
- fakeid
- 作者、`aid`、`appmsgid`、`itemidx`
- 原始接口响应片段

正文抓取和转 Markdown/TXT 作为独立后续阶段。

### 5. 调度串行执行

所有到点任务由调度器串行执行，不做并发。理由：

- 降低微信后台风控压力
- 共享 session 更容易排错
- DB 写入和通知顺序更清晰
- 后续如有需要，可在执行层扩展成受限并发

### 6. 目录命名使用 `db/`

数据库相关代码统一放入 `db/`，而不是 `storage/`。`storage/` 预留给未来的文件缓存、导出结果和正文落盘。

## Proposed Architecture

### Module Layout

```text
src/wechat_mp_scraper/
├── auth/
├── api/
├── notifier/
├── db/
│   ├── __init__.py
│   ├── database.py
│   └── repositories/
│       ├── __init__.py
│       ├── article_repo.py
│       ├── task_repo.py
│       └── task_run_repo.py
├── scheduler/
│   ├── __init__.py
│   └── engine.py
├── services/
│   ├── __init__.py
│   ├── notifier_factory.py
│   ├── task_service.py
│   └── task_execution_service.py
└── cli.py
```

### Responsibilities

- `db/database.py`
  - 连接 SQLite
  - 初始化表结构
  - 提供基础连接管理
- `db/repositories/*`
  - 仅负责 CRUD
  - 不写业务规则
- `scheduler/engine.py`
  - 启动 APScheduler
  - 注册任务
  - 串行触发执行
- `services/task_service.py`
  - 创建、列出、暂停、恢复任务
- `services/task_execution_service.py`
  - 单次任务执行闭环
  - 调用微信接口、入库、写日志、触发通知、处理登录失效
- `services/notifier_factory.py`
  - 根据 `config.yaml` 选择当前默认 notifier
- `cli.py`
  - 只做命令入口和参数解析

## Data Model

### scheduled_tasks

保存定时抓取任务。

字段：

- `id`
- `name`
- `fakeid`
- `cron_expr`
- `enabled`
- `paused_reason`
- `last_run_at`
- `last_status`
- `last_error`
- `created_at`
- `updated_at`

说明：

- 一个任务只绑定一个 `fakeid`
- `paused_reason` 使用稳定枚举值，例如 `session_expired`

### articles

保存文章列表元数据。

字段：

- `id`
- `task_id`
- `fakeid`
- `title`
- `url`，唯一
- `cover`
- `digest`
- `publish_time`
- `author_name`
- `appmsgid`
- `aid`
- `itemidx`
- `raw_json`
- `created_at`

说明：

- 以 `url` 作为全局唯一去重键
- `task_id` 用于追踪来源任务

### task_runs

保存每次任务执行记录。

字段：

- `id`
- `task_id`
- `status`
- `new_count`
- `error_msg`
- `started_at`
- `ended_at`

V1 保留三种状态：

- `running`
- `success`
- `failed`

## Suggested Indexes

- `scheduled_tasks(enabled)`
- `articles(url)` 唯一索引
- `articles(fakeid, publish_time)`
- `articles(task_id, created_at)`
- `task_runs(task_id, started_at)`

## Execution Flow

### Scheduler Flow

1. 调度器启动
2. 读取所有 `enabled = true` 的任务
3. 用每个任务的 `cron_expr` 注册 APScheduler job
4. job 触发时串行调用 `TaskExecutionService.run_task(task_id)`

### Single Task Execution Flow

1. 读取任务
2. 写入 `task_runs(status=running)` 记录
3. 使用任务绑定的 `fakeid` 分页拉取公众号文章列表
4. 判断接口是否返回登录失效
5. 若失效：
   - 本次执行更新为 `failed`
   - `error_msg` 写明登录失效
   - 任务自动禁用
   - `paused_reason = session_expired`
   - 回写 `scheduled_tasks.last_run_at`、`last_status`、`last_error`
   - 发送登录失效通知
   - 结束执行
6. 若成功：
   - 按 `url` 查询已存在文章
   - 只插入新增文章
   - 统计 `new_count`
7. 若 `new_count > 0`：
   - 发送一条新文章汇总通知
   - 通知正文仅包含本次真正新增的文章
8. 更新任务的 `last_run_at`、`last_status`、`last_error`
9. 更新 `task_runs` 为 `success`

## Notification Rules

### Login Expired

触发条件：

- 微信接口返回登录失效
- session 无法继续访问业务接口

通知内容建议：

- 标题：`微信登录已失效`
- 正文：
  - 任务名
  - 公众号名
  - 失败时间
  - 说明任务已自动暂停，需要重新登录

通知级别：

- 高优先级

### New Articles

触发条件：

- 单次任务执行新增文章数大于 0

通知内容建议：

- 标题：`发现新文章`
- 正文：
  - 任务名
  - 公众号名
  - 新增数量
  - 前 3 篇文章标题和 URL

### No Notification

以下情况不发通知：

- 正常执行但没有新文章
- 人工暂停任务

## CLI Surface

V1 推荐增加以下命令：

```bash
uv run scraper login
uv run scraper account search <keyword>

uv run scraper task add --fakeid <fakeid> --name <name> --cron "<expr>"
uv run scraper task list
uv run scraper task pause <task-id>
uv run scraper task resume <task-id>
uv run scraper task run <task-id>

uv run scraper scheduler start
```

说明：

- `task add`
  - 新增一个单公众号任务
- `task list`
  - 查看任务、状态、cron、暂停原因、最近执行结果
- `task pause/resume`
  - 手工控制任务
- `task run`
  - 立即执行一次，便于联调
- `scheduler start`
  - 启动常驻调度

## Config Implications

V1 延续当前 `config.yaml` 方案。

当前只要求：

- 通知平台配置
- `data_dir`
- `request_interval_seconds`

为后续扩展保留配置位：

```yaml
database:
  url: sqlite:///data/wechat_mp.db

scheduler:
  timezone: Asia/Shanghai

execution:
  max_concurrency: 1

redis:
  url: ""
```

V1 不实现这些配置项，但整体边界按可扩展方式设计。

## Future Evolution

### Docker / PostgreSQL

未来容器化时，优先替换为：

- `database.url`
  - 从 SQLite 切到 PostgreSQL
- 独立 `scheduler` 进程
- 独立 `worker` 进程

### Redis

只有在以下条件出现时再引入 Redis：

- 多实例部署
- 分布式任务锁
- 去重通知队列
- worker 异步执行

V1 不为 Redis 增加实际依赖。

### Web UI

Web 页面应作为后续独立阶段，在当前后端闭环稳定后再引入。Web 端需要的能力包括：

- 登录状态展示
- 公众号搜索与选择
- 任务新增、暂停、恢复
- 执行日志查看
- 新文章查看

这些页面应复用本设计中的 service 和 repository，而不是直接访问底层 API。

## Risks

### 1. 微信后台风控

通过串行执行和请求间隔降低风险，但不能完全避免。

### 2. Session 失效恢复依赖人工操作

V1 以安全失败为主，不自动重新登录。

### 3. SQLite 适合单机，不适合多实例

这对 V1 是可接受的，后续可以切 PostgreSQL。

### 4. 文章列表接口不保证永远稳定

Repository 和 service 需要保留 `raw_json` 字段，便于后续问题定位和接口适配。

## Testing Strategy

V1 至少覆盖以下测试：

- 配置加载与平台校验
- 任务创建、暂停、恢复
- cron 任务注册
- 单次任务执行成功并写入新增文章
- 无新增文章时不发送通知
- 登录失效时自动暂停任务并发送通知
- 文章按 `url` 去重
- CLI 命令的基本交互

## Summary

V1 目标不是做成完整平台，而是先形成一个稳定的后端闭环：

- 可登录
- 可建任务
- 可调度
- 可增量入库
- 可通知
- 出现登录失效时能安全停下

这套设计保留了未来扩展 Web、Redis、Docker、PostgreSQL 和正文解析的空间，但不把这些内容提前带入当前交付范围。
