import re
from dataclasses import dataclass
from html.parser import HTMLParser


@dataclass
class _TagContext:
    tag: str
    href: str | None = None
    heading_prefix: str | None = None
    list_marker: str | None = None
    is_code_block: bool = False
    skip_content: bool = False


class _HTMLToMarkdownParser(HTMLParser):
    _HEADINGS = {f"h{i}": i for i in range(1, 7)}
    _BLOCK_TAGS = {"p", "div", "section", "blockquote"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._parts: list[str] = []
        self._stack: list[_TagContext] = []
        self._skip_data_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        attr_dict = dict(attrs)

        if tag in {"script", "style"}:
            self._skip_data_depth += 1
            self._stack.append(_TagContext(tag=tag))
            return

        if tag in {"ul", "ol"}:
            class_name = (attr_dict.get("class") or "").strip()
            # WeChat renders code blocks with a nested numbered <ul>; those markers
            # should not leak into the exported Markdown body.
            skip_content = "code-snippet__line-index" in class_name
            self._stack.append(_TagContext(tag=tag, skip_content=skip_content))
            return

        if tag == "li":
            if self._current_skip_content():
                self._stack.append(_TagContext(tag=tag, skip_content=True))
                return
            self._ensure_block_break()
            self._parts.append("- ")
            self._stack.append(_TagContext(tag=tag, list_marker="- "))
            return

        if tag == "pre":
            lang = (attr_dict.get("data-lang") or "").strip()
            self._ensure_block_break()
            self._parts.append(f"```{lang}\n" if lang else "```\n")
            self._stack.append(_TagContext(tag=tag, is_code_block=True))
            return

        if tag == "code" and self._in_code_block():
            self._stack.append(_TagContext(tag=tag, is_code_block=True))
            return

        if tag in self._HEADINGS:
            self._ensure_block_break()
            prefix = "#" * self._HEADINGS[tag] + " "
            self._parts.append(prefix)
            self._stack.append(_TagContext(tag=tag, heading_prefix=prefix))
            return

        if tag == "span":
            heading_prefix = self._styled_heading_prefix(attr_dict.get("style"))
            if heading_prefix is not None:
                self._ensure_block_break()
                self._parts.append(heading_prefix)
            self._stack.append(_TagContext(tag=tag, heading_prefix=heading_prefix))
            return

        if tag in self._BLOCK_TAGS:
            self._stack.append(_TagContext(tag=tag))
            return

        if tag == "a":
            href = (attr_dict.get("href") or "").strip()
            self._parts.append("[")
            self._stack.append(_TagContext(tag=tag, href=href))
            return

        if tag == "img":
            alt = (attr_dict.get("alt") or "").strip()
            src = (attr_dict.get("src") or attr_dict.get("data-src") or "").strip()
            self._parts.append(f"![{alt}]({src})" if src else f"![{alt}]()")
            self._stack.append(_TagContext(tag=tag))
            return

        if tag in {"strong", "b"}:
            self._parts.append("**")
            self._stack.append(_TagContext(tag=tag))
            return

        if tag in {"em", "i"}:
            self._parts.append("*")
            self._stack.append(_TagContext(tag=tag))
            return

        if tag == "br":
            self._parts.append("\n")
            self._stack.append(_TagContext(tag=tag))
            return

        if tag == "hr":
            self._ensure_block_break()
            self._parts.append("---\n\n")
            self._stack.append(_TagContext(tag=tag))
            return

        self._stack.append(_TagContext(tag=tag))

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        context = self._pop_context(tag)

        if tag in {"script", "style"}:
            if self._skip_data_depth:
                self._skip_data_depth -= 1
            return

        if context and context.skip_content:
            return

        if tag == "pre" and context and context.is_code_block:
            self._parts.append("\n```\n\n")
            return

        if tag == "code" and context and context.is_code_block:
            self._parts.append("\n")
            return

        if tag == "li":
            self._ensure_paragraph_break()
            return

        if tag in self._HEADINGS or (context and context.heading_prefix is not None):
            self._ensure_paragraph_break()
            return

        if tag in self._BLOCK_TAGS:
            self._ensure_paragraph_break()
            return

        if tag == "a":
            href = context.href if context else ""
            self._parts.append(f"]({href})" if href else "]")
            return

        if tag in {"strong", "b"}:
            self._parts.append("**")
            return

        if tag in {"em", "i"}:
            self._parts.append("*")

    def handle_data(self, data: str) -> None:
        if self._skip_data_depth:
            return

        if self._current_skip_content():
            return

        if self._in_code_block():
            if data.strip():
                self._parts.append(data.strip())
            return

        normalized = re.sub(r"\s+", " ", data)
        if not normalized.strip():
            return
        self._parts.append(normalized)

    def get_markdown(self) -> str:
        text = "".join(self._parts)
        text = re.sub(r"[ \t]+\n", "\n", text)
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip()

    def _pop_context(self, tag: str) -> _TagContext | None:
        for index in range(len(self._stack) - 1, -1, -1):
            if self._stack[index].tag == tag:
                return self._stack.pop(index)
        return None

    def _current_skip_content(self) -> bool:
        return any(context.skip_content for context in self._stack)

    def _in_code_block(self) -> bool:
        return any(context.is_code_block for context in self._stack)

    def _ensure_block_break(self) -> None:
        if not self._parts:
            return
        current = "".join(self._parts[-2:]) if len(self._parts) >= 2 else self._parts[-1]
        if current.endswith("\n\n"):
            return
        if current.endswith("\n"):
            self._parts.append("\n")
            return
        self._parts.append("\n\n")

    def _ensure_paragraph_break(self) -> None:
        if not self._parts:
            return
        current = "".join(self._parts[-2:]) if len(self._parts) >= 2 else self._parts[-1]
        if current.endswith("\n\n"):
            return
        if current.endswith("\n"):
            self._parts.append("\n")
            return
        self._parts.append("\n\n")

    @staticmethod
    def _styled_heading_prefix(style: str | None) -> str | None:
        if not style:
            return None
        lowered = style.lower().replace(" ", "")
        if "font-weight:bold" not in lowered and "font-weight:700" not in lowered:
            return None
        match = re.search(r"font-size:(\d+)px", lowered)
        if match is None:
            return None
        font_size = int(match.group(1))
        # WeChat articles often fake headings with styled spans instead of semantic
        # heading tags, so treat clearly prominent spans as section headings.
        if font_size >= 20:
            return "## "
        return None


def html_to_markdown(content_html: str) -> str:
    if not content_html:
        return ""
    parser = _HTMLToMarkdownParser()
    parser.feed(content_html)
    parser.close()
    return parser.get_markdown()


_IMAGE_PATTERN = re.compile(r"!\[([^\]]*)\]\(([^)]*)\)")
_LINK_PATTERN = re.compile(r"\[([^\]]+)\]\(([^)]*)\)")
_HEADING_PATTERN = re.compile(r"^\s{0,6}#+\s*", re.MULTILINE)
_BOLD_PATTERN = re.compile(r"\*\*(?!\s)(.+?)(?<!\s)\*\*")
_ITALIC_PATTERN = re.compile(r"(?<!\*)\*(?!\s)(.+?)(?<!\s)\*(?!\*)")


def markdown_to_text(markdown: str) -> str:
    if not markdown:
        return ""
    text = markdown
    text = _IMAGE_PATTERN.sub(r"\1", text)
    text = _LINK_PATTERN.sub(r"\1", text)
    text = _HEADING_PATTERN.sub("", text)
    text = _BOLD_PATTERN.sub(r"\1", text)
    text = _ITALIC_PATTERN.sub(r"\1", text)
    text = re.sub(r"(?m)^\s*\*+\s", "- ", text)
    text = text.replace("`", "")
    text = re.sub(r"\n{3,}", "\n\n", text)
    lines = [line.strip() for line in text.splitlines()]
    normalized: list[str] = []
    for line in lines:
        if not line:
            continue
        if line.startswith("-"):
            normalized.append(line)
            continue
        normalized.append(line)
    return "\n".join(normalized)
