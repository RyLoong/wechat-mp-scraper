import "@testing-library/jest-dom/vitest"
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import App from "./App"
import type {
  ArticleContent,
  ArticleItem,
  NotificationChannelItem,
  NotificationDeliveryItem,
  NotificationProviderList,
  NotificationSubscriptionItem,
  SessionStatus,
  TaskItem,
  TaskRunItem,
  WechatAccountItem,
} from "./types"

const initialSessionStatus: SessionStatus = {
  exists: true,
  hasToken: true,
  status: "available",
}

const initialTasks: TaskItem[] = [
  {
    id: 1,
    wechatAccountId: 1,
    name: "Spring Monitor",
    fakeid: "MzA4Spring",
    accountName: "FlowMail Lab",
    accountAlias: "flowmail-lab",
    cronExpr: "0 */2 * * *",
    enabled: true,
    pausedReason: null,
    lastStatus: "success",
    lastError: null,
    lastRunAt: "2026-05-08 18:20",
    nextRunAt: "2026-05-08 20:00",
  },
  {
    id: 2,
    wechatAccountId: 1,
    name: "pojie_52",
    fakeid: "MjM5Mjc3MDM2Mw==",
    accountName: "吾爱破解论坛",
    accountAlias: "pojie_52",
    cronExpr: "*/30 * * * *",
    enabled: true,
    pausedReason: null,
    lastStatus: "success",
    lastError: null,
    lastRunAt: "2026-05-08 18:30",
    nextRunAt: "2026-05-08 19:00",
  },
  {
    id: 8,
    wechatAccountId: 1,
    name: "ikanxue",
    fakeid: "MjM5NTc2MDYxMw==",
    accountName: "看雪学苑",
    accountAlias: "ikanxue",
    cronExpr: "*/2 * * * *",
    enabled: true,
    pausedReason: null,
    lastStatus: "success",
    lastError: null,
    lastRunAt: "2026-05-09 08:34:59",
    nextRunAt: "2026-05-09T16:36:00+08:00",
  },
]

const initialWechatAccounts: WechatAccountItem[] = [
  {
    id: 1,
    name: "测试账号",
    bizuin: "1",
    slaveUser: "gh_test",
    status: "available",
    lastLoginAt: "2026-05-09 10:00:00",
    lastCheckedAt: null,
    updatedAt: "2026-05-09 10:00:00",
  },
]

const mockArticles: ArticleItem[] = [
  {
    id: 101,
    taskId: 1,
    title: "Spring launch recap",
    url: "https://mp.weixin.qq.com/s/spring-launch-recap",
    publishTime: 1778230800,
    digest: "Spring campaign learnings and next steps.",
    cover: null,
    authorName: "FlowMail Lab",
  },
  {
    id: 202,
    taskId: 2,
    title: "Pojie update",
    url: "https://mp.weixin.qq.com/s/pojie-update",
    publishTime: 1778231800,
    digest: "Pojie task article.",
    cover: null,
    authorName: "吾爱破解论坛",
  },
  {
    id: 409,
    taskId: 5,
    title: "RiskEngine 开源设备指纹和风险监测SDK",
    url: "https://mp.weixin.qq.com/s/pBgmB7BkQTTXb7uwJhiO-A",
    publishTime: 1778234340,
    digest: "看雪论坛作者ID：WsttXm",
    cover: null,
    authorName: "WsttXm",
  },
]

const mockArticleContent: Record<number, ArticleContent> = {
  101: {
    status: "ready",
    hasMarkdown: true,
    hasText: true,
    markdown: "## Spring highlights\n\nThe launch campaign focused on **segmented offers**, clean copy, and fast follow-up.",
    text: "Plain text version of the spring launch recap. The launch campaign focused on segmented offers, clean copy, and fast follow-up.",
  },
}

const mockRuns: TaskRunItem[] = [
  { id: 5001, taskId: 1, status: "success", newCount: 2, errorMsg: null, startedAt: "2026-05-08 18:20", endedAt: "2026-05-08 18:21" },
  { id: 5002, taskId: 2, status: "success", newCount: 21, errorMsg: null, startedAt: "2026-05-08 18:30", endedAt: "2026-05-08 18:31" },
]

const initialChannels: NotificationChannelItem[] = [
  { id: 1, name: "Ops Bark", provider: "bark", configJson: { base_url: "https://bark.example.com", device_key: "masked" }, enabled: true, updatedAt: "2026-05-08 18:05" },
]

const initialSubscriptions: NotificationSubscriptionItem[] = [
  { id: 1, name: "文章通知", category: "article", channelId: 1, taskId: null, enabled: true, level: "active", contentFormat: "markdown", optionsJson: { auto_push_latest: true }, updatedAt: "2026-05-08 18:05" },
]

const mockDeliveries: NotificationDeliveryItem[] = [
  { id: 9001, channelId: 1, title: "Spring launch recap", bodyPreview: "2 new articles from FlowMail Lab", status: "success", attempts: 1, lastError: null, sentAt: "2026-05-08 18:22", createdAt: "2026-05-08 18:22" },
]

const mockNotificationProviders: NotificationProviderList = {
  items: [
    {
      provider: "bark",
      label: "Bark",
      fields: [
        { key: "base_url", label: "Bark URL", type: "url", required: true, default: "https://api.day.app" },
        { key: "device_key", label: "设备 Key", type: "password", required: true },
        { key: "sound", label: "提示音", type: "text", required: false, default: "alarm" },
        { key: "group", label: "分组", type: "text", required: false, default: "wechat-mp-scraper" },
        { key: "level", label: "通知等级", type: "select", required: false, default: "active", options: ["active", "timeSensitive", "passive", "critical"] },
      ],
    },
    {
      provider: "serverchan",
      label: "ServerChan",
      fields: [
        { key: "base_url", label: "ServerChan URL", type: "url", required: true, default: "https://sctapi.ftqq.com" },
        { key: "send_key", label: "SendKey", type: "password", required: true },
      ],
    },
    {
      provider: "pushplus",
      label: "PushPlus",
      fields: [
        { key: "webhook", label: "接口地址", type: "url", required: true, default: "https://www.pushplus.plus/send" },
        { key: "token", label: "Token", type: "password", required: true },
        { key: "topic", label: "群组编码", type: "text", required: false },
        { key: "template", label: "消息模板", type: "select", required: false, default: "markdown", options: ["html", "markdown", "txt", "json"] },
        { key: "channel", label: "发送渠道", type: "text", required: false, default: "wechat" },
      ],
    },
  ],
}

const fetchMock = vi.fn()
let runTaskResponse: Promise<Response> | null = null
let mockConsoleAuthSession = { enabled: true, authenticated: true, username: "admin" as string | null }

class ResizeObserverMock {
  observe() {}
  unobserve() {}
  disconnect() {}
}

function createMatchMediaMock(query: string): MediaQueryList {
  return {
    matches: false,
    media: query,
    onchange: null,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    addListener: vi.fn(),
    removeListener: vi.fn(),
    dispatchEvent: vi.fn(),
  }
}

function jsonResponse(payload: unknown, init?: ResponseInit) {
  return new Response(JSON.stringify(payload), {
    status: 200,
    headers: { "Content-Type": "application/json" },
    ...init,
  })
}

async function chooseAntOption(user: ReturnType<typeof userEvent.setup>, control: HTMLElement, optionName: string) {
  const optionValue = Array.from(control.querySelectorAll("option")).find((option) => option.textContent === optionName)?.value ?? optionName
  fireEvent.change(control, { target: { value: optionValue } })
}

beforeEach(() => {
  runTaskResponse = null
  mockConsoleAuthSession = { enabled: true, authenticated: true, username: "admin" }
  fetchMock.mockReset()
  vi.stubGlobal("ResizeObserver", ResizeObserverMock)
  vi.stubGlobal("matchMedia", vi.fn(createMatchMediaMock))
  const originalGetComputedStyle = window.getComputedStyle
  vi.spyOn(window, "getComputedStyle").mockImplementation((element) => originalGetComputedStyle(element))
  fetchMock.mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    const method = init?.method ?? "GET"

    if (url === "/api/v1/auth/session") {
      return jsonResponse(mockConsoleAuthSession)
    }
    if (url === "/api/v1/auth/logout" && method === "POST") {
      mockConsoleAuthSession = { enabled: true, authenticated: false, username: null }
      return jsonResponse(mockConsoleAuthSession)
    }
    if (url === "/api/v1/session/status") {
      return jsonResponse(initialSessionStatus)
    }
    if (url.startsWith("/api/v1/tasks?")) {
      return jsonResponse({ items: initialTasks, page: 1, pageSize: 20, total: initialTasks.length })
    }
    if (url === "/api/v1/accounts?page=1&pageSize=20") {
      return jsonResponse({ items: initialWechatAccounts, page: 1, pageSize: 20, total: initialWechatAccounts.length })
    }
    if (url === "/api/v1/accounts/1" && method === "PATCH") {
      const payload = init?.body ? JSON.parse(String(init.body)) : {}
      return jsonResponse({ ...initialWechatAccounts[0], name: payload.name ?? initialWechatAccounts[0].name, updatedAt: "2026-05-09 10:05:00" })
    }
    if (url === "/api/v1/tasks/1" && method === "GET") {
      return jsonResponse(initialTasks[0])
    }
    if (url === "/api/v1/tasks/2" && method === "GET") {
      return jsonResponse(initialTasks[1])
    }
    if (url === "/api/v1/tasks/8" && method === "GET") {
      return jsonResponse(initialTasks[2])
    }
    if (url === "/api/v1/tasks/1/articles?page=1&pageSize=10") {
      const items = mockArticles.filter((article) => article.taskId === 1)
      return jsonResponse({ items, page: 1, pageSize: 10, total: items.length })
    }
    if (url === "/api/v1/tasks/1/runs?page=1&pageSize=5") {
      const items = mockRuns.filter((run) => run.taskId === 1)
      return jsonResponse({ items, page: 1, pageSize: 5, total: items.length })
    }
    if (url === "/api/v1/tasks/2/articles?page=1&pageSize=10") {
      const items = mockArticles.filter((article) => article.taskId === 2)
      return jsonResponse({ items, page: 1, pageSize: 10, total: items.length })
    }
    if (url === "/api/v1/tasks/2/runs?page=1&pageSize=5") {
      const items = mockRuns.filter((run) => run.taskId === 2)
      return jsonResponse({ items, page: 1, pageSize: 5, total: items.length })
    }
    if (url === "/api/v1/tasks/8/articles?page=1&pageSize=10") {
      const items = mockArticles.filter((article) => article.id === 409)
      return jsonResponse({ items, page: 1, pageSize: 10, total: items.length })
    }
    if (url === "/api/v1/tasks/8/runs?page=1&pageSize=5") {
      return jsonResponse({ items: [], page: 1, pageSize: 5, total: 0 })
    }
    if (url === "/api/v1/tasks/1/run") {
      return runTaskResponse ?? jsonResponse({ status: "success", newCount: 1 })
    }
    if (url === "/api/v1/tasks/1/pause") {
      return new Response(null, { status: 204 })
    }
    if (url === "/api/v1/articles/101") {
      return jsonResponse(mockArticles[0])
    }
    if (url === "/api/v1/articles/101/content") {
      return jsonResponse(mockArticleContent[101])
    }
    if (url === "/api/v1/notifications/providers") {
      return jsonResponse(mockNotificationProviders)
    }
    if (url === "/api/v1/notifications/channels" && method === "POST") {
      return jsonResponse({ id: 2, name: "Custom Bark", provider: "bark", configJson: { base_url: "https://custom-bark.example.com", device_key: "device-123" }, enabled: true, updatedAt: "2026-05-09 10:00" })
    }
    if (url === "/api/v1/notifications/channels/1" && method === "DELETE") {
      return new Response(null, { status: 204 })
    }
    if (url.startsWith("/api/v1/notifications/channels")) {
      return jsonResponse({ items: initialChannels, page: 1, pageSize: 20, total: initialChannels.length })
    }
    if (url === "/api/v1/notifications/subscriptions" && method === "POST") {
      const payload = init?.body ? JSON.parse(String(init.body)) : {}
      if (payload.name === "重复系统通知") {
        return jsonResponse(
          {
            code: "notification_subscription_conflict",
            message: "同一类型、通道和任务范围的通知订阅已存在。",
            traceId: "trace-duplicate",
          },
          { status: 409 },
        )
      }
      return jsonResponse({ id: 2, name: "系统通知", category: "system", channelId: 1, taskId: null, enabled: true, level: "timeSensitive", contentFormat: "markdown", optionsJson: { system_events: ["task_failed", "session_expired"] }, updatedAt: "2026-05-09 10:01" }, { status: 201 })
    }
    if (url === "/api/v1/notifications/subscriptions/1" && method === "DELETE") {
      return new Response(null, { status: 204 })
    }
    if (url.startsWith("/api/v1/notifications/subscriptions")) {
      return jsonResponse({ items: initialSubscriptions, page: 1, pageSize: 20, total: initialSubscriptions.length })
    }
    if (url.startsWith("/api/v1/notifications/deliveries")) {
      return jsonResponse({ items: mockDeliveries, page: 1, pageSize: 10, total: mockDeliveries.length })
    }
    if (url === "/api/v1/session/login" && method === "POST") {
      const payload = init?.body ? JSON.parse(String(init.body)) : {}
      if (payload.accountName !== undefined) {
        expect(payload.accountName).toBe("主采集账号")
      }
      if (payload.wechatAccountId !== undefined) {
        expect(payload.wechatAccountId).toBe(1)
      }
      return jsonResponse({
        loginId: "login-1",
        status: "pending",
        qrcodeUrl: "https://mp.weixin.qq.com/cgi-bin/scanloginqrcode?action=getqrcode",
        qrcodeImageBase64: "ZmFrZS1xcmNvZGUtaW1hZ2U=",
        createdAt: "2026-05-08 20:40",
        expiresAt: "2026-05-08 20:45",
        errorMessage: null,
        sessionSaved: false,
      })
    }
    if (url === "/api/v1/session/login/login-1") {
      return jsonResponse({
        loginId: "login-1",
        status: "success",
        qrcodeUrl: "https://mp.weixin.qq.com/cgi-bin/scanloginqrcode?action=getqrcode",
        qrcodeImageBase64: "ZmFrZS1xcmNvZGUtaW1hZ2U=",
        createdAt: "2026-05-08 20:40",
        expiresAt: "2026-05-08 20:45",
        errorMessage: null,
        sessionSaved: true,
      })
    }
    if (url === "/api/v1/accounts/search" && method === "POST") {
      const payload = init?.body ? JSON.parse(String(init.body)) : {}
      expect(payload.wechatAccountId).toBe(1)
      return jsonResponse({
        items: [
          {
            fakeid: "Mzk0ODcxODM2Mg==",
            nickname: "Reqable",
            alias: "reqable",
            serviceType: 2,
            verifyStatus: 1,
            signature: "Reqable account",
          },
        ],
      })
    }
    if (url === "/api/v1/tasks" && method === "POST") {
      const payload = init?.body ? JSON.parse(String(init.body)) : {}
      expect(payload.wechatAccountId).toBe(1)
      return jsonResponse({
        id: 12,
        wechatAccountId: 1,
        name: payload.name,
        fakeid: payload.fakeid,
        accountName: payload.accountName,
        accountAlias: payload.accountAlias,
        cronExpr: payload.cronExpr,
        enabled: true,
        pausedReason: null,
        lastStatus: null,
        lastError: null,
        lastRunAt: null,
        nextRunAt: "2026-05-09T20:00:00+08:00",
      }, { status: 201 })
    }

    return jsonResponse({ code: "not_found", message: `Unhandled mock request: ${method} ${url}` }, { status: 404 })
  })
  vi.stubGlobal("fetch", fetchMock)
})

afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

describe("React frontend API integration", () => {
  it("shows only the login screen before console authentication", async () => {
    mockConsoleAuthSession = { enabled: true, authenticated: false, username: null }

    render(<App />)

    expect(await screen.findByRole("heading", { name: "运营控制台登录" })).toBeInTheDocument()
    expect(screen.queryByTestId("flowmail-sidebar")).not.toBeInTheDocument()
    expect(screen.queryByTestId("flowmail-header")).not.toBeInTheDocument()
    expect(screen.queryByRole("heading", { name: "仪表盘" })).not.toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "采集任务" })).not.toBeInTheDocument()
    expect(fetchMock).not.toHaveBeenCalledWith("/api/v1/tasks?page=1&pageSize=20", { credentials: "same-origin" })
  })

  it("renders the compact dashboard shell after loading API data", async () => {
    render(<App />)

    expect(await screen.findByRole("heading", { name: "仪表盘" })).toBeInTheDocument()
    expect(screen.queryByText("查看会话健康、任务节奏和最新文章产出。")).not.toBeInTheDocument()
    expect(screen.queryByText("控制台沿用现有后端接口，并整理为日常运营可快速查看的工作台。")).not.toBeInTheDocument()
    expect(screen.getByText("公众号采集")).toBeInTheDocument()
    expect(screen.getByTestId("flowmail-sidebar")).toHaveClass("lg:w-[260px]")
    expect(screen.getByTestId("flowmail-header")).toHaveClass("min-h-[72px]")
    expect(screen.getByRole("button", { name: "采集任务" })).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "账户会话" })).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "通知管理" })).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "扫码登录" })).not.toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "文章预览" })).not.toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "控制台登录" })).not.toBeInTheDocument()
    expect(screen.queryByRole("button", { name: /获取 AI 洞察/i })).not.toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledWith("/api/v1/tasks?page=1&pageSize=20", { credentials: "same-origin" })
  })

  it("logs out from the sidebar account control", async () => {
    const user = userEvent.setup()
    render(<App />)

    await screen.findByRole("heading", { name: "仪表盘" })
    await user.click(screen.getByRole("button", { name: "退出登录" }))

    expect(await screen.findByRole("heading", { name: "运营控制台登录" })).toBeInTheDocument()
    expect(screen.queryByTestId("flowmail-sidebar")).not.toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledWith("/api/v1/auth/logout", {
      method: "POST",
      credentials: "same-origin",
    })
  })

  it("collapses and expands the sidebar from the sidebar control", async () => {
    const user = userEvent.setup()
    render(<App />)

    await screen.findByRole("heading", { name: "仪表盘" })
    await user.click(screen.getByRole("button", { name: "收起侧边栏" }))

    expect(screen.getByTestId("flowmail-sidebar")).toHaveClass("lg:w-[84px]")
    expect(screen.queryByText("公众号采集")).not.toBeInTheDocument()

    await user.click(screen.getByRole("button", { name: "展开侧边栏" }))
    expect(screen.getByTestId("flowmail-sidebar")).toHaveClass("lg:w-[260px]")
    expect(screen.getByText("公众号采集")).toBeInTheDocument()
  })

  it("opens the clicked dashboard task instead of the previously selected task", async () => {
    const user = userEvent.setup()
    render(<App />)

    await screen.findByRole("heading", { name: "仪表盘" })
    await user.click(screen.getByRole("button", { name: /pojie_52/i }))

    expect(await screen.findByRole("heading", { name: "pojie_52" })).toBeInTheDocument()
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith("/api/v1/tasks/2", { credentials: "same-origin" }))
  })

  it("shows fakeid article history when a task was recreated", async () => {
    const user = userEvent.setup()
    render(<App />)

    await screen.findByRole("heading", { name: "仪表盘" })
    await user.click(screen.getByRole("button", { name: "采集任务" }))
    await user.click(screen.getByRole("button", { name: /打开任务 ikanxue/i }))

    expect(await screen.findByRole("heading", { name: "ikanxue" })).toBeInTheDocument()
    expect(screen.getByText("RiskEngine 开源设备指纹和风险监测SDK")).toBeInTheDocument()
  })

  it("calls task action APIs and shows copied feedback", async () => {
    const user = userEvent.setup()
    render(<App />)

    await screen.findByRole("heading", { name: "仪表盘" })
    await user.click(screen.getByRole("button", { name: "采集任务" }))
    expect(screen.getByRole("heading", { name: "采集任务" })).toBeInTheDocument()

    await user.click(screen.getAllByRole("button", { name: "立即运行" })[0])
    expect(await screen.findByText(/任务运行完成/i)).toBeInTheDocument()

    await user.click(screen.getAllByRole("button", { name: "暂停" })[0])
    expect(await screen.findByText(/任务已暂停/i)).toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledWith("/api/v1/tasks/1/pause", expect.objectContaining({ method: "POST" }))
  })

  it("shows disabled in-progress feedback while a task action is running", async () => {
    const user = userEvent.setup()
    let resolveRun!: (response: Response) => void
    runTaskResponse = new Promise((resolve) => {
      resolveRun = resolve
    })
    render(<App />)

    await screen.findByRole("heading", { name: "仪表盘" })
    await user.click(screen.getByRole("button", { name: "采集任务" }))

    const clickPromise = user.click(screen.getAllByRole("button", { name: "立即运行" })[0])
    const runningButton = await screen.findByRole("button", { name: "运行中..." })
    expect(runningButton).toBeDisabled()

    resolveRun(jsonResponse({ status: "success", newCount: 1 }))
    await clickPromise
    expect(await screen.findByText(/任务运行完成/i)).toBeInTheDocument()
  })

  it("creates a task with the selected WeChat login account", async () => {
    const user = userEvent.setup()
    render(<App />)

    await screen.findByRole("heading", { name: "仪表盘" })
    await user.click(screen.getByRole("button", { name: "采集任务" }))
    await user.click(screen.getByRole("button", { name: "新建任务" }))
    const dialog = within(screen.getByText("创建任务").closest("div")!.parentElement!)

    await user.type(dialog.getByPlaceholderText("公众号名称或关键词"), "reqable")
    await user.click(dialog.getByRole("button", { name: "搜索公众号" }))
    await user.click(await dialog.findByRole("button", { name: "使用该账号" }))
    await user.click(dialog.getByRole("button", { name: "创建任务" }))

    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/accounts/search",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ keyword: "reqable", wechatAccountId: 1 }),
      }),
    ))
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/tasks",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({
          wechatAccountId: 1,
          name: "reqable",
          fakeid: "Mzk0ODcxODM2Mg==",
          accountName: "Reqable",
          accountAlias: "reqable",
          cronExpr: "*/30 * * * *",
        }),
      }),
    ))
  })

  it("validates notification channel forms before API calls", async () => {
    const user = userEvent.setup()
    render(<App />)

    await screen.findByRole("heading", { name: "仪表盘" })
    await user.click(screen.getByRole("button", { name: "通知管理" }))
    expect(screen.getByRole("heading", { name: "通知通道与订阅" })).toBeInTheDocument()

    await user.click(screen.getByRole("button", { name: "创建通道" }))
    expect(screen.getByRole("dialog")).toBeInTheDocument()
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "创建通道" }))
    expect(within(screen.getByRole("dialog")).getByText("请输入通道名称。")).toBeInTheDocument()
  })

  it("creates notification channels from provider schema fields", async () => {
    const user = userEvent.setup()
    render(<App />)

    await screen.findByRole("heading", { name: "仪表盘" })
    await user.click(screen.getByRole("button", { name: "通知管理" }))
    expect(screen.getByText("https://bark.example.com")).toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "创建通道" }))
    const dialog = within(screen.getByRole("dialog"))

    await user.type(dialog.getByLabelText("通道名称"), "Custom Bark")
    await user.clear(dialog.getByLabelText("Bark URL"))
    await user.type(dialog.getByLabelText("Bark URL"), "https://custom-bark.example.com")
    await user.type(dialog.getByLabelText("设备 Key"), "device-123")
    await user.clear(dialog.getByLabelText("提示音"))
    await user.type(dialog.getByLabelText("提示音"), "minuet")
    await user.clear(dialog.getByLabelText("分组"))
    await user.type(dialog.getByLabelText("分组"), "ops")
    await chooseAntOption(user, dialog.getByLabelText("通知等级"), "timeSensitive")
    await user.click(dialog.getByRole("button", { name: /创建通道/i }))

    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/notifications/channels",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({
          name: "Custom Bark",
          provider: "bark",
          configJson: {
            base_url: "https://custom-bark.example.com",
            device_key: "device-123",
            sound: "minuet",
            group: "ops",
            level: "timeSensitive",
          },
          enabled: true,
        }),
      }),
    ))

    await user.click(screen.getByRole("button", { name: "创建通道" }))
    const nextDialog = within(screen.getByRole("dialog"))
    await chooseAntOption(user, nextDialog.getByLabelText("服务商"), "ServerChan")
    expect(nextDialog.getByLabelText("ServerChan URL")).toHaveValue("https://sctapi.ftqq.com")
    expect(nextDialog.getByLabelText("SendKey")).toBeInTheDocument()

    await chooseAntOption(user, nextDialog.getByLabelText("服务商"), "PushPlus")
    expect(nextDialog.getByLabelText("接口地址")).toHaveValue("https://www.pushplus.plus/send")
    expect(nextDialog.getByLabelText("Token")).toBeInTheDocument()
    expect(nextDialog.getByLabelText("消息模板")).toHaveValue("markdown")
  })

  it("shows a newly created notification channel when creating a subscription", async () => {
    const user = userEvent.setup()
    render(<App />)

    await screen.findByRole("heading", { name: "仪表盘" })
    await user.click(screen.getByRole("button", { name: "通知管理" }))
    await user.click(screen.getByRole("button", { name: "创建通道" }))
    const channelDialog = within(screen.getByRole("dialog"))

    await user.type(channelDialog.getByLabelText("通道名称"), "Custom Bark")
    await user.type(channelDialog.getByLabelText("设备 Key"), "device-123")
    await user.click(channelDialog.getByRole("button", { name: /创建通道/i }))

    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument())
    await user.click(screen.getByRole("button", { name: "创建订阅" }))
    const subscriptionDialog = within(screen.getByRole("dialog"))

    expect(subscriptionDialog.getByLabelText("通知通道")).toHaveDisplayValue("Custom Bark")
    expect(subscriptionDialog.getAllByText("Custom Bark").length).toBeGreaterThan(0)
  })

  it("creates and deletes notification subscriptions from the management page", async () => {
    const user = userEvent.setup()
    render(<App />)

    await screen.findByRole("heading", { name: "仪表盘" })
    await user.click(screen.getByRole("button", { name: "通知管理" }))

    expect(screen.getAllByText("文章通知").length).toBeGreaterThan(0)
    expect(screen.queryByText("new_articles")).not.toBeInTheDocument()

    await user.click(screen.getByRole("button", { name: "创建订阅" }))
    const dialog = within(screen.getByRole("dialog"))
    await chooseAntOption(user, dialog.getByLabelText("订阅类型"), "系统通知")
    await user.click(dialog.getByRole("button", { name: /创建订阅/i }))
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/notifications/subscriptions",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({
          name: "系统通知",
          category: "system",
          channelId: 1,
          taskId: null,
          enabled: true,
          level: "timeSensitive",
          contentFormat: "markdown",
          optionsJson: { system_events: ["task_failed", "session_expired"] },
        }),
      }),
    ))

    await user.click(screen.getByRole("button", { name: "删除订阅 文章通知" }))
    expect(await screen.findByText("通知订阅已删除。")).toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/notifications/subscriptions/1",
      expect.objectContaining({ method: "DELETE" }),
    )

    await user.click(screen.getByRole("button", { name: "删除通道 Ops Bark" }))
    expect(await screen.findByText("通知通道已删除。")).toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/notifications/channels/1",
      expect.objectContaining({ method: "DELETE" }),
    )
  })

  it("shows backend duplicate subscription conflicts in the subscription dialog", async () => {
    const user = userEvent.setup()
    render(<App />)

    await screen.findByRole("heading", { name: "仪表盘" })
    await user.click(screen.getByRole("button", { name: "通知管理" }))
    await user.click(screen.getByRole("button", { name: "创建订阅" }))

    const dialog = within(screen.getByRole("dialog"))
    await user.clear(dialog.getByLabelText("订阅名称"))
    await user.type(dialog.getByLabelText("订阅名称"), "重复系统通知")
    await chooseAntOption(user, dialog.getByLabelText("订阅类型"), "系统通知")
    await user.click(dialog.getByRole("button", { name: /创建订阅/i }))

    expect(await dialog.findByText("同一类型、通道和任务范围的通知订阅已存在。")).toBeInTheDocument()
  })

  it("loads article detail through API and switches preview tabs", async () => {
    const user = userEvent.setup()
    render(<App />)

    await screen.findByRole("heading", { name: "仪表盘" })
    await user.click(screen.getByRole("button", { name: "采集任务" }))
    await user.click(screen.getByRole("button", { name: /打开任务 Spring Monitor/i }))
    let breadcrumb = within(screen.getByRole("navigation", { name: "面包屑导航" }))
    expect(breadcrumb.getByRole("button", { name: "采集任务" })).toBeInTheDocument()
    expect(breadcrumb.getByText("任务详情")).toBeInTheDocument()
    await user.click(await screen.findByRole("button", { name: /打开文章 Spring launch recap/i }))

    expect(await screen.findByRole("heading", { name: "Spring launch recap" })).toBeInTheDocument()
    breadcrumb = within(screen.getByRole("navigation", { name: "面包屑导航" }))
    expect(breadcrumb.getByRole("button", { name: "采集任务" })).toBeInTheDocument()
    expect(breadcrumb.getByRole("button", { name: "任务详情" })).toBeInTheDocument()
    expect(breadcrumb.getByText("文章详情")).toBeInTheDocument()
    expect(screen.getByText("Markdown 预览")).toBeInTheDocument()
    expect(screen.getByText("Spring highlights")).toBeInTheDocument()

    await user.click(screen.getByText("TXT"))
    expect(screen.getByText(/Plain text version of the spring launch recap/i)).toBeInTheDocument()

    await user.click(breadcrumb.getByRole("button", { name: "任务详情" }))
    expect(await screen.findByRole("heading", { name: "Spring Monitor" })).toBeInTheDocument()
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith("/api/v1/articles/101", { credentials: "same-origin" }))
  })

  it("renders the backend QR image when starting operator login", async () => {
    const user = userEvent.setup()
    render(<App />)

    await screen.findByRole("heading", { name: "仪表盘" })
    await user.click(screen.getByRole("button", { name: "账户会话" }))
    await user.click(screen.getByRole("button", { name: "扫码添加账号" }))
    await user.click(screen.getByRole("button", { name: "开始登录" }))

    const qrImage = await screen.findByRole("img", { name: "微信登录二维码" })
    expect(qrImage).toHaveAttribute("src", "data:image/png;base64,ZmFrZS1xcmNvZGUtaW1hZ2U=")
  })

  it("starts login with an account name and refreshes login status automatically", async () => {
    const user = userEvent.setup()
    render(<App />)

    await screen.findByRole("heading", { name: "仪表盘" })
    await user.click(screen.getByRole("button", { name: "账户会话" }))
    await user.click(screen.getByRole("button", { name: "扫码添加账号" }))
    await user.type(screen.getByLabelText("账号名称"), "主采集账号")
    await user.click(screen.getByRole("button", { name: "开始登录" }))

    expect(await screen.findByText("登录成功", {}, { timeout: 3000 })).toBeInTheDocument()
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/session/login",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ accountName: "主采集账号" }),
      }),
    ))
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/session/login/login-1",
      { credentials: "same-origin" },
    ))
    expect(screen.queryByRole("img", { name: "微信登录二维码" })).not.toBeInTheDocument()
    expect(screen.getByText("登录已完成，二维码已失效。")).toBeInTheDocument()
    expect(screen.getByText("暂无二维码地址。")).toBeInTheDocument()
  })

  it("updates a WeChat account display name from the account list", async () => {
    const user = userEvent.setup()
    render(<App />)

    await screen.findByRole("heading", { name: "仪表盘" })
    await user.click(screen.getByRole("button", { name: "账户会话" }))
    await user.click(screen.getByRole("button", { name: "编辑" }))
    const dialog = within(screen.getByRole("dialog"))
    await user.clear(dialog.getByLabelText("账号名称"))
    await user.type(dialog.getByLabelText("账号名称"), "主采集账号")
    await user.click(dialog.getByRole("button", { name: "保存" }))

    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/accounts/1",
      expect.objectContaining({
        method: "PATCH",
        body: JSON.stringify({ name: "主采集账号" }),
      }),
    ))
  })

  it("starts login refresh for an existing WeChat account without creating a new account", async () => {
    const user = userEvent.setup()
    render(<App />)

    await screen.findByRole("heading", { name: "仪表盘" })
    await user.click(screen.getByRole("button", { name: "账户会话" }))
    await user.click(screen.getByRole("button", { name: "更新会话" }))

    expect(await screen.findByRole("heading", { name: "更新微信账号会话" })).toBeInTheDocument()
    expect(screen.getByLabelText("账号名称")).toHaveValue("测试账号")
    await user.clear(screen.getByLabelText("账号名称"))
    await user.type(screen.getByLabelText("账号名称"), "主采集账号")
    await user.click(screen.getByRole("button", { name: "开始登录" }))

    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/session/login",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ accountName: "主采集账号", wechatAccountId: 1 }),
      }),
    ))
  })
})
