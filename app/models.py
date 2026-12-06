from datetime import UTC, datetime
from typing import Annotated

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
)


class FrozenModel(BaseModel):
    model_config = ConfigDict(frozen=True)


def _to_utc(value: datetime) -> datetime:
    return value.astimezone(UTC)


PostId = Annotated[str, Field(pattern=r"^[0-9]+$")]
UserId = Annotated[str, Field(pattern=r"^[0-9]{1,19}$")]
UserName = Annotated[
    str, StringConstraints(strip_whitespace=True, to_lower=True, min_length=1)
]
UtcDatetime = Annotated[AwareDatetime, AfterValidator(_to_utc)]
