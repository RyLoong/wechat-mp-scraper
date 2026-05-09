import { useEffect, useMemo, useState } from "react"
import { ConfigProvider } from "antd"

import { AppLayout } from "./components/layout/AppLayout"
import {
  ApiError,
  getArticle,
  getArticleContent,
  getConsoleAuthSession,
  getSessionStatus,
  getTask,
  listWechatAccounts,
  listNotificationChannels,
  listNotificationDeliveries,
  listNotificationProviders,
  listNotificationSubscriptions,
  listTaskArticles,
  listTaskRuns,
  listTasks,
  logoutConsole,
} from "./lib/api"
import type {
  ArticleContent,
  ArticleItem,
  NotificationChannelItem,
  NotificationDeliveryItem,
  NotificationProviderItem,
  NotificationSubscriptionItem,
  RouteKey,
  SessionStatus,
  TaskItem,
  TaskRunItem,
  WebLogin,
  WechatAccountItem,
} from "./types"
import { AccountsView } from "./views/AccountsView"
import { ArticleDetailView } from "./views/ArticleDetailView"
import { DashboardView } from "./views/DashboardView"
import { LoginView } from "./views/LoginView"
import { NotificationsView } from "./views/NotificationsView"
import { OperatorLoginView } from "./views/OperatorLoginView"
import { TaskDetailView } from "./views/TaskDetailView"
import { TasksView } from "./views/TasksView"

const initialSessionStatus: SessionStatus = {
  exists: false,
  hasToken: false,
  status: "missing",
}

const initialLogin: WebLogin = {
  loginId: "",
  status: "idle",
  qrcodeUrl: null,
  qrcodeImageBase64: null,
  createdAt: "-",
  expiresAt: null,
  errorMessage: null,
  sessionSaved: false,
}

function App() {
  const [activeRoute, setActiveRoute] = useState<RouteKey>("dashboard")
  const [tasks, setTasks] = useState<TaskItem[]>([])
  const [session, setSession] = useState<SessionStatus>(initialSessionStatus)
  const [wechatAccounts, setWechatAccounts] = useState<WechatAccountItem[]>([])
  const [channels, setChannels] = useState<NotificationChannelItem[]>([])
  const [notificationProviders, setNotificationProviders] = useState<NotificationProviderItem[]>([])
  const [subscriptions, setSubscriptions] = useState<NotificationSubscriptionItem[]>([])
  const [deliveries, setDeliveries] = useState<NotificationDeliveryItem[]>([])
  const [articles, setArticles] = useState<ArticleItem[]>([])
  const [runs, setRuns] = useState<TaskRunItem[]>([])
  const [selectedTaskId, setSelectedTaskId] = useState<number | null>(null)
  const [selectedArticle, setSelectedArticle] = useState<ArticleItem | null>(null)
  const [selectedArticleContent, setSelectedArticleContent] = useState<ArticleContent | null>(null)
  const [loginTargetAccount, setLoginTargetAccount] = useState<WechatAccountItem | null>(null)
  const [login, setLogin] = useState<WebLogin>(initialLogin)
  const [authChecked, setAuthChecked] = useState(false)
  const [isAuthenticated, setIsAuthenticated] = useState(false)
  const [appError, setAppError] = useState("")

  async function refreshShellData() {
    const [sessionStatus, accountPage, taskPage, providerPage, channelPage, subscriptionPage, deliveryPage] = await Promise.all([
      getSessionStatus(),
      listWechatAccounts(),
      listTasks(),
      listNotificationProviders(),
      listNotificationChannels(),
      listNotificationSubscriptions(),
      listNotificationDeliveries(),
    ])
    setSession(sessionStatus)
    setWechatAccounts(accountPage.items)
    setTasks(taskPage.items)
    setNotificationProviders(providerPage.items)
    setChannels(channelPage.items)
    setSubscriptions(subscriptionPage.items)
    setDeliveries(deliveryPage.items)
    setSelectedTaskId((current) => current ?? taskPage.items[0]?.id ?? null)
  }

  useEffect(() => {
    let cancelled = false

    async function bootstrap() {
      try {
        const auth = await getConsoleAuthSession()
        if (cancelled) return
        if (!auth.authenticated) {
          setIsAuthenticated(false)
          setActiveRoute("console-login")
          return
        }
        setIsAuthenticated(true)
        await refreshShellData()
      } catch (error) {
        if (!cancelled) {
          if (error instanceof ApiError && error.code === "unauthorized") {
            setIsAuthenticated(false)
            setActiveRoute("console-login")
          } else {
            setAppError(error instanceof Error ? error.message : "加载前端数据失败。")
          }
        }
      } finally {
        if (!cancelled) {
          setAuthChecked(true)
        }
      }
    }

    void bootstrap()
    return () => {
      cancelled = true
    }
  }, [])

  const selectedTask = useMemo(() => {
    return tasks.find((task) => task.id === selectedTaskId) ?? tasks[0] ?? null
  }, [selectedTaskId, tasks])

  function navigate(route: RouteKey) {
    setActiveRoute(route)
  }

  function resetShellState() {
    setTasks([])
    setSession(initialSessionStatus)
    setWechatAccounts([])
    setChannels([])
    setNotificationProviders([])
    setSubscriptions([])
    setDeliveries([])
    setArticles([])
    setRuns([])
    setSelectedTaskId(null)
    setSelectedArticle(null)
    setSelectedArticleContent(null)
    setLoginTargetAccount(null)
    setLogin(initialLogin)
  }

  async function logout() {
    try {
      await logoutConsole()
    } catch (error) {
      setAppError(error instanceof Error ? error.message : "退出登录失败。")
      return
    }
    resetShellState()
    setAppError("")
    setIsAuthenticated(false)
    setActiveRoute("console-login")
  }

  async function openTask(taskId: number) {
    setSelectedTaskId(taskId)
    try {
      const [task, taskArticles, taskRuns] = await Promise.all([
        getTask(taskId),
        listTaskArticles(taskId, 1, 10),
        listTaskRuns(taskId, 1, 5),
      ])
      setTasks((current) => current.map((item) => (item.id === task.id ? task : item)))
      setArticles(taskArticles.items)
      setRuns(taskRuns.items)
    } catch (error) {
      setAppError(error instanceof Error ? error.message : "加载任务详情失败。")
    }
    setActiveRoute("task-detail")
  }

  async function openArticle(articleId: number) {
    try {
      const [article, content] = await Promise.all([
        getArticle(articleId),
        getArticleContent(articleId),
      ])
      setSelectedArticle(article)
      setSelectedArticleContent(content)
    } catch (error) {
      setAppError(error instanceof Error ? error.message : "加载文章详情失败。")
    }
    setActiveRoute("article-detail")
  }

  function renderPage() {
    if (activeRoute === "dashboard") {
      return <DashboardView wechatAccounts={wechatAccounts} tasks={tasks} onNavigate={navigate} onOpenTask={openTask} />
    }

    if (activeRoute === "tasks") {
      return <TasksView tasks={tasks} setTasks={setTasks} wechatAccounts={wechatAccounts} onOpenTask={openTask} onRefresh={refreshShellData} onOpenAccounts={() => setActiveRoute("accounts")} />
    }

    if (activeRoute === "task-detail" && selectedTask) {
      return (
        <TaskDetailView
          task={selectedTask}
          articles={articles}
          runs={runs}
          setTasks={setTasks}
          onRefresh={() => selectedTaskId ? openTask(selectedTaskId) : refreshShellData()}
          onBack={() => setActiveRoute("tasks")}
          onOpenArticle={openArticle}
        />
      )
    }

    if (activeRoute === "article-detail" && selectedArticle && selectedArticleContent) {
      return (
        <ArticleDetailView
          article={selectedArticle}
          content={selectedArticleContent}
          onBack={() => setActiveRoute("task-detail")}
        />
      )
    }

    if (activeRoute === "accounts") {
      return <AccountsView accounts={wechatAccounts} onLogin={(account) => {
        setLoginTargetAccount(account ?? null)
        setLogin(initialLogin)
        setActiveRoute("operator-login")
      }} onRefresh={refreshShellData} />
    }

    if (activeRoute === "notifications") {
      return (
        <NotificationsView
          channels={channels}
          providers={notificationProviders}
          tasks={tasks}
          setChannels={setChannels}
          subscriptions={subscriptions}
          setSubscriptions={setSubscriptions}
          deliveries={deliveries}
          onRefresh={refreshShellData}
        />
      )
    }

    if (activeRoute === "operator-login") {
      return <OperatorLoginView session={session} setSession={setSession} login={login} setLogin={setLogin} onRefresh={refreshShellData} onBack={() => setActiveRoute("accounts")} targetAccount={loginTargetAccount} />
    }

    if (activeRoute === "console-login") {
      return <LoginView onLogin={async () => {
        setIsAuthenticated(true)
        await refreshShellData()
        setActiveRoute("dashboard")
      }} />
    }

    return <DashboardView wechatAccounts={wechatAccounts} tasks={tasks} onNavigate={navigate} onOpenTask={openTask} />
  }

  if (!authChecked) {
    return (
      <AntdShell>
        <div className="min-h-screen bg-[#f8f9fb] p-4 sm:p-8">
          <div className="rounded-3xl border border-gray-100 bg-white p-6 text-sm font-semibold text-gray-500 shadow-sm">正在检查登录状态...</div>
        </div>
      </AntdShell>
    )
  }

  if (!isAuthenticated) {
    return (
      <AntdShell>
        <main className="min-h-screen bg-[#f8f9fb] flex items-center justify-center p-4 sm:p-6 lg:p-8">
          <LoginView onLogin={async () => {
            setIsAuthenticated(true)
            await refreshShellData()
            setActiveRoute("dashboard")
          }} />
        </main>
      </AntdShell>
    )
  }

  return (
    <AntdShell>
      <AppLayout activeRoute={activeRoute} onNavigate={navigate} onLogout={logout}>
        {appError ? (
          <div className="mb-4 rounded-2xl border border-rose-100 bg-rose-50 px-4 py-3 text-sm font-semibold text-rose-700">
            {appError}
          </div>
        ) : null}
        {renderPage()}
      </AppLayout>
    </AntdShell>
  )
}

function AntdShell({ children }: { children: React.ReactNode }) {
  return (
    <ConfigProvider
      button={{ autoInsertSpace: false }}
      theme={{
        token: {
          borderRadius: 12,
          colorPrimary: "#2563eb",
          fontFamily: "Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif",
        },
      }}
    >
      {children}
    </ConfigProvider>
  )
}

export default App
