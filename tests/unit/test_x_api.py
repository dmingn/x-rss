from datetime import UTC, datetime

from app.x_api import TweetPage, Window, lookup_request, timeline_request

START = datetime(2026, 11, 28, tzinfo=UTC)


def test_timeline_request_reads_only_posts_and_media() -> None:
    # Arrange
    window = Window(since_id=None, start_time=START)

    # Act
    request = timeline_request("42", exclude="replies", window=window)

    # Assert
    assert "user.fields" not in request.params
    assert request.params["expansions"] == "attachments.media_keys"
    assert request.params["exclude"] == "replies"
    assert request.params["start_time"] == "2026-11-28T00:00:00Z"


def test_timeline_request_sends_since_id_instead_of_start_time() -> None:
    # Arrange
    window = Window(since_id="99", start_time=START)

    # Act
    request = timeline_request("42", exclude="", window=window)

    # Assert
    assert request.params["since_id"] == "99"
    assert "start_time" not in request.params
    assert "exclude" not in request.params


def test_lookup_request_reads_only_posts_and_media() -> None:
    # Arrange
    post_ids = ["10", "11"]

    # Act
    request = lookup_request(post_ids)

    # Assert
    assert request.params["ids"] == "10,11"
    assert request.params["expansions"] == "attachments.media_keys"
    assert "max_results" not in request.params


def test_tweet_page_posts_maps_note_text_images_and_references() -> None:
    # Arrange
    page = TweetPage.model_validate(
        {
            "data": [
                {
                    "id": "100",
                    "text": "short",
                    "created_at": "2026-12-05T00:00:00.000Z",
                    "note_tweet": {"text": "long text"},
                    "attachments": {"media_keys": ["photo", "video"]},
                    "referenced_tweets": [
                        {"type": "retweeted", "id": "9"},
                        {"type": "quoted", "id": "8"},
                    ],
                }
            ],
            "includes": {
                "media": [
                    {
                        "media_key": "photo",
                        "type": "photo",
                        "url": "https://pbs.twimg.com/media/a.jpg",
                    },
                    {
                        "media_key": "video",
                        "type": "video",
                        "preview_image_url": "https://pbs.twimg.com/media/b.jpg",
                    },
                ]
            },
        }
    )

    # Act
    post = page.posts()[0]

    # Assert
    assert post.text == "long text"
    assert [str(url) for url in post.image_urls] == [
        "https://pbs.twimg.com/media/a.jpg",
        "https://pbs.twimg.com/media/b.jpg",
    ]
    assert post.retweeted_id == "9"
    assert post.quoted_id == "8"


def test_tweet_page_newest_id_falls_back_to_largest_post_id() -> None:
    # Arrange
    page = TweetPage.model_validate(
        {
            "data": [
                {"id": "99", "created_at": "2026-12-05T00:00:00Z"},
                {"id": "100", "created_at": "2026-12-05T00:00:00Z"},
            ]
        }
    )

    # Act
    newest_id = page.newest_id()

    # Assert
    assert newest_id == "100"
