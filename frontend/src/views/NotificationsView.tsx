import { BellRing, Loader2, PauseCircle, PlayCircle, Plus, Trash2 } from "lucide-react"
import { useMemo, useState } from "react"

import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Checkbox, Field, Input, Modal, PageHeader, Select, SimpleTable } from "../components/ui"
import { createNotificationChannel, createNotificationSubscription, deleteNotificationChannel, deleteNotificationSubscription, patchNotificationChannel, patchNotificationSubscription } from "../lib/api"
import type { NotificationChannelItem, NotificationChannelProvider, NotificationDeliveryItem, NotificationProviderField, NotificationProviderItem, NotificationSubscriptionCategory, NotificationSubscriptionItem, TaskItem } from "../types"

type ChannelFormState = {
  name: string
  provider: NotificationChannelProvider
  configValues: Record<string, string>
}

type SubscriptionFormState = {
  name: string
  category: NotificationSubscriptionCategory
  channelId: string
  taskId: string
  level: string
  contentFormat: string
  autoPushLatest: boolean
}

export function NotificationsView({
  channels,
  providers,
  tasks,
  setChannels,
  subscriptions,
  setSubscriptions,
  deliveries,
  onRefresh,
}: {
  channels: NotificationChannelItem[]
  providers: NotificationProviderItem[]
  tasks: TaskItem[]
  setChannels: React.Dispatch<React.SetStateAction<NotificationChannelItem[]>>
  subscriptions: NotificationSubscriptionItem[]
  setSubscriptions: React.Dispatch<React.SetStateAction<NotificationSubscriptionItem[]>>
  deliveries: NotificationDeliveryItem[]
  onRefresh: () => Promise<void>
}) {
  const defaultProvider = providers[0]?.provider ?? "bark"
  const [channelModalOpen, setChannelModalOpen] = useState(false)
  const [subscriptionModalOpen, setSubscriptionModalOpen] = useState(false)
  const [channelForm, setChannelForm] = useState<ChannelFormState>({
    name: "",
    provider: defaultProvider,
    configValues: {},
  })
  const [subscriptionForm, setSubscriptionForm] = useState<SubscriptionFormState>({
    name: "文章通知",
    category: "article",
    channelId: String(channels[0]?.id ?? ""),
    taskId: "",
    level: "active",
    contentFormat: "markdown",
    autoPushLatest: true,
  })
  const [channelError, setChannelError] = useState("")
  const [channelFeedback, setChannelFeedback] = useState("")
  const [subscriptionError, setSubscriptionError] = useState("")
  const [subscriptionFeedback, setSubscriptionFeedback] = useState("")
  const [pendingAction, setPendingAction] = useState<string | null>(null)

  const enabledChannelCount = channels.filter((item) => item.enabled).length
  const enabledSubscriptionCount = subscriptions.filter((item) => item.enabled).length
  const channelById = useMemo(() => new Map(channels.map((channel) => [channel.id, channel.name])), [channels])
  const taskById = useMemo(() => new Map(tasks.map((task) => [task.id, task.name])), [tasks])
  const selectedProvider = providers.find((provider) => provider.provider === channelForm.provider) ?? providers[0]
  const selectedProviderFields = selectedProvider?.fields ?? []

  function fieldValue(field: NotificationProviderField): string {
    const value = channelForm.configValues[field.key]
    if (value !== undefined) return value
    return field.default ?? ""
  }

  function setChannelField(key: keyof ChannelFormState, value: string) {
    setChannelForm((current) => ({ ...current, [key]: value }))
  }

  function setSubscriptionField(key: keyof SubscriptionFormState, value: string | boolean) {
    setSubscriptionForm((current) => {
      if (key === "category" && value === "system") {
        return { ...current, category: "system", name: current.name === "文章通知" ? "系统通知" : current.name, level: "timeSensitive" }
      }
      if (key === "category" && value === "article") {
        return { ...current, category: "article", name: current.name === "系统通知" ? "文章通知" : current.name, level: "active" }
      }
      return { ...current, [key]: value }
    })
  }

  function validateChannelForm(): string {
    if (!channelForm.name.trim()) return "请输入通道名称。"
    for (const field of selectedProviderFields) {
      if (field.required && !fieldValue(field).trim()) {
        return `请输入${field.label}。`
      }
    }
    return ""
  }

  function validateSubscriptionForm(): string {
    if (!subscriptionForm.name.trim()) return "请输入订阅名称。"
    if (!Number(subscriptionForm.channelId)) return "请选择通知通道。"
    return ""
  }

  function buildChannelConfig(): Record<string, string> {
    const config: Record<string, string> = {}
    for (const field of selectedProviderFields) {
      const value = fieldValue(field).trim()
      if (value || field.required) {
        config[field.key] = value
      }
    }
    return config
  }

  function buildSubscriptionOptions(): Record<string, unknown> {
    if (subscriptionForm.category === "article") {
      return { auto_push_latest: subscriptionForm.autoPushLatest }
    }
    return { system_events: ["task_failed", "session_expired"] }
  }

  function selectProvider(provider: NotificationChannelProvider) {
    setChannelForm({ name: channelForm.name, provider, configValues: {} })
  }

  function channelEndpoint(channel: NotificationChannelItem): string {
    const baseUrl = channel.configJson?.base_url ?? channel.configJson?.webhook
    return typeof baseUrl === "string" && baseUrl.trim() ? baseUrl : "-"
  }

  async function createChannel() {
    const error = validateChannelForm()
    setChannelFeedback("")
    setChannelError(error)
    if (error) return
    try {
      setPendingAction("channel-create")
      const created = await createNotificationChannel({
        name: channelForm.name.trim(),
        provider: channelForm.provider,
        configJson: buildChannelConfig(),
        enabled: true,
      })
      await onRefresh()
      setChannels((current) => [created, ...current.filter((item) => item.id !== created.id)])
      setSubscriptionForm((current) => ({ ...current, channelId: String(created.id) }))
      setChannelForm({ name: "", provider: channelForm.provider, configValues: {} })
      setChannelFeedback("通知通道已创建。")
      setChannelModalOpen(false)
    } catch (apiError) {
      setChannelError(apiError instanceof Error ? apiError.message : "创建通道失败。")
    } finally {
      setPendingAction(null)
    }
  }

  function openSubscriptionModal() {
    setSubscriptionError("")
    setSubscriptionForm((current) => ({
      ...current,
      channelId: current.channelId || String(channels[0]?.id ?? ""),
    }))
    setSubscriptionModalOpen(true)
  }

  async function createSubscription() {
    const error = validateSubscriptionForm()
    setSubscriptionFeedback("")
    setSubscriptionError(error)
    if (error) return
    try {
      setPendingAction("subscription-create")
      await createNotificationSubscription({
        name: subscriptionForm.name.trim(),
        category: subscriptionForm.category,
        channelId: Number(subscriptionForm.channelId),
        taskId: subscriptionForm.taskId ? Number(subscriptionForm.taskId) : null,
        enabled: true,
        level: subscriptionForm.level,
        contentFormat: subscriptionForm.contentFormat,
        optionsJson: buildSubscriptionOptions(),
      })
      await onRefresh()
      setSubscriptionFeedback("通知订阅已创建。")
      setSubscriptionModalOpen(false)
    } catch (apiError) {
      setSubscriptionError(apiError instanceof Error ? apiError.message : "创建订阅失败。")
    } finally {
      setPendingAction(null)
    }
  }

  async function toggleChannel(channel: NotificationChannelItem) {
    setChannelFeedback("")
    setChannelError("")
    try {
      setPendingAction(`channel-toggle:${channel.id}`)
      const updated = await patchNotificationChannel(channel.id, { enabled: !channel.enabled })
      setChannels((current) => current.map((item) => item.id === updated.id ? updated : item))
      setChannelFeedback(updated.enabled ? "通知通道已启用。" : "通知通道已停用。")
    } catch (apiError) {
      setChannelError(apiError instanceof Error ? apiError.message : "更新通道失败。")
    } finally {
      setPendingAction(null)
    }
  }

  async function removeChannel(channel: NotificationChannelItem) {
    setChannelFeedback("")
    setChannelError("")
    try {
      setPendingAction(`channel-delete:${channel.id}`)
      await deleteNotificationChannel(channel.id)
      setChannels((current) => current.filter((item) => item.id !== channel.id))
      setSubscriptions((current) => current.filter((item) => item.channelId !== channel.id))
      if (subscriptionForm.channelId === String(channel.id)) {
        setSubscriptionForm((current) => ({ ...current, channelId: "" }))
      }
      setChannelFeedback("通知通道已删除。")
    } catch (apiError) {
      setChannelError(apiError instanceof Error ? apiError.message : "删除通道失败。")
    } finally {
      setPendingAction(null)
    }
  }

  async function toggleSubscription(subscription: NotificationSubscriptionItem) {
    setSubscriptionFeedback("")
    setSubscriptionError("")
    try {
      setPendingAction(`subscription-toggle:${subscription.id}`)
      const updated = await patchNotificationSubscription(subscription.id, { enabled: !subscription.enabled })
      setSubscriptions((current) => current.map((item) => item.id === updated.id ? updated : item))
      setSubscriptionFeedback(updated.enabled ? "通知订阅已启用。" : "通知订阅已停用。")
    } catch (apiError) {
      setSubscriptionError(apiError instanceof Error ? apiError.message : "更新订阅失败。")
    } finally {
      setPendingAction(null)
    }
  }

  async function removeSubscription(subscription: NotificationSubscriptionItem) {
    setSubscriptionFeedback("")
    setSubscriptionError("")
    try {
      setPendingAction(`subscription-delete:${subscription.id}`)
      await deleteNotificationSubscription(subscription.id)
      setSubscriptions((current) => current.filter((item) => item.id !== subscription.id))
      setSubscriptionFeedback("通知订阅已删除。")
    } catch (apiError) {
      setSubscriptionError(apiError instanceof Error ? apiError.message : "删除订阅失败。")
    } finally {
      setPendingAction(null)
    }
  }

  return (
    <div className="space-y-5">
      <PageHeader
        badge="通知管理"
        title="通知通道与订阅"
        actions={
          <>
            <div className="flex min-h-9 items-center gap-2 rounded-xl border border-gray-100 bg-white px-3 py-2 text-xs font-bold text-gray-500"><BellRing size={15} />{enabledChannelCount} 个启用通道</div>
            <Button variant="outline" onClick={() => setChannelModalOpen(true)}><Plus size={15} />创建通道</Button>
            <Button onClick={openSubscriptionModal}><Plus size={15} />创建订阅</Button>
          </>
        }
      />

      <div className="grid gap-4 md:grid-cols-3">
        <MiniStat label="通道" value={channels.length} description={`${enabledChannelCount} 个推送目标已启用`} />
        <MiniStat label="订阅" value={subscriptions.length} description={`${enabledSubscriptionCount} 个通知订阅已启用`} />
        <MiniStat label="最近推送" value={deliveries.length} description="最近通知分发结果" />
      </div>

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1.05fr)_minmax(22rem,0.95fr)]">
        <Card>
          <CardHeader>
            <CardTitle>通知通道</CardTitle>
            <CardDescription>Bark、ServerChan、PushPlus 等推送目标。</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {channelError && !channelModalOpen ? <p className="text-xs font-bold text-rose-600">{channelError}</p> : null}
            {channelFeedback ? <p className="text-xs font-bold text-emerald-600">{channelFeedback}</p> : null}
            <SimpleTable
              columns={["名称", "服务商", "地址", "状态", "操作"]}
              template="minmax(160px,1fr) minmax(100px,0.7fr) minmax(220px,1.4fr) minmax(100px,0.7fr) minmax(210px,1fr)"
              minWidth="850px"
              rows={channels.map((channel) => (
                <div
                  key={channel.id}
                  className="grid items-center gap-3 px-4 py-3 text-sm"
                  style={{ gridTemplateColumns: "minmax(160px,1fr) minmax(100px,0.7fr) minmax(220px,1.4fr) minmax(100px,0.7fr) minmax(210px,1fr)" }}
                >
                  <span className="truncate font-bold">{channel.name}</span>
                  <span>{channel.provider}</span>
                  <span className="truncate font-mono text-xs text-gray-400">{channelEndpoint(channel)}</span>
                  <span><Badge tone={channel.enabled ? "success" : "outline"}>{channel.enabled ? "已启用" : "已停用"}</Badge></span>
                  <span className="flex justify-end gap-2">
                    <Button
                      variant="outline"
                      onClick={() => toggleChannel(channel)}
                      disabled={pendingAction === `channel-toggle:${channel.id}` || pendingAction === `channel-delete:${channel.id}`}
                    >
                      {pendingAction === `channel-toggle:${channel.id}` ? <Loader2 className="animate-spin" size={15} /> : channel.enabled ? <PauseCircle size={15} /> : <PlayCircle size={15} />}
                      {pendingAction === `channel-toggle:${channel.id}` ? "处理中..." : channel.enabled ? "停用" : "启用"}
                    </Button>
                    <Button
                      aria-label={`删除通道 ${channel.name}`}
                      variant="danger"
                      onClick={() => removeChannel(channel)}
                      disabled={pendingAction === `channel-delete:${channel.id}`}
                    >
                      {pendingAction === `channel-delete:${channel.id}` ? <Loader2 className="animate-spin" size={15} /> : <Trash2 size={15} />}
                      删除
                    </Button>
                  </span>
                </div>
              ))}
            />
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>通知订阅</CardTitle>
            <CardDescription>只区分文章通知和系统通知。</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {subscriptionError && !subscriptionModalOpen ? <p className="text-xs font-bold text-rose-600">{subscriptionError}</p> : null}
            {subscriptionFeedback ? <p className="text-xs font-bold text-emerald-600">{subscriptionFeedback}</p> : null}
            <div className="space-y-2">
              {subscriptions.map((subscription) => (
                <div key={subscription.id} className="flex flex-col gap-3 rounded-2xl border border-gray-100 p-3 sm:flex-row sm:items-center sm:justify-between">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-bold">{subscription.name}</span>
                      <Badge tone={subscription.category === "article" ? "secondary" : "outline"}>{subscription.category === "article" ? "文章通知" : "系统通知"}</Badge>
                      <Badge tone={subscription.enabled ? "success" : "outline"}>{subscription.enabled ? "已启用" : "已停用"}</Badge>
                    </div>
                    <p className="mt-1 truncate text-xs text-gray-400">
                      {channelById.get(subscription.channelId) ?? `通道 #${subscription.channelId}`} · {subscription.taskId ? taskById.get(subscription.taskId) ?? `任务 #${subscription.taskId}` : "全部任务"}
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-2 sm:justify-end">
                    <Button
                      variant="outline"
                      onClick={() => toggleSubscription(subscription)}
                      disabled={pendingAction === `subscription-toggle:${subscription.id}` || pendingAction === `subscription-delete:${subscription.id}`}
                    >
                      {pendingAction === `subscription-toggle:${subscription.id}` ? "处理中..." : subscription.enabled ? "停用" : "启用"}
                    </Button>
                    <Button
                      aria-label={`删除订阅 ${subscription.name}`}
                      variant="danger"
                      onClick={() => removeSubscription(subscription)}
                      disabled={pendingAction === `subscription-delete:${subscription.id}`}
                    >
                      {pendingAction === `subscription-delete:${subscription.id}` ? <Loader2 className="animate-spin" size={15} /> : <Trash2 size={15} />}
                      删除
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader><CardTitle>最近推送</CardTitle><CardDescription>通知分发的最新推送尝试记录。</CardDescription></CardHeader>
        <CardContent>
          <SimpleTable
            columns={["标题", "通道", "状态", "尝试次数", "发送时间"]}
            template="minmax(260px,1.8fr) minmax(140px,0.9fr) minmax(110px,0.7fr) minmax(90px,0.6fr) minmax(170px,1fr)"
            minWidth="820px"
            rows={deliveries.map((delivery) => (
              <div
                key={delivery.id}
                className="grid items-center gap-3 px-4 py-3 text-sm"
                style={{ gridTemplateColumns: "minmax(260px,1.8fr) minmax(140px,0.9fr) minmax(110px,0.7fr) minmax(90px,0.6fr) minmax(170px,1fr)" }}
              >
                <span className="min-w-0"><span className="block truncate font-bold">{delivery.title ?? `推送 #${delivery.id}`}</span><span className="block truncate text-xs text-gray-400">{delivery.bodyPreview ?? delivery.lastError ?? "暂无预览"}</span></span>
                <span className="truncate">{channelById.get(delivery.channelId)}</span>
                <span><Badge tone={delivery.status === "success" ? "success" : delivery.status === "pending" ? "outline" : "danger"}>{delivery.status}</Badge></span>
                <span className="tabular-nums">{delivery.attempts}</span>
                <span className="text-xs text-gray-400">{delivery.sentAt ?? delivery.createdAt}</span>
              </div>
            ))}
          />
        </CardContent>
      </Card>

      <Modal
        open={channelModalOpen}
        onClose={() => setChannelModalOpen(false)}
        title="创建通知通道"
        description="选择服务商后填写对应参数。"
        footer={
          <>
            <Button variant="ghost" onClick={() => setChannelModalOpen(false)}>取消</Button>
            <Button onClick={createChannel} disabled={pendingAction === "channel-create"}>
              {pendingAction === "channel-create" ? <Loader2 className="animate-spin" size={15} /> : <Plus size={15} />}
              {pendingAction === "channel-create" ? "创建中..." : "创建通道"}
            </Button>
          </>
        }
      >
        <div className="grid gap-3 md:grid-cols-2">
          <Field label="通道名称"><Input value={channelForm.name} onChange={(event) => setChannelField("name", event.target.value)} placeholder="运营 Bark" /></Field>
          <Field label="服务商">
            <Select value={channelForm.provider} onChange={(event) => selectProvider(event.target.value)}>
              {providers.map((provider) => <option key={provider.provider} value={provider.provider}>{provider.label}</option>)}
            </Select>
          </Field>
          {selectedProviderFields.map((field) => (
            <ProviderConfigField
              key={`${channelForm.provider}:${field.key}`}
              field={field}
              value={fieldValue(field)}
              onChange={(value) => setChannelForm((current) => ({ ...current, configValues: { ...current.configValues, [field.key]: value } }))}
            />
          ))}
        </div>
        {channelError ? <p className="mt-3 text-xs font-bold text-rose-600">{channelError}</p> : null}
      </Modal>

      <Modal
        open={subscriptionModalOpen}
        onClose={() => setSubscriptionModalOpen(false)}
        title="创建通知订阅"
        description="文章通知用于新文章，系统通知用于任务失败和会话过期。"
        footer={
          <>
            <Button variant="ghost" onClick={() => setSubscriptionModalOpen(false)}>取消</Button>
            <Button onClick={createSubscription} disabled={pendingAction === "subscription-create"}>
              {pendingAction === "subscription-create" ? <Loader2 className="animate-spin" size={15} /> : <Plus size={15} />}
              {pendingAction === "subscription-create" ? "创建中..." : "创建订阅"}
            </Button>
          </>
        }
      >
        <div className="grid gap-3 md:grid-cols-2">
          <Field label="订阅名称"><Input value={subscriptionForm.name} onChange={(event) => setSubscriptionField("name", event.target.value)} /></Field>
          <Field label="订阅类型">
            <Select value={subscriptionForm.category} onChange={(event) => setSubscriptionField("category", event.target.value as NotificationSubscriptionCategory)}>
              <option value="article">文章通知</option>
              <option value="system">系统通知</option>
            </Select>
          </Field>
          <Field label="通知通道">
            <Select value={subscriptionForm.channelId} onChange={(event) => setSubscriptionField("channelId", event.target.value)}>
              <option value="">选择通道</option>
              {channels.map((channel) => <option key={channel.id} value={channel.id}>{channel.name}</option>)}
            </Select>
          </Field>
          <Field label="任务范围">
            <Select value={subscriptionForm.taskId} onChange={(event) => setSubscriptionField("taskId", event.target.value)}>
              <option value="">全部任务</option>
              {tasks.map((task) => <option key={task.id} value={task.id}>{task.name}</option>)}
            </Select>
          </Field>
          <Field label="通知等级">
            <Select value={subscriptionForm.level} onChange={(event) => setSubscriptionField("level", event.target.value)}>
              <option value="active">active</option>
              <option value="timeSensitive">timeSensitive</option>
              <option value="passive">passive</option>
              <option value="critical">critical</option>
            </Select>
          </Field>
          <Field label="内容格式">
            <Select value={subscriptionForm.contentFormat} onChange={(event) => setSubscriptionField("contentFormat", event.target.value)}>
              <option value="markdown">markdown</option>
              <option value="txt">txt</option>
            </Select>
          </Field>
        </div>
        {subscriptionForm.category === "article" ? (
          <div className="mt-4">
            <Checkbox
              checked={subscriptionForm.autoPushLatest}
              onChange={(checked) => setSubscriptionField("autoPushLatest", checked)}
            >
              新文章通知直接推送最新文章正文
            </Checkbox>
          </div>
        ) : null}
        {subscriptionError ? <p className="mt-3 text-xs font-bold text-rose-600">{subscriptionError}</p> : null}
      </Modal>
    </div>
  )
}

function MiniStat({ label, value, description }: { label: string; value: number; description: string }) {
  return (
    <Card>
      <CardHeader><CardDescription>{label}</CardDescription><CardTitle className="text-2xl">{value}</CardTitle></CardHeader>
      <CardContent className="text-xs text-gray-400">{description}</CardContent>
    </Card>
  )
}

function ProviderConfigField({
  field,
  value,
  onChange,
}: {
  field: NotificationProviderField
  value: string
  onChange: (value: string) => void
}) {
  if (field.type === "select") {
    return (
      <Field label={field.label}>
        <Select value={value} onChange={(event) => onChange(event.target.value)}>
          {(field.options ?? []).map((option) => <option key={option} value={option}>{option}</option>)}
        </Select>
      </Field>
    )
  }

  return (
    <Field label={field.label}>
      <Input
        value={value}
        onChange={(event) => onChange(event.target.value)}
        placeholder={field.default ?? field.key}
        type={field.type === "password" ? "password" : field.type === "url" ? "url" : "text"}
      />
    </Field>
  )
}
