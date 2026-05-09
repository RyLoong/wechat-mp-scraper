export type RouteKey =
  | "dashboard"
  | "tasks"
  | "task-detail"
  | "article-detail"
  | "accounts"
  | "notifications"
  | "operator-login"
  | "console-login"

export type SessionStatus = {
  exists: boolean
  hasToken: boolean
  status: "missing" | "available" | "invalid"
}

export type TaskItem = {
  id: number
  wechatAccountId: number | null
  name: string
  fakeid: string
  accountName: string | null
  accountAlias: string | null
  cronExpr: string
  enabled: boolean
  pausedReason: string | null
  lastStatus: string | null
  lastError: string | null
  lastRunAt: string | null
  nextRunAt: string | null
}

export type AccountItem = {
  fakeid: string
  nickname: string
  alias: string | null
  serviceType: number
  verifyStatus: number
  signature: string | null
}

export type WechatAccountItem = {
  id: number
  name: string
  bizuin: string | null
  slaveUser: string | null
  status: "available" | "expired" | "disabled" | string
  lastLoginAt: string | null
  lastCheckedAt: string | null
  updatedAt: string
}

export type TaskRunItem = {
  id: number
  taskId: number
  status: string
  newCount: number
  errorMsg: string | null
  startedAt: string
  endedAt: string | null
}

export type ArticleItem = {
  id: number
  taskId: number
  title: string
  url: string
  publishTime: number
  digest: string | null
  cover: string | null
  authorName: string | null
}

export type ArticleContent = {
  status: string
  markdown: string | null
  text: string | null
  hasMarkdown: boolean
  hasText: boolean
}

export type NotificationChannelProvider = string

export type NotificationProviderField = {
  key: string
  label: string
  type: "text" | "password" | "url" | "select"
  required: boolean
  default?: string | null
  options?: string[] | null
}

export type NotificationProviderItem = {
  provider: NotificationChannelProvider
  label: string
  fields: NotificationProviderField[]
}

export type NotificationProviderList = {
  items: NotificationProviderItem[]
}

export type NotificationChannelItem = {
  id: number
  name: string
  provider: NotificationChannelProvider
  configJson?: Record<string, unknown>
  enabled: boolean
  updatedAt: string
}

export type NotificationSubscriptionCategory = "article" | "system"

export type NotificationSubscriptionItem = {
  id: number
  name: string
  category: NotificationSubscriptionCategory
  channelId: number
  taskId: number | null
  enabled: boolean
  level: string | null
  contentFormat: string | null
  optionsJson: Record<string, unknown>
  updatedAt: string
}

export type NotificationDeliveryItem = {
  id: number
  channelId: number
  subscriptionId?: number | null
  title: string | null
  bodyPreview: string | null
  status: string
  attempts: number
  lastError: string | null
  sentAt: string | null
  createdAt: string
}

export type WebLoginStatus =
  | "idle"
  | "pending"
  | "scanned"
  | "confirmed"
  | "success"
  | "expired"
  | "cancelled"
  | "failed"

export type WebLogin = {
  loginId: string
  status: WebLoginStatus
  qrcodeUrl: string | null
  qrcodeImageBase64: string | null
  createdAt: string
  expiresAt: string | null
  errorMessage: string | null
  sessionSaved: boolean
}

export type ActionFeedback = {
  tone: "success" | "error"
  title: string
  description: string
}
