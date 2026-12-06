from collections.abc import Mapping, Sequence

import httpx
from pydantic import Field, HttpUrl

from app.models import FrozenModel, PostId, UserId, UtcDatetime

API_BASE = "https://api.x.com"

_FIELDS = {
    "tweet.fields": "created_at,attachments,referenced_tweets,note_tweet",
    "expansions": "attachments.media_keys",
    "media.fields": "type,url,preview_image_url",
}
_PAGE = {**_FIELDS, "max_results": "100"}


class ApiRequest(FrozenModel):
    path: str
    params: dict[str, str]


class Window(FrozenModel):
    since_id: PostId | None
    start_time: UtcDatetime

    def params(self) -> dict[str, str]:
        if self.since_id is not None:
            return {"since_id": self.since_id}
        return {"start_time": self.start_time.strftime("%Y-%m-%dT%H:%M:%SZ")}


def timeline_request(user_id: UserId, *, exclude: str, window: Window) -> ApiRequest:
    exclude_params = {"exclude": exclude} if exclude else {}
    return ApiRequest(
        path=f"/2/users/{user_id}/tweets",
        params={**_PAGE, **exclude_params, **window.params()},
    )


def search_request(query: str, *, window: Window) -> ApiRequest:
    return ApiRequest(
        path="/2/tweets/search/recent",
        params={**_PAGE, "query": query, "sort_order": "recency", **window.params()},
    )


def lookup_request(post_ids: Sequence[str]) -> ApiRequest:
    return ApiRequest(path="/2/tweets", params={**_FIELDS, "ids": ",".join(post_ids)})


class RemotePost(FrozenModel):
    post_id: PostId
    text: str
    created_at: UtcDatetime
    image_urls: tuple[HttpUrl, ...]
    retweeted_id: PostId | None = None
    quoted_id: PostId | None = None

    @property
    def original_id(self) -> PostId | None:
        return self.retweeted_id or self.quoted_id


class TweetReference(FrozenModel):
    type: str
    id: PostId


class NoteTweet(FrozenModel):
    text: str = ""


class Attachments(FrozenModel):
    media_keys: tuple[str, ...] = ()


class Tweet(FrozenModel):
    id: PostId
    text: str = ""
    created_at: UtcDatetime
    attachments: Attachments = Field(default_factory=Attachments)
    referenced_tweets: tuple[TweetReference, ...] = ()
    note_tweet: NoteTweet | None = None

    @property
    def body(self) -> str:
        if self.note_tweet is not None and self.note_tweet.text:
            return self.note_tweet.text
        return self.text

    def referenced_id(self, kind: str) -> PostId | None:
        return next(
            (
                reference.id
                for reference in self.referenced_tweets
                if reference.type == kind
            ),
            None,
        )


class Media(FrozenModel):
    media_key: str
    type: str
    url: HttpUrl | None = None
    preview_image_url: HttpUrl | None = None

    @property
    def image_url(self) -> HttpUrl | None:
        if self.type == "photo" and self.url is not None:
            return self.url
        return self.preview_image_url


class Includes(FrozenModel):
    media: tuple[Media, ...] = ()


class Meta(FrozenModel):
    newest_id: PostId | None = None


class TweetPage(FrozenModel):
    data: tuple[Tweet, ...] = ()
    includes: Includes = Field(default_factory=Includes)
    meta: Meta = Field(default_factory=Meta)

    def posts(self) -> tuple[RemotePost, ...]:
        media = {item.media_key: item for item in self.includes.media}
        return tuple(_remote_post(tweet, media) for tweet in self.data)

    def newest_id(self) -> PostId | None:
        return self.meta.newest_id or max(
            (tweet.id for tweet in self.data), key=int, default=None
        )


def _remote_post(tweet: Tweet, media: Mapping[str, Media]) -> RemotePost:
    images = (
        media[key].image_url for key in tweet.attachments.media_keys if key in media
    )
    return RemotePost(
        post_id=tweet.id,
        text=tweet.body,
        created_at=tweet.created_at,
        image_urls=tuple(url for url in images if url is not None),
        retweeted_id=tweet.referenced_id("retweeted"),
        quoted_id=tweet.referenced_id("quoted"),
    )


class XApiClient:
    def __init__(self, client: httpx.AsyncClient, bearer_token: str):
        self._client = client
        self._headers = {"Authorization": f"Bearer {bearer_token}"}

    async def fetch(self, request: ApiRequest) -> TweetPage:
        response = await self._client.get(
            API_BASE + request.path,
            params=request.params,
            headers=self._headers,
        )
        response.raise_for_status()
        return TweetPage.model_validate_json(response.content)
