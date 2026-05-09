# wechat-mp-scraper

微信公众号文章采集、归档与通知控制台。

wechat-mp-scraper 面向个人备份和内部运营场景，提供微信公众平台扫码登录、多账号会话管理、公众号搜索、定时采集、正文转换、通知推送和 Web 控制台。项目默认使用 SQLite 存储，支持 CLI、FastAPI 后端、APScheduler 调度器和 React 前端。

> 使用本项目前，请确认你拥有相关账号和数据的授权，并遵守微信公众平台规则、内容版权要求和所在地法律法规。

## 特性

- 多微信账号扫码登录，会话独立保存，账号过期后可原地更新会话
- 通过已登录账号搜索公众号，选择公众号后创建采集任务
- 支持 Cron 定时采集、立即运行、暂停、恢复和删除任务
- 任务按账号排队执行，避免同一账号并发请求微信接口
- 增量保存文章列表，自动补抓新增文章正文
- 文章正文转换为 Markdown 和 TXT，便于归档、检索和通知
- 通知通道和订阅可在页面配置，支持 Bark、ServerChan、PushPlus
- 通知采用 outbox 模式，业务写事件，调度器异步投递
- React + Tailwind CSS + Ant Design 控制台，覆盖账户、任务、文章和通知管理
- Docker Compose 一键启动 API、调度器和前端

## 目录

- [工作原理](#工作原理)
- [系统架构](#系统架构)
- [快速开始](#快速开始)
- [Docker Compose](#docker-compose)
- [配置](#配置)
- [CLI](#cli)
- [API](#api)
- [数据目录](#数据目录)
- [开发与测试](#开发与测试)
- [安全与合规](#安全与合规)
- [License](#license)

## 工作原理

项目不会内置任何微信凭证。用户需要先通过控制台或 CLI 扫码登录微信公众平台，后端会把登录态保存到本地 `data/sessions/account-<id>.json`。每个采集任务都会绑定一个微信账号 id，因此任务执行时可以找到对应账号的 session 文件，并使用该账号访问公众号后台接口。

创建任务时，系统先用选定的微信账号搜索公众号，拿到公众号 `fakeid`。`fakeid` 是后续分页获取该公众号历史文章列表的关键标识。任务保存后，调度器根据 Cron 表达式计算下次运行时间，到点后执行采集流程。

采集流程分为三步：

1. 读取任务绑定的微信账号会话，构造微信公众平台请求客户端。
2. 以任务的 `fakeid` 拉取文章列表，并按文章链接、发布时间等信息做增量入库。
3. 对新增文章抓取正文 HTML，转换为 Markdown 和 TXT，写入数据库和 `data/articles/<article_id>/`。

通知流程与采集流程解耦。任务执行产生新文章、失败、会话失效等事件时，业务层先写入通知事件；调度器随后根据通知订阅把事件投递到 Bark、ServerChan 或 PushPlus。这样即使通知平台短暂失败，也不会阻塞任务入库。

账号过期时，不需要删除任务。进入「账户会话」点击对应账号的「更新会话」，扫码成功后会覆盖原账号会话文件，账号 id 保持不变，已有任务继续使用该账号。

## 系统架构

```mermaid
flowchart LR
  Browser[React 控制台] --> API[FastAPI API]
  CLI[Typer CLI] --> API
  API --> DB[(SQLite)]
  API --> Sessions[data/sessions]
  Scheduler[APScheduler 调度器] --> DB
  Scheduler --> Sessions
  Scheduler --> WeChat[微信公众平台接口]
  Scheduler --> Articles[data/articles]
  Scheduler --> Notify[通知服务商]
```

核心组件：

- `frontend/`：React 控制台，负责账户、任务、文章和通知管理。
- `src/wechat_mp_scraper/api/`：FastAPI 后端，提供 Web API 和控制台静态资源入口。
- `src/wechat_mp_scraper/scheduler/`：调度器，负责 Cron 任务触发和账号级排队。
- `src/wechat_mp_scraper/services/`：业务服务，封装任务执行、正文抓取、通知分发等规则。
- `src/wechat_mp_scraper/db/repositories/`：SQLite 数据访问层。
- `src/wechat_mp_scraper/wechat_mp/`：微信公众平台请求和响应解析逻辑。

## 快速开始

准备依赖：

```bash
uv sync
cd frontend
npm install
cd ..
```

创建本地配置：

```bash
cp config.example.yaml config.yaml
mkdir -p data
```

启动后端 API：

```bash
PYTHONPATH=src uv run uvicorn wechat_mp_scraper.api.app:app --reload --host 127.0.0.1 --port 8000
```

启动前端：

```bash
cd frontend
npm run dev
```

本地开发时，前端通过 `/api/v1/...` 访问后端。生产或容器部署建议使用 Docker Compose 中的 Nginx 反向代理。

## Docker Compose

准备配置和数据目录：

```bash
cp config.example.yaml config.yaml
mkdir -p data
```

启动整套服务：

```bash
docker compose up -d --build
```

默认端口：

- 控制台：`http://127.0.0.1:15303`
- API：`http://127.0.0.1:15304`
- 健康检查：`http://127.0.0.1:15304/api/v1/health`

常用命令：

```bash
docker compose ps
docker compose logs -f api
docker compose logs -f scheduler
docker compose logs -f frontend
docker compose restart api scheduler frontend
docker compose down
```

## 配置

项目默认读取根目录 `config.yaml`。该文件用于本地私有配置，不应提交到 Git。

最小配置：

```yaml
data_dir: data
request_interval_seconds: 1.5

notifications:
  backend: null
```

控制台登录默认强制开启。`web_auth.secret_key` 用于签名控制台 Cookie，必须配置为一段足够长的随机字符串，并保持稳定：

```yaml
web_auth:
  username: admin
  password: change-me
  secret_key: replace-with-a-long-random-secret
  session_ttl_hours: 24
```

通知通道推荐在控制台「通知管理」中创建。后端会暴露服务商 schema，前端根据 schema 动态渲染 Bark、ServerChan、PushPlus 等服务商需要的字段，并把配置保存到 `notification_channels.config_json`。

如果你希望启动时自动创建默认通知通道，可以配置 `notifications.backend`：

```yaml
notifications:
  backend: bark
  bark:
    base_url: https://api.day.app
    device_key: your-device-key
    sound: alarm
    group: wechat-mp-scraper
    level: active
    format: markdown
```

## CLI

扫码登录：

```bash
PYTHONPATH=src uv run scraper login
```

搜索公众号：

```bash
PYTHONPATH=src uv run scraper account search reqable
```

查看文章：

```bash
PYTHONPATH=src uv run scraper article list 'fakeid'
```

创建并执行任务：

```bash
PYTHONPATH=src uv run scraper task add --fakeid 'fakeid' --name reqable-demo --cron '*/5 * * * *' --wechat-account-id 1
PYTHONPATH=src uv run scraper task list
PYTHONPATH=src uv run scraper task run 1
```

正文抓取：

```bash
PYTHONPATH=src uv run scraper content fetch --article-id 123
PYTHONPATH=src uv run scraper content fetch-pending --task-id 1
PYTHONPATH=src uv run scraper content fetch-failed --task-id 1
```

启动调度器：

```bash
PYTHONPATH=src uv run scraper scheduler start
```

## API

主要 API 分组：

- `GET /api/v1/health`
- `GET /api/v1/session/status`
- `POST /api/v1/session/login`
- `GET /api/v1/accounts`
- `POST /api/v1/accounts/search`
- `GET /api/v1/tasks`
- `POST /api/v1/tasks`
- `POST /api/v1/tasks/{id}/run`
- `GET /api/v1/tasks/{id}/articles`
- `GET /api/v1/articles/{id}/content`
- `GET /api/v1/notifications/providers`
- `GET /api/v1/notifications/channels`
- `GET /api/v1/notifications/subscriptions`
- `GET /api/v1/notifications/deliveries`

启动 API 后，也可以访问 FastAPI 自动生成的 OpenAPI 文档：

```text
http://127.0.0.1:8000/docs
```

## 数据目录

运行时数据默认写入 `data/`：

```text
data/
├── session.json
├── sessions/
│   └── account-<id>.json
├── wechat_mp.db
└── articles/
    └── <article_id>/
        ├── content.md
        └── content.txt
```

这些文件可能包含 Cookie、登录态、SQLite 数据库、文章正文和通知配置，请勿提交到 Git。

## 开发与测试

后端测试：

```bash
uv run pytest -q
```

前端测试与构建：

```bash
cd frontend
npm run test -- --run
npm run build
```

技术栈：

- Backend: Python 3.12, FastAPI, Typer, APScheduler, SQLite, aiosqlite
- Frontend: React, TypeScript, Tailwind CSS, Ant Design, Lucide Icons, Vite
- Tooling: uv, pytest, Vitest, Docker Compose

## 安全与合规

- 不要提交 `data/`、`config.yaml`、`.env`、日志、数据库、文章正文或登录会话。
- 不要公开 Cookie、Token、通知服务商密钥或二维码。
- 本项目不会绕过平台授权流程，所有采集都依赖用户扫码后的本地会话。
- 使用者需要自行确保采集、存储、转发和通知行为符合平台规则、版权要求和适用法律。

## License

MIT. See [LICENSE](LICENSE).
