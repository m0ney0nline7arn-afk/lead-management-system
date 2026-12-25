from datetime import date, datetime, time, timedelta, timezone
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

from sqlalchemy.orm import Session

from src.models import Lead, Manager, Task


def apply_date_filters(query, column, start_date, end_date):
    """Применяет фильтрацию по датам к SQLAlchemy-запросу."""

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


def style_worksheet(ws):
    """Форматирование листа Excel."""

    header_fill = PatternFill(
        fill_type="solid",
        fgColor="1F4E78",
    )

    for cell in ws[1]:
        cell.font = Font(
            bold=True,
            color="FFFFFF",
        )
        cell.fill = header_fill
        cell.alignment = Alignment(
            horizontal="center",
            vertical="center",
        )

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions

    for row in ws.iter_rows():
        for cell in row:
            if isinstance(cell.value, datetime):
                cell.number_format = "dd.mm.yyyy hh:mm"

    for column in ws.columns:
        max_length = 0

        column_letter = get_column_letter(
            column[0].column
        )

        for cell in column:
            value = str(cell.value or "")
            max_length = max(max_length, len(value))

        ws.column_dimensions[column_letter].width = min(
            max_length + 3,
            40,
        )


def create_excel_file(
    db: Session,
    report_type: str,
    start_date: date | None = None,
    end_date: date | None = None,
):
    """Создаёт Excel-отчёт с необязательной фильтрацией по датам."""

    wb = Workbook()
    ws = wb.active

    if report_type == "leads":
        ws.title = "Leads"

        ws.append([
            "ID",
            "Name",
            "Email",
            "Phone",
            "Service",
            "Source",
            "Status",
            "Manager",
            "Created At",
            "Next Follow Up",
        ])

        query = db.query(Lead)

        query = apply_date_filters(
            query,
            Lead.created_at,
            start_date,
            end_date,
        )

        leads = query.order_by(Lead.id).all()

        for lead in leads:
            manager = (
                db.get(Manager, lead.assigned_to)
                if lead.assigned_to is not None
                else None
            )

            ws.append([
                lead.id,
                lead.name,
                lead.email,
                lead.phone,
                lead.service,
                lead.source,
                lead.status,
                manager.name if manager else None,
                lead.created_at,
                lead.next_follow_up,
            ])

    elif report_type == "managers":
        ws.title = "Managers"

        ws.append([
            "Manager ID",
            "Name",
            "Email",
            "Active",
            "Total Leads",
            "Won Leads",
            "Lost Leads",
            "Conversion Rate (%)",
        ])

        managers = (
            db.query(Manager)
            .order_by(Manager.id)
            .all()
        )

        for manager in managers:
            query = db.query(Lead).filter(
                Lead.assigned_to == manager.id
            )

            query = apply_date_filters(
                query,
                Lead.created_at,
                start_date,
                end_date,
            )

            leads = query.all()

            total = len(leads)

            won = sum(
                1 for lead in leads
                if lead.status == "won"
            )

            lost = sum(
                1 for lead in leads
                if lead.status == "lost"
            )

            conversion = (
                round(won / total * 100, 2)
                if total
                else 0.0
            )

            ws.append([
                manager.id,
                manager.name,
                manager.email,
                manager.is_active,
                total,
                won,
                lost,
                conversion,
            ])

    elif report_type == "tasks":
        ws.title = "Tasks"

        ws.append([
            "Task ID",
            "Lead ID",
            "Lead Name",
            "Title",
            "Description",
            "Manager",
            "Due Date",
            "Status",
            "Overdue",
        ])

        query = db.query(Task)

        query = apply_date_filters(
            query,
            Task.due_date,
            start_date,
            end_date,
        )

        tasks = query.order_by(Task.id).all()

        now = datetime.now(timezone.utc).replace(
            tzinfo=None
        )

        for task in tasks:
            lead = db.get(Lead, task.lead_id)

            manager = (
                db.get(Manager, task.assigned_to)
                if task.assigned_to is not None
                else None
            )

            overdue = (
                task.due_date is not None
                and task.due_date < now
                and task.status in ["pending", "in_progress"]
            )

            ws.append([
                task.id,
                task.lead_id,
                lead.name if lead else None,
                task.title,
                task.description,
                manager.name if manager else None,
                task.due_date,
                task.status,
                overdue,
            ])

    else:
        raise ValueError("Unknown report type")

    style_worksheet(ws)

    output = BytesIO()
    wb.save(output)
    output.seek(0)

    return output