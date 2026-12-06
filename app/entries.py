from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime, timedelta

from pydantic import HttpUrl

from app.models import FrozenModel, PostId, UtcDatetime
from app.x_api import RemotePost

RETENTION = timedelta(days=3)
MINIMUM_ENTRIES = 20


class Entry(FrozenModel):
    post_id: PostId
    link_post_id: PostId
    username: str | None = None
    text: str
    quote_text: str | None = None
    image_urls: tuple[HttpUrl, ...] = ()
    created_at: UtcDatetime


def original_ids(posts: Iterable[RemotePost]) -> list[PostId]:
    return list(dict.fromkeys(post.original_id for post in posts if post.original_id))


def to_entry(post: RemotePost, originals: Mapping[str, RemotePost]) -> Entry:
    retweeted = _find(originals, post.retweeted_id)
    if retweeted is not None:
        return Entry(
            post_id=post.post_id,
            link_post_id=retweeted.post_id,
            text=retweeted.text,
            image_urls=retweeted.image_urls,
            created_at=post.created_at,
        )

    quoted = _find(originals, post.quoted_id)
    return Entry(
        post_id=post.post_id,
        link_post_id=post.post_id,
        text=post.text,
        quote_text=None if quoted is None else quoted.text,
        image_urls=post.image_urls + (() if quoted is None else quoted.image_urls),
        created_at=post.created_at,
    )


def retained(entries: Sequence[Entry], now: datetime) -> list[Entry]:
    cutoff = now - RETENTION
    return [
        entry
        for index, entry in enumerate(entries)
        if entry.created_at >= cutoff or index < MINIMUM_ENTRIES
    ]


def _find(
    originals: Mapping[str, RemotePost], post_id: PostId | None
) -> RemotePost | None:
    return None if post_id is None else originals.get(post_id)
