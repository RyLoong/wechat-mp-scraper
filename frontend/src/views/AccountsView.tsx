import { Pencil, RefreshCcw, Trash2 } from "lucide-react"
import { useState } from "react"

import { PageHeader, Badge, Button, Card, CardContent, CardHeader, CardTitle, Field, Input, Modal, SimpleTable } from "../components/ui"
import { deleteWechatAccount, updateWechatAccount } from "../lib/api"
import type { WechatAccountItem } from "../types"

function formatStatus(status: string): string {
  if (status === "available") return "可用"
  if (status === "expired") return "已失效"
  if (status === "disabled") return "已停用"
  return status
}

function statusTone(status: string): "success" | "danger" | "outline" {
  if (status === "available") return "success"
  if (status === "expired") return "danger"
  return "outline"
}

export function AccountsView({
  accounts,
  onLogin,
  onRefresh,
}: {
  accounts: WechatAccountItem[]
  onLogin: (account?: WechatAccountItem) => void
  onRefresh: () => Promise<void>
}) {
  const [deleting, setDeleting] = useState<number | null>(null)
  const [saving, setSaving] = useState(false)
  const [editing, setEditing] = useState<WechatAccountItem | null>(null)
  const [editingName, setEditingName] = useState("")
  const [error, setError] = useState("")

  async function handleDelete(accountId: number) {
    setDeleting(accountId)
    setError("")
    try {
      await deleteWechatAccount(accountId)
      await onRefresh()
    } catch (err) {
      setError(err instanceof Error ? err.message : "删除账号失败")
    } finally {
      setDeleting(null)
    }
  }

  function openEdit(account: WechatAccountItem) {
    setEditing(account)
    setEditingName(account.name)
    setError("")
  }

  async function handleSaveEdit() {
    if (!editing || !editingName.trim()) return
    setSaving(true)
    setError("")
    try {
      await updateWechatAccount(editing.id, { name: editingName.trim() })
      await onRefresh()
      setEditing(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : "保存账号失败")
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="space-y-5">
      <PageHeader
        badge="账户会话"
        title="微信登录账号"
        actions={<Button onClick={() => onLogin()}>扫码添加账号</Button>}
      />
      {error ? <div className="rounded-2xl border border-rose-100 bg-rose-50 px-4 py-3 text-sm font-semibold text-rose-700">{error}</div> : null}
      <Card>
        <CardHeader>
          <CardTitle>账号列表</CardTitle>
        </CardHeader>
        <CardContent>
          <SimpleTable
            columns={["名称", "状态", "Bizuin", "Slave User", "最近登录", "操作"]}
            template="minmax(160px,1fr) minmax(100px,0.7fr) minmax(150px,0.9fr) minmax(180px,1fr) minmax(170px,1fr) minmax(290px,1.3fr)"
            minWidth="1060px"
            rows={accounts.length === 0 ? (
              <div className="px-4 py-8 text-center text-sm font-semibold text-gray-400">暂无微信登录账号</div>
            ) : accounts.map((account) => (
              <div
                key={account.id}
                className="grid items-center gap-3 px-4 py-3 text-sm"
                style={{ gridTemplateColumns: "minmax(160px,1fr) minmax(100px,0.7fr) minmax(150px,0.9fr) minmax(180px,1fr) minmax(170px,1fr) minmax(290px,1.3fr)" }}
              >
                <span className="truncate font-bold">{account.name}</span>
                <span><Badge tone={statusTone(account.status)}>{formatStatus(account.status)}</Badge></span>
                <span className="truncate font-mono text-xs text-gray-400">{account.bizuin ?? "-"}</span>
                <span className="truncate font-mono text-xs text-gray-400">{account.slaveUser ?? "-"}</span>
                <span className="truncate text-xs font-medium text-gray-400">{account.lastLoginAt ?? "-"}</span>
                <span className="flex flex-wrap justify-end gap-1.5">
                  <Button variant="outline" onClick={() => onLogin(account)}>
                    <RefreshCcw size={14} />更新会话
                  </Button>
                  <Button variant="outline" disabled={saving} onClick={() => openEdit(account)}>
                    <Pencil size={14} />编辑
                  </Button>
                  <Button variant="outline" disabled={deleting === account.id} onClick={() => handleDelete(account.id)}>
                    <Trash2 size={14} />{deleting === account.id ? "删除中..." : "删除"}
                  </Button>
                </span>
              </div>
            ))}
          />
        </CardContent>
      </Card>
      <Modal
        open={editing !== null}
        title="编辑微信账号"
        description="只修改控制台显示名称，不影响已保存的微信会话。"
        onClose={() => setEditing(null)}
        footer={
          <>
            <Button className="w-full sm:w-auto" variant="outline" disabled={saving} onClick={() => setEditing(null)}>取消</Button>
            <Button className="w-full sm:w-auto" disabled={saving || !editingName.trim()} onClick={handleSaveEdit}>{saving ? "保存中..." : "保存"}</Button>
          </>
        }
      >
        <Field label="账号名称">
          <Input value={editingName} onChange={(event) => setEditingName(event.target.value)} />
        </Field>
      </Modal>
    </div>
  )
}
