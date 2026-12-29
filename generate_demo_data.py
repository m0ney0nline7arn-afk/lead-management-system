"""Create a separate, repeatable demonstration database."""

import argparse
import random
import sqlite3
from contextlib import closing
from datetime import timedelta
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from src.database import Base
from src.migrations import DEFAULT_SOURCES
from src.models import Activity, Contact, Lead, Manager, Source, StatusHistory, Task, utc_now


def generate(path: Path, reset: bool = False):
    path = path.resolve()
    if path.exists():
        if not reset:
            raise ValueError("Файл уже существует. Для сброса демонстрационной базы используйте --reset.")
        with closing(sqlite3.connect(path)) as connection:
            marker = connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='demo_metadata'"
            ).fetchone()
        if not marker:
            raise ValueError("Сброс разрешён только для базы, созданной этим генератором.")
        path.unlink()
    path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{path.as_posix()}")

    @event.listens_for(engine, "connect")
    def foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    with engine.begin() as connection:
        from sqlalchemy import text
        connection.execute(text("CREATE TABLE demo_metadata (version INTEGER NOT NULL)"))
        connection.execute(text("INSERT INTO demo_metadata (version) VALUES (1)"))

    rng = random.Random(42)
    now = utc_now().replace(microsecond=0)
    first = [("Анна", True), ("Илья", False), ("Мария", True), ("Артём", False),
             ("Елена", True), ("Денис", False), ("Ольга", True), ("Никита", False),
             ("Вера", True), ("Павел", False), ("Алина", True), ("Роман", False)]
    last = ["Ветров", "Лесков", "Соколов", "Берестов", "Миронов", "Ладин", "Тихонов",
            "Озеров", "Яров", "Крылов", "Зорин", "Белов", "Орлов", "Рудин", "Львов"]
    companies = ["Северный квартал", "Маяк", "Городская линия", "Тёплый дом", "Вектор", "Панорама", "Клевер", "Линия света"]
    services = ["Обслуживание", "Подбор решения", "Комплексная услуга", "Консультация", "Плановые работы"]
    reasons = ["Не подошла цена", "Выбрали другое предложение", "Перенесли решение", "Нет бюджета"]
    stages = ["new", "contacted", "qualified", "proposal", "negotiation", "won"]
    with Session(engine) as db:
        db.add_all(Source(name=s) for s in DEFAULT_SOURCES)
        managers = [Manager(name=n, email=f"manager{i+1}@example.test", phone=f"+70000000{i+1:03}", created_at=now-timedelta(days=120))
                    for i, n in enumerate(["Алексей Ветров", "Мария Лескова", "Илья Соколов", "Елена Миронова", "Денис Ладин", "Ольга Ярова"])]
        db.add_all(managers)
        db.flush()
        contacts = []
        for i in range(175):
            given, female = first[i % len(first)]
            surname = last[i // len(first)] + ("а" if female else "")
            name = f"{given} {surname}"
            contact = Contact(name=name, company=companies[i % len(companies)],
                              email=f"client{i+1:03}@example.test", phone=f"+7000000{i+1:04}",
                              created_at=now-timedelta(days=100))
            db.add(contact)
            contacts.append(contact)
        db.flush()
        leads = []
        for i in range(240):
            c = contacts[i % len(contacts)]
            status = rng.choices(["new", "contacted", "qualified", "proposal", "negotiation", "won", "lost"],
                                 [16, 15, 13, 12, 9, 24, 11])[0]
            created = now-timedelta(days=rng.randrange(0, 91), hours=rng.randrange(0, 18))
            manager = rng.choice(managers)
            lead = Lead(name=c.name, company=c.company, email=c.email, phone=c.phone, contact_id=c.id,
                        service=rng.choice(services), source=rng.choice(DEFAULT_SOURCES), status=status,
                        assigned_to=manager.id, created_at=created, updated_at=created,
                        priority=rng.choice(["low", "medium", "medium", "high"]),
                        deal_value=rng.randrange(15, 180) * 1000,
                        probability={"new": 10, "contacted": 20, "qualified": 40, "proposal": 55, "negotiation": 75, "won": 100, "lost": 0}[status],
                        loss_reason=rng.choice(reasons) if status == "lost" else None,
                        next_follow_up=now+timedelta(days=rng.randrange(-3, 8)) if status not in ("won", "lost") else None,
                        message="Клиент интересуется сроками и условиями оказания услуги.")
            db.add(lead)
            db.flush()
            leads.append(lead)
            path_stages = stages[:stages.index(status)+1] if status in stages else stages[:rng.randrange(2, 5)] + ["lost"]
            for j, stage in enumerate(path_stages):
                when = created + (now-created) * (j / max(len(path_stages), 1))
                db.add(StatusHistory(lead_id=lead.id, old_status=path_stages[j-1] if j else None,
                                     new_status=stage, created_at=when))
            if status != "new":
                db.add(Activity(lead_id=lead.id, manager_id=manager.id, activity_type=rng.choice(["call", "email", "meeting", "message"]),
                                description="Обсудили запрос и согласовали дальнейшие действия.",
                                created_at=created+(now-created)/2))
        for i, lead in enumerate(rng.sample(leads, 145)):
            due = max(lead.created_at + timedelta(hours=2),
                      now + timedelta(days=rng.randrange(-12, 15), hours=rng.randrange(-4, 5)))
            status = rng.choice(["pending", "pending", "in_progress", "completed", "cancelled"])
            db.add(Task(lead_id=lead.id, assigned_to=lead.assigned_to, title=rng.choice([
                "Связаться с клиентом", "Уточнить условия", "Подготовить предложение", "Согласовать встречу"]),
                due_date=due, status=status, priority=rng.choice(["low", "medium", "high"]),
                task_type=rng.choice(["call", "proposal", "meeting", "reminder", "documents", "other"]),
                created_at=max(lead.created_at, due-timedelta(days=1))))
        db.commit()
    engine.dispose()
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=Path("data/demo.db"))
    parser.add_argument("--reset", action="store_true", help="Удалить и пересоздать указанную демо-базу")
    args = parser.parse_args()
    try:
        print(f"Демо-база создана: {generate(args.database, args.reset)}")
    except (ValueError, sqlite3.Error) as exc:
        parser.exit(1, f"{exc}\n")
