import base64
import csv
import sqlite3
from datetime import datetime, timedelta, timezone
from io import BytesIO, StringIO

from openpyxl import Workbook, load_workbook
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from src.database import Base
from src.migrations import migrate_existing_database
from src.models import Contact, Lead, Source, StatusHistory


API = "/workspace/api"


def post(client, path, data):
    response = client.post(API + path, json=data)
    assert response.status_code == 200, response.text
    return response.json()


def setup_lead(client):
    post(client, "/sources", {"name": "Сайт"})
    manager = post(client, "/managers", {"name": "Менеджер", "email": "manager@example.test"})
    values = {"name": "Клиент", "company": "Компания", "email": "client@example.test",
              "service": "Услуга", "source": "Сайт", "assigned_to": manager["id"], "deal_value": 12000}
    return post(client, "/leads", values), manager, values


def test_lead_lifecycle_and_shared_contact(client):
    lead, manager, values = setup_lead(client)
    duplicate = client.post(API + "/leads", json=values)
    assert duplicate.status_code == 409
    second = post(client, "/leads", {**values, "contact_id": lead["contact_id"], "service": "Другая услуга"})
    assert second["contact_id"] == lead["contact_id"]
    contact = client.put(API + f'/contacts/{lead["contact_id"]}', json={
        "name": "Новое имя", "email": values["email"], "company": "Компания"}).json()
    assert contact["name"] == "Новое имя"
    assert client.patch(API + f'/leads/{lead["id"]}/stage', json={"status": "lost"}).status_code == 422
    assert client.patch(API + f'/leads/{lead["id"]}/stage', json={"status": "negotiation"}).status_code == 200
    assert client.patch(API + f'/leads/{lead["id"]}/stage', json={"status": "won"}).status_code == 200
    post(client, "/interactions", {"lead_id": lead["id"], "manager_id": manager["id"],
                                  "activity_type": "call", "description": "Обсудили заказ"})
    snapshot = client.get(API + "/data").json()
    assert all(l["name"] == "Новое имя" for l in snapshot["leads"])
    assert [h["new_status"] for h in snapshot["history"] if h["lead_id"] == lead["id"]] == ["new", "negotiation", "won"]
    assert snapshot["interactions"][0]["manager_id"] == manager["id"]
    analytics = client.get(API + "/analytics", params={"manager": manager["id"]}).json()
    assert (analytics["total"], analytics["won"], analytics["revenue"]) == (2, 1, 12000)
    assert client.delete(API + f'/leads/{lead["id"]}').status_code == 200
    assert len(client.get(API + "/data").json()["leads"]) == 1


def test_tasks_sources_and_filters(client):
    lead, manager, _ = setup_lead(client)
    task = post(client, "/tasks", {"lead_id": lead["id"], "title": "Позвонить",
                                 "assigned_to": manager["id"], "task_type": "call",
                                 "due_date": (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()})
    assert client.get(API + "/analytics").json()["overdue"] == 1
    update = {k: task[k] for k in ("lead_id", "title", "assigned_to", "task_type", "due_date", "priority")}
    update["status"] = "completed"
    assert client.put(API + f'/tasks/{task["id"]}', json=update).status_code == 200
    assert client.get(API + "/analytics").json()["overdue"] == 0
    source = client.get(API + "/data").json()["sources"][0]
    assert client.put(API + f'/sources/{source["id"]}', json={"name": "Веб", "is_active": False}).status_code == 200
    assert client.get(API + "/data").json()["leads"][0]["source"] == "Веб"
    assert client.get(API + "/analytics", params={"source": "другой"}).json()["total"] == 0
    assert client.delete(API + f'/tasks/{task["id"]}').status_code == 200


def test_bulk_stage_is_atomic(client):
    lead, _, values = setup_lead(client)
    second = post(client, "/leads", {**values, "contact_id": lead["contact_id"]})
    response = client.patch(API + "/bulk-stage", json={
        "ids": [lead["id"], 999999], "status": "won"})
    assert response.status_code == 404
    assert all(l["status"] == "new" for l in client.get(API + "/data").json()["leads"])
    response = client.patch(API + "/bulk-stage", json={
        "ids": [lead["id"], second["id"]], "status": "lost", "loss_reason": "Нет бюджета"})
    assert response.json()["updated"] == 2
    assert all(l["status"] == "lost" for l in client.get(API + "/data").json()["leads"])


def test_import_and_exports(client):
    post(client, "/sources", {"name": "Другое"})
    content = "name,email,service\nПервый,one@example.test,Услуга\nОшибка,invalid,Услуга\nПовтор,one@example.test,Услуга\n"
    request = {"filename": "leads.csv", "content": base64.b64encode(content.encode()).decode(),
               "mapping": {"name": "name", "email": "email", "service": "service"}}
    preview = post(client, "/import", {**request, "action": "inspect"})
    assert preview["total"] == 3
    validation = post(client, "/import", {**request, "action": "validate"})
    assert validation["valid"] == 1 and len(validation["errors"]) == 2
    assert not client.get(API + "/data").json()["leads"]
    assert post(client, "/import", {**request, "action": "commit"})["imported"] == 1
    book = Workbook()
    book.active.append(["name", "email"])
    book.active.append(["Второй", "two@example.test"])
    stream = BytesIO()
    book.save(stream)
    xlsx = {"filename": "leads.xlsx", "content": base64.b64encode(stream.getvalue()).decode(),
            "mapping": {"name": "name", "email": "email"}, "action": "commit"}
    assert post(client, "/import", xlsx)["imported"] == 1
    for fmt in ("csv", "xlsx"):
        result = client.post(API + "/export", json={"resource": "leads", "format": fmt})
        assert result.status_code == 200
        rows = list(csv.reader(StringIO(result.content.decode("utf-8-sig")))) if fmt == "csv" else list(load_workbook(BytesIO(result.content)).active.values)
        assert len(rows) == 3
    assert client.post(API + "/import", json={**request, "filename": "bad.txt"}).status_code == 422


def test_additive_upgrade_preserves_legacy_data(tmp_path):
    path = tmp_path / "legacy.db"
    with sqlite3.connect(path) as connection:
        connection.executescript("""
        CREATE TABLE managers (id INTEGER PRIMARY KEY, name VARCHAR(120) NOT NULL, email VARCHAR(254) NOT NULL, is_active BOOLEAN NOT NULL);
        CREATE TABLE leads (id INTEGER PRIMARY KEY, name VARCHAR(120) NOT NULL, email VARCHAR(254), phone VARCHAR(40), service VARCHAR(150) NOT NULL, message TEXT, source VARCHAR(50) NOT NULL, status VARCHAR(30) NOT NULL, assigned_to INTEGER, created_at DATETIME NOT NULL, next_follow_up DATETIME);
        CREATE TABLE tasks (id INTEGER PRIMARY KEY, lead_id INTEGER NOT NULL, assigned_to INTEGER, title VARCHAR(255) NOT NULL, description TEXT, due_date DATETIME, status VARCHAR(30) NOT NULL);
        CREATE TABLE activities (id INTEGER PRIMARY KEY, lead_id INTEGER NOT NULL, activity_type VARCHAR(50) NOT NULL, description TEXT NOT NULL, created_at DATETIME NOT NULL);
        INSERT INTO leads VALUES (1, 'Клиент', 'old@example.test', NULL, 'Услуга', NULL, 'Старый канал', 'new', NULL, '2026-01-01 00:00:00', NULL);
        """)
    engine = create_engine(f"sqlite:///{path.as_posix()}")
    Base.metadata.create_all(engine)
    migrate_existing_database(engine)
    migrate_existing_database(engine)
    with Session(engine) as db:
        lead = db.get(Lead, 1)
        assert lead.name == "Клиент" and db.get(Contact, lead.contact_id).email == "old@example.test"
        assert db.query(Source).filter_by(name="Старый канал").count() == 1
        assert db.query(StatusHistory).count() == 0
    engine.dispose()
