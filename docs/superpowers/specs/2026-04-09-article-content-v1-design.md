# WeChat MP Scraper Article Content V1 Design

## Goal

在现有“文章列表增量抓取”闭环的基础上，补齐正文抓取能力：

- 抓取单篇公众号文章正文页面
- 提取正文主内容并保存原始 HTML
- 生成 Markdown 与 TXT 两种可消费产物
- 将正文抓取状态纳入数据库管理
- 在任务执行时仅对新增文章自动补抓正文
- 提供手动补抓命令处理失败或待抓取正文

V1 明确不包含图片本地化、视频/音频完整还原、复杂微信组件高保真转换、Web UI 管理页。

## Scope

### In Scope

- 为文章新增正文抓取状态与结果存储
- 新增 `article_contents` 表
- 保存正文原始 HTML 到数据库
- 将 Markdown / TXT 落盘到 `data/articles/<article_id>/`
- 任务执行时对新增文章自动抓正文
- 提供单篇抓取与批量补抓 CLI
- 失败记录、状态回写与重试入口

### Out of Scope

- 历史文章自动全量补抓
- 图片下载到本地
- 媒体资源镜像
- 复杂卡片组件结构化还原
- 正文抓取失败通知
- Web 页面管理入口

## Key Decisions

### 1. 使用混合存储

正文能力采用“数据库 + 文件系统”混合方案：

- 数据库存：
  - 原始 HTML
  - 抓取状态
  - 抓取错误
  - 文件路径
  - 内容哈希
- 文件系统存：
  - `content.md`
  - `content.txt`

这样可以同时满足：

- 保留可重放的原始底稿
- 避免将大文本全塞入 SQLite
- 后续转换规则变化时可从 HTML 重新生成产物

### 2. 不改造现有 `articles` 表语义

`articles` 仍然只保存文章列表元数据，不混入大文本字段。

正文抓取结果单独落到 `article_contents` 表，避免：

- 元数据表膨胀
- 列表查询性能下降
- 文章发现与正文抓取职责耦合

### 3. 任务自动抓正文只处理新增文章

调度任务或 `task run` 执行时：

- 先完成文章列表抓取与增量入库
- 仅对本次真正新增的文章建立正文抓取记录并尝试抓取

这样可以避免每次任务执行都回扫历史文章，减少风控压力与无效请求。

### 4. 正文抓取失败不影响任务主流程成功

正文抓取是“新增文章后置动作”，不是列表抓取的主成功条件。

因此：

- 列表抓取成功、正文部分失败时，任务仍记为 `success`
- 失败正文在 `article_contents.fetch_status` 中单独记录
- 后续通过独立 CLI 补抓

### 5. Markdown 为主消费格式，TXT 由 Markdown 降级生成

转换链固定为：

`HTML -> Markdown -> TXT`

原因：

- 避免 HTML 和 TXT 两套独立转换逻辑分叉
- Markdown 更适合作为长期主输出格式
- TXT 可作为兼容导出格式

## Proposed Architecture

### Module Layout

```text
src/wechat_mp_scraper/
├── api/
│   └── article_content.py        # 正文抓取与页面提取
├── db/
│   ├── database.py
│   └── repositories/
│       ├── article_repo.py
│       └── article_content_repo.py
├── services/
│   ├── task_execution_service.py
│   └── article_content_service.py
├── utils/
│   └── content_transform.py      # HTML -> Markdown -> TXT
└── cli.py
```

### Responsibilities

- `api/article_content.py`
  - 请求公众号文章页面
  - 提取正文主容器与基础页面信息
  - 返回结构化抓取结果
- `db/repositories/article_content_repo.py`
  - 创建正文抓取记录
  - 更新抓取状态
  - 查询 `pending / failed / success`
- `services/article_content_service.py`
  - 协调正文抓取、转换、落盘、状态更新
  - 提供单篇抓取与批量补抓入口
- `services/task_execution_service.py`
  - 在新增文章入库后触发正文抓取
- `utils/content_transform.py`
  - 正文 HTML 提取后转换为 Markdown
  - 再由 Markdown 生成 TXT
- `cli.py`
  - 暴露 `content` 子命令

## Data Model

### article_contents

新增正文表，和 `articles` 一对一关联。

字段：

- `id`
- `article_id`，唯一，关联 `articles.id`
- `source_url`
- `content_html`
- `content_hash`
- `fetch_status`
- `fetch_error`
- `markdown_path`
- `text_path`
- `fetched_at`
- `created_at`
- `updated_at`

说明：

- `fetch_status` 取值建议：
  - `pending`
  - `success`
  - `failed`
- `content_hash` 用于标识正文 HTML 是否变化，便于未来重抓或重转换
- `markdown_path`、`text_path` 记录相对路径，根目录固定为 `data_dir`

### File Layout

正文产物目录固定为：

```text
data/articles/<article_id>/
├── content.md
└── content.txt
```

说明：

- 目录按 `article_id` 分隔，路径稳定
- V1 不保存 `content.html` 文件，因为 HTML 已入库

## Execution Flow

### Automatic Content Fetch Flow

1. 调度任务或 `task run` 执行文章列表抓取
2. 将新增文章写入 `articles`
3. 为每篇新增文章创建 `article_contents(status=pending)`
4. 逐篇抓取文章页面
5. 提取正文主内容和页面基础信息
6. 将原始正文 HTML 存入 `article_contents.content_html`
7. 计算 `content_hash`
8. 转换为 Markdown
9. 由 Markdown 生成 TXT
10. 将 `content.md` 与 `content.txt` 落盘
11. 更新 `article_contents` 为 `success`
12. 如果单篇失败：
    - `fetch_status = failed`
    - 写入 `fetch_error`
    - 继续处理下一篇

### Manual Recovery Flow

手动补抓命令只处理以下目标之一：

- 指定 `article_id`
- 指定 `task_id` 下所有 `pending`
- 指定 `task_id` 下所有 `failed`

批量补抓时：

- 每篇单独处理
- 单篇失败不阻断后续文章
- 结束后输出成功数、失败数、跳过数

## HTML Extraction Rules

V1 以稳定为优先，只提取正文主内容，不追求微信页面全量还原。

提取结果需要覆盖：

- 页面标题
- 作者
- 公众号名
- 发布时间
- 正文主 HTML
- 原始文章 URL

实现约束：

- `content_html` 保存完整的 `<div id="js_content">...</div>` 容器，而不是只保存内部片段
- 这样数据库中的 HTML 可以作为后续重转换与排查时的稳定原始底稿

不保留：

- 导航栏
- 页面脚本
- 与正文无关的装饰性区块

## Markdown And TXT Rules

### Markdown

转换规则：

- 标题转 `#`
- 小标题转 `## / ###`
- 段落转普通段落
- 图片保留原始 URL
- 链接转 Markdown 链接
- 引用转 `>`
- 列表转标准 Markdown 列表

复杂组件降级为普通文本块，不做高保真还原。

### TXT

TXT 不直接由 HTML 生成，统一由 Markdown 再降级生成。

这样可以：

- 减少双份转换逻辑
- 保持 Markdown 和 TXT 语义一致

## CLI Surface

V1 新增 `content` 子命令。

### 单篇抓取

```bash
uv run scraper content fetch --article-id 123
```

输出：

- 抓取状态
- Markdown 路径
- TXT 路径

### 批量补抓待处理正文

```bash
uv run scraper content fetch-pending --task-id 7
```

### 批量补抓失败正文

```bash
uv run scraper content fetch-failed --task-id 7
```

输出：

- 每篇进度行
- 最终汇总：成功数 / 失败数 / 跳过数

## Error Handling

- 登录态失效：
  - 沿用现有 `MissingSessionError` / session-expired 语义
  - 正文抓取失败记录到 `article_contents.fetch_error`
- 单篇正文抓取失败：
  - 不影响本次任务整体 `success`
- 转换失败：
  - 记为 `failed`
  - 保存原始 HTML，便于后续重试
- 文件落盘失败：
  - 记为 `failed`
  - 错误信息写入 `fetch_error`

## Testing Strategy

### Unit Tests

- 正文页面解析
- HTML 主内容提取
- Markdown 转换
- TXT 生成
- `article_content_repo` 的状态流转
- 单篇抓取成功 / 失败路径

### Integration Tests

- 任务执行后仅对新增文章抓正文
- 手动补抓 `pending / failed`
- 文件落盘路径正确
- 失败时数据库状态正确

## Future Extensions

- 重新转换 Markdown / TXT 而不重抓 HTML
- 图片下载和本地化
- 更高质量的微信组件还原
- Web UI 中的正文补抓与预览
