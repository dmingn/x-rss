import asyncio
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from pydantic import ValidationError

from app.feeds import FeedRefreshError, FeedService, SearchFeed, TimelineFeed
from app.store import Store
from app.x_api import XApiClient
from app.x_com import XComClient

NOW = datetime(2026, 12, 5, tzinfo=UTC)
POST = {"id": "100", "text": "hello", "created_at": "2026-12-05T00:00:00.000Z"}

Handler = Callable[[httpx.Request], httpx.Response]


def _x(request: httpx.Request) -> httpx.Response | None:
    if request.url.host != "x.com":
        return None
    if request.url.path == "/alice":
        return httpx.Response(200, text=r"\"rest_id\":\"42\"")
    return httpx.Response(307, headers={"location": "/alice/status/100"})


async def _render_twice(store: Store, handler: Handler) -> list[str]:
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        service = FeedService(
            store,
            XApiClient(client, "token"),
            XComClient(client),
            clock=lambda: NOW,
        )
        return [
            await service.rss(TimelineFeed(username="Alice")),
            await service.rss(TimelineFeed(username="alice")),
        ]


def test_timeline_feed_normalizes_username() -> None:
    # Arrange
    username = " Alice "

    # Act
    feed = TimelineFeed(username=username)

    # Assert
    assert feed.username == "alice"


def test_timeline_feed_exclude_joins_enabled_flags() -> None:
    # Arrange
    feed = TimelineFeed(username="alice", exclude_replies=True, exclude_retweets=True)

    # Act
    exclude = feed.exclude

    # Assert
    assert exclude == "replies,retweets"


def test_search_feed_rejects_blank_query() -> None:
    # Arrange
    query = "   "

    # Act & Assert
    with pytest.raises(ValidationError):
        SearchFeed(query=query)


def test_feed_service_sends_since_id_on_the_second_fetch(tmp_path: Path) -> None:
    # Arrange
    store = Store(tmp_path / "x-rss.sqlite")
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if (response := _x(request)) is not None:
            return response
        data = [] if "since_id" in request.url.params else [POST]
        return httpx.Response(200, json={"data": data})

    # Act
    asyncio.run(_render_twice(store, handler))

    # Assert
    timeline = [r for r in requests if r.url.path == "/2/users/42/tweets"]
    assert "since_id" not in timeline[0].url.params
    assert timeline[1].url.params["since_id"] == "100"
    store.close()


def test_feed_service_returns_stored_rss_when_refresh_fails(tmp_path: Path) -> None:
    # Arrange
    store = Store(tmp_path / "x-rss.sqlite")
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        if (response := _x(request)) is not None:
            return response
        calls += 1
        if calls > 1:
            return httpx.Response(503)
        return httpx.Response(200, json={"data": [POST]})

    # Act
    first, second = asyncio.run(_render_twice(store, handler))

    # Assert
    assert second == first
    store.close()


def test_feed_service_raises_when_first_refresh_fails(tmp_path: Path) -> None:
    # Arrange
    store = Store(tmp_path / "x-rss.sqlite")

    def handler(request: httpx.Request) -> httpx.Response:
        return _x(request) or httpx.Response(503)

    # Act & Assert
    with pytest.raises(FeedRefreshError):
        asyncio.run(_render_twice(store, handler))
    store.close()
