from pydantic import BaseModel, ConfigDict, Field


class Ticket(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    title: str
    severity: int = Field(ge=1, le=5)
    tags: list[str]
