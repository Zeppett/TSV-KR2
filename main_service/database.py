import os
import sqlite3
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path


DB_PATH = Path(os.getenv("DB_PATH", "data/events.sqlite3"))


@contextmanager
def database():
    connection = sqlite3.connect(DB_PATH, timeout=10)
    try:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        # Встроенный lower() в SQLite не меняет регистр кириллицы.
        connection.create_function("casefold", 1, str.casefold)
        with connection:
            yield connection
    finally:
        connection.close()


def initialize():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='events'").fetchone():
            for table in ("events", "participants"):
                columns = db.execute(f"PRAGMA table_info({table})")
                if not any(column["name"] == "version" for column in columns):
                    db.execute(f"ALTER TABLE {table} ADD COLUMN version INTEGER NOT NULL DEFAULT 1")
            return
        db.execute("""
            CREATE TABLE events (
                id INTEGER PRIMARY KEY,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                date TEXT NOT NULL,
                location TEXT NOT NULL,
                version INTEGER NOT NULL DEFAULT 1
            )
        """)
        db.execute("""
            CREATE TABLE participants (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                email TEXT NOT NULL,
                version INTEGER NOT NULL DEFAULT 1
            )
        """)
        db.execute("""
            CREATE TABLE registrations (
                event_id INTEGER NOT NULL REFERENCES events(id),
                participant_id INTEGER NOT NULL REFERENCES participants(id),
                PRIMARY KEY (event_id, participant_id)
            )
        """)
        add_examples(db)


def add_examples(db):
    today = date.today()
    examples = [
        (2, "Практикум по типографике", "Разберём, как подбирать шрифты и выстраивать иерархию текста. На практике соберём макет афиши для студенческой встречи.", "Дизайн-студия, аудитория 204"),
        (4, "Книжный клуб", "Обсудим рассказы, которые участники выбрали для осенней встречи клуба.", "Библиотека, малый зал"),
        (7, "Городская фотопрогулка", "Пройдём по центру города и поищем интересные сочетания света, линий и фактур.", "Главный вход в парк"),
        (9, "Вечер настольных игр", "Познакомимся за короткими партиями. Можно принести любимую игру.", "Студенческий центр"),
        (12, "Лекция об архитектуре", "Посмотрим, как менялись общественные здания города, на примерах площадей, библиотек и вокзалов.", "Лекторий, корпус Б"),
    ]
    db.executemany(
        "INSERT INTO events (title, description, date, location) VALUES (?, ?, ?, ?)",
        [(title, info, (today + timedelta(days=days)).isoformat(), place)
         for days, title, info, place in examples],
    )
    db.executemany("INSERT INTO participants (name, email) VALUES (?, ?)", [
        ("Анна Белова", "a.belova@example.org"),
        ("Илья Воронов", "i.voronov@example.org"),
        ("Мария Лебедева", "m.lebedeva@example.org"),
        ("Павел Орлов", "p.orlov@example.org"),
        ("Софья Волкова", "s.volkova@example.org"),
    ])
    db.executemany("INSERT INTO registrations VALUES (?, ?)", [
        (1, 1), (1, 2), (1, 3), (2, 1), (2, 5), (3, 4), (4, 2), (4, 4),
    ])
