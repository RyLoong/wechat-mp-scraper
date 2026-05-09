import { FileText, Link2 } from "lucide-react"
import { useState } from "react"

import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, PageHeader, Segmented } from "../components/ui"
import { renderMarkdownToHtml } from "../lib/markdown"
import type { ArticleContent, ArticleItem } from "../types"

export function ArticleDetailView({
  article,
  content,
  onBack,
}: {
  article: ArticleItem
  content: ArticleContent
  onBack: () => void
}) {
  const [activeTab, setActiveTab] = useState<"markdown" | "txt">("markdown")

  return (
    <div className="space-y-5">
      <PageHeader
        badge="文章详情"
        title={article.title}
        actions={<Button variant="outline" onClick={onBack}>返回任务</Button>}
      />

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardDescription>文章来源</CardDescription>
            <CardTitle>原始微信文章</CardTitle>
          </CardHeader>
          <CardContent className="flex items-center justify-between gap-3 text-xs">
            <span className="min-w-0 break-all text-blue-600">{article.url}</span>
            <Link2 size={16} className="shrink-0 text-gray-400" />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardDescription>作者</CardDescription>
            <CardTitle>{article.authorName ?? "未知作者"}</CardTitle>
          </CardHeader>
          <CardContent className="flex items-center justify-between gap-3 text-xs text-gray-400">
            <span className="min-w-0">用于预览和后续通知内容生成。</span>
            <FileText size={16} className="shrink-0" />
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardContent className="space-y-4 pt-4">
          <Segmented
            value={activeTab}
            options={[
              { label: "Markdown", value: "markdown" },
              { label: "TXT", value: "txt" },
            ]}
            onChange={setActiveTab}
          />
          {activeTab === "markdown" ? (
            <div>
              <Badge>Markdown 预览</Badge>
              <div
                className="mt-3 min-h-56 overflow-x-auto rounded-2xl border border-gray-100 bg-white px-4 py-4 text-sm leading-7 text-gray-800 sm:px-5 [&_h2]:mb-3 [&_h2]:text-xl [&_h2]:font-bold [&_li]:ml-5 [&_li]:list-disc [&_p]:my-3 [&_strong]:font-bold"
                dangerouslySetInnerHTML={{ __html: renderMarkdownToHtml(content.markdown ?? "") }}
              />
            </div>
          ) : (
            <pre className="min-h-56 whitespace-pre-wrap break-words rounded-2xl border border-gray-100 bg-gray-50 px-4 py-4 text-sm leading-7 text-gray-800 sm:px-5">{content.text ?? "暂无文本预览。"}</pre>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
