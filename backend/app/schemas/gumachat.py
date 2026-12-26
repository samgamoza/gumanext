from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator


class GumaChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    text: str = Field(max_length=1000)


class GumaChatIn(BaseModel):
    message: str = Field("", max_length=1000)
    history: list[GumaChatTurn] = Field(default_factory=list, max_length=6)  # nothing is kept on our side
    person: bool = False  # "Talk to a person" was pressed, or their details were just asked for

    @model_validator(mode="after")
    def _something_to_send(self) -> GumaChatIn:
        if not self.message.strip() and not self.person:
            raise ValueError("message is required")
        return self


class GumaChatAction(BaseModel):
    label: str
    href: str


class GumaChatOut(BaseModel):
    reply: str
    action: GumaChatAction | None = None
    ask_contact: bool = False
    passed_on: bool = False
