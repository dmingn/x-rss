from datetime import UTC, datetime, timedelta

import pytest
from pydantic import HttpUrl, ValidationError

from app.entries import Entry, retained, to_entry
from app.x_api import RemotePost

NOW = datetime(2026, 12, 5, tzinfo=UTC)
ORIGINAL = RemotePost(
    post_id="9",
    text="original",
    created_at=NOW - timedelta(days=1),
    image_urls=(HttpUrl("https://pbs.twimg.com/media/original.jpg"),),
)


def _entry(post_id: str, days_ago: int) -> Entry:
    return Entry(
        post_id=post_id,
        link_post_id=post_id,
        text=post_id,
        created_at=NOW - timedelta(days=days_ago),
    )


def test_to_entry_uses_original_content_for_retweet() -> None:
    # Arrange
    retweet = RemotePost(
        post_id="100",
        text="RT",
        created_at=NOW,
        image_urls=(),
        retweeted_id="9",
    )

    # Act
    entry = to_entry(retweet, {"9": ORIGINAL})

    # Assert
    assert entry.post_id == "100"
    assert entry.link_post_id == "9"
    assert entry.text == "original"
    assert entry.image_urls == ORIGINAL.image_urls
    assert entry.created_at == NOW


def test_to_entry_appends_quoted_text_and_images() -> None:
    # Arrange
    quote = RemotePost(
        post_id="100",
        text="comment",
        created_at=NOW,
        image_urls=(HttpUrl("https://pbs.twimg.com/media/own.jpg"),),
        quoted_id="9",
    )

    # Act
    entry = to_entry(quote, {"9": ORIGINAL})

    # Assert
    assert entry.link_post_id == "100"
    assert entry.text == "comment"
    assert entry.quote_text == "original"
    assert entry.image_urls == quote.image_urls + ORIGINAL.image_urls


def test_entry_rejects_naive_created_at() -> None:
    # Arrange
    created_at = datetime(2026, 12, 5)

    # Act & Assert
    with pytest.raises(ValidationError):
        Entry(post_id="1", link_post_id="1", text="hello", created_at=created_at)


def test_retained_keeps_every_entry_from_the_last_three_days() -> None:
    # Arrange
    entries = [_entry(str(index), 1) for index in range(25)]

    # Act
    kept = retained(entries, NOW)

    # Assert
    assert len(kept) == 25


def test_retained_pads_to_twenty_entries_when_three_days_are_fewer() -> None:
    # Arrange
    recent = [_entry(str(index), 1) for index in range(5)]
    older = [_entry(str(index + 5), 10) for index in range(20)]

    # Act
    kept = retained(recent + older, NOW)

    # Assert
    assert [entry.post_id for entry in kept] == [str(index) for index in range(20)]
