import { ArrowLeft, LoaderCircle, QrCode, RefreshCcw, ShieldCheck } from "lucide-react"
import { useEffect, useMemo, useState } from "react"

import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Field, Input, PageHeader } from "../components/ui"
import { getLogin, startLogin as startLoginRequest } from "../lib/api"
import type { SessionStatus, WebLogin } from "../types"

function formatLoginStatus(status: WebLogin["status"]): string {
  if (status === "idle") return "未开始"
  if (status === "pending") return "等待扫码"
  if (status === "scanned") return "已扫码"
  if (status === "confirmed") return "已确认"
  if (status === "success") return "登录成功"
  if (status === "expired") return "已过期"
  if (status === "cancelled") return "已取消"
  if (status === "failed") return "失败"
  return status
}

export function OperatorLoginView({
  session,
  setSession,
  login,
  setLogin,
  onRefresh,
  onBack,
  targetAccount,
}: {
  session: SessionStatus
  setSession: React.Dispatch<React.SetStateAction<SessionStatus>>
  login: WebLogin
  setLogin: React.Dispatch<React.SetStateAction<WebLogin>>
  onRefresh: () => Promise<void>
  onBack: () => void
  targetAccount?: { id: number; name: string } | null
}) {
  const [error, setError] = useState("")
  const [accountName, setAccountName] = useState(targetAccount?.name ?? "")
  const currentStatus = login?.status ?? "idle"
  const hasLoginAttempt = Boolean(login?.loginId)
  const hasAvailableSession = session.status === "available"
  const loginCompleted = currentStatus === "success" || currentStatus === "expired" || currentStatus === "cancelled" || currentStatus === "failed"
  const qrcodeImageSrc = !loginCompleted && login?.qrcodeImageBase64 ? `data:image/png;base64,${login.qrcodeImageBase64}` : null
  const qrcodeUrlText = !loginCompleted && login?.qrcodeUrl ? login.qrcodeUrl : "暂无二维码地址。"
  const loginHint = useMemo(() => {
    switch (currentStatus) {
      case "pending":
        return "请使用微信扫描二维码，并在微信客户端内确认登录。"
      case "scanned":
        return "二维码已扫描，请在微信内确认登录以完成会话保存。"
      case "success":
        return "会话已保存，可以返回账户会话页面查看状态。"
      default:
        return hasAvailableSession ? "已经存在可用的登录账号。" : "开始二维码登录流程，并把结果保存为一个新的微信登录账号。"
    }
  }, [currentStatus, hasAvailableSession])

  async function startLogin() {
    setError("")
    try {
      const payload = {
        ...(accountName.trim() ? { accountName: accountName.trim() } : {}),
        ...(targetAccount?.id ? { wechatAccountId: targetAccount.id } : {}),
      }
      setLogin(await startLoginRequest(Object.keys(payload).length > 0 ? payload : undefined))
    } catch (apiError) {
      setError(apiError instanceof Error ? apiError.message : "启动登录失败。")
    }
  }

  async function refreshLogin() {
    if (!login) return
    setError("")
    try {
      const next = await getLogin(login.loginId)
      setLogin(next)
      if (next.status === "success") {
        await onRefresh()
      }
    } catch (apiError) {
      setError(apiError instanceof Error ? apiError.message : "刷新登录状态失败。")
    }
  }

  void setSession

  useEffect(() => {
    if (!login?.loginId || login.status === "success" || login.status === "expired" || login.status === "cancelled" || login.status === "failed") {
      return undefined
    }

    const timer = window.setInterval(() => {
      void refreshLogin()
    }, 2000)
    return () => window.clearInterval(timer)
  }, [login?.loginId, login?.status])

  return (
    <div className="space-y-5">
      <PageHeader
        badge="运营会话"
        title={targetAccount ? "更新微信账号会话" : "添加微信登录账号"}
        description={targetAccount ? "扫码确认后会覆盖当前账号的登录会话，已有任务会继续使用该账号。" : "扫码确认后，后端会为该账号保存独立会话，并供采集任务选择使用。"}
        actions={<Button variant="outline" onClick={onBack}><ArrowLeft size={15} />返回账户</Button>}
      />

      <div className="grid gap-5 xl:grid-cols-[380px_minmax(0,1fr)]">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2"><QrCode size={18} />微信登录二维码</CardTitle>
            <CardDescription>{qrcodeImageSrc ? "请使用微信扫描当前二维码。" : "当前没有可用二维码。"}</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="flex min-h-[18rem] items-center justify-center rounded-2xl border border-gray-100 bg-gray-50 p-6">
              {qrcodeImageSrc ? (
                <div className="grid size-48 place-items-center rounded-2xl border border-gray-100 bg-white p-4 shadow-sm">
                  <img
                    alt="微信登录二维码"
                    className="size-full rounded-xl object-contain"
                    src={qrcodeImageSrc}
                  />
                </div>
              ) : (
                <div className="space-y-3 text-center">
                  <QrCode className="mx-auto text-gray-400" size={40} />
                  <p className="text-xs text-gray-400">{currentStatus === "success" ? "登录已完成，二维码已失效。" : "开始一次登录后会生成当前二维码。"}</p>
                </div>
              )}
            </div>
            <div>
              <p className="text-[11px] font-bold uppercase text-gray-400">二维码地址</p>
              <p className="mt-1 break-all text-xs text-gray-400">{qrcodeUrlText}</p>
            </div>
          </CardContent>
        </Card>

        <div className="space-y-5">
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2"><ShieldCheck size={18} />登录状态</CardTitle>
              <CardDescription>{loginHint}</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <Field label="账号名称">
                <Input
                  value={accountName}
                  onChange={(event) => setAccountName(event.target.value)}
                  placeholder="例如：主采集账号"
                />
              </Field>
              <div className="flex flex-wrap items-center gap-2">
                <Badge tone="outline">{formatLoginStatus(currentStatus)}</Badge>
                {hasAvailableSession ? <Badge tone="success">会话可用</Badge> : null}
                {currentStatus === "pending" ? <span className="inline-flex items-center gap-2 text-xs text-gray-400"><LoaderCircle size={14} className="animate-spin" />更新中</span> : null}
              </div>
              {error ? <p className="text-xs font-bold text-rose-600">{error}</p> : null}
              <div className="grid gap-3 rounded-2xl border border-gray-100 bg-gray-50 p-4 sm:grid-cols-2">
                <div><p className="text-[11px] font-bold uppercase text-gray-400">创建时间</p><p className="mt-2 text-xs">{login?.createdAt ?? "-"}</p></div>
                <div><p className="text-[11px] font-bold uppercase text-gray-400">会话保存</p><p className="mt-2 text-xs">{login?.sessionSaved ? "是" : "否"}</p></div>
              </div>
              <div className="flex flex-col gap-2 sm:flex-row">
                <Button className="w-full sm:w-auto" onClick={startLogin}><RefreshCcw size={15} />{hasLoginAttempt ? currentStatus === "success" ? "重新登录" : "刷新二维码" : "开始登录"}</Button>
                {hasLoginAttempt && login.status !== "success" ? <Button className="w-full sm:w-auto" variant="outline" onClick={refreshLogin}>刷新状态</Button> : null}
              </div>
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  )
}
