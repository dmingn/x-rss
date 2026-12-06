from collections.abc import AsyncIterator, Callable, Coroutine
from contextlib import asynccontextmanager, closing
from typing import Annotated, Any

import httpx
from fastapi import APIRouter, Depends, FastAPI, Request, Response

from app.config import Settings
from app.feeds import (
    FeedRefreshError,
    FeedService,
    SearchFeed,
    SearchText,
    TimelineFeed,
)
from app.models import UserName
from app.store import Store
from app.x_api import XApiClient
from app.x_com import ProfileNotFound, ProfileUnavailable, XComClient


class RssResponse(Response):
    media_type = "application/rss+xml"


def _feed_service(request: Request) -> FeedService:
    service: FeedService = request.app.state.service
    return service


Service = Annotated[FeedService, Depends(_feed_service)]

router = APIRouter()


@router.get("/timelines/{username}", response_class=RssResponse)
async def timeline(
    username: UserName,
    service: Service,
    exclude_replies: bool = False,
    exclude_retweets: bool = False,
) -> RssResponse:
    feed = TimelineFeed(
        username=username,
        exclude_replies=exclude_replies,
        exclude_retweets=exclude_retweets,
    )
    return RssResponse(await service.rss(feed))


@router.get("/searches", response_class=RssResponse)
async def search(query: SearchText, service: Service) -> RssResponse:
    return RssResponse(await service.rss(SearchFeed(query=query)))


def _status(
    code: int,
) -> Callable[[Request, Exception], Coroutine[Any, Any, Response]]:
    async def handle(request: Request, error: Exception) -> Response:
        return Response(status_code=code)

    return handle


_ERROR_STATUS: dict[type[Exception], int] = {
    ProfileNotFound: 404,
    ProfileUnavailable: 502,
    FeedRefreshError: 502,
}


def create_app(service: FeedService | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if service is not None:
            app.state.service = service
            yield
            return

        settings = Settings()
        async with httpx.AsyncClient(
            timeout=settings.http_timeout_seconds,
            headers={"User-Agent": settings.user_agent},
            follow_redirects=False,
        ) as client:
            with closing(Store(settings.database_path)) as store:
                app.state.service = FeedService(
                    store,
                    XApiClient(client, settings.x_bearer_token.get_secret_value()),
                    XComClient(client),
                )
                yield

    app = FastAPI(
        lifespan=lifespan,
        exception_handlers={
            error: _status(code) for error, code in _ERROR_STATUS.items()
        },
    )
    app.include_router(router)
    return app


app = create_app()
