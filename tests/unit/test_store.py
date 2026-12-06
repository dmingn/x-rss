from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.entries import Entry
from app.store import Store

NOW = datetime(2026, 12, 5, tzinfo=UTC)


@pytest.fixture
def store(tmp_path: Path) -> Iterator[Store]:
    store = Store(tmp_path / "x-rss.sqlite")
    yield store
    store.close()


def _entry(post_id: str, link_post_id: str | None = None) -> Entry:
    return Entry(
        post_id=post_id,
        link_post_id=link_post_id or post_id,
        text=post_id,
        created_at=NOW,
    )


def test_feed_returns_the_same_feed_for_the_same_key(store: Store) -> None:
    # Arrange
    first = store.feed("key")

    # Act
    second = store.feed("key")

    # Assert
    assert second.id == first.id


def test_entries_reads_username_of_link_post(store: Store) -> None:
    # Arrange
    feed = store.feed("key")
    store.save_usernames({"9": "alice"})
    store.save(feed.id, [_entry("100", link_post_id="9")], since_id="100")

    # Act
    entries = store.entries(feed.id)

    # Assert
    assert entries[0].username == "alice"


def test_save_keeps_since_id_when_page_is_empty(store: Store) -> None:
    # Arrange
    feed = store.feed("key")
    store.save(feed.id, [_entry("100")], since_id="100")

    # Act
    store.save(feed.id, [], since_id=None)

    # Assert
    assert store.feed("key").since_id == "100"


def test_prune_deletes_posts_outside_keep(store: Store) -> None:
    # Arrange
    feed = store.feed("key")
    store.save(feed.id, [_entry("100"), _entry("101")], since_id="101")

    # Act
    store.prune(feed.id, ["101"])

    # Assert
    assert [entry.post_id for entry in store.entries(feed.id)] == ["101"]


def test_prune_keeps_posts_still_linked_from_another_feed(store: Store) -> None:
    # Arrange
    first = store.feed("first")
    second = store.feed("second")
    store.save(first.id, [_entry("100")], since_id="100")
    store.save(second.id, [_entry("100")], since_id="100")

    # Act
    store.prune(first.id, [])

    # Assert
    assert [entry.post_id for entry in store.entries(second.id)] == ["100"]
