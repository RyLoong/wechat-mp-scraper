import { Clock3, FileText, Orbit, TriangleAlert } from "lucide-react"
import { useMemo, useState } from "react"

import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, FeedbackCard, PageHeader } from "../components/ui"
import { pauseTask, resumeTask, runTaskNow } from "../lib/api"
import { buildTaskPauseFeedback, buildTaskResumeFeedback, buildTaskRunFeedback } from "../lib/taskFeedback"
import type { ActionFeedback, ArticleItem, TaskItem, TaskRunItem } from "../types"

function formatStatus(status: string | null | undefined): string {
  if (status === "success") return "成功"
  if (status === "failed") return "失败"
  if (status === "running") return "运行中"
  if (status === "idle") return "空闲"
  if (status === "pending") return "等待中"
  return status ?? "空闲"
}

function formatTaskDetailStatus(task: TaskItem): string {
  if (!task.enabled) return "已暂停"
  return formatStatus(task.lastStatus)
}

export function TaskDetailView({
  task,
  articles,
  runs,
  setTasks,
  onRefresh,
  onBack,
  onOpenArticle,
}: {
  task: TaskItem
  articles: ArticleItem[]
  runs: TaskRunItem[]
  setTasks: React.Dispatch<React.SetStateAction<TaskItem[]>>
  onRefresh: () => Promise<void>
  onBack: () => void
  onOpenArticle: (articleId: number) => void | Promise<void>
}) {
  const [feedback, setFeedback] = useState<ActionFeedback | null>(null)
  const [pendingAction, setPendingAction] = useState<"run" | "pause" | "resume" | null>(null)
  const accountHeading = task.accountName || task.accountAlias || task.fakeid
  const accountMeta = task.accountName && task.accountAlias ? task.accountAlias : task.fakeid || task.accountAlias || "-"
  const taskRuns = useMemo(() => runs.filter((run) => run.taskId === task.id), [runs, task.id])

  async function runNow() {
    setPendingAction("run")
    try {
      const response = await runTaskNow(task.id)
      await onRefresh()
      setFeedback(buildTaskRunFeedback(response.newCount))
    } catch (error) {
      setFeedback({ tone: "error", title: "任务操作失败。", description: error instanceof Error ? error.message : "未知错误" })
    } finally {
      setPendingAction(null)
    }
  }

  async function pause() {
    setPendingAction("pause")
    try {
      await pauseTask(task.id)
      setTasks((current) => current.map((item) => (
        item.id === task.id ? { ...item, enabled: false, pausedReason: "manual", nextRunAt: null } : item
      )))
      await onRefresh()
      setFeedback(buildTaskPauseFeedback())
    } catch (error) {
      setFeedback({ tone: "error", title: "任务操作失败。", description: error instanceof Error ? error.message : "未知错误" })
    } finally {
      setPendingAction(null)
    }
  }

  async function resume() {
    setPendingAction("resume")
    try {
      await resumeTask(task.id)
      setTasks((current) => current.map((item) => (
        item.id === task.id ? { ...item, enabled: true, pausedReason: null } : item
      )))
      await onRefresh()
      setFeedback(buildTaskResumeFeedback())
    } catch (error) {
      setFeedback({ tone: "error", title: "任务操作失败。", description: error instanceof Error ? error.message : "未知错误" })
    } finally {
      setPendingAction(null)
    }
  }

  return (
    <div className="space-y-5">
      <PageHeader
        badge="任务详情"
        title={task.name}
        actions={
          <>
            <Badge tone={task.enabled ? "success" : "outline"}>{task.enabled ? "已启用" : "已暂停"}</Badge>
            <Button variant="outline" disabled={pendingAction === "run"} onClick={runNow}>{pendingAction === "run" ? "运行中..." : "立即运行"}</Button>
            {task.enabled ? (
              <Button variant="outline" disabled={pendingAction === "pause"} onClick={pause}>{pendingAction === "pause" ? "暂停中..." : "暂停"}</Button>
            ) : (
              <Button variant="secondary" disabled={pendingAction === "resume"} onClick={resume}>{pendingAction === "resume" ? "恢复中..." : "恢复"}</Button>
            )}
            <Button variant="outline" onClick={onBack}>返回</Button>
          </>
        }
      />

      {feedback ? <FeedbackCard tone={feedback.tone} title={feedback.title} description={feedback.description} /> : null}

      <div className="grid gap-4 md:grid-cols-3">
        <DetailStat label="公众号" value={accountHeading} description={accountMeta} icon={Orbit} />
        <DetailStat label="Cron" value={task.cronExpr} description={`下次运行：${task.enabled ? task.nextRunAt ?? "等待调度" : "已暂停"}`} icon={Clock3} />
        <DetailStat label="最近状态" value={formatTaskDetailStatus(task)} description={task.lastError ?? "最近一次执行结果。"} icon={TriangleAlert} />
      </div>

      <Card>
        <CardHeader>
          <CardTitle>文章列表</CardTitle>
          <CardDescription>打开任意历史文章，查看 Markdown 和纯文本转换结果。</CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          {articles.map((article) => (
            <button key={article.id} className="block w-full rounded-2xl border border-gray-100 bg-white px-4 py-3 text-left transition hover:bg-gray-50" type="button" aria-label={`打开文章 ${article.title}`} onClick={() => onOpenArticle(article.id)}>
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="break-words font-bold text-gray-950">{article.title}</p>
                  <p className="mt-1 truncate text-xs text-gray-400">{article.url}</p>
                  <p className="mt-2 text-xs text-gray-400">作者：{article.authorName ?? "未知"}</p>
                </div>
                <FileText size={16} className="shrink-0 text-gray-400" />
              </div>
            </button>
          ))}
          <div className="flex flex-col gap-3 border-t border-gray-100 pt-4 text-xs text-gray-400 sm:flex-row sm:items-center sm:justify-between">
            <span>Page 1 / 1</span>
            <div className="flex gap-2"><Button className="flex-1 sm:flex-none" variant="outline" disabled>上一页</Button><Button className="flex-1 sm:flex-none" variant="outline" disabled>下一页</Button></div>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>最近运行</CardTitle>
          <CardDescription>展示该任务最新执行记录，便于快速排查。</CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          {taskRuns.map((run) => (
            <div key={run.id} className="rounded-2xl border border-gray-100 bg-gray-50 px-4 py-3 text-sm">
              <p className="font-bold">{formatStatus(run.status)} · 新增 {run.newCount} 篇</p>
              <p className="mt-1 text-xs text-gray-400">{run.startedAt}</p>
            </div>
          ))}
        </CardContent>
      </Card>
    </div>
  )
}

function DetailStat({ label, value, description, icon: Icon }: { label: string; value: string; description: string; icon: typeof Orbit }) {
  return (
    <Card>
      <CardHeader>
        <CardDescription>{label}</CardDescription>
        <CardTitle className="break-words">{value}</CardTitle>
      </CardHeader>
      <CardContent className="flex items-center justify-between gap-3 text-xs text-gray-400">
        <span className="min-w-0 break-words">{description}</span>
        <Icon size={16} className="shrink-0" />
      </CardContent>
    </Card>
  )
}
