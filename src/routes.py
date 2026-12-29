from datetime import date

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from src import crud
from src.database import get_db
from src.schemas import (
    LeadCreate,
    LeadRead,
    LeadUpdate,
    ManagerCreate,
    ManagerRead,
    ManagerUpdate,
    LeadAssign,
    LeadStatusUpdate,
    ActivityCreate,
    ActivityRead,
    TaskCreate,
    TaskRead,
    TaskUpdate,
    LeadAnalyticsOverview,
    TaskAnalyticsOverview,
    ManagerAnalyticsOverview,
)


router = APIRouter(prefix="/leads", tags=["Leads"])


def validate_date_range(
    start_date: date | None,
    end_date: date | None,
) -> None:
    if start_date and end_date and start_date > end_date:
        raise HTTPException(
            status_code=400,
            detail="start_date cannot be later than end_date",
        )


@router.get(
    "/analytics/overview",
    response_model=LeadAnalyticsOverview,
)
def lead_analytics(
    start_date: date | None = None,
    end_date: date | None = None,
    db: Session = Depends(get_db),
):
    validate_date_range(start_date, end_date)
    return crud.get_lead_analytics(db, start_date, end_date)


@router.get(
    "/analytics/tasks",
    response_model=TaskAnalyticsOverview,
)
def task_analytics(
    start_date: date | None = None,
    end_date: date | None = None,
    db: Session = Depends(get_db),
):
    validate_date_range(start_date, end_date)
    return crud.get_task_analytics(db, start_date, end_date)


@router.get(
    "/analytics/managers",
    response_model=ManagerAnalyticsOverview,
)
def manager_analytics(
    start_date: date | None = None,
    end_date: date | None = None,
    db: Session = Depends(get_db),
):
    validate_date_range(start_date, end_date)
    return crud.get_manager_analytics(db, start_date, end_date)


@router.get("/export/{report_type}")
def export_report(
    report_type: str,
    start_date: date | None = None,
    end_date: date | None = None,
    db: Session = Depends(get_db),
):
    if report_type not in ["leads", "managers", "tasks"]:
        raise HTTPException(
            status_code=400,
            detail="Invalid report type",
        )

    if (
        start_date is not None
        and end_date is not None
        and start_date > end_date
    ):
        raise HTTPException(
            status_code=400,
            detail="start_date cannot be later than end_date",
        )

    from src.excel_export import create_excel_file

    file = create_excel_file(
        db,
        report_type,
        start_date=start_date,
        end_date=end_date,
    )

    filename = f"{report_type}_report.xlsx"

    return StreamingResponse(
        file,
        media_type=(
            "application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet"
        ),
        headers={
            "Content-Disposition": (
                f'attachment; filename="{filename}"'
            )
        },
    )


@router.post("", response_model=LeadRead, status_code=201)
def create_lead(data: LeadCreate, db: Session = Depends(get_db)):
    return crud.create_lead(db, data)


@router.get("", response_model=list[LeadRead])
def get_leads(
    status: Literal[
        "new", "contacted", "qualified",
        "proposal", "negotiation", "won", "lost"
    ] | None = None,
    source: str | None = None,
    search: str | None = None,
    manager_id: int | None = Query(default=None, ge=1),
    start_date: date | None = None,
    end_date: date | None = None,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    validate_date_range(start_date, end_date)

    return crud.list_leads(
        db,
        status=status,
        source=source,
        search=search,
        manager_id=manager_id,
        start_date=start_date,
        end_date=end_date,
        skip=skip,
        limit=limit,
    )


@router.post("/managers", response_model=ManagerRead, status_code=201)
def create_manager(
    manager_data: ManagerCreate,
    db: Session = Depends(get_db),
):
    return crud.create_manager(db, manager_data)


@router.get("/managers", response_model=list[ManagerRead])
def get_managers(db: Session = Depends(get_db)):
    return crud.get_managers(db)


@router.get("/managers/{manager_id}", response_model=ManagerRead)
def get_manager(
    manager_id: int,
    db: Session = Depends(get_db),
):
    manager = crud.get_manager(db, manager_id)

    if not manager:
        raise HTTPException(
            status_code=404,
            detail="Manager not found",
        )

    return manager


@router.put("/managers/{manager_id}", response_model=ManagerRead)
def update_manager(
    manager_id: int,
    manager_data: ManagerUpdate,
    db: Session = Depends(get_db),
):
    return crud.update_manager(db, manager_id, manager_data)


@router.get(
    "/managers/{manager_id}/leads",
    response_model=list[LeadRead],
)
def get_manager_leads(
    manager_id: int,
    db: Session = Depends(get_db),
):
    return crud.get_manager_leads(db, manager_id)


@router.get("/activities/{activity_id}", response_model=ActivityRead)
def get_activity(
    activity_id: int,
    db: Session = Depends(get_db),
):
    return crud.get_activity(db, activity_id)


@router.post("/tasks", response_model=TaskRead, status_code=201)
def create_task(
    task_data: TaskCreate,
    db: Session = Depends(get_db),
):
    return crud.create_task(db, task_data)


@router.get("/tasks", response_model=list[TaskRead])
def get_tasks(
    status: Literal[
        "pending", "in_progress", "completed", "cancelled"
    ] | None = None,
    manager_id: int | None = Query(default=None, ge=1),
    start_date: date | None = None,
    end_date: date | None = None,
    overdue: bool | None = None,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    validate_date_range(start_date, end_date)

    return crud.get_tasks(
        db,
        status=status,
        manager_id=manager_id,
        start_date=start_date,
        end_date=end_date,
        overdue=overdue,
        skip=skip,
        limit=limit,
    )


@router.get("/tasks/{task_id}", response_model=TaskRead)
def get_task(
    task_id: int,
    db: Session = Depends(get_db),
):
    return crud.get_task(db, task_id)


@router.patch("/tasks/{task_id}", response_model=TaskRead)
def update_task(
    task_id: int,
    task_data: TaskUpdate,
    db: Session = Depends(get_db),
):
    return crud.update_task(db, task_id, task_data)


@router.delete("/tasks/{task_id}")
def delete_task(
    task_id: int,
    db: Session = Depends(get_db),
):
    return crud.delete_task(db, task_id)


@router.post(
    "/{lead_id}/activities",
    response_model=ActivityRead,
    status_code=201,
)
def create_activity(
    lead_id: int,
    activity_data: ActivityCreate,
    db: Session = Depends(get_db),
):
    return crud.create_activity(db, lead_id, activity_data)


@router.get(
    "/{lead_id}/activities",
    response_model=list[ActivityRead],
)
def get_lead_activities(
    lead_id: int,
    db: Session = Depends(get_db),
):
    return crud.get_lead_activities(db, lead_id)


@router.get("/{lead_id}", response_model=LeadRead)
def get_lead(lead_id: int, db: Session = Depends(get_db)):
    lead = crud.get_lead(db, lead_id)

    if lead is None:
        raise HTTPException(
            status_code=404,
            detail="Заявка не найдена",
        )

    return lead


@router.put("/{lead_id}", response_model=LeadRead)
def update_lead(
    lead_id: int,
    data: LeadUpdate,
    db: Session = Depends(get_db),
):
    lead = crud.get_lead(db, lead_id)

    if lead is None:
        raise HTTPException(
            status_code=404,
            detail="Заявка не найдена",
        )

    return crud.update_lead(db, lead, data)


@router.delete("/{lead_id}")
def remove_lead(
    lead_id: int,
    db: Session = Depends(get_db),
):
    return crud.delete_lead(db, lead_id)


@router.patch("/{lead_id}/assign", response_model=LeadRead)
def assign_lead(
    lead_id: int,
    assignment: LeadAssign,
    db: Session = Depends(get_db),
):
    return crud.assign_lead(
        db,
        lead_id,
        assignment.manager_id,
    )


@router.patch("/{lead_id}/status", response_model=LeadRead)
def update_lead_status(
    lead_id: int,
    status_data: LeadStatusUpdate,
    db: Session = Depends(get_db),
):
    return crud.update_lead_status(
        db,
        lead_id,
        status_data.status,
    )
