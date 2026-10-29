from datetime import date as CalendarDate
from typing import Annotated

from fastapi import Path
from pydantic import BaseModel, ConfigDict, Field


MAX_ID = 2**63 - 1
EventId = Annotated[int, Path(gt=0, le=MAX_ID, description="Идентификатор мероприятия")]


class InputModel(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class EventInput(InputModel):
    title: str = Field(min_length=1, max_length=150, description="Название мероприятия")
    description: str = Field(min_length=1, max_length=2000, description="Описание мероприятия")
    date: CalendarDate = Field(description="Дата проведения в формате ГГГГ-ММ-ДД")
    location: str = Field(min_length=1, max_length=200, description="Место проведения")


class Event(EventInput):
    id: int = Field(description="Идентификатор мероприятия")


class ErrorMessage(BaseModel):
    detail: str = Field(description="Понятное сообщение о причине ошибки")
