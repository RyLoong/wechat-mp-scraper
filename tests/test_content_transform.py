from wechat_mp_scraper.utils.content_transform import html_to_markdown, markdown_to_text


def test_html_to_markdown_basic():
    html = """<h1>Title</h1><p>Paragraph with <a href="https://example.com">a link</a> and <strong>bold</strong>.</p>"""
    expected = "# Title\n\nParagraph with [a link](https://example.com) and **bold**."
    assert html_to_markdown(html).strip() == expected


def test_html_to_markdown_image_and_paragraphs():
    html = """<p>Intro paragraph.</p><p>Follow-up with an image <img alt="logo" src="https://example.com/logo.png" /> and extra text.</p>"""
    md = html_to_markdown(html)
    assert "Intro paragraph." in md
    assert "![logo](https://example.com/logo.png)" in md
    assert "\n\nFollow-up" in md


def test_markdown_to_text_basic():
    markdown = """# Title\nParagraph with **bold** and *italic* plus [a link](https://example.com) and ![alt text](image.png)."""
    expected = "Title\nParagraph with bold and italic plus a link and alt text."
    assert markdown_to_text(markdown) == expected


def test_html_to_markdown_ignores_script_and_style():
    html = """<p>Visible</p><script>malicious()</script><style>.hidden{}</style>"""
    md = html_to_markdown(html)
    assert "Visible" in md
    assert "malicious" not in md
    assert ".hidden" not in md


def test_markdown_to_text_handles_empty_links_and_images():
    markdown = "Check [link]() and ![logo]() plus extras."
    expected = "Check link and logo plus extras."
    assert markdown_to_text(markdown) == expected


def test_markdown_to_text_preserves_literal_asterisks():
    markdown = "Use 3 * 4 = 12 and keep the * literal star."
    result = markdown_to_text(markdown)
    assert "3 * 4" in result
    assert "literal star" in result


def test_markdown_to_text_list_items_preserve_blocks():
    markdown = "* first item\n* second item"
    expected = "- first item\n- second item"
    assert markdown_to_text(markdown) == expected


def test_html_to_markdown_handles_wechat_sections_and_data_src_images():
    html = """
    <div id="js_content">
      <section><span>第一段</span></section>
      <section><span style="font-size: 20px;font-weight: bold;">1. 小标题</span></section>
      <section style="text-align: center;">
        <img data-src="https://mmbiz.qpic.cn/example.png" />
      </section>
      <section><span>第二段</span></section>
    </div>
    """
    md = html_to_markdown(html)
    assert "第一段" in md
    assert "\n\n## 1. 小标题\n\n" in md
    assert "![]()" not in md
    assert "![](https://mmbiz.qpic.cn/example.png)" in md
    assert "第二段" in md


def test_html_to_markdown_preserves_paragraph_breaks_for_wechat_sections():
    html = """
    <div id="js_content">
      <section><span>段落一</span></section>
      <section><span>段落二</span></section>
      <section><span>段落三</span></section>
    </div>
    """
    md = html_to_markdown(html)
    assert "段落一\n\n段落二\n\n段落三" in md


def test_html_to_markdown_converts_wechat_unordered_lists():
    html = """
    <div id="js_content">
      <ul style="list-style-type: disc;" class="list-paddingleft-1">
        <li><section><span leaf="">标题</span></section></li>
        <li><section><span leaf="">加粗</span></section></li>
        <li><section><span leaf="">代码块</span></section></li>
      </ul>
    </div>
    """
    md = html_to_markdown(html)
    assert "- 标题" in md
    assert "- 加粗" in md
    assert "- 代码块" in md


def test_html_to_markdown_converts_wechat_code_snippet_blocks():
    html = """
    <div id="js_content">
      <section class="code-snippet__fix code-snippet__js">
        <ul class="code-snippet__line-index code-snippet__js"><li></li><li></li></ul>
        <pre class="code-snippet__js" data-lang="apache">
          <code><span leaf="">GT-AAAAA-BBBBB-CCCCC</span></code>
          <code><span leaf="">GT-DDDDD-EEEEE-FFFFF</span></code>
        </pre>
      </section>
    </div>
    """
    md = html_to_markdown(html)
    assert "```apache" in md
    assert "GT-AAAAA-BBBBB-CCCCC" in md
    assert "GT-DDDDD-EEEEE-FFFFF" in md
    assert "GT-AAAAA-BBBBB-CCCCCGT-DDDDD-EEEEE-FFFFF" not in md
