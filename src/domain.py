from sqlalchemy import or_
from sqlalchemy.orm import Session

from src.models import Contact, Lead, Source, StatusHistory

STAGES = ("new", "contacted", "qualified", "proposal", "negotiation", "won", "lost")
PRIORITIES = ("low", "medium", "high")
TASK_TYPES = ("call", "proposal", "meeting", "reminder", "documents", "other")
TASK_STATUSES = ("pending", "in_progress", "completed", "cancelled")
INTERACTION_TYPES = ("call", "email", "meeting", "message", "note")


def find_contact(db: Session, email: str | None, phone: str | None) -> Contact | None:
    conditions = []
    if email:
        conditions.append(Contact.email == email)
    if phone:
        conditions.append(Contact.phone == phone)
    return db.query(Contact).filter(or_(*conditions)).first() if conditions else None


def attach_contact(db: Session, lead: Lead) -> Contact:
    contact = find_contact(db, lead.email, lead.phone)
    if contact is None:
        contact = Contact(name=lead.name, company=lead.company, email=lead.email, phone=lead.phone)
        db.add(contact)
        db.flush()
    lead.contact_id = contact.id
    return contact


def ensure_source(db: Session, name: str) -> None:
    if not db.query(Source).filter_by(name=name).first():
        db.add(Source(name=name))


def record_stage(db: Session, lead: Lead, old: str | None, new: str) -> None:
    db.add(StatusHistory(lead_id=lead.id, old_status=old, new_status=new))
