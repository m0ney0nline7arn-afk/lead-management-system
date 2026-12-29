"""Local workspace operations shared by the browser interface and tests."""

from collections import Counter, defaultdict
from datetime import datetime, timezone

from fastapi import HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import inspect
from sqlalchemy.orm import Session

from src.domain import (
    INTERACTION_TYPES, PRIORITIES, STAGES, TASK_STATUSES, TASK_TYPES,
    find_contact, record_stage,
)
from src.models import Activity, Contact, Lead, Manager, Source, StatusHistory, Task, utc_now
from src.validators import normalize_email, normalize_phone


def utc_naive(value):
    if value and value.tzinfo:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


class ContactInput(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    company: str | None = Field(default=None, max_length=150)
    email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=40)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value):
        if not value.strip():
            raise ValueError("Укажите имя")
        return value.strip()

    @field_validator("email")
    @classmethod
    def clean_email(cls, value):
        return normalize_email(value)

    @field_validator("phone")
    @classmethod
    def clean_phone(cls, value):
        return normalize_phone(value)


class LeadInput(ContactInput):
    contact_id: int | None = None
    service: str = Field(min_length=1, max_length=150)
    source: str = Field(min_length=1, max_length=50)
    message: str | None = None
    status: str = "new"
    priority: str = "medium"
    assigned_to: int | None = None
    deal_value: float = Field(default=0, ge=0, allow_inf_nan=False)
    probability: int = Field(default=0, ge=0, le=100)
    next_follow_up: datetime | None = None
    loss_reason: str | None = Field(default=None, max_length=200)
    notes: str | None = None

    @field_validator("next_follow_up")
    @classmethod
    def normalize_date(cls, value):
        return utc_naive(value)


class StageInput(BaseModel):
    status: str
    loss_reason: str | None = None


class ManagerInput(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: str = Field(min_length=1, max_length=254)
    phone: str | None = None
    is_active: bool = True

    @field_validator("email")
    @classmethod
    def clean_email(cls, value):
        email = normalize_email(value)
        if not email:
            raise ValueError("Укажите email")
        return email

    @field_validator("phone")
    @classmethod
    def clean_phone(cls, value):
        return normalize_phone(value)


class SourceInput(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    is_active: bool = True


class TaskInput(BaseModel):
    lead_id: int
    title: str = Field(min_length=1, max_length=255)
    description: str | None = None
    assigned_to: int | None = None
    due_date: datetime | None = None
    status: str = "pending"
    priority: str = "medium"
    task_type: str = "other"

    @field_validator("due_date")
    @classmethod
    def normalize_date(cls, value):
        return utc_naive(value)


class InteractionInput(BaseModel):
    lead_id: int
    manager_id: int | None = None
    activity_type: str
    description: str = Field(min_length=1)
    created_at: datetime | None = None

    @field_validator("created_at")
    @classmethod
    def normalize_date(cls, value):
        return utc_naive(value)


def require(db: Session, model, key):
    item = db.get(model, key) if key is not None else None
    if item is None:
        raise HTTPException(404, "Запись не найдена")
    return item


def check_choice(value, choices, label):
    if value not in choices:
        raise HTTPException(422, f"Некорректное значение поля «{label}»")


def check_manager(db, manager_id, previous=None):
    if manager_id is not None:
        manager = require(db, Manager, manager_id)
        if not manager.is_active and manager_id != previous:
            raise HTTPException(422, "Менеджер отключён")


def check_stage(status, reason):
    check_choice(status, STAGES, "Этап")
    if status == "lost" and not (reason and reason.strip()):
        raise HTTPException(422, "Укажите причину проигрыша")


def serialize(item):
    return {column.key: getattr(item, column.key) for column in inspect(type(item)).columns}


def save(db, item):
    db.add(item)
    db.commit()
    db.refresh(item)
    return serialize(item)


def snapshot(db):
    return {
        key: [serialize(item) for item in db.query(model).order_by(model.id).all()]
        for key, model in (
            ("leads", Lead), ("contacts", Contact), ("managers", Manager),
            ("sources", Source), ("tasks", Task), ("interactions", Activity),
            ("history", StatusHistory),
        )
    }


def save_contact(db, data: ContactInput, key=None):
    item = require(db, Contact, key) if key else Contact()
    duplicate = find_contact(db, data.email, data.phone)
    if duplicate and duplicate.id != key:
        raise HTTPException(409, f"Контакт уже существует, ID {duplicate.id}")
    for field, value in data.model_dump().items():
        setattr(item, field, value)
    db.add(item)
    db.flush()
    for lead in db.query(Lead).filter_by(contact_id=item.id):
        for field in ("name", "company", "email", "phone"):
            setattr(lead, field, getattr(item, field))
    return save(db, item)


def save_lead(db, data: LeadInput, key=None, commit=True):
    item = require(db, Lead, key) if key else Lead()
    check_stage(data.status, data.loss_reason)
    check_choice(data.priority, PRIORITIES, "Приоритет")
    check_manager(db, data.assigned_to, item.assigned_to if key else None)
    source = db.query(Source).filter_by(name=data.source).first()
    if not source or (not source.is_active and (not key or item.source != data.source)):
        raise HTTPException(422, "Выберите действующий источник")
    if data.contact_id:
        contact = require(db, Contact, data.contact_id)
        if not contact.email and not contact.phone:
            raise HTTPException(422, "У контакта должен быть email или телефон")
    else:
        if not data.email and not data.phone:
            raise HTTPException(422, "Укажите email или телефон")
        contact = find_contact(db, data.email, data.phone)
        if contact and contact.id != (item.contact_id if key else None):
            raise HTTPException(409, f"Возможный дубликат контакта, ID {contact.id}. Выберите существующий контакт.")
        if contact is None:
            contact = Contact(name=data.name, company=data.company, email=data.email, phone=data.phone)
            db.add(contact)
            db.flush()
        for field in ("name", "company", "email", "phone"):
            setattr(contact, field, getattr(data, field))
        for linked in db.query(Lead).filter_by(contact_id=contact.id):
            for field in ("name", "company", "email", "phone"):
                setattr(linked, field, getattr(contact, field))
    old = item.status if key else None
    for field, value in data.model_dump(exclude={"contact_id", "name", "company", "email", "phone"}).items():
        setattr(item, field, value)
    item.contact_id = contact.id
    if item.status != "lost":
        item.loss_reason = None
    for field in ("name", "company", "email", "phone"):
        setattr(item, field, getattr(contact, field))
    item.updated_at = utc_now()
    db.add(item)
    db.flush()
    if old != item.status:
        record_stage(db, item, old, item.status)
    if commit:
        return save(db, item)
    return item


def change_stage(db, key, data: StageInput):
    item = require(db, Lead, key)
    check_stage(data.status, data.loss_reason)
    if item.status != data.status:
        record_stage(db, item, item.status, data.status)
        item.status = data.status
    item.loss_reason = data.loss_reason if data.status == "lost" else None
    return save(db, item)


def save_manager(db, data: ManagerInput, key=None):
    item = require(db, Manager, key) if key else Manager()
    duplicate = db.query(Manager).filter_by(email=data.email).first()
    if duplicate and duplicate.id != key:
        raise HTTPException(409, "Менеджер с таким email уже существует")
    for field, value in data.model_dump().items():
        setattr(item, field, value)
    return save(db, item)


def save_source(db, data: SourceInput, key=None):
    item = require(db, Source, key) if key else Source()
    duplicate = db.query(Source).filter_by(name=data.name).first()
    if duplicate and duplicate.id != key:
        raise HTTPException(409, "Источник уже существует")
    if key and item.name != data.name:
        for lead in db.query(Lead).filter_by(source=item.name):
            lead.source = data.name
    item.name, item.is_active = data.name, data.is_active
    return save(db, item)


def save_task(db, data: TaskInput, key=None):
    item = require(db, Task, key) if key else Task()
    require(db, Lead, data.lead_id)
    check_manager(db, data.assigned_to, item.assigned_to if key else None)
    check_choice(data.status, TASK_STATUSES, "Статус задачи")
    check_choice(data.priority, PRIORITIES, "Приоритет")
    check_choice(data.task_type, TASK_TYPES, "Тип задачи")
    for field, value in data.model_dump().items():
        setattr(item, field, value)
    return save(db, item)


def add_interaction(db, data: InteractionInput):
    require(db, Lead, data.lead_id)
    if data.manager_id:
        require(db, Manager, data.manager_id)
    check_choice(data.activity_type, INTERACTION_TYPES, "Тип контакта")
    values = data.model_dump(exclude={"created_at"})
    if data.created_at:
        values["created_at"] = data.created_at
    return save(db, Activity(**values))


def remove(db, model, key):
    item = require(db, model, key)
    db.delete(item)
    db.commit()
    return {"ok": True}


def analytics(leads, tasks, history, now=None):
    now = now or utc_now()
    counts = Counter(l.status for l in leads)
    by_source, by_manager, by_day, losses = {}, {}, Counter(), Counter()
    reached = defaultdict(set)
    for h in history:
        reached[h.lead_id].add(h.new_status)
    for lead in leads:
        reached[lead.id].add(lead.status)
        by_day[lead.created_at.date().isoformat()] += 1
        if lead.status == "lost":
            losses[lead.loss_reason or "Не указана"] += 1
        for group, key in ((by_source, lead.source), (by_manager, lead.assigned_to)):
            row = group.setdefault(key, {"total": 0, "won": 0, "lost": 0, "revenue": 0, "potential": 0})
            row["total"] += 1
            row["won"] += lead.status == "won"
            row["lost"] += lead.status == "lost"
            row["revenue"] += lead.deal_value if lead.status == "won" else 0
            row["potential"] += lead.deal_value if lead.status not in ("won", "lost") else 0
    total = len(leads)
    return {
        "total": total, "active": total - counts["won"] - counts["lost"],
        "won": counts["won"], "lost": counts["lost"],
        "conversion": round(counts["won"] / total * 100, 1) if total else 0,
        "potential": sum(l.deal_value for l in leads if l.status not in ("won", "lost")),
        "revenue": sum(l.deal_value for l in leads if l.status == "won"),
        "average": round(sum(l.deal_value for l in leads) / total, 2) if total else 0,
        "overdue": sum(t.due_date is not None and t.due_date < now and t.status in ("pending", "in_progress") for t in tasks),
        "followups": sum(l.next_follow_up is not None and l.next_follow_up <= now and l.status not in ("won", "lost") for l in leads),
        "stages": {s: counts[s] for s in STAGES},
        "reached": {s: sum(s in stages for stages in reached.values()) for s in STAGES},
        "sources": by_source, "managers": by_manager, "days": dict(sorted(by_day.items())),
        "losses": dict(losses),
    }
