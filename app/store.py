import json
import sqlite3
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path

from app.entries import Entry
from app.models import FrozenModel, PostId, UserId

_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    username TEXT PRIMARY KEY,
    user_id TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS usernames (
    post_id TEXT PRIMARY KEY,
    username TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS feeds (
    id INTEGER PRIMARY KEY,
    key TEXT NOT NULL UNIQUE,
    since_id TEXT
);
CREATE TABLE IF NOT EXISTS posts (
    post_id TEXT PRIMARY KEY,
    link_post_id TEXT NOT NULL,
    text TEXT NOT NULL,
    quote_text TEXT,
    image_urls TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS feed_posts (
    feed_id INTEGER NOT NULL,
    post_id TEXT NOT NULL,
    PRIMARY KEY (feed_id, post_id)
);
"""


class Feed(FrozenModel):
    id: int
    since_id: PostId | None


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_SCHEMA)

    def close(self) -> None:
        self._conn.close()

    def feed(self, key: str) -> Feed:
        with self._conn:
            row = self._conn.execute(
                """
                INSERT INTO feeds (key) VALUES (?)
                ON CONFLICT (key) DO UPDATE SET key = excluded.key
                RETURNING id, since_id
                """,
                (key,),
            ).fetchone()
        return Feed.model_validate(dict(row))

    def user_id(self, username: str) -> UserId | None:
        row = self._conn.execute(
            "SELECT user_id FROM users WHERE username = ?",
            (username,),
        ).fetchone()
        return None if row is None else str(row["user_id"])

    def save_user_id(self, username: str, user_id: UserId) -> None:
        with self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO users (username, user_id) VALUES (?, ?)",
                (username, user_id),
            )

    def known_usernames(self, post_ids: Iterable[PostId]) -> set[PostId]:
        rows = self._conn.execute(
            """
            SELECT post_id FROM usernames
            WHERE post_id IN (SELECT value FROM json_each(?))
            """,
            (json.dumps(list(post_ids)),),
        ).fetchall()
        return {str(row["post_id"]) for row in rows}

    def save_usernames(self, usernames: Mapping[PostId, str]) -> None:
        with self._conn:
            self._conn.executemany(
                "INSERT OR REPLACE INTO usernames (post_id, username) VALUES (?, ?)",
                usernames.items(),
            )

    def save(
        self, feed_id: int, entries: Sequence[Entry], since_id: PostId | None
    ) -> None:
        with self._conn:
            self._conn.executemany(
                """
                INSERT OR IGNORE INTO posts (
                    post_id, link_post_id, text, quote_text, image_urls, created_at
                ) VALUES (
                    :post_id, :link_post_id, :text, :quote_text,
                    :image_urls, :created_at
                )
                """,
                [_post_row(entry) for entry in entries],
            )
            self._conn.executemany(
                "INSERT OR IGNORE INTO feed_posts (feed_id, post_id) VALUES (?, ?)",
                [(feed_id, entry.post_id) for entry in entries],
            )
            self._conn.execute(
                "UPDATE feeds SET since_id = COALESCE(?, since_id) WHERE id = ?",
                (since_id, feed_id),
            )

    def has_entries(self, feed_id: int) -> bool:
        row = self._conn.execute(
            "SELECT EXISTS (SELECT 1 FROM feed_posts WHERE feed_id = ?) AS present",
            (feed_id,),
        ).fetchone()
        return bool(row["present"])

    def entries(self, feed_id: int) -> list[Entry]:
        rows = self._conn.execute(
            """
            SELECT posts.*, usernames.username
            FROM feed_posts
            JOIN posts USING (post_id)
            LEFT JOIN usernames ON usernames.post_id = posts.link_post_id
            WHERE feed_posts.feed_id = ?
            ORDER BY posts.created_at DESC
            """,
            (feed_id,),
        ).fetchall()
        return [_entry(row) for row in rows]

    def prune(self, feed_id: int, keep: Iterable[PostId]) -> None:
        with self._conn:
            self._conn.execute(
                """
                DELETE FROM feed_posts
                WHERE feed_id = ?
                AND post_id NOT IN (SELECT value FROM json_each(?))
                """,
                (feed_id, json.dumps(list(keep))),
            )
            self._conn.execute(
                """
                DELETE FROM posts
                WHERE post_id NOT IN (SELECT post_id FROM feed_posts)
                """
            )
            self._conn.execute(
                """
                DELETE FROM usernames
                WHERE post_id NOT IN (SELECT link_post_id FROM posts)
                """
            )


def _post_row(entry: Entry) -> dict[str, object]:
    row = entry.model_dump(mode="json", exclude={"username"})
    return {**row, "image_urls": json.dumps(row["image_urls"])}


def _entry(row: sqlite3.Row) -> Entry:
    return Entry.model_validate(
        {**dict(row), "image_urls": json.loads(row["image_urls"])}
    )
