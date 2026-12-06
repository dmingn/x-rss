import html
from collections.abc import Sequence

from pydantic import BaseModel, Field, HttpUrl

from app.entries import Entry
from app.models import FrozenModel


class RssItem(FrozenModel):
    title: str
    link: HttpUrl
    guid: HttpUrl
    author: str | None = None
    description: str
    pub_date: str = Field(serialization_alias="pubDate")


class RssChannel(FrozenModel):
    title: str
    link: HttpUrl
    description: str
    item: tuple[RssItem, ...]


def render_rss(title: str, link: str, entries: Sequence[Entry]) -> str:
    channel = RssChannel(
        title=title,
        link=HttpUrl(link),
        description=title,
        item=tuple(_rss_item(entry) for entry in entries),
    )
    return (
        "<?xml version='1.0' encoding='UTF-8'?>"
        f'<rss version="2.0">{_xml("channel", channel)}</rss>'
    )


def _rss_item(entry: Entry) -> RssItem:
    return RssItem(
        title=entry.text.replace("\n", " ")[:80],
        link=HttpUrl(_status_url(entry.link_post_id, entry.username)),
        guid=HttpUrl(_status_url(entry.post_id, None)),
        author=entry.username,
        description=_description(entry),
        pub_date=entry.created_at.strftime("%a, %d %b %Y %H:%M:%S %z"),
    )


def _status_url(post_id: str, username: str | None) -> str:
    if username is None:
        return f"https://x.com/i/web/status/{post_id}"
    return f"https://x.com/{username}/status/{post_id}"


def _description(entry: Entry) -> str:
    quote = (
        ""
        if entry.quote_text is None
        else f"<blockquote>{html.escape(entry.quote_text)}</blockquote>"
    )
    images = "".join(
        f'<p><img src="{html.escape(str(url), quote=True)}"/></p>'
        for url in entry.image_urls
    )
    return f"<p>{html.escape(entry.text)}</p>{quote}{images}"


def _xml(tag: str, value: object) -> str:
    if isinstance(value, BaseModel):
        return _xml(
            tag, value.model_dump(mode="json", by_alias=True, exclude_none=True)
        )
    if isinstance(value, dict):
        inner = "".join(_xml(name, child) for name, child in value.items())
        return f"<{tag}>{inner}</{tag}>"
    if isinstance(value, list):
        return "".join(_xml(tag, child) for child in value)
    return f"<{tag}>{html.escape(str(value), quote=False)}</{tag}>"
