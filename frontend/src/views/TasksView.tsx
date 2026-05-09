import { Clock3, Plus } from "lucide-react"
import { useMemo, useState } from "react"

import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, FeedbackCard, Field, Input, PageHeader, Select, SimpleTable } from "../components/ui"
import { createTask, deleteTask, pauseTask, resumeTask, runTaskNow, searchAccounts } from "../lib/api"
import { buildTaskArchiveFeedback, buildTaskPauseFeedback, buildTaskResumeFeedback, buildTaskRunFeedback } from "../lib/taskFeedback"
import type { ActionFeedback, AccountItem, RouteKey, TaskItem, WechatAccountItem } from "../types"

function formatTaskStatus(status: string | null | undefined, enabled: boolean): string {
  if (!enabled) return "已暂停"
  if (status === "running") return "运行中"
  if (status === "success") return "成功"
  if (status === "failed") return "失败"
  if (status === "idle") return "空闲"
  if (status === "paused") return "已暂停"
  if (!status) return "空闲"
  return status
}

function taskStatusTone(item: TaskItem): "danger" | "success" | "outline" | "secondary" {
  if (!item.enabled) return "outline"
  if (item.lastStatus === "failed") return "danger"
  if (item.lastStatus === "running") return "secondary"
  return "success"
}

export function TasksView({
  tasks,
  setTasks,
  wechatAccounts,
  onOpenTask,
  onRefresh,
  onOpenAccounts,
}: {
  tasks: TaskItem[]
  setTasks: React.Dispatch<React.SetStateAction<TaskItem[]>>
  wechatAccounts: WechatAccountItem[]
  onOpenTask: (taskId: number) => void | Promise<void>
  onRefresh: () => Promise<void>
  onOpenAccounts: () => void
}) {
  const [feedback, setFeedback] = useState<ActionFeedback | null>(null)
  const [pendingAction, setPendingAction] = useState<string | null>(null)
  const [newTaskOpen, setNewTaskOpen] = useState(false)
  const [archiveTask, setArchiveTask] = useState<TaskItem | null>(null)
  const accountBlocked = wechatAccounts.length === 0
  const healthyCount = tasks.filter((item) => item.enabled && item.lastStatus !== "failed").length
  const attentionCount = tasks.filter((item) => !item.enabled || item.lastStatus === "failed").length

  async function handleRunNow(taskId: number) {
    const actionKey = `run:${taskId}`
    setPendingAction(actionKey)
    try {
      const response = await runTaskNow(taskId)
      await onRefresh()
      setFeedback(buildTaskRunFeedback(response.newCount))
    } catch (error) {
      setFeedback({ tone: "error", title: "任务操作失败。", description: error instanceof Error ? error.message : "未知错误" })
    } finally {
      setPendingAction(null)
    }
  }

  async function handlePause(taskId: number) {
    const actionKey = `pause:${taskId}`
    setPendingAction(actionKey)
    try {
      await pauseTask(taskId)
      setTasks((current) => current.map((item) => (
        item.id === taskId ? { ...item, enabled: false, pausedReason: "manual", nextRunAt: null } : item
      )))
      await onRefresh()
      setFeedback(buildTaskPauseFeedback())
    } catch (error) {
      setFeedback({ tone: "error", title: "任务操作失败。", description: error instanceof Error ? error.message : "未知错误" })
    } finally {
      setPendingAction(null)
    }
  }

  async function handleResume(taskId: number) {
    const actionKey = `resume:${taskId}`
    setPendingAction(actionKey)
    try {
      await resumeTask(taskId)
      setTasks((current) => current.map((item) => (
        item.id === taskId ? { ...item, enabled: true, pausedReason: null } : item
      )))
      await onRefresh()
      setFeedback(buildTaskResumeFeedback())
    } catch (error) {
      setFeedback({ tone: "error", title: "任务操作失败。", description: error instanceof Error ? error.message : "未知错误" })
    } finally {
      setPendingAction(null)
    }
  }

  async function handleArchive() {
    if (!archiveTask) return
    const actionKey = `archive:${archiveTask.id}`
    setPendingAction(actionKey)
    try {
      await deleteTask(archiveTask.id)
      await onRefresh()
      setArchiveTask(null)
      setFeedback(buildTaskArchiveFeedback())
    } catch (error) {
      setFeedback({ tone: "error", title: "任务操作失败。", description: error instanceof Error ? error.message : "未知错误" })
    } finally {
      setPendingAction(null)
    }
  }

  return (
    <div className="space-y-5">
      <PageHeader
        badge="采集任务"
        title="采集任务"
        actions={<Button disabled={accountBlocked} onClick={() => setNewTaskOpen(true)}><Plus size={15} />新建任务</Button>}
      />

      {accountBlocked ? <FeedbackCard tone="error" title="创建任务前需要先添加微信登录账号。" description="请到账户会话中扫码添加账号。" /> : null}

      <div className="grid gap-4 md:grid-cols-3">
        <Summary label="任务总数" value={tasks.length} description="包含启用和暂停的任务。" />
        <Summary label="运行正常" value={healthyCount} description="当前可以继续采集的任务。" />
        <Summary label="需要处理" value={attentionCount} description="暂停任务和最近运行失败的任务。" />
      </div>

      {feedback ? <FeedbackCard tone={feedback.tone} title={feedback.title} description={feedback.description} /> : null}

      <Card>
        <CardHeader>
          <CardTitle>任务列表</CardTitle>
          <CardDescription>一个任务对应一个公众号和一个 Cron 表达式。</CardDescription>
        </CardHeader>
        <CardContent>
          <SimpleTable
            columns={["任务", "Cron", "状态", "最近运行", "操作"]}
            template="minmax(220px,1.4fr) minmax(150px,0.9fr) minmax(120px,0.7fr) minmax(150px,0.8fr) minmax(290px,1.2fr)"
            minWidth="960px"
            rows={tasks.map((item) => (
              <div
                key={item.id}
                className="grid items-center gap-3 px-5 py-3.5 text-[13px] transition-colors hover:bg-gray-50/50"
                style={{ gridTemplateColumns: "minmax(220px,1.4fr) minmax(150px,0.9fr) minmax(120px,0.7fr) minmax(150px,0.8fr) minmax(290px,1.2fr)" }}
              >
                <div className="min-w-0 self-center">
                  <button className="truncate font-bold text-gray-950 hover:text-blue-600" type="button" aria-label={`打开任务 ${item.name}`} onClick={() => onOpenTask(item.id)}>
                    {item.name}
                  </button>
                  <p className="mt-1 truncate text-xs text-gray-400">{item.accountName || item.accountAlias || item.fakeid}</p>
                  <p className="mt-1 truncate text-xs text-gray-400">下次运行：{!item.enabled ? "已暂停" : item.nextRunAt ?? "等待调度"}</p>
                </div>
                <div className="flex items-center gap-2 font-semibold"><Clock3 size={15} className="shrink-0 text-gray-400" />{item.cronExpr}</div>
                <div className="flex flex-col items-start justify-center gap-1">
                  <Badge tone={taskStatusTone(item)}>{formatTaskStatus(item.lastStatus, item.enabled)}</Badge>
                  {item.lastError ? <p className="truncate text-xs font-medium text-rose-500">{item.lastError}</p> : null}
                </div>
                <div className="text-xs font-medium text-gray-400">{item.lastRunAt ?? "从未运行"}</div>
                <div className="flex flex-wrap justify-end gap-1.5">
                  <Button variant="outline" disabled={pendingAction === `run:${item.id}`} onClick={() => handleRunNow(item.id)}>
                    {pendingAction === `run:${item.id}` ? "运行中..." : "立即运行"}
                  </Button>
                  {item.enabled ? (
                    <Button variant="outline" disabled={pendingAction === `pause:${item.id}`} onClick={() => handlePause(item.id)}>
                      {pendingAction === `pause:${item.id}` ? "暂停中..." : "暂停"}
                    </Button>
                  ) : (
                    <Button variant="secondary" disabled={pendingAction === `resume:${item.id}`} onClick={() => handleResume(item.id)}>
                      {pendingAction === `resume:${item.id}` ? "恢复中..." : "恢复"}
                    </Button>
                  )}
                  <Button variant="danger" onClick={() => setArchiveTask(item)}>删除</Button>
                </div>
              </div>
            ))}
          />
        </CardContent>
      </Card>

      {newTaskOpen ? <NewTaskModal accounts={wechatAccounts} onClose={() => setNewTaskOpen(false)} setTasks={setTasks} onRefresh={onRefresh} onOpenAccounts={onOpenAccounts} /> : null}
      {archiveTask ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-gray-950/20 p-4 sm:p-6">
          <Card className="w-full max-w-md">
            <CardHeader>
              <CardTitle>确认删除任务？</CardTitle>
              <CardDescription>该任务会从当前工作区删除，历史文章和运行记录仍会保留。</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="rounded-2xl bg-gray-50 p-3 text-sm">
                <p className="font-bold">{archiveTask.name}</p>
                <p className="text-xs text-gray-400">{archiveTask.accountName || archiveTask.accountAlias || archiveTask.fakeid}</p>
              </div>
              <div className="flex justify-end gap-2">
                <Button variant="outline" disabled={pendingAction === `archive:${archiveTask.id}`} onClick={() => setArchiveTask(null)}>取消</Button>
                <Button variant="danger" disabled={pendingAction === `archive:${archiveTask.id}`} onClick={handleArchive}>
                  {pendingAction === `archive:${archiveTask.id}` ? "删除中..." : "删除任务"}
                </Button>
              </div>
            </CardContent>
          </Card>
        </div>
      ) : null}
    </div>
  )
}

function Summary({ label, value, description }: { label: string; value: number; description: string }) {
  return (
    <Card>
      <CardHeader>
        <CardDescription>{label}</CardDescription>
        <CardTitle className="text-2xl">{value}</CardTitle>
      </CardHeader>
      <CardContent className="text-xs text-gray-400">{description}</CardContent>
    </Card>
  )
}

function NewTaskModal({
  accounts,
  onClose,
  setTasks,
  onRefresh,
  onOpenAccounts,
}: {
  accounts: WechatAccountItem[]
  onClose: () => void
  setTasks: React.Dispatch<React.SetStateAction<TaskItem[]>>
  onRefresh: () => Promise<void>
  onOpenAccounts: () => void
}) {
  const [step, setStep] = useState<"search" | "configure">("search")
  const [keyword, setKeyword] = useState("")
  const [selected, setSelected] = useState<AccountItem | null>(null)
  const [wechatAccountId, setWechatAccountId] = useState(accounts[0]?.id ? String(accounts[0].id) : "")
  const [taskName, setTaskName] = useState("")
  const [cronExpr, setCronExpr] = useState("*/30 * * * *")
  const [results, setResults] = useState<AccountItem[]>([])
  const [searchError, setSearchError] = useState("")
  const [createError, setCreateError] = useState("")
  const [searching, setSearching] = useState(false)
  const [creating, setCreating] = useState(false)

  function selectAccount(account: AccountItem) {
    setSelected(account)
    setTaskName(account.alias || account.nickname)
    setStep("configure")
  }

  async function handleSearch() {
    setSearchError("")
    setSearching(true)
    try {
      const response = await searchAccounts(keyword.trim(), Number(wechatAccountId))
      setResults(response.items)
    } catch (error) {
      setSearchError(error instanceof Error ? error.message : "搜索失败")
    } finally {
      setSearching(false)
    }
  }

  async function handleCreateTask() {
    if (!selected || !taskName.trim() || !cronExpr.trim()) return
    setCreateError("")
    setCreating(true)
    try {
      const created = await createTask({
        wechatAccountId: Number(wechatAccountId),
        name: taskName.trim(),
        fakeid: selected.fakeid,
        accountName: selected.nickname,
        accountAlias: selected.alias,
        cronExpr: cronExpr.trim(),
      })
      setTasks((current) => [...current, created])
      await onRefresh()
      onClose()
    } catch (error) {
      setCreateError(error instanceof Error ? error.message : "创建失败")
    } finally {
      setCreating(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-gray-950/20 p-4 sm:p-6">
      <Card className="w-full max-w-3xl">
        <CardHeader>
          <CardTitle>创建任务</CardTitle>
          <CardDescription>搜索公众号，选择一个结果，然后为它配置一个定时采集任务。</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex gap-2 text-xs font-bold">
            <Badge tone={step === "search" ? "default" : "outline"}>1. 搜索公众号</Badge>
            <Badge tone={step === "configure" ? "default" : "outline"}>2. 配置任务</Badge>
          </div>
          {step === "search" ? (
            <div className="space-y-4">
              <Field label="登录账号">
                <Select value={wechatAccountId} onChange={(event) => setWechatAccountId(event.target.value)}>
                  {accounts.map((account) => (
                    <option key={account.id} value={account.id}>{account.name}</option>
                  ))}
                </Select>
              </Field>
              {accounts.length === 0 ? (
                <Button variant="outline" onClick={onOpenAccounts}>添加微信登录账号</Button>
              ) : null}
              <div className="grid gap-3 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-end">
                <Field label="关键词"><Input value={keyword} onChange={(event) => setKeyword(event.target.value)} placeholder="公众号名称或关键词" /></Field>
                <Button className="w-full sm:w-auto" disabled={!keyword.trim() || searching} onClick={handleSearch}>{searching ? "搜索中..." : "搜索公众号"}</Button>
              </div>
              {searchError ? <p className="text-xs font-bold text-rose-600">{searchError}</p> : null}
              <div className="space-y-2 rounded-2xl border border-gray-100 p-3">
                {results.length === 0 ? (
                  <div className="rounded-xl border border-dashed border-gray-200 p-8 text-center text-xs font-semibold text-gray-400">输入关键词后搜索匹配的公众号。</div>
                ) : null}
                {results.map((account) => (
                  <div key={account.fakeid} className="flex flex-col gap-3 rounded-xl bg-gray-50 p-3 sm:flex-row sm:items-center sm:justify-between">
                    <div className="min-w-0">
                      <p className="text-sm font-bold">{account.nickname}</p>
                      <p className="text-xs text-gray-400">{account.alias || account.fakeid}</p>
                    </div>
                    <Button className="w-full sm:w-auto" variant="secondary" onClick={() => selectAccount(account)}>使用该账号</Button>
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <div className="grid gap-4 md:grid-cols-2">
              <Card className="shadow-none">
                <CardHeader><CardTitle className="text-sm">已选择账号</CardTitle></CardHeader>
                <CardContent>
                  <p className="text-sm font-bold">{selected?.nickname}</p>
                  <p className="mt-1 text-xs text-gray-400">{selected?.signature}</p>
                  <Button className="mt-4 w-full" variant="outline" onClick={() => setStep("search")}>返回结果</Button>
                </CardContent>
              </Card>
              <div className="space-y-3">
                <Field label="任务名称"><Input value={taskName} onChange={(event) => setTaskName(event.target.value)} /></Field>
                <Field label="Cron 表达式"><Input value={cronExpr} onChange={(event) => setCronExpr(event.target.value)} /></Field>
                <p className="text-xs leading-5 text-gray-400">
                  示例：*/30 * * * * 表示每 30 分钟执行一次；0 */2 * * * 表示每 2 小时整点执行一次。
                </p>
                {createError ? <p className="text-xs font-bold text-rose-600">{createError}</p> : null}
              </div>
            </div>
          )}
          <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
            <Button className="w-full sm:w-auto" variant="outline" disabled={creating} onClick={onClose}>关闭</Button>
            {step === "configure" ? <Button className="w-full sm:w-auto" disabled={creating || !selected || !wechatAccountId || !taskName.trim() || !cronExpr.trim()} onClick={handleCreateTask}>{creating ? "创建中..." : "创建任务"}</Button> : null}
          </div>
        </CardContent>
      </Card>
    </div>
  )
}
