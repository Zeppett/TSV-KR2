import re
from datetime import date as CalendarDate
from typing import Annotated

from fastapi import Path
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field


MAX_ID = 2**63 - 1
EventId = Annotated[int, Path(gt=0, le=MAX_ID, description="Идентификатор мероприятия")]
ParticipantId = Annotated[int, Path(gt=0, le=MAX_ID, description="Идентификатор участника")]

DATE_PATTERN = r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"
# Формат одиночного адреса из HTML input type="email".
DOMAIN_LABEL = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
EMAIL_PATTERN = rf"^[A-Za-z0-9.!#$%&'*+/=?^_`{{|}}~-]+@{DOMAIN_LABEL}(?:[.]{DOMAIN_LABEL})*$"
EmailAddress = Annotated[str, Field(
    max_length=254, pattern=EMAIL_PATTERN, description="Адрес электронной почты участника",
    examples=["anna@example.org"],
)]
RecordVersion = Annotated[int, Field(
    ge=1, le=MAX_ID, strict=True, description="Версия записи. Передайте значение из последнего ответа API",
)]


def parse_calendar_date(value: object) -> CalendarDate:
    if type(value) is CalendarDate:
        return value
    if isinstance(value, str) and re.fullmatch(DATE_PATTERN, value):
        return CalendarDate.fromisoformat(value)
    raise ValueError("Введите дату в формате ГГГГ-ММ-ДД")


DateInput = Annotated[
    CalendarDate, BeforeValidator(parse_calendar_date), Field(json_schema_extra={"pattern": DATE_PATTERN}),
]


class InputModel(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class EventInput(InputModel):
    title: str = Field(min_length=1, max_length=150, description="Название мероприятия")
    description: str = Field(min_length=1, max_length=2000, description="Описание мероприятия")
    date: DateInput = Field(description="Дата проведения в формате ГГГГ-ММ-ДД")
    location: str = Field(min_length=1, max_length=200, description="Место проведения")


class EventUpdate(EventInput):
    version: RecordVersion


class Event(EventUpdate):
    id: int = Field(description="Идентификатор мероприятия")


class ParticipantName(InputModel):
    name: str = Field(min_length=1, max_length=100, description="Имя участника")


class ParticipantInput(ParticipantName):
    email: EmailAddress


class ParticipantUpdate(ParticipantName):
    version: RecordVersion
    email: EmailAddress | None = Field(
        default=None, description="Новый адрес. Пропуск поля или null сохраняет текущий адрес",
    )


class Participant(ParticipantName):
    id: int = Field(description="Идентификатор участника")
    email: str = Field(description="Сохранённый адрес электронной почты")
    version: RecordVersion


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
