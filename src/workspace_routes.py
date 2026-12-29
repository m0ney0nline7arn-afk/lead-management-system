from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from src import workspace as ws
from src.database import get_db
from src.domain import STAGES
from src.exchange import ImportRequest, make_file, process_import
from src.models import Contact, Lead, Manager, Source, StatusHistory, Task

router = APIRouter(prefix="/workspace/api", tags=["Рабочее место"])


@router.get("/data")
def data(db: Session = Depends(get_db)):
    return ws.snapshot(db)


@router.post("/leads")
def create_lead(data: ws.LeadInput, db: Session = Depends(get_db)):
    return ws.save_lead(db, data)


@router.put("/leads/{key}")
def update_lead(key: int, data: ws.LeadInput, db: Session = Depends(get_db)):
    return ws.save_lead(db, data, key)


@router.patch("/leads/{key}/stage")
def stage(key: int, data: ws.StageInput, db: Session = Depends(get_db)):
    return ws.change_stage(db, key, data)


@router.delete("/leads/{key}")
def delete_lead(key: int, db: Session = Depends(get_db)):
    return ws.remove(db, Lead, key)


@router.post("/contacts")
def create_contact(data: ws.ContactInput, db: Session = Depends(get_db)):
    return ws.save_contact(db, data)


@router.put("/contacts/{key}")
def update_contact(key: int, data: ws.ContactInput, db: Session = Depends(get_db)):
    return ws.save_contact(db, data, key)


@router.post("/managers")
def create_manager(data: ws.ManagerInput, db: Session = Depends(get_db)):
    return ws.save_manager(db, data)


@router.put("/managers/{key}")
def update_manager(key: int, data: ws.ManagerInput, db: Session = Depends(get_db)):
    return ws.save_manager(db, data, key)


@router.post("/sources")
def create_source(data: ws.SourceInput, db: Session = Depends(get_db)):
    return ws.save_source(db, data)


@router.put("/sources/{key}")
def update_source(key: int, data: ws.SourceInput, db: Session = Depends(get_db)):
    return ws.save_source(db, data, key)


@router.post("/tasks")
def create_task(data: ws.TaskInput, db: Session = Depends(get_db)):
    return ws.save_task(db, data)


@router.put("/tasks/{key}")
def update_task(key: int, data: ws.TaskInput, db: Session = Depends(get_db)):
    return ws.save_task(db, data, key)


@router.delete("/tasks/{key}")
def delete_task(key: int, db: Session = Depends(get_db)):
    return ws.remove(db, Task, key)


@router.post("/interactions")
def interaction(data: ws.InteractionInput, db: Session = Depends(get_db)):
    return ws.add_interaction(db, data)


@router.post("/import")
def import_data(data: ImportRequest, db: Session = Depends(get_db)):
    return process_import(db, data)


def filtered_analytics(db, start, end, manager, source, status):
    if start and end and start > end:
        raise HTTPException(422, "Начало периода позже окончания")
    leads = db.query(Lead).all()
    leads = [l for l in leads if
             (not start or l.created_at.date() >= start) and
             (not end or l.created_at.date() <= end) and
             (manager is None or l.assigned_to == manager) and
             (not source or l.source == source) and (not status or l.status == status)]
    ids = {l.id for l in leads}
    tasks = [t for t in db.query(Task).all() if t.lead_id in ids]
    history = [h for h in db.query(StatusHistory).all() if h.lead_id in ids]
    return ws.analytics(leads, tasks, history)


@router.get("/analytics")
def analytics(start: date | None = None, end: date | None = None,
              manager: int | None = None, source: str | None = None,
              status: str | None = None, db: Session = Depends(get_db)):
    return filtered_analytics(db, start, end, manager, source, status)


COLUMNS = {
    "leads": {"id": "ID", "name": "Имя", "company": "Компания", "email": "Email",
              "phone": "Телефон", "service": "Услуга", "source": "Источник",
              "status": "Этап", "priority": "Приоритет", "assigned_to": "ID менеджера",
              "deal_value": "Сумма", "probability": "Вероятность", "created_at": "Создан",
              "next_follow_up": "Следующий контакт", "loss_reason": "Причина потери",
              "message": "Запрос", "notes": "Заметки"},
    "contacts": {"id": "ID", "name": "Имя", "company": "Компания", "email": "Email", "phone": "Телефон"},
    "tasks": {"id": "ID", "title": "Название", "lead_id": "ID лида", "assigned_to": "ID менеджера",
              "due_date": "Срок", "status": "Статус", "priority": "Приоритет",
              "task_type": "Тип", "description": "Описание"},
    "report": {"group": "Группа", "name": "Название", "total": "Лиды", "won": "Выиграно",
               "lost": "Проиграно", "revenue": "Выручка", "potential": "Потенциал"},
    "template": {"name": "name", "company": "company", "email": "email", "phone": "phone",
                 "service": "service", "source": "source", "message": "message", "deal_value": "deal_value"},
}


class ExportRequest(BaseModel):
    resource: str
    format: str
    ids: list[int] | None = None
    start: date | None = None
    end: date | None = None
    manager: int | None = None
    source: str | None = None
    status: str | None = None


class BulkStageInput(ws.StageInput):
    ids: list[int]


@router.patch("/bulk-stage")
def bulk_stage(data: BulkStageInput, db: Session = Depends(get_db)):
    ws.check_stage(data.status, data.loss_reason)
    items = [ws.require(db, Lead, key) for key in set(data.ids)]
    for item in items:
        if item.status != data.status:
            from src.domain import record_stage
            record_stage(db, item, item.status, data.status)
            item.status = data.status
        item.loss_reason = data.loss_reason if data.status == "lost" else None
    db.commit()
    return {"updated": len(items)}


@router.post("/export")
def export(data: ExportRequest, db: Session = Depends(get_db)):
    if data.resource not in COLUMNS:
        raise HTTPException(422, "Неизвестный отчёт")
    if data.resource == "template":
        rows = []
    elif data.resource == "report":
        result = filtered_analytics(db, data.start, data.end, data.manager, data.source, data.status)
        rows = [{"group": "Источник", "name": key, **value} for key, value in result["sources"].items()]
        rows += [{"group": "Менеджер", "name": (db.get(Manager, key).name if key is not None else "Не назначен"),
                  **value} for key, value in result["managers"].items()]
        rows += [{"group": "Этап", "name": stage, "total": result["reached"][stage]} for stage in STAGES]
    else:
        model = {"leads": Lead, "contacts": Contact, "tasks": Task}[data.resource]
        query = db.query(model)
        if data.ids is not None:
            query = query.filter(model.id.in_(data.ids))
        rows = [ws.serialize(item) for item in query.order_by(model.id)]
    content, media = make_file(rows, COLUMNS[data.resource], data.format)
    return Response(content, media_type=media,
                    headers={"Content-Disposition": f'attachment; filename="{data.resource}.{data.format}"'})
