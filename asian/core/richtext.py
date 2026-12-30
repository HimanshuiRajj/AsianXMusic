# Copyright (c) 2026 Asian Music
# Licensed under the MIT License.

"""/setuitext ke rich (table, heading, list...) text: incoming blocks -> HTML, aur purane look ke liye fallback.

Aise text ke aage MARK laga hota hai; bot.py ka RichUI use dekh kar Rich Message bhejta hai.
"""

import html
import re

MARK = "<!--rich-->"

# HTML mein haath se likha ho to in tags se pehchano
BLOCK_HTML = re.compile(r"<(table|h[1-6]|details|ul|ol|aside|footer|hr|tg-math-block|p)\b[^>]*>", re.I)

_WRAP = {
    "Bold": "b", "Italic": "i", "Underline": "u", "Strikethrough": "s", "Spoiler": "tg-spoiler",
    "Code": "code", "Marked": "mark", "Subscript": "sub", "Superscript": "sup",
}


def is_rich(text) -> bool:
    return isinstance(text, str) and MARK in text


def _plain(node) -> str:
    if node is None:
        return ""
    if isinstance(node, str):
        return node
    if isinstance(node, list):
        return "".join(map(_plain, node))
    return _plain(getattr(node, "text", None) or getattr(node, "alternative_text", None))


def _inline(node) -> str:
    """RichText -> HTML."""
    if node is None:
        return ""
    if isinstance(node, str):
        return html.escape(node, quote=False).replace("\n", "<br>")
    if isinstance(node, list):
        return "".join(map(_inline, node))
    kind = type(node).__name__.removeprefix("RichText")
    if kind == "CustomEmoji":
        return f'<tg-emoji emoji-id="{node.custom_emoji_id}">{html.escape(node.alternative_text or "⭐")}</tg-emoji>'
    if kind == "MathematicalExpression":
        return f"<tg-math>{html.escape(node.expression, quote=False)}</tg-math>"
    body = _inline(getattr(node, "text", None))
    if kind == "AnchorLink":
        return f'<a href="#{html.escape(node.anchor_name)}">{body}</a>'
    if kind in _WRAP:
        return f"<{_WRAP[kind]}>{body}</{_WRAP[kind]}>"
    if kind == "Url":
        return f'<a href="{html.escape(_plain(node.url))}">{body}</a>'
    if kind == "TextMention" and node.user:
        return f'<a href="tg://user?id={node.user.id}">{body}</a>'
    return body


def _cell(cell) -> str:
    tag = "th" if cell.is_header else "td"
    attrs = "".join(f' {k}="{v}"' for k, v, default in (
        ("colspan", cell.colspan, 1), ("rowspan", cell.rowspan, 1),
        ("align", cell.align, "left"), ("valign", cell.valign, "top"),
    ) if v and v != default)
    return f"<{tag}{attrs}>{_inline(cell.text)}</{tag}>"


def _credit(node) -> str:
    return f"<cite>{body}</cite>" if (body := _inline(node)) else ""


def _block(block, skipped: list) -> str:
    kind = type(block).__name__.removeprefix("RichBlock")
    inner = lambda blocks: "".join(_block(b, skipped) for b in blocks)
    if kind == "Paragraph":
        return f"<p>{_inline(block.text)}</p>"
    if kind == "SectionHeading":
        return f"<h{block.size}>{_inline(block.text)}</h{block.size}>"
    if kind == "Footer":
        return f"<footer>{_inline(block.text)}</footer>"
    if kind == "Anchor":
        return f'<a name="{html.escape(block.name)}"></a>'
    if kind == "Divider":
        return "<hr/>"
    if kind == "Preformatted":
        body = html.escape(_plain(block.text), quote=False)
        lang = f' class="language-{html.escape(block.language)}"' if block.language else ""
        return f"<pre><code{lang}>{body}</code></pre>"
    if kind == "MathematicalExpression":
        return f"<tg-math-block>{html.escape(block.expression, quote=False)}</tg-math-block>"
    if kind == "BlockQuotation":
        return f"<blockquote>{inner(block.blocks)}{_credit(block.credit)}</blockquote>"
    if kind == "PullQuotation":
        return f"<aside>{_inline(block.text)}{_credit(block.credit)}</aside>"
    if kind == "Details":
        is_open = " open" if block.is_open else ""
        return f"<details{is_open}><summary>{_inline(block.summary)}</summary>{inner(block.blocks)}</details>"
    if kind == "List":
        ordered = bool(block.items) and block.items[0].value is not None
        items = ""
        for item in block.items:
            box = ""
            if item.has_checkbox:
                box = f'<input type="checkbox"{" checked" if item.is_checked else ""}/>'
            value = f' value="{item.value}"' if ordered and item.value is not None else ""
            items += f"<li{value}>{box}{inner(item.blocks)}</li>"
        tag = "ol" if ordered else "ul"
        kind_attr = f' type="{block.items[0].type}"' if ordered and block.items[0].type else ""
        return f"<{tag}{kind_attr}>{items}</{tag}>"
    if kind == "Table":
        attrs = (" bordered" if block.is_bordered else "") + (" striped" if block.is_striped else "")
        caption = _inline(block.caption)
        caption = f"<caption>{caption}</caption>" if caption else ""
        rows = "".join(f"<tr>{''.join(map(_cell, row))}</tr>" for row in block.cells)
        return f"<table{attrs}>{caption}{rows}</table>"
    skipped.append(kind)  # photo / video / map waghera save nahi hote
    return ""


def from_message(rich_message) -> tuple[str, list]:
    """(MARK wala HTML, jo blocks chhoot gaye unke naam)."""
    skipped: list = []
    body = "".join(_block(b, skipped) for b in rich_message.blocks)
    return (MARK + body if body else ""), skipped


_BLOCKS = r"</?(?:p|h[1-6]|table|caption|tr|td|th|ul|ol|li|details|summary|blockquote|aside|footer|hr)\b[^>]*>"


def centered(content: str) -> str:
    """Telegram heading mein align nahi hota, isliye bina border wala ek cell."""
    return f'<table><tr><td align="center" valign="middle">{content}</td></tr></table>'


def to_html(text: str) -> str:
    """Bhejne layak Rich HTML. Code ne jo '\\n' se text joda hai wo <br> banta hai."""
    parts = re.split(r"(<pre>.*?</pre>)", text.replace(MARK, ""), flags=re.S)
    for i in range(0, len(parts), 2):
        parts[i] = re.sub(r"<h([1-6])>(.*?)</h\1>", lambda m: centered(f"<b>{m[2]}</b>"), parts[i], flags=re.S)
        joined = re.sub(rf"\n*({_BLOCKS})\n*", r"\1", parts[i].strip("\n"))
        parts[i] = joined.replace("\n", "<br>")
    return "".join(parts)


def to_plain(text: str) -> str:
    """Rich na chale to normal Telegram HTML (table ki har row ek line)."""
    out = text.replace(MARK, "")
    for pattern, repl in (
        (r'<input[^>]*checked[^>]*>', "☑ "), (r"<input[^>]*>", "☐ "),
        (r"<br\s*/?>", "\n"), (r"<hr\s*/?>", "──────────\n"),
        (r"</t[dh]>\s*<t[dh][^>]*>", " | "), (r"</tr>", "\n"),
        (r"<li[^>]*>\s*(?:<p>)?", "• "), (r"(?:</p>)?\s*</li>", "\n"),
        (r"<h[1-6]>", "<b>"), (r"</h[1-6]>", "</b>\n"),
        (r"<summary>(.*?)</summary>", r"<b>\1</b>\n"),
        (r"<details[^>]*>", "<blockquote expandable>"), (r"</details>", "</blockquote>\n"),
        (r"<caption>(.*?)</caption>", r"<b>\1</b>\n"),
        (r"</(?:p|footer|aside)>", "\n"), (r"</?tg-math(?:-block)?>", ""),
        (r"</?(?:p|footer|aside|table|tr|td|th|ul|ol|mark|sub|sup|cite)\b[^>]*>", ""),
    ):
        out = re.sub(pattern, repl, out, flags=re.S)
    return out.strip("\n")
