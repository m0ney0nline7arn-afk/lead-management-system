from datetime import datetime, date, time, timedelta, timezone

from sqlalchemy import select, func, case, or_
from sqlalchemy.orm import Session

from fastapi import HTTPException

from src.models import Activity, Lead, Manager, Task
from src.schemas import LeadCreate, LeadUpdate
from src.domain import attach_contact, ensure_source, record_stage


def apply_date_filters(
    query,
    column,
    start_date: date | None = None,
    end_date: date | None = None,
):
    """Добавляет фильтры по диапазону дат к SQLAlchemy-запросу."""

    if start_date is not None:
        start_datetime = datetime.combine(
            start_date,
            time.min,
        )
        query = query.filter(column >= start_datetime)

    if end_date is not None:
        end_datetime_exclusive = datetime.combine(
            end_date + timedelta(days=1),
            time.min,
        )
        query = query.filter(column < end_datetime_exclusive)

    return query


def find_duplicate_lead(
    db: Session,
    email: str | None = None,
    phone: str | None = None,
):
    conditions = []

    if email:
        conditions.append(Lead.email == email)

    if phone:
        conditions.append(Lead.phone == phone)

    if not conditions:
        return None

    return db.query(Lead).filter(or_(*conditions)).first()


def create_lead(db: Session, lead: LeadCreate):
    duplicate = find_duplicate_lead(
        db,
        email=lead.email,
        phone=lead.phone,
    )

    if duplicate:
        raise HTTPException(
            status_code=409,
            detail=f"Lead already exists with ID {duplicate.id}",
        )

    db_lead = Lead(**lead.model_dump())

    db.add(db_lead)
    db.flush()
    attach_contact(db, db_lead)
    ensure_source(db, db_lead.source)
    record_stage(db, db_lead, None, db_lead.status)

    activity = Activity(
        lead_id=db_lead.id,
        activity_type="created",
        description="Lead created",
    )

    db.add(activity)
    db.commit()
    db.refresh(db_lead)

    return db_lead


def get_lead(db: Session, lead_id: int) -> Lead | None:
    return db.get(Lead, lead_id)


def list_leads(
    db: Session,
    status: str | None = None,
    source: str | None = None,
    search: str | None = None,
    manager_id: int | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    skip: int = 0,
    limit: int = 100,
):
    query = db.query(Lead)

    if status:
        query = query.filter(Lead.status == status)

    if source:
        query = query.filter(Lead.source == source)

    if manager_id is not None:
        query = query.filter(Lead.assigned_to == manager_id)

    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                Lead.name.ilike(term),
                Lead.email.ilike(term),
                Lead.phone.ilike(term),
            )
        )

    query = apply_date_filters(
        query,
        Lead.created_at,
        start_date,
        end_date,
    )

    return (
        query
        .order_by(Lead.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )



def update_lead(db: Session, lead: Lead, data: LeadUpdate):
    conditions = []

    if data.email is not None:
        conditions.append(Lead.email == data.email)

    if data.phone is not None:
        conditions.append(Lead.phone == data.phone)

    if conditions:
        duplicate = db.query(Lead).filter(
            Lead.id != lead.id,
            or_(*conditions),
        ).first()

        if duplicate:
            raise HTTPException(
                status_code=409,
                detail="Lead with this email or phone already exists",
            )

    for key, value in data.model_dump().items():
        setattr(lead, key, value)

    if lead.contact_id:
        from src.models import Contact
        contact = db.get(Contact, lead.contact_id)
        if contact:
            for key in ("name", "email", "phone"):
                setattr(contact, key, getattr(lead, key))
            for linked in db.query(Lead).filter_by(contact_id=contact.id).all():
                for key in ("name", "email", "phone"):
                    setattr(linked, key, getattr(contact, key))
    else:
        attach_contact(db, lead)
    ensure_source(db, lead.source)

    db.add(Activity(
        lead_id=lead.id,
        activity_type="updated",
        description="Lead updated",
    ))

    db.commit()
    db.refresh(lead)

    return lead



def delete_lead(db: Session, lead_id: int):
    lead = db.query(Lead).filter(Lead.id == lead_id).first()

    if not lead:
        raise HTTPException(
            status_code=404,
            detail="Lead not found",
        )

    db.delete(lead)
    db.commit()

    return {"message": "Lead deleted successfully"}


def create_manager(db: Session, manager_data):
    existing_manager = db.query(Manager).filter(
        Manager.email == manager_data.email
    ).first()

    if existing_manager:
        raise HTTPException(
            status_code=409,
            detail="Manager with this email already exists",
        )

    manager = Manager(
        name=manager_data.name,
        email=manager_data.email,
    )

    db.add(manager)
    db.commit()
    db.refresh(manager)

    return manager


def get_managers(db: Session):
    return db.query(Manager).order_by(Manager.id.desc()).all()


def get_manager(db: Session, manager_id: int):
    return db.query(Manager).filter(
        Manager.id == manager_id
    ).first()


def update_manager(db: Session, manager_id: int, manager_data):
    manager = get_manager(db, manager_id)

    if not manager:
        raise HTTPException(
            status_code=404,
            detail="Manager not found",
        )

    update_data = manager_data.model_dump(exclude_unset=True)

    if "email" in update_data:
        existing_manager = db.query(Manager).filter(
            Manager.email == update_data["email"],
            Manager.id != manager_id,
        ).first()

        if existing_manager:
            raise HTTPException(
                status_code=409,
                detail="Manager with this email already exists",
            )

    for field, value in update_data.items():
        setattr(manager, field, value)

    db.commit()
    db.refresh(manager)

    return manager


def assign_lead(
    db: Session,
    lead_id: int,
    manager_id: int | None,
):
    lead = db.query(Lead).filter(Lead.id == lead_id).first()

    if not lead:
        raise HTTPException(
            status_code=404,
            detail="Lead not found",
        )

    if manager_id is not None:
        manager = db.query(Manager).filter(
            Manager.id == manager_id
        ).first()

        if not manager:
            raise HTTPException(
                status_code=404,
                detail="Manager not found",
            )

        if not manager.is_active:
            raise HTTPException(
                status_code=400,
                detail="Cannot assign lead to inactive manager",
            )

    lead.assigned_to = manager_id

    activity = Activity(
        lead_id=lead.id,
        activity_type="assigned" if manager_id else "unassigned",
        description=(
            f"Lead assigned to manager {manager_id}"
            if manager_id
            else "Lead assignment removed"
        ),
    )

    db.add(activity)
    db.commit()
    db.refresh(lead)

    return lead


def get_manager_leads(db: Session, manager_id: int):
    manager = db.query(Manager).filter(
        Manager.id == manager_id
    ).first()

    if not manager:
        raise HTTPException(
            status_code=404,
            detail="Manager not found",
        )

    return db.query(Lead).filter(
        Lead.assigned_to == manager_id
    ).order_by(Lead.id.desc()).all()


def update_lead_status(
    db: Session,
    lead_id: int,
    new_status: str,
):
    lead = db.query(Lead).filter(
        Lead.id == lead_id
    ).first()

    if not lead:
        raise HTTPException(
            status_code=404,
            detail="Lead not found",
        )

    old_status = lead.status

    if old_status == new_status:
        return lead

    lead.status = new_status
    record_stage(db, lead, old_status, new_status)

    activity = Activity(
        lead_id=lead.id,
        activity_type="status_changed",
        description=f"Status changed from {old_status} to {new_status}",
    )

    db.add(activity)
    db.commit()
    db.refresh(lead)

    return lead

def create_activity(
    db: Session,
    lead_id: int,
    activity_data,
):
    lead = db.query(Lead).filter(
        Lead.id == lead_id
    ).first()

    if not lead:
        raise HTTPException(
            status_code=404,
            detail="Lead not found",
        )

    activity = Activity(
        lead_id=lead_id,
        activity_type=activity_data.activity_type,
        description=activity_data.description,
    )

    db.add(activity)
    db.commit()
    db.refresh(activity)

    return activity


def get_lead_activities(db: Session, lead_id: int):
    lead = db.query(Lead).filter(
        Lead.id == lead_id
    ).first()

    if not lead:
        raise HTTPException(
            status_code=404,
            detail="Lead not found",
        )

    return (
        db.query(Activity)
        .filter(Activity.lead_id == lead_id)
        .order_by(Activity.created_at.desc(), Activity.id.desc())
        .all()
    )


def get_activity(db: Session, activity_id: int):
    activity = db.query(Activity).filter(
        Activity.id == activity_id
    ).first()

    if not activity:
        raise HTTPException(
            status_code=404,
            detail="Activity not found",
        )

    return activity


def create_task(db: Session, task_data):
    lead = db.query(Lead).filter(
        Lead.id == task_data.lead_id
    ).first()

    if not lead:
        raise HTTPException(
            status_code=404,
            detail="Lead not found",
        )

    if task_data.assigned_to is not None:
        manager = db.query(Manager).filter(
            Manager.id == task_data.assigned_to
        ).first()

        if not manager:
            raise HTTPException(
                status_code=404,
                detail="Manager not found",
            )

        if not manager.is_active:
            raise HTTPException(
                status_code=400,
                detail="Cannot assign task to inactive manager",
            )

    task = Task(**task_data.model_dump())

    db.add(task)
    db.commit()
    db.refresh(task)

    return task


def get_task(db: Session, task_id: int):
    task = db.query(Task).filter(
        Task.id == task_id
    ).first()

    if not task:
        raise HTTPException(
            status_code=404,
            detail="Task not found",
        )

    return task


def get_tasks(
    db: Session,
    status: str | None = None,
    manager_id: int | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    overdue: bool | None = None,
    skip: int = 0,
    limit: int = 100,
):
    query = db.query(Task)

    if status:
        query = query.filter(Task.status == status)

    if manager_id is not None:
        query = query.filter(Task.assigned_to == manager_id)

    query = apply_date_filters(
        query,
        Task.due_date,
        start_date,
        end_date,
    )

    if overdue is not None:
        now = datetime.now(timezone.utc).replace(tzinfo=None)

        if overdue:
            query = query.filter(
                Task.due_date < now,
                Task.status.in_(["pending", "in_progress"]),
            )
        else:
            query = query.filter(
                or_(
                    Task.due_date >= now,
                    Task.due_date.is_(None),
                    Task.status.in_(["completed", "cancelled"]),
                )
            )

    return (
        query
        .order_by(Task.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


def update_task(
    db: Session,
    task_id: int,
    task_data,
):
    task = get_task(db, task_id)

    update_data = task_data.model_dump(exclude_unset=True)

    if "assigned_to" in update_data:
        manager_id = update_data["assigned_to"]

        if manager_id is not None:
            manager = db.query(Manager).filter(
                Manager.id == manager_id
            ).first()

            if not manager:
                raise HTTPException(
                    status_code=404,
                    detail="Manager not found",
                )

            if not manager.is_active:
                raise HTTPException(
                    status_code=400,
                    detail="Cannot assign task to inactive manager",
                )

    for field, value in update_data.items():
        setattr(task, field, value)

    db.commit()
    db.refresh(task)

    return task


def delete_task(db: Session, task_id: int):
    task = get_task(db, task_id)

    db.delete(task)
    db.commit()

    return {"message": "Task deleted successfully"}


def get_lead_analytics(
    db: Session,
    start_date: date | None = None,
    end_date: date | None = None,
):
    leads_query = db.query(Lead)

    leads_query = apply_date_filters(
        leads_query,
        Lead.created_at,
        start_date,
        end_date,
    )

    total_leads = leads_query.count()

    unassigned_leads = (
        leads_query
        .filter(Lead.assigned_to.is_(None))
        .count()
    )

    status_results = (
        leads_query
        .with_entities(
            Lead.status,
            func.count(Lead.id),
        )
        .group_by(Lead.status)
        .all()
    )

    status_counts = {
        status: count
        for status, count in status_results
    }

    statuses = [
        "new",
        "contacted",
        "qualified",
        "proposal",
        "negotiation",
        "won",
        "lost",
    ]

    leads_by_status = [
        {
            "status": status,
            "count": status_counts.get(status, 0),
        }
        for status in statuses
    ]

    manager_join_condition = Lead.assigned_to == Manager.id

    if start_date is not None:
        manager_join_condition &= Lead.created_at >= datetime.combine(
            start_date,
            time.min,
        )

    if end_date is not None:
        manager_join_condition &= Lead.created_at < datetime.combine(
            end_date + timedelta(days=1),
            time.min,
        )

    manager_results = (
        db.query(
            Manager.id,
            Manager.name,
            Manager.is_active,
            func.count(Lead.id),
        )
        .outerjoin(Lead, manager_join_condition)
        .group_by(
            Manager.id,
            Manager.name,
            Manager.is_active,
        )
        .order_by(Manager.id)
        .all()
    )

    leads_by_manager = [
        {
            "manager_id": manager_id,
            "manager_name": manager_name,
            "is_active": is_active,
            "leads_count": leads_count,
        }
        for (
            manager_id,
            manager_name,
            is_active,
            leads_count,
        ) in manager_results
    ]

    return {
        "total_leads": total_leads,
        "unassigned_leads": unassigned_leads,
        "leads_by_status": leads_by_status,
        "leads_by_manager": leads_by_manager,
    }


def get_task_analytics(
    db: Session,
    start_date: date | None = None,
    end_date: date | None = None,
):
    now = datetime.now(timezone.utc).replace(tzinfo=None)

    tasks_query = db.query(Task)

    tasks_query = apply_date_filters(
        tasks_query,
        Task.due_date,
        start_date,
        end_date,
    )

    total_tasks = tasks_query.count()

    status_results = (
        tasks_query
        .with_entities(
            Task.status,
            func.count(Task.id),
        )
        .group_by(Task.status)
        .all()
    )

    status_counts = {
        status: count
        for status, count in status_results
    }

    statuses = [
        "pending",
        "in_progress",
        "completed",
        "cancelled",
    ]

    tasks_by_status = [
        {
            "status": status,
            "count": status_counts.get(status, 0),
        }
        for status in statuses
    ]

    overdue_tasks = (
        tasks_query
        .filter(
            Task.due_date < now,
            Task.status.in_(["pending", "in_progress"]),
        )
        .count()
    )

    unassigned_tasks = (
        tasks_query
        .filter(Task.assigned_to.is_(None))
        .count()
    )

    completed_tasks = (
        tasks_query
        .filter(Task.status == "completed")
        .count()
    )

    return {
        "total_tasks": total_tasks,
        "tasks_by_status": tasks_by_status,
        "overdue_tasks": overdue_tasks,
        "unassigned_tasks": unassigned_tasks,
        "completed_tasks": completed_tasks,
    }


def get_manager_analytics(
    db: Session,
    start_date: date | None = None,
    end_date: date | None = None,
):
    join_condition = Lead.assigned_to == Manager.id

    if start_date is not None:
        join_condition &= Lead.created_at >= datetime.combine(
            start_date,
            time.min,
        )

    if end_date is not None:
        join_condition &= Lead.created_at < datetime.combine(
            end_date + timedelta(days=1),
            time.min,
        )

    results = (
        db.query(
            Manager.id,
            Manager.name,
            Manager.is_active,
            func.count(Lead.id).label("total_leads"),
            func.sum(
                case(
                    (Lead.status == "won", 1),
                    else_=0,
                )
            ).label("won_leads"),
            func.sum(
                case(
                    (Lead.status == "lost", 1),
                    else_=0,
                )
            ).label("lost_leads"),
        )
        .outerjoin(Lead, join_condition)
        .group_by(
            Manager.id,
            Manager.name,
            Manager.is_active,
        )
        .order_by(Manager.id)
        .all()
    )

    managers = []

    for row in results:
        total = row.total_leads
        won = row.won_leads or 0
        lost = row.lost_leads or 0

        conversion_rate = (
            round(won / total * 100, 2)
            if total > 0
            else 0.0
        )

        managers.append({
            "manager_id": row.id,
            "manager_name": row.name,
            "is_active": row.is_active,
            "total_leads": total,
            "won_leads": won,
            "lost_leads": lost,
            "conversion_rate": conversion_rate,
        })

    return {
        "total_managers": len(managers),
        "managers": managers,
    }
