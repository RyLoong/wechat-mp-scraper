import { ArrowRight, CircleAlert, CircleCheckBig, Clock3, ShieldCheck } from "lucide-react"

import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, PageHeader, ResponsiveGrid, SimpleTable } from "../components/ui"
import type { RouteKey, TaskItem, WechatAccountItem } from "../types"

function formatStatus(status: string | null | undefined, enabled?: boolean): string {
  if (status === "success") return "成功"
  if (status === "failed") return "失败"
  if (status === "idle") return "空闲"
  if (status === "paused") return "已暂停"
  if (!status) return enabled ? "空闲" : "已暂停"
  return status
}

export function DashboardView({
  wechatAccounts,
  tasks,
  onNavigate,
  onOpenTask,
}: {
  wechatAccounts: WechatAccountItem[]
  tasks: TaskItem[]
  onNavigate: (route: RouteKey) => void
  onOpenTask: (taskId: number) => void | Promise<void>
}) {
  const enabledTasks = tasks.filter((task) => task.enabled)
  const pausedTasks = tasks.filter((task) => !task.enabled)
  const needsLogin = wechatAccounts.length === 0

  return (
    <div className="space-y-5">
      <PageHeader
        badge="运营概览"
        title="仪表盘"
        actions={
          <>
            <Button onClick={() => onNavigate("tasks")}>
              打开任务
              <ArrowRight size={15} />
            </Button>
            <Button variant="outline" onClick={() => onNavigate("accounts")}>
              {needsLogin ? "添加账号" : "查看账号"}
            </Button>
          </>
        }
      />

      {needsLogin ? (
        <div className="rounded-2xl border border-rose-100 bg-rose-50 p-4 text-rose-800">
          <p className="text-sm font-bold">需要登录</p>
          <p className="mt-1 text-xs">请先添加至少一个微信登录账号，定时采集和新建任务才能继续使用。</p>
        </div>
      ) : null}

      <ResponsiveGrid minColWidth={240}>
        <StatCard label="微信账号" value={`${wechatAccounts.length} 个账号`} description="可用于采集的登录账号数量。" icon={ShieldCheck} />
        <StatCard label="启用中" value={`${enabledTasks.length} 个启用任务`} description="会按照计划继续运行的任务。" icon={CircleCheckBig} />
        <StatCard label="已暂停" value={`${pausedTasks.length} 个暂停任务`} description="被会话状态或手动操作阻止的任务。" icon={CircleAlert} />
        <StatCard label="任务总数" value={String(tasks.length)} description="全部已配置的公众号采集任务。" icon={Clock3} />
      </ResponsiveGrid>

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.5fr)_360px]">
        <Card>
          <CardHeader>
            <CardTitle>最近任务</CardTitle>
            <CardDescription>进入任务详情前，可先在这里快速查看运行状态。</CardDescription>
          </CardHeader>
          <CardContent>
            <SimpleTable
              columns={["任务", "状态", "最近运行"]}
              template="minmax(240px,1.6fr) minmax(120px,0.8fr) minmax(160px,1fr)"
              minWidth="560px"
              rows={tasks.map((item) => (
                <button
                  key={item.id}
                  className="grid w-full items-center gap-3 px-5 py-3 text-left text-sm transition hover:bg-gray-50"
                  style={{ gridTemplateColumns: "minmax(240px,1.6fr) minmax(120px,0.8fr) minmax(160px,1fr)" }}
                  type="button"
                  onClick={() => onOpenTask(item.id)}
                >
                  <span className="min-w-0">
                    <span className="block truncate font-bold text-gray-950">{item.name}</span>
                    <span className="mt-1 block truncate text-xs text-gray-400">{item.accountName || item.accountAlias || item.fakeid}</span>
                  </span>
                  <span><Badge tone={item.lastStatus === "failed" ? "danger" : item.enabled ? "success" : "outline"}>{formatStatus(item.lastStatus, item.enabled)}</Badge></span>
                  <span className="text-xs font-medium text-gray-400">{item.lastRunAt ?? "从未运行"}</span>
                </button>
              ))}
            />
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>运行信号</CardTitle>
            <CardDescription>这些状态来自后端账号和任务数据。</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <Signal label="登录账号" value={wechatAccounts.length > 0 ? "已添加" : "未添加"} />
            <Signal label="可用账号" value={`${wechatAccounts.filter((account) => account.status === "available").length} 个账号可用`} />
            <Signal label="待处理任务" value={`${pausedTasks.length} 个任务需要在下次计划运行前处理。`} />
          </CardContent>
        </Card>
      </div>
    </div>
  )
}

function StatCard({ label, value, description, icon: Icon }: { label: string; value: string; description: string; icon: typeof ShieldCheck }) {
  return (
    <Card>
      <CardHeader>
        <CardDescription>{label}</CardDescription>
        <CardTitle className="text-xl">{value}</CardTitle>
      </CardHeader>
      <CardContent className="flex items-center justify-between text-xs text-gray-400">
        <span>{description}</span>
        <Icon size={16} />
      </CardContent>
    </Card>
  )
}

function Signal({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-2xl border border-gray-100 bg-gray-50 p-4">
      <p className="text-xs font-bold text-gray-700">{label}</p>
      <p className="mt-1 text-xs leading-5 text-gray-400">{value}</p>
    </div>
  )
}
