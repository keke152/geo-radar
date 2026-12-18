"""Markdown rendering shared by the reading preview, export and WordPress drafts."""

from html import escape
from html.parser import HTMLParser
import re
from urllib.parse import urlsplit

from markdown_it import MarkdownIt


def editorial_text(value):
    return re.sub(r"<!--\s*【阶段回执】[\s\S]*?-->", "", value).strip()


class ArticleMarkdown(MarkdownIt):
    def validateLink(self, url):
        # Source links are absolute. A relative link would point inside the workbench.
        try:
            parts = urlsplit(url)
            return (parts.scheme in {"http", "https"} and bool(parts.hostname)
                    and parts.username is None and parts.password is None
                    and "\\" not in url and super().validateLink(url))
        except ValueError:
            return False


def _image_reference(renderer, tokens, index, options, env):
    # Keep image references available without loading remote assets on preview.
    token = tokens[index]
    label = renderer.renderInlineAsText(token.children or [], options, env) or "查看配图"
    return '<a href="{}" target="_blank" rel="noopener noreferrer">{}</a>'.format(
        escape(token.attrGet("src") or "", quote=True), escape(label))


def _source_link(renderer, tokens, index, options, env):
    tokens[index].attrSet("target", "_blank")
    tokens[index].attrSet("rel", "noopener noreferrer")
    return renderer.renderToken(tokens, index, options, env)


_parser = ArticleMarkdown("commonmark", {"html": False, "breaks": True}).enable("table")
_parser.add_render_rule("image", _image_reference)
_parser.add_render_rule("link_open", _source_link)


def article_html(markdown):
    return _parser.render(editorial_text(markdown)).strip()


class _VisibleText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.characters = 0

    def handle_data(self, data):
        self.characters += sum(not char.isspace() for char in data)


def article_preview(markdown):
    html = article_html(markdown)
    counter = _VisibleText()
    counter.feed(html)
    counter.close()
    return {"html": html, "characters": counter.characters}
