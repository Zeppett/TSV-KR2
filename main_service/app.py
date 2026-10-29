from contextlib import asynccontextmanager
from datetime import date as CalendarDate
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from .database import database, initialize
from .models import ErrorMessage, Event, EventId, EventInput


@asynccontextmanager
async def lifespan(app: FastAPI):
    initialize()
    yield


app = FastAPI(
    title="Перекличка · Основной API",
    description="Расписание мероприятий.",
    version="1.0", lifespan=lifespan,
    responses={422: {"model": ErrorMessage, "description": "Ошибка входных данных"}},
)
NOT_FOUND = {404: {"model": ErrorMessage, "description": "Запись не найдена"}}


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    issue = exc.errors()[0]
    field = issue["loc"][-1]
    labels = {"title": "Название", "description": "Описание", "date": "Дата",
              "location": "Место", "event_id": "Номер мероприятия", "search": "Поиск"}
    reason = issue["type"]
    message = "Проверьте данные запроса."
    if reason == "missing" or reason == "string_too_short":
        message = "Заполните обязательное поле."
    elif reason == "string_too_long":
        message = f"Максимальная длина — {issue['ctx']['max_length']} символов."
    elif field == "date":
        message = "Введите существующую дату в формате ГГГГ-ММ-ДД."
    elif field == "event_id":
        message = "Укажите положительный целочисленный идентификатор."
    elif reason == "extra_forbidden":
        message = "В запросе есть неизвестное поле."
    if field in labels:
        message = f"{labels[field]}. {message}"
    return JSONResponse({"detail": message}, status_code=422)


@app.get("/api/events", response_model=list[Event], tags=["Мероприятия"], summary="Посмотреть мероприятия")
def list_events(
    search: Annotated[str, Query(max_length=150, description="Часть названия без учёта регистра")] = "",
    date: Annotated[CalendarDate | None, Query(description="Точная дата проведения")] = None,
):
    """Возвращает мероприятия по дате проведения. Оба фильтра можно применять одновременно."""
    with database() as db:
        day = date.isoformat() if date else None
        rows = db.execute("""
            SELECT * FROM events
            WHERE instr(casefold(title), ?) > 0 AND (? IS NULL OR date = ?)
            ORDER BY date, id
        """, (search.strip().casefold(), day, day))
        return [dict(row) for row in rows]


@app.post("/api/events", response_model=Event, status_code=201, tags=["Мероприятия"],
          summary="Создать мероприятие", response_description="Созданное мероприятие")
def create_event(event: EventInput):
    with database() as db:
        result = db.execute("""
            INSERT INTO events (title, description, date, location)
            VALUES (:title, :description, :date, :location)
        """, event.model_dump(mode="json"))
        return Event(id=result.lastrowid, **event.model_dump())


@app.put("/api/events/{event_id}", response_model=Event, tags=["Мероприятия"],
         summary="Изменить мероприятие", responses=NOT_FOUND, response_description="Обновлённое мероприятие")
def update_event(event_id: EventId, event: EventInput):
    with database() as db:
        result = db.execute("""
            UPDATE events SET title=:title, description=:description, date=:date, location=:location
            WHERE id=:id
        """, {**event.model_dump(mode="json"), "id": event_id})
        if not result.rowcount:
            raise HTTPException(404, "Мероприятие не найдено.")
        return Event(id=event_id, **event.model_dump())
