from datetime import date as CalendarDate
from typing import Annotated

from fastapi import Path
from pydantic import BaseModel, ConfigDict, Field


MAX_ID = 2**63 - 1
EventId = Annotated[int, Path(gt=0, le=MAX_ID, description="Идентификатор мероприятия")]
ParticipantId = Annotated[int, Path(gt=0, le=MAX_ID, description="Идентификатор участника")]


class InputModel(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class EventInput(InputModel):
    title: str = Field(min_length=1, max_length=150, description="Название мероприятия")
    description: str = Field(min_length=1, max_length=2000, description="Описание мероприятия")
    date: CalendarDate = Field(description="Дата проведения в формате ГГГГ-ММ-ДД")
    location: str = Field(min_length=1, max_length=200, description="Место проведения")


class Event(EventInput):
    id: int = Field(description="Идентификатор мероприятия")


class ParticipantInput(InputModel):
    name: str = Field(min_length=1, max_length=100, description="Имя участника")
    email: str = Field(
        max_length=254, pattern=r"^[^\s@<>]+@[^\s@.<>]+(\.[^\s@.<>]+)+$",
        description="Адрес электронной почты участника", examples=["anna@example.org"],
    )


class Participant(ParticipantInput):
    id: int = Field(description="Идентификатор участника")


class RegistrationInput(InputModel):
    participant_id: int = Field(gt=0, le=MAX_ID, strict=True, description="Идентификатор участника")


class Registration(RegistrationInput):
    event_id: int = Field(description="Идентификатор мероприятия")


class ReportSourceRow(BaseModel):
    event_id: int = Field(description="Идентификатор мероприятия")
    title: str = Field(description="Название мероприятия")
    date: CalendarDate = Field(description="Дата проведения")
    participant_id: int | None = Field(description="Идентификатор участника или null, если записей нет")


class ErrorMessage(BaseModel):
    detail: str = Field(description="Понятное сообщение о причине ошибки")
