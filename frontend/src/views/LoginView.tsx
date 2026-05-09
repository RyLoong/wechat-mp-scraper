import { LockKeyhole, LogIn, Newspaper, Radar, ShieldCheck, UserRound } from "lucide-react"
import { useState } from "react"

import { Button, Field, Input } from "../components/ui"
import { ApiError, loginConsole } from "../lib/api"

export function LoginView({ onLogin }: { onLogin: () => void }) {
  const [username, setUsername] = useState("")
  const [password, setPassword] = useState("")
  const [error, setError] = useState("")
  const canSubmit = Boolean(username.trim() && password.trim())

  async function submit() {
    if (!canSubmit) return
    try {
      await loginConsole({ username: username.trim(), password })
      setError("")
      await onLogin()
    } catch (apiError) {
      if (apiError instanceof ApiError && apiError.code === "invalid_credentials") {
        setError("用户名或密码错误。")
        return
      }
      setError(apiError instanceof Error ? apiError.message : "登录失败。")
    }
  }

  return (
    <div className="relative min-h-[calc(100vh-2rem)] w-full overflow-hidden rounded-[32px] border border-white/80 bg-[#f4f9ff] shadow-[0_24px_80px_rgba(15,23,42,0.08)]">
      <div className="absolute inset-0 bg-[linear-gradient(rgba(37,99,235,0.04)_1px,transparent_1px),linear-gradient(90deg,rgba(37,99,235,0.04)_1px,transparent_1px)] bg-[size:44px_44px]" />
      <div className="absolute -left-24 top-16 size-72 rounded-full bg-blue-200/40 blur-3xl" />
      <div className="absolute right-[-120px] top-[-100px] size-96 rounded-full bg-sky-200/40 blur-3xl" />
      <div className="absolute bottom-[-140px] right-1/3 size-80 rounded-full bg-cyan-100/50 blur-3xl" />

      <div className="relative grid min-h-[calc(100vh-2rem)] lg:grid-cols-[minmax(0,1fr)_500px]">
        <section className="hidden flex-col justify-between p-12 lg:flex xl:p-16">
          <div className="flex items-center gap-4">
            <div className="flex size-14 items-center justify-center rounded-2xl bg-[#0f62fe] text-white shadow-[0_8px_24px_rgba(15,98,254,0.3)]">
              <Newspaper size={24} strokeWidth={2} />
            </div>
            <div>
              <p className="text-xl font-bold text-slate-800">公众号采集</p>
              <p className="text-sm font-medium text-slate-500">WeChat MP Scraper Console</p>
            </div>
          </div>

          <div className="grid max-w-2xl grid-cols-3 gap-6">
            {[
              { icon: ShieldCheck, label: "控制台认证", value: "已启用" },
              { icon: Radar, label: "任务调度", value: "可观测" },
              { icon: LockKeyhole, label: "会话保护", value: "已签名" },
            ].map((item) => {
              const Icon = item.icon
              return (
                <div key={item.label} className="rounded-3xl bg-white p-6 shadow-[0_8px_30px_rgba(0,0,0,0.04)]">
                  <div className="mb-6 flex size-12 items-center justify-center rounded-full bg-slate-900 text-white shadow-md">
                    <Icon size={20} />
                  </div>
                  <p className="text-sm font-medium text-slate-500">{item.label}</p>
                  <p className="mt-1.5 text-base font-bold text-slate-800">{item.value}</p>
                </div>
              )
            })}
          </div>
        </section>

        <section className="flex items-center justify-center p-4 sm:p-8">
          <div className="w-full max-w-[400px] rounded-[32px] bg-white p-8 shadow-[0_20px_60px_rgba(0,0,0,0.06)] sm:p-10">
            <div className="mb-10">
              <div className="mb-6 flex size-14 items-center justify-center rounded-full bg-slate-900 text-white shadow-md">
                <ShieldCheck size={24} />
              </div>
              <h2 className="text-2xl font-bold text-slate-800">运营控制台</h2>
              <p className="mt-2 text-sm text-slate-500">请输入账号密码以登录系统</p>
            </div>

            <div className="space-y-6">
              <Field label="用户名" className="space-y-2">
                <Input
                  autoComplete="username"
                  prefix={<UserRound size={18} className="text-slate-400" />}
                  value={username}
                  onChange={(event) => setUsername(event.target.value)}
                  placeholder="admin"
                  style={{ padding: "0.6rem 0.75rem", borderRadius: "12px", border: "1px solid #e2e8f0" }}
                />
              </Field>
              <Field label="密码" className="space-y-2">
                <Input
                  autoComplete="current-password"
                  prefix={<LockKeyhole size={18} className="text-slate-400" />}
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  type="password"
                  placeholder="请输入密码"
                  style={{ padding: "0.6rem 0.75rem", borderRadius: "12px", border: "1px solid #e2e8f0" }}
                  onKeyDown={(e) => { if (e.key === "Enter") submit() }}
                />
              </Field>
              {error ? <div className="rounded-xl border border-rose-100 bg-rose-50 px-4 py-3 text-sm text-rose-700">{error}</div> : null}
              <Button
                className="mt-4 h-[52px] w-full rounded-2xl bg-[#eff4fa] text-base font-medium text-slate-700 hover:bg-[#e2eaf4] shadow-none disabled:bg-slate-50 disabled:text-slate-400"
                disabled={!canSubmit}
                onClick={submit}
              >
                ➔ 登录控制台
              </Button>
            </div>
          </div>
        </section>
      </div>
    </div>
  )
}
