import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .database import database, initialize
from .models import (
    DateInput, ErrorMessage, Event, EventId, EventInput, EventUpdate, Participant, ParticipantId,
    ParticipantInput, ParticipantUpdate, Registration, RegistrationInput, ReportSourceRow,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    initialize()
    yield


app = FastAPI(
    title="Перекличка · Основной API",
    description="Мероприятия, участники и записи на мероприятия.",
    version="1.0", lifespan=lifespan,
    responses={422: {"model": ErrorMessage, "description": "Ошибка входных данных"}},
)
static = Path(__file__).with_name("static")
app.mount("/static", StaticFiles(directory=static), name="static")
NOT_FOUND = {404: {"model": ErrorMessage, "description": "Запись не найдена"}}
UPDATE_ERRORS = {**NOT_FOUND, 409: {"model": ErrorMessage, "description": "Версия записи устарела"}}


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    issue = exc.errors()[0]
    field = issue["loc"][-1]
    labels = {"title": "Название", "description": "Описание", "date": "Дата",
              "location": "Место", "name": "Имя", "email": "Электронная почта",
              "event_id": "Номер мероприятия", "participant_id": "Номер участника",
              "search": "Поиск", "version": "Версия записи"}
    reason = issue["type"]
    message = "Проверьте данные запроса."
    if reason == "missing" or reason == "string_too_short":
        message = "Заполните обязательное поле."
    elif reason == "string_too_long":
        message = f"Максимальная длина — {issue['ctx']['max_length']} символов."
    elif field == "email":
        message = "Введите адрес в формате name@example.org."
    elif field == "date":
        message = "Введите существующую дату в формате ГГГГ-ММ-ДД."
    elif field in ("event_id", "participant_id"):
        message = "Укажите положительный целочисленный идентификатор."
    elif field == "version":
        message = "Укажите версию из ответа API."
    elif reason == "extra_forbidden":
        message = "В запросе есть неизвестное поле."
    if field in labels:
        message = f"{labels[field]}. {message}"
    return JSONResponse({"detail": message}, status_code=422)


def require_event(db, event_id):
    if not db.execute("SELECT 1 FROM events WHERE id = ?", (event_id,)).fetchone():
        raise HTTPException(404, "Мероприятие не найдено.")


def require_participant(db, participant_id):
    if not db.execute("SELECT 1 FROM participants WHERE id = ?", (participant_id,)).fetchone():
        raise HTTPException(404, "Участник не найден.")


@app.get("/", response_class=HTMLResponse, tags=["Интерфейс"], summary="Открыть приложение",
         response_description="HTML-страница приложения")
def index():
    return FileResponse(static / "index.html")


@app.get("/api/events", response_model=list[Event], tags=["Мероприятия"], summary="Посмотреть мероприятия")
def list_events(
    search: Annotated[str, Query(max_length=150, description="Часть названия без учёта регистра")] = "",
    date: Annotated[DateInput | None, Query(description="Точная дата проведения")] = None,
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
        row = db.execute("""
            INSERT INTO events (title, description, date, location)
            VALUES (:title, :description, :date, :location)
            RETURNING *
        """, event.model_dump(mode="json")).fetchone()
        return dict(row)


@app.put("/api/events/{event_id}", response_model=Event, tags=["Мероприятия"],
         summary="Изменить мероприятие", responses=UPDATE_ERRORS, response_description="Обновлённое мероприятие")
def update_event(event_id: EventId, event: EventUpdate):
    with database() as db:
        row = db.execute("""
            UPDATE events
            SET title=:title, description=:description, date=:date, location=:location, version=version+1
            WHERE id=:id AND version=:version
            RETURNING *
        """, {**event.model_dump(mode="json"), "id": event_id}).fetchone()
        if row is None:
            require_event(db, event_id)
            raise HTTPException(409, "Мероприятие уже изменили. Скопируйте свои правки и откройте форму заново.")
        return dict(row)


@app.get("/api/participants", response_model=list[Participant], tags=["Участники"],
         summary="Посмотреть участников", response_description="Справочник участников в алфавитном порядке")
def list_participants():
    with database() as db:
        return [dict(row) for row in db.execute("SELECT * FROM participants ORDER BY casefold(name), id")]


@app.post("/api/participants", response_model=Participant, status_code=201, tags=["Участники"],
          summary="Создать участника", response_description="Созданный участник")
def create_participant(person: ParticipantInput):
    with database() as db:
        row = db.execute("""
            INSERT INTO participants (name, email) VALUES (:name, :email) RETURNING *
        """, person.model_dump()).fetchone()
        return dict(row)


@app.put("/api/participants/{participant_id}", response_model=Participant, tags=["Участники"],
         summary="Изменить участника", responses=UPDATE_ERRORS, response_description="Обновлённый участник")
def update_participant(participant_id: ParticipantId, person: ParticipantUpdate):
    with database() as db:
        row = db.execute("""
            UPDATE participants SET name=:name, email=coalesce(:email, email), version=version+1
            WHERE id=:id AND version=:version
            RETURNING *
        """, {**person.model_dump(), "id": participant_id}).fetchone()
        if row is None:
            require_participant(db, participant_id)
            raise HTTPException(409, "Данные участника уже изменили. Скопируйте свои правки и откройте форму заново.")
        return dict(row)


@app.get("/api/events/{event_id}/participants", response_model=list[Participant], tags=["Регистрации"],
         summary="Посмотреть участников мероприятия", responses=NOT_FOUND)
def event_participants(event_id: EventId):
    """Возвращает текущий список участников мероприятия в алфавитном порядке."""
    with database() as db:
        require_event(db, event_id)
        rows = db.execute("""
            SELECT p.* FROM participants p JOIN registrations r ON r.participant_id = p.id
            WHERE r.event_id = ? ORDER BY casefold(p.name), p.id
        """, (event_id,))
        return [dict(row) for row in rows]


@app.post("/api/events/{event_id}/registrations", response_model=Registration, status_code=201,
          tags=["Регистрации"], summary="Записать участника на мероприятие",
          responses={**NOT_FOUND, 409: {"model": ErrorMessage, "description": "Участник уже записан"}},
          response_description="Созданная регистрация")
def register(event_id: EventId, entry: RegistrationInput):
    with database() as db:
        require_event(db, event_id)
        require_participant(db, entry.participant_id)
        try:
            db.execute("INSERT INTO registrations (event_id, participant_id) VALUES (?, ?)",
                       (event_id, entry.participant_id))
        except sqlite3.IntegrityError as error:
            if error.sqlite_errorcode == sqlite3.SQLITE_CONSTRAINT_PRIMARYKEY:
                raise HTTPException(409, "Участник уже зарегистрирован на это мероприятие.") from error
            raise
        return Registration(event_id=event_id, participant_id=entry.participant_id)


@app.delete("/api/events/{event_id}/registrations/{participant_id}", status_code=204,
            response_class=Response, tags=["Регистрации"], summary="Отменить регистрацию",
            responses=NOT_FOUND, response_description="Регистрация отменена, тело ответа пустое")
def cancel_registration(event_id: EventId, participant_id: ParticipantId):
    with database() as db:
        result = db.execute("DELETE FROM registrations WHERE event_id=? AND participant_id=?",
                            (event_id, participant_id))
        if not result.rowcount:
            raise HTTPException(404, "Регистрация не найдена.")
        return Response(status_code=204)


@app.get("/api/report-data", response_model=list[ReportSourceRow], tags=["Данные для отчёта"],
         summary="Передать сведения сервису отчётов")
def report_data():
    """Одна строка на регистрацию. Для мероприятия без участников возвращается строка с participant_id = null."""
    with database() as db:
        rows = db.execute("""
            SELECT e.id AS event_id, e.title, e.date, r.participant_id
            FROM events e LEFT JOIN registrations r ON r.event_id = e.id
            ORDER BY e.date, e.id, r.participant_id
        """)
        return [dict(row) for row in rows]
