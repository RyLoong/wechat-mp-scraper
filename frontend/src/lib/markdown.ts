const ESCAPE_LOOKUP: Record<string, string> = {
  "&": "&amp;",
  "<": "&lt;",
  ">": "&gt;",
  '"': "&quot;",
  "'": "&#39;",
}

function escapeHtml(value: string): string {
  return value.replace(/[&<>"']/g, (char) => ESCAPE_LOOKUP[char] ?? char)
}

function renderInline(text: string): string {
  let html = escapeHtml(text)
  html = html.replace(/`([^`]+)`/g, (_match, code) => `<code>${escapeHtml(String(code))}</code>`)
  html = html.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
  html = html.replace(/(^|[^*])\*([^*]+)\*/g, "$1<em>$2</em>")
  html = html.replace(/~~([^~]+)~~/g, "<del>$1</del>")
  return html
}

function flushParagraph(lines: string[], blocks: string[]): void {
  if (!lines.length) return
  blocks.push(`<p>${lines.map((line) => renderInline(line)).join("<br />")}</p>`)
  lines.length = 0
}

function flushList(items: string[], blocks: string[]): void {
  if (!items.length) return
  blocks.push(`<ul>${items.map((item) => `<li>${renderInline(item)}</li>`).join("")}</ul>`)
  items.length = 0
}

export function renderMarkdownToHtml(markdown: string): string {
  if (!markdown.trim()) {
    return "<p>暂无 Markdown 预览。</p>"
  }

  const blocks: string[] = []
  const paragraphLines: string[] = []
  const listItems: string[] = []

  for (const rawLine of markdown.replace(/\r\n/g, "\n").split("\n")) {
    const line = rawLine.trimEnd()

    if (!line) {
      flushParagraph(paragraphLines, blocks)
      flushList(listItems, blocks)
      continue
    }

    const headingMatch = line.match(/^(#{1,6})\s+(.*)$/)
    if (headingMatch) {
      flushParagraph(paragraphLines, blocks)
      flushList(listItems, blocks)
      const level = headingMatch[1].length
      blocks.push(`<h${level}>${renderInline(headingMatch[2])}</h${level}>`)
      continue
    }

    const unorderedMatch = line.match(/^[-*]\s+(.*)$/)
    if (unorderedMatch) {
      flushParagraph(paragraphLines, blocks)
      listItems.push(unorderedMatch[1])
      continue
    }

    flushList(listItems, blocks)
    paragraphLines.push(line)
  }

  flushParagraph(paragraphLines, blocks)
  flushList(listItems, blocks)
  return blocks.join("")
}
