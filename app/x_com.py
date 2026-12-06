import logging
import re
from urllib.parse import urlparse

import httpx

from app.models import UserId

logger = logging.getLogger(__name__)

_USER_ID = re.compile(r'rest_id\\":\\"(\d{1,19})')
_STATUS_PATH = re.compile(r"^/([^/]+)/status/\d+")


class ProfileNotFound(Exception):
    pass


class ProfileUnavailable(Exception):
    pass


def parse_user_id(html: str) -> UserId | None:
    match = _USER_ID.search(html)
    return None if match is None else match.group(1)


def parse_username_from_location(location: str) -> str | None:
    match = _STATUS_PATH.match(urlparse(location).path)
    if match is None or match.group(1) == "i":
        return None
    return match.group(1)


class XComClient:
    def __init__(self, client: httpx.AsyncClient):
        self._client = client

    async def user_id(self, username: str) -> UserId:
        try:
            response = await self._client.get(f"https://x.com/{username}")
        except httpx.HTTPError as error:
            raise ProfileUnavailable from error

        if response.status_code == httpx.codes.NOT_FOUND:
            raise ProfileNotFound
        if response.status_code != httpx.codes.OK:
            raise ProfileUnavailable

        user_id = parse_user_id(response.text)
        if user_id is None:
            raise ProfileNotFound
        return user_id

    async def status_username(self, post_id: str) -> str | None:
        try:
            response = await self._client.get(f"https://x.com/i/status/{post_id}")
        except httpx.HTTPError:
            logger.warning("status redirect failed: %s", post_id, exc_info=True)
            return None

        if not response.is_redirect:
            return None
        return parse_username_from_location(response.headers["location"])
