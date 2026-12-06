import html
from datetime import UTC, datetime

from pydantic import HttpUrl

from app.entries import Entry
from app.rss import render_rss

NOW = datetime(2026, 12, 5, tzinfo=UTC)


def test_render_rss_keeps_guid_on_post_id_when_link_uses_username() -> None:
    # Arrange
    entry = Entry(
        post_id="100",
        link_post_id="200",
        username="bob",
        text="hello",
        image_urls=(HttpUrl("https://pbs.twimg.com/media/a.jpg"),),
        created_at=NOW,
    )

    # Act
    xml = render_rss("@bob", "https://x.com/bob", [entry])

    # Assert
    assert "<guid>https://x.com/i/web/status/100</guid>" in xml
    assert "<link>https://x.com/bob/status/200</link>" in xml
    assert '<img src="https://pbs.twimg.com/media/a.jpg"/>' in html.unescape(xml)


def test_render_rss_links_web_status_without_username() -> None:
    # Arrange
    entry = Entry(post_id="100", link_post_id="200", text="hello", created_at=NOW)

    # Act
    xml = render_rss("query", "https://x.com/search?q=query", [entry])

    # Assert
    assert "<link>https://x.com/i/web/status/200</link>" in xml
    assert "<author>" not in xml


def test_render_rss_pub_date_uses_utc_offset() -> None:
    # Arrange
    entry = Entry(post_id="100", link_post_id="100", text="hello", created_at=NOW)

    # Act
    xml = render_rss("query", "https://x.com/search?q=query", [entry])

    # Assert
    assert "<pubDate>Sat, 05 Dec 2026 00:00:00 +0000</pubDate>" in xml
