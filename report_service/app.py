import os
from datetime import date as CalendarDate
from http.client import HTTPException as HTTPProtocolError
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, TypeAdapter, ValidationError


MAIN_API_URL = os.getenv("MAIN_API_URL", "http://127.0.0.1:8000").rstrip("/")
app = FastAPI(
    title="Перекличка · Сервис отчётов", version="1.0",
    description="Подсчитывает участников по сведениям, полученным через HTTP API основного сервиса.",
)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET"])


class EventInfo(BaseModel):
    event_id: int = Field(description="Идентификатор мероприятия")
    title: str = Field(description="Название мероприятия")
    date: CalendarDate = Field(description="Дата проведения")


class SourceRow(EventInfo):
    participant_id: int | None


class ReportItem(EventInfo):
    participant_count: int = Field(ge=0, description="Количество зарегистрированных участников")


class ErrorMessage(BaseModel):
    detail: str = Field(description="Причина ошибки получения отчёта")


@app.get("/api/reports/attendance", response_model=list[ReportItem], tags=["Отчёт"],
         summary="Получить количество участников каждого мероприятия",
         responses={
             502: {"model": ErrorMessage, "description": "Основной сервис вернул ошибку или неверные данные"},
             503: {"model": ErrorMessage, "description": "Нет связи с основным сервисом"},
         })
def attendance():
    """Возвращает по одной строке на мероприятие в порядке дат, включая мероприятия без участников."""
    try:
        with urlopen(f"{MAIN_API_URL}/api/report-data", timeout=5) as response:
            rows = TypeAdapter(list[SourceRow]).validate_json(response.read())
    except HTTPError as error:
        raise HTTPException(502, "Основной сервис вернул ошибку. Попробуйте позже.") from error
    except (URLError, OSError, HTTPProtocolError) as error:
        raise HTTPException(503, "Нет связи с основным сервисом. Попробуйте позже.") from error
    except ValidationError as error:
        raise HTTPException(502, "Основной сервис вернул некорректные данные.") from error

    by_event: dict[int, ReportItem] = {}
    for row in rows:
        if row.event_id not in by_event:
            by_event[row.event_id] = ReportItem(
                event_id=row.event_id, title=row.title, date=row.date, participant_count=0,
            )
        if row.participant_id is not None:
            by_event[row.event_id].participant_count += 1
    return list(by_event.values())
