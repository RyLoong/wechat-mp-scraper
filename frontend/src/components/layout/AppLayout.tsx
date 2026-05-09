import {
  Bell,
  ChevronsLeft,
  ChevronsRight,
  LayoutDashboard,
  LogOut,
  Newspaper,
  Search,
  Users,
  Workflow,
} from "lucide-react"
import type { LucideIcon } from "lucide-react"
import type { ReactNode } from "react"
import { useState } from "react"

import { Button, Input } from "../ui"
import type { RouteKey } from "../../types"

type NavItem = {
  key: RouteKey
  label: string
  icon: LucideIcon
}

const navItems: NavItem[] = [
  { key: "dashboard", label: "仪表盘", icon: LayoutDashboard },
  { key: "tasks", label: "采集任务", icon: Workflow },
  { key: "accounts", label: "账户会话", icon: Users },
  { key: "notifications", label: "通知管理", icon: Bell },
]

const pageLabels: Record<RouteKey, string> = {
  dashboard: "仪表盘",
  tasks: "采集任务",
  "task-detail": "任务详情",
  "article-detail": "文章详情",
  accounts: "账户会话",
  notifications: "通知管理",
  "operator-login": "扫码登录",
  "console-login": "控制台登录",
}

export function AppLayout({
  activeRoute,
  onNavigate,
  onLogout,
  children,
}: {
  activeRoute: RouteKey
  onNavigate: (route: RouteKey) => void
  onLogout: () => void
  children: ReactNode
}) {
  return (
    <div className="flex min-h-screen flex-col bg-[#f8f9fb] text-gray-950 lg:flex-row">
      <Sidebar activeRoute={activeRoute} onNavigate={onNavigate} onLogout={onLogout} />
      <main className="flex min-h-0 min-w-0 flex-1 flex-col lg:h-screen lg:overflow-y-auto">
        <Header activeRoute={activeRoute} onNavigate={onNavigate} />
        <section className="flex-1 px-4 pb-8 pt-5 sm:px-6">{children}</section>
      </main>
    </div>
  )
}

function Sidebar({
  activeRoute,
  onNavigate,
  onLogout,
}: {
  activeRoute: RouteKey
  onNavigate: (route: RouteKey) => void
  onLogout: () => void
}) {
  const [collapsed, setCollapsed] = useState(false)

  return (
    <aside
      className={[
        "sticky top-0 z-30 flex w-full shrink-0 flex-col border-b border-gray-100 bg-white px-3 py-3 shadow-[0_12px_30px_rgba(15,23,42,0.035)]",
        "lg:h-screen lg:border-b-0 lg:border-r lg:px-4 lg:py-5 lg:shadow-[12px_0_40px_rgba(15,23,42,0.025)] lg:transition-[width]",
        collapsed ? "lg:w-[84px]" : "lg:w-[260px]",
      ].join(" ")}
      data-testid="flowmail-sidebar"
    >
      <div className="mb-3 flex items-center justify-between lg:mb-7">
        <div className="flex items-center gap-2.5">
          <div className="flex size-10 items-center justify-center rounded-2xl bg-blue-600 text-white shadow-[0_14px_34px_rgba(37,99,235,0.22)]">
            <Newspaper size={20} strokeWidth={2.4} />
          </div>
          {collapsed ? null : <span className="text-lg font-bold tracking-tight">公众号采集</span>}
        </div>
        <Button
          className="hidden size-8 p-0 text-gray-400 lg:inline-flex"
          aria-label={collapsed ? "展开侧边栏" : "收起侧边栏"}
          iconOnly
          variant="ghost"
          onClick={() => setCollapsed((current) => !current)}
        >
          {collapsed ? <ChevronsRight size={17} /> : <ChevronsLeft size={17} />}
        </Button>
      </div>

      <nav className="grid grid-cols-4 gap-1 lg:block lg:space-y-1">
        {navItems.map((item, index) => (
          <SidebarItem
            key={`${item.label}-${index}`}
            item={item}
            active={item.key === activeRoute || ((activeRoute === "task-detail" || activeRoute === "article-detail") && item.key === "tasks")}
            onNavigate={onNavigate}
            collapsed={collapsed}
          />
        ))}
      </nav>

      <div className="mt-auto hidden lg:block">
        <div className={collapsed ? "flex flex-col items-center gap-3" : "flex items-center gap-2 rounded-2xl p-2 transition-colors hover:bg-gray-100/50"}>
          <div className="flex size-9 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-blue-500 via-sky-500 to-cyan-400 text-[12px] font-bold text-white shadow-sm">
            AD
          </div>

          {collapsed ? (
            <Button className="size-8 shrink-0 p-0 text-gray-400 hover:bg-rose-50 hover:text-rose-600 rounded-full" iconOnly variant="ghost" aria-label="退出登录" onClick={onLogout}>
              <LogOut size={16} strokeWidth={2} />
            </Button>
          ) : (
            <>
              <div className="flex-1 min-w-0 flex items-center h-full">
                <p className="truncate text-[13px] font-semibold text-gray-900 leading-none">Admin</p>
              </div>
              <Button className="size-8 shrink-0 p-0 text-gray-400 hover:bg-rose-50 hover:text-rose-600 rounded-xl" iconOnly variant="ghost" aria-label="退出登录" onClick={onLogout}>
                <LogOut size={16} strokeWidth={2} />
              </Button>
            </>
          )}
        </div>
      </div>
    </aside>
  )
}

function SidebarItem({
  item,
  active,
  onNavigate,
  collapsed,
}: {
  item: NavItem
  active: boolean
  onNavigate: (route: RouteKey) => void
  collapsed: boolean
}) {
  const Icon = item.icon

  return (
    <Button
      className={[
        "group relative w-full gap-2 px-2 text-[12px] sm:gap-2.5 sm:px-3 sm:text-[13px]",
        active ? "bg-blue-50/80 font-bold text-gray-950" : "font-medium text-gray-500",
        collapsed ? "lg:justify-center lg:px-0" : "justify-start text-left",
      ].join(" ")}
      style={{ height: 40 }}
      variant="ghost"
      aria-label={collapsed ? item.label : undefined}
      onClick={() => onNavigate(item.key)}
    >
      {active ? <span className="absolute left-0 hidden h-5 w-1 rounded-r-full bg-blue-600 lg:block" /> : null}
      <Icon size={17} className={`shrink-0 ${active ? "text-blue-600" : "text-gray-400 group-hover:text-gray-700"}`} />
      {collapsed ? null : <span className="min-w-0 flex-1 truncate text-left">{item.label}</span>}
    </Button>
  )
}

function getBreadcrumbs(activeRoute: RouteKey): Array<{ label: string; route?: RouteKey }> {
  if (activeRoute === "task-detail") {
    return [
      { label: "采集任务", route: "tasks" },
      { label: "任务详情" },
    ]
  }
  if (activeRoute === "article-detail") {
    return [
      { label: "采集任务", route: "tasks" },
      { label: "任务详情", route: "task-detail" },
      { label: "文章详情" },
    ]
  }
  return [{ label: pageLabels[activeRoute] }]
}

function Header({ activeRoute, onNavigate }: { activeRoute: RouteKey; onNavigate: (route: RouteKey) => void }) {
  const breadcrumbs = getBreadcrumbs(activeRoute)

  return (
    <header
      className="flex min-h-[72px] flex-col gap-3 border-b border-gray-100/80 bg-white/72 px-4 py-4 backdrop-blur-xl lg:flex-row lg:items-center lg:justify-between lg:px-6"
      data-testid="flowmail-header"
    >
      <nav className="flex min-w-0 flex-wrap items-center gap-2.5 text-xs" aria-label="面包屑导航">
        {breadcrumbs.map((item, index) => (
          <span key={`${item.label}-${index}`} className="flex items-center gap-2.5">
            {item.route ? (
              <Button className="h-auto p-0 font-semibold text-gray-500" style={{ height: "auto" }} variant="ghost" onClick={() => onNavigate(item.route!)}>
                {item.label}
              </Button>
            ) : (
              <span className="font-semibold text-gray-950">{item.label}</span>
            )}
            {index < breadcrumbs.length - 1 ? <span className="text-gray-300">/</span> : null}
          </span>
        ))}
      </nav>

      <div className="flex w-full items-center gap-3 lg:w-auto">
        <Input className="min-w-0 flex-1 lg:w-[260px] lg:flex-none" placeholder="搜索..." prefix={<Search size={16} className="text-gray-400" />} />
        <Button className="relative size-10 shrink-0 p-0 text-gray-500" iconOnly variant="outline" aria-label="通知中心">
          <Bell size={17} />
          <span className="absolute right-2.5 top-2.5 size-2 rounded-full bg-rose-500 ring-2 ring-white" />
        </Button>
      </div>
    </header>
  )
}
