"""Additive SQLite upgrades for databases created by earlier releases."""

from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from src.models import Contact, Lead, Source
from src.models import utc_now

DEFAULT_SOURCES = (
    "Сайт", "Telegram", "Instagram", "Facebook", "Телефон",
    "WhatsApp", "Рекомендация", "Реклама", "Другое",
)

ADDITIONS = {
    "managers": {"phone": "VARCHAR(40)", "created_at": "DATETIME"},
    "leads": {
        "contact_id": "INTEGER REFERENCES contacts(id)",
        "company": "VARCHAR(150)", "priority": "VARCHAR(20) DEFAULT 'medium'",
        "deal_value": "FLOAT DEFAULT 0", "probability": "INTEGER DEFAULT 0",
        "loss_reason": "VARCHAR(200)", "notes": "TEXT", "updated_at": "DATETIME",
    },
    "activities": {"manager_id": "INTEGER REFERENCES managers(id) ON DELETE SET NULL"},
    "tasks": {
        "priority": "VARCHAR(20) DEFAULT 'medium'",
        "task_type": "VARCHAR(40) DEFAULT 'other'", "created_at": "DATETIME",
    },
}


def migrate_existing_database(engine) -> None:
    with engine.begin() as connection:
        inspector = inspect(connection)
        for table, additions in ADDITIONS.items():
            existing = {column["name"] for column in inspector.get_columns(table)}
            for name, definition in additions.items():
                if name not in existing:
                    connection.execute(text(f'ALTER TABLE "{table}" ADD COLUMN "{name}" {definition}'))
        now = utc_now().isoformat(sep=" ")
        for table, column in (("managers", "created_at"), ("leads", "updated_at"), ("tasks", "created_at")):
            connection.execute(text(f'UPDATE "{table}" SET "{column}" = :now WHERE "{column}" IS NULL'), {"now": now})
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_leads_contact_id ON leads(contact_id)"))

        # Legacy leads retain their original identifiers and API fields.
        with Session(bind=connection) as db:
            known = {s.name for s in db.query(Source).all()}
            for name in (*DEFAULT_SOURCES, *(row[0] for row in db.query(Lead.source).distinct())):
                if name and name not in known:
                    db.add(Source(name=name))
                    known.add(name)
            db.flush()
            for lead in db.query(Lead).filter(Lead.contact_id.is_(None)).all():
                from src.domain import find_contact
                contact = find_contact(db, lead.email, lead.phone)
                if contact is None:
                    contact = Contact(name=lead.name, company=lead.company, email=lead.email, phone=lead.phone)
                    db.add(contact)
                    db.flush()
                lead.contact_id = contact.id
            db.flush()
