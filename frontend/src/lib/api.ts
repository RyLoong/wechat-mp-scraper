import type {
  AccountItem,
  ArticleContent,
  ArticleItem,
  NotificationChannelItem,
  NotificationChannelProvider,
  NotificationDeliveryItem,
  NotificationProviderList,
  NotificationSubscriptionCategory,
  NotificationSubscriptionItem,
  SessionStatus,
  TaskItem,
  TaskRunItem,
  WebLogin,
  WechatAccountItem,
} from "../types"

export type ApiErrorPayload = {
  code: string
  message: string
  traceId?: string
}

export class ApiError extends Error {
  code: string
  traceId?: string

  constructor(payload: ApiErrorPayload) {
    super(payload.message)
    this.name = "ApiError"
    this.code = payload.code
    this.traceId = payload.traceId
  }
}

export type ListResponse<T> = {
  items: T[]
  page: number
  pageSize: number
  total: number
}

export type ConsoleAuthSession = {
  enabled: boolean
  authenticated: boolean
  username: string | null
}

export type TaskRunNowResponse = {
  status: string
  newCount: number
}

export type CurrentWebLoginResponse = {
  login: WebLogin | null
}

async function parseResponse<T>(response: Response): Promise<T> {
  if (response.status === 204) {
    return undefined as T
  }

  const contentType = response.headers.get("content-type") ?? ""
  if (!contentType.includes("application/json")) {
    throw new ApiError({
      code: "invalid_api_response",
      message: `${response.url || "API"} 返回了非 JSON 响应：${contentType || "未知内容类型"}。`,
    })
  }

  const payload = await response.json()
  if (!response.ok) {
    throw new ApiError(payload)
  }
  return payload as T
}

function getJson<T>(path: string): Promise<T> {
  return fetch(path, { credentials: "same-origin" }).then(parseResponse<T>)
}

function sendJson<T>(path: string, method: string, payload?: unknown): Promise<T> {
  return fetch(path, {
    method,
    credentials: "same-origin",
    headers: payload === undefined ? undefined : { "Content-Type": "application/json" },
    body: payload === undefined ? undefined : JSON.stringify(payload),
  }).then(parseResponse<T>)
}

export function getConsoleAuthSession(): Promise<ConsoleAuthSession> {
  return getJson<ConsoleAuthSession>("/api/v1/auth/session")
}

export function loginConsole(payload: { username: string; password: string }): Promise<ConsoleAuthSession> {
  return sendJson<ConsoleAuthSession>("/api/v1/auth/login", "POST", payload)
}

export function logoutConsole(): Promise<ConsoleAuthSession> {
  return sendJson<ConsoleAuthSession>("/api/v1/auth/logout", "POST")
}

export function getSessionStatus(): Promise<SessionStatus> {
  return getJson<SessionStatus>("/api/v1/session/status")
}

export function listTasks(enabled?: boolean): Promise<ListResponse<TaskItem>> {
  const search = new URLSearchParams({ page: "1", pageSize: "20" })
  if (enabled !== undefined) {
    search.set("enabled", String(enabled))
  }
  return getJson<ListResponse<TaskItem>>(`/api/v1/tasks?${search.toString()}`)
}

export function getTask(taskId: number | string): Promise<TaskItem> {
  return getJson<TaskItem>(`/api/v1/tasks/${taskId}`)
}

export function searchAccounts(keyword: string, wechatAccountId: number): Promise<{ items: AccountItem[] }> {
  return sendJson<{ items: AccountItem[] }>("/api/v1/accounts/search", "POST", { keyword, wechatAccountId })
}

export function listWechatAccounts(page = 1, pageSize = 20): Promise<ListResponse<WechatAccountItem>> {
  return getJson<ListResponse<WechatAccountItem>>(`/api/v1/accounts?page=${page}&pageSize=${pageSize}`)
}

export function deleteWechatAccount(accountId: number): Promise<void> {
  return sendJson<void>(`/api/v1/accounts/${accountId}`, "DELETE")
}

export function updateWechatAccount(accountId: number, payload: { name?: string; status?: string }): Promise<WechatAccountItem> {
  return sendJson<WechatAccountItem>(`/api/v1/accounts/${accountId}`, "PATCH", payload)
}

export function createTask(payload: {
  wechatAccountId: number
  name: string
  fakeid: string
  accountName: string
  accountAlias: string | null
  cronExpr: string
}): Promise<TaskItem> {
  return sendJson<TaskItem>("/api/v1/tasks", "POST", payload)
}

export function pauseTask(taskId: number | string): Promise<void> {
  return sendJson<void>(`/api/v1/tasks/${taskId}/pause`, "POST")
}

export function resumeTask(taskId: number | string): Promise<void> {
  return sendJson<void>(`/api/v1/tasks/${taskId}/resume`, "POST")
}

export function runTaskNow(taskId: number | string): Promise<TaskRunNowResponse> {
  return sendJson<TaskRunNowResponse>(`/api/v1/tasks/${taskId}/run`, "POST")
}

export function deleteTask(taskId: number | string): Promise<void> {
  return sendJson<void>(`/api/v1/tasks/${taskId}`, "DELETE")
}

export function listTaskRuns(taskId: number | string, page = 1, pageSize = 5): Promise<ListResponse<TaskRunItem>> {
  return getJson<ListResponse<TaskRunItem>>(`/api/v1/tasks/${taskId}/runs?page=${page}&pageSize=${pageSize}`)
}

export function listTaskArticles(taskId: number | string, page = 1, pageSize = 10): Promise<ListResponse<ArticleItem>> {
  return getJson<ListResponse<ArticleItem>>(`/api/v1/tasks/${taskId}/articles?page=${page}&pageSize=${pageSize}`)
}

export function getArticle(articleId: number | string): Promise<ArticleItem> {
  return getJson<ArticleItem>(`/api/v1/articles/${articleId}`)
}

export function getArticleContent(articleId: number | string): Promise<ArticleContent> {
  return getJson<ArticleContent>(`/api/v1/articles/${articleId}/content`)
}

export function listNotificationChannels(page = 1, pageSize = 20): Promise<ListResponse<NotificationChannelItem>> {
  return getJson<ListResponse<NotificationChannelItem>>(`/api/v1/notifications/channels?page=${page}&pageSize=${pageSize}`)
}

export function listNotificationProviders(): Promise<NotificationProviderList> {
  return getJson<NotificationProviderList>("/api/v1/notifications/providers")
}

export function createNotificationChannel(payload: {
  name: string
  provider: NotificationChannelProvider
  configJson: Record<string, unknown>
  enabled: boolean
}): Promise<NotificationChannelItem> {
  return sendJson<NotificationChannelItem>("/api/v1/notifications/channels", "POST", payload)
}

export function patchNotificationChannel(channelId: number, payload: { enabled?: boolean }): Promise<NotificationChannelItem> {
  return sendJson<NotificationChannelItem>(`/api/v1/notifications/channels/${channelId}`, "PATCH", payload)
}

export function deleteNotificationChannel(channelId: number): Promise<void> {
  return sendJson<void>(`/api/v1/notifications/channels/${channelId}`, "DELETE")
}

export function listNotificationSubscriptions(page = 1, pageSize = 20): Promise<ListResponse<NotificationSubscriptionItem>> {
  return getJson<ListResponse<NotificationSubscriptionItem>>(`/api/v1/notifications/subscriptions?page=${page}&pageSize=${pageSize}`)
}

export function createNotificationSubscription(payload: {
  name: string
  category: NotificationSubscriptionCategory
  channelId: number
  taskId: number | null
  enabled: boolean
  level: string | null
  contentFormat: string | null
  optionsJson: Record<string, unknown>
}): Promise<NotificationSubscriptionItem> {
  return sendJson<NotificationSubscriptionItem>("/api/v1/notifications/subscriptions", "POST", payload)
}

export function patchNotificationSubscription(subscriptionId: number, payload: { enabled?: boolean }): Promise<NotificationSubscriptionItem> {
  return sendJson<NotificationSubscriptionItem>(`/api/v1/notifications/subscriptions/${subscriptionId}`, "PATCH", payload)
}

export function deleteNotificationSubscription(subscriptionId: number): Promise<void> {
  return sendJson<void>(`/api/v1/notifications/subscriptions/${subscriptionId}`, "DELETE")
}

export function listNotificationDeliveries(page = 1, pageSize = 10): Promise<ListResponse<NotificationDeliveryItem>> {
  return getJson<ListResponse<NotificationDeliveryItem>>(`/api/v1/notifications/deliveries?page=${page}&pageSize=${pageSize}`)
}

export function startLogin(payload?: { accountName?: string; wechatAccountId?: number }): Promise<WebLogin> {
  return sendJson<WebLogin>("/api/v1/session/login", "POST", payload)
}

export function getCurrentLogin(): Promise<CurrentWebLoginResponse> {
  return getJson<CurrentWebLoginResponse>("/api/v1/session/login/current")
}

export function getLogin(loginId: string): Promise<WebLogin> {
  return getJson<WebLogin>(`/api/v1/session/login/${loginId}`)
}

export function cancelLogin(loginId: string): Promise<WebLogin> {
  return sendJson<WebLogin>(`/api/v1/session/login/${loginId}`, "DELETE")
}
