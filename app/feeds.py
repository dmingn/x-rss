import asyncio
import logging
from collections import defaultdict
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from urllib.parse import urlencode

from pydantic import StringConstraints

from app.entries import original_ids, retained, to_entry
from app.models import FrozenModel, PostId, UserId, UserName
from app.rss import render_rss
from app.store import Feed, Store
from app.x_api import (
    ApiRequest,
    RemotePost,
    Window,
    XApiClient,
    lookup_request,
    search_request,
    timeline_request,
)
from app.x_com import ProfileNotFound, ProfileUnavailable, XComClient

logger = logging.getLogger(__name__)

INITIAL_WINDOW = timedelta(days=7)

SearchText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class TimelineFeed(FrozenModel):
    kind: Literal["timeline"] = "timeline"
    username: UserName
    exclude_replies: bool = False
    exclude_retweets: bool = False

    @property
    def title(self) -> str:
        return f"@{self.username}"

    @property
    def link(self) -> str:
        return f"https://x.com/{self.username}"

    @property
    def exclude(self) -> str:
        flags = (("replies", self.exclude_replies), ("retweets", self.exclude_retweets))
        return ",".join(name for name, enabled in flags if enabled)


class SearchFeed(FrozenModel):
    kind: Literal["search"] = "search"
    query: SearchText

    @property
    def title(self) -> str:
        return self.query

    @property
    def link(self) -> str:
        return "https://x.com/search?" + urlencode({"q": self.query})


FeedSpec = TimelineFeed | SearchFeed


class FeedRefreshError(Exception):
    pass


def _utc_now() -> datetime:
    return datetime.now(UTC)


class FeedService:
    def __init__(
        self,
        store: Store,
        x_api: XApiClient,
        x_com: XComClient,
        clock: Callable[[], datetime] = _utc_now,
    ):
        self._store = store
        self._x_api = x_api
        self._x_com = x_com
        self._clock = clock
        self._locks: defaultdict[FeedSpec, asyncio.Lock] = defaultdict(asyncio.Lock)

    async def rss(self, spec: FeedSpec) -> str:
        async with self._locks[spec]:
            feed = self._store.feed(spec.model_dump_json())
            await self._refresh_or_keep(spec, feed)

            entries = retained(self._store.entries(feed.id), self._clock())
            self._store.prune(feed.id, [entry.post_id for entry in entries])
            return render_rss(spec.title, spec.link, entries)

    async def _refresh_or_keep(self, spec: FeedSpec, feed: Feed) -> None:
        try:
            await self._refresh(spec, feed)
        except (ProfileNotFound, ProfileUnavailable):
            raise
        except Exception as error:
            logger.exception("feed refresh failed: %s", spec)
            if not self._store.has_entries(feed.id):
                raise FeedRefreshError from error

    async def _refresh(self, spec: FeedSpec, feed: Feed) -> None:
        window = Window(
            since_id=feed.since_id,
            start_time=self._clock() - INITIAL_WINDOW,
        )
        page = await self._x_api.fetch(await self._request(spec, window))
        posts = page.posts()

        originals = await self._originals(posts)
        entries = [to_entry(post, originals) for post in posts]
        await self._resolve_usernames([entry.link_post_id for entry in entries])

        self._store.save(feed.id, entries, page.newest_id())

    async def _request(self, spec: FeedSpec, window: Window) -> ApiRequest:
        match spec:
            case TimelineFeed():
                user_id = await self._user_id(spec.username)
                return timeline_request(user_id, exclude=spec.exclude, window=window)
            case SearchFeed():
                return search_request(spec.query, window=window)

    async def _user_id(self, username: str) -> UserId:
        cached = self._store.user_id(username)
        if cached is not None:
            return cached

        user_id = await self._x_com.user_id(username)
        self._store.save_user_id(username, user_id)
        return user_id

    async def _originals(self, posts: Sequence[RemotePost]) -> dict[PostId, RemotePost]:
        ids = original_ids(posts)
        if not ids:
            return {}

        page = await self._x_api.fetch(lookup_request(ids))
        return {post.post_id: post for post in page.posts()}

    async def _resolve_usernames(self, post_ids: Sequence[PostId]) -> None:
        known = self._store.known_usernames(post_ids)
        missing = [
            post_id for post_id in dict.fromkeys(post_ids) if post_id not in known
        ]
        resolved = {
            post_id: username
            for post_id in missing
            if (username := await self._x_com.status_username(post_id)) is not None
        }
        self._store.save_usernames(resolved)
