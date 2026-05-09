# WeChat MP Scraper Web V1 Admin Design

> 文档状态：草案已按当前会话确认范围收敛。本文只覆盖 Web 管理端 V1，不改变现有 CLI 登录方式，也不引入完整网页登录流。

## Goal

在当前 Python CLI 项目基础上，新增一个前后端分离的 Web 管理端 V1，用于完成以下闭环：

- 查看当前登录态状态
- 搜索公众号并创建定时任务
- 查看任务列表和任务详情
- 手动执行、暂停、恢复任务
- 查看任务运行记录
- 查看文章列表与正文预览

V1 的目标是让“搜索公众号 -> 创建任务 -> 运行任务 -> 查看文章结果”可以在网页里完成，同时继续复用现有 CLI 登录态。

## Scope

### In Scope

- 新增 FastAPI 后端 API
- 新增 `Vue 3 + Vite + shadcn-vue` 前端工程
- 读取 `data/session.json` 并展示登录态状态
- 在任务页通过弹层完成公众号搜索与任务创建
- 查看任务列表、任务详情、最近运行记录
- 手动运行、暂停、恢复任务
- 查看文章列表与 Markdown/TXT 正文预览
- 统一错误响应格式

### Out of Scope

- 网页内扫码登录
- 网页内轮询登录状态
- 多用户认证与权限系统
- WebSocket 或实时推送
- 前端 SSR
- Redis、队列、分布式调度
- Docker 编排细节
- 通知配置页面
- 失败重试管理页面

## Key Decisions

### 1. Web V1 复用现有 CLI 登录态

Web 端只读取和展示当前登录态状态，不负责发起扫码登录。登录仍通过 CLI 完成。

理由：

- 避免第一版就把微信扫码流搬进浏览器
- 最大化复用已验证的登录实现
- 缩小 Web V1 范围，优先完成后台闭环

### 2. 任务页承担“搜索公众号并创建任务”的入口

V1 不单独提供公众号搜索页面。用户在任务页点击 `New Task` 后，使用弹层完成：

- 输入关键词
- 搜索公众号
- 选择目标账号
- 填写任务名和 cron
- 创建任务

理由：

- 搜索公众号只是创建任务过程中的一步，不是独立业务域
- 操作路径更短，更符合后台工具模型

### 3. 后端继续复用现有 service/repository 分层

FastAPI 只负责：

- 请求解析
- 参数校验
- 调用服务层
- 统一错误响应

现有 repository、service、scheduler 和抓取逻辑不迁移、不重写。

### 4. 错误响应遵循仓库既有规范

错误响应必须包含：

- `code`：稳定的机器可读字符串错误码
- `message`：人类可读信息
- `traceId`：请求追踪 ID

HTTP 状态码仍通过响应状态表达，`code` 不复用数值状态码。

示例：

```json
HTTP/1.1 404 Not Found

{
  "code": "task_not_found",
  "message": "task not found: 7",
  "traceId": "f27f6e1b6f8a4a73"
}
```

### 5. 前端使用 Vue 3 + Vite + shadcn-vue

V1 采用前后端分离架构：

- 前端：`Vue 3 + Vite + TypeScript + Vue Router + TanStack Query + shadcn-vue`
- 后端：`FastAPI`

说明：

- 用户确认采用 Vue 路线
- `ui.shadcn.com` 官方组件体系是 React 方案，因此 Vue 侧使用 `shadcn-vue`

## Proposed Architecture

### Repository Layout

```text
wechat-mp-scraper/
├── src/wechat_mp_scraper/
│   ├── web/
│   │   ├── __init__.py
│   │   ├── app.py
│   │   ├── deps.py
│   │   ├── errors.py
│   │   ├── middleware.py
│   │   ├── schemas/
│   │   │   ├── __init__.py
│   │   │   ├── common.py
│   │   │   ├── session.py
│   │   │   ├── tasks.py
│   │   │   ├── accounts.py
│   │   │   ├── articles.py
│   │   │   └── runs.py
│   │   └── routers/
│   │       ├── __init__.py
│   │       ├── health.py
│   │       ├── session.py
│   │       ├── accounts.py
│   │       ├── tasks.py
│   │       ├── articles.py
│   │       └── runs.py
│   └── ...
├── web/
│   ├── package.json
│   ├── vite.config.ts
│   ├── src/
│   │   ├── main.ts
│   │   ├── App.vue
│   │   ├── router/
│   │   ├── lib/
│   │   ├── api/
│   │   ├── components/
│   │   ├── features/
│   │   └── views/
│   └── ...
└── ...
```

### Backend Responsibilities

- `web/app.py`
  - 创建 FastAPI 应用
  - 注册路由、中间件、异常处理
- `web/deps.py`
  - 提供 `Settings`、数据库连接、repository/service 依赖
- `web/errors.py`
  - 统一业务异常与错误码映射
- `web/middleware.py`
  - 生成和传播 `traceId`
- `web/routers/*`
  - 只做请求解析、验证、调用 service、返回 schema
- `web/schemas/*`
  - 定义请求和响应模型

### Frontend Responsibilities

- `router/`
  - 页面路由注册
- `api/`
  - 封装后端 API 调用
- `features/tasks`
  - 任务列表、创建任务弹层、任务详情查询
- `features/articles`
  - 文章列表、文章详情、内容预览
- `components/`
  - 通用 UI 组件
- `views/`
  - 页面级组合

## UI Structure

V1 保留 4 个主视图：

### 1. Dashboard

展示：

- 登录态状态卡片
- 最近任务运行记录
- 任务总数、启用任务数、最近新增文章数等统计

### 2. Tasks

展示：

- 任务列表
- 启用/暂停筛选
- 操作按钮：`Run Now`、`Pause`、`Resume`
- 顶部 `New Task` 按钮

`New Task` 弹层内部流程：

1. 输入关键词
2. 搜索公众号
3. 展示公众号列表
4. 选择一个公众号
5. 自动填充 `fakeid` 和公众号名称
6. 输入 `task name` 和 `cron`
7. 创建任务

### 3. Task Detail

展示：

- 任务基础信息
- 最近运行记录
- 当前状态
- 该任务对应文章列表
- 文章正文抓取状态

### 4. Article Detail

展示：

- 文章标题、发布时间、原文链接
- Markdown / TXT 预览切换

## API Design

所有接口统一使用前缀：

```text
/api/v1
```

### Session

- `GET /api/v1/session/status`
  - 返回 session 文件是否存在、token 是否存在、状态是否可用

响应示例：

```json
{
  "exists": true,
  "hasToken": true,
  "status": "available"
}
```

状态枚举建议：

- `missing`
- `available`
- `expired`
- `invalid`

### Accounts

- `POST /api/v1/accounts/search`

请求体：

```json
{
  "keyword": "reqable"
}
```

响应体：

```json
{
  "items": [
    {
      "fakeid": "Mzk0ODcxODM2Mg==",
      "nickname": "Reqable",
      "alias": "reqable",
      "serviceType": 2,
      "verifyStatus": 1,
      "signature": "..."
    }
  ]
}
```

### Tasks

- `GET /api/v1/tasks?enabled=true&page=1&pageSize=20`
- `POST /api/v1/tasks`
- `GET /api/v1/tasks/{taskId}`
- `POST /api/v1/tasks/{taskId}/run`
- `POST /api/v1/tasks/{taskId}/pause`
- `POST /api/v1/tasks/{taskId}/resume`
- `GET /api/v1/tasks/{taskId}/runs?page=1&pageSize=20`
- `GET /api/v1/tasks/{taskId}/articles?page=1&pageSize=20`

创建任务请求体：

```json
{
  "name": "reqable-daily",
  "fakeid": "Mzk0ODcxODM2Mg==",
  "cronExpr": "0 */2 * * *"
}
```

### Articles

- `GET /api/v1/articles/{articleId}`
- `GET /api/v1/articles/{articleId}/content`

`GET /content` 直接返回正文内容，而不是内部文件路径。

响应示例：

```json
{
  "status": "success",
  "markdown": "# Title\n...",
  "text": "Title\n...",
  "hasMarkdown": true,
  "hasText": true
}
```

## Backend Data Flow

### Task Creation

1. 前端在任务页弹层搜索公众号
2. 用户选择公众号并填写任务名、cron
3. 后端校验请求参数
4. `TaskService` 校验 cron 表达式
5. repository 写入任务
6. 返回创建结果

### Run Task Now

1. 前端点击 `Run Now`
2. 调用 `POST /tasks/{id}/run`
3. 后端复用现有 `TaskExecutionService.run_task(task_id)`
4. 返回本次执行状态和 `new_count`

### View Articles

1. 前端打开任务详情页
2. 获取任务信息、运行记录、文章列表
3. 打开文章详情时请求文章正文内容
4. 后端从 DB 和落盘文件读取 Markdown/TXT 内容并返回给前端

## Validation Rules

### Common

- 所有列表接口强制分页
- `pageSize` 最大值固定为 100
- 所有路径参数必须为正整数

### Accounts Search

- `keyword` 不能为空白
- 超长关键词按 400 处理

### Create Task

- `name` 不能为空白
- `fakeid` 不能为空白
- `cronExpr` 必须是合法 crontab 表达式

### Article Content

- 若正文不存在，返回稳定错误码，不暴露内部路径

## Error Handling

### HTTP Status Mapping

- `400` -> `invalid_input`
- `401` -> `session_missing`
- `403` -> `session_expired`
- `404` -> `task_not_found` / `article_not_found`
- `409` -> `task_conflict`
- `500` -> `internal_error`

### Stable Error Codes

- `invalid_input`
- `invalid_cron_expr`
- `session_missing`
- `session_expired`
- `task_not_found`
- `article_not_found`
- `account_search_failed`
- `content_not_ready`
- `task_run_failed`
- `internal_error`

### Error Response Shape

```json
{
  "code": "invalid_cron_expr",
  "message": "invalid cron expression",
  "traceId": "2a9623df8f9c46f8"
}
```

## Security and Boundaries

- 后端不记录 Cookie、Token、设备密钥等敏感信息
- 前端不直接读取本地文件路径
- 所有微信交互仍通过后端完成
- API 层不信任前端传入的状态字段
- 错误响应不暴露堆栈和内部文件路径

V1 暂不实现用户登录系统，因此默认部署场景应视为受控内部工具。

## Frontend State Strategy

V1 使用轻量状态策略：

- 服务端数据：`@tanstack/vue-query`
- 页面内表单：组件本地状态
- 路由：`vue-router`
- 不在 V1 引入复杂全局业务状态仓库

全局仅保留：

- 当前 session 状态
- 全局 toast 通知
- 当前页面筛选条件

## Testing Plan

### Backend

- API schema 校验测试
- 错误响应格式测试
- session 状态接口测试
- 任务创建/列表/暂停/恢复/立即执行 API 测试
- 文章详情和正文 API 测试

### Frontend

- 页面级交互测试：
  - 任务页加载
  - 新增任务弹层交互
  - 任务运行按钮行为
  - 文章详情页切换 Markdown/TXT
- 关键组件渲染测试
- 基础 API client 测试

## Implementation Sequence

建议实现顺序：

1. FastAPI 基础应用、统一错误模型、健康检查
2. session 状态与任务列表 API
3. 任务创建弹层所需的公众号搜索与创建任务 API
4. 任务运行、暂停、恢复 API
5. 任务详情、任务运行记录、文章列表 API
6. 文章详情与正文 API
7. Vue 前端壳、路由、基础布局
8. Tasks 页面与新增任务弹层
9. Task Detail 与 Article Detail
10. Dashboard 收尾

## Open Constraints Already Resolved

- Web V1 使用 Vue，而不是 React
- 组件体系采用 `shadcn-vue`
- 登录态继续复用 CLI，不在 Web 中实现扫码
- 搜索公众号不做独立页面，收进“新增任务”弹层
- 后端错误响应中的 `code` 使用稳定字符串错误码，而不是 HTTP 数字状态码
