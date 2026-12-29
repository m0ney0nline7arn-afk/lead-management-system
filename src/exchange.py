import base64
import binascii
import csv
from io import BytesIO, StringIO
from pathlib import Path

from fastapi import HTTPException
from openpyxl import Workbook, load_workbook
from pydantic import BaseModel

from src.domain import find_contact
from src.models import Lead, Source
from src.workspace import LeadInput, save_lead

IMPORT_FIELDS = ("name", "company", "email", "phone", "service", "source", "message", "deal_value")


class ImportRequest(BaseModel):
    filename: str
    content: str
    mapping: dict[str, str] = {}
    default_source: str = "Другое"
    action: str = "inspect"


def read_rows(filename, content):
    try:
        raw = base64.b64decode(content, validate=True)
        if len(raw) > 5 * 1024 * 1024:
            raise ValueError("Файл больше 5 МБ")
        extension = Path(filename).suffix.lower()
        if extension == ".csv":
            rows = list(csv.reader(StringIO(raw.decode("utf-8-sig"))))
        elif extension == ".xlsx":
            book = load_workbook(BytesIO(raw), read_only=True, data_only=True)
            try:
                rows = list(book.active.values)
            finally:
                book.close()
        else:
            raise ValueError("Поддерживаются CSV и XLSX")
        if not rows or not rows[0]:
            raise ValueError("В файле нет заголовков")
        headers = [str(value or "").strip() for value in rows[0]]
        if not all(headers) or len(set(headers)) != len(headers):
            raise ValueError("Заголовки должны быть заполнены и уникальны")
        return headers, [
            dict(zip(headers, (str(v) if v is not None else "" for v in row)))
            for row in rows[1:] if any(v is not None and str(v).strip() for v in row)
        ]
    except (ValueError, UnicodeError, binascii.Error, OSError, KeyError, IndexError) as exc:
        raise HTTPException(422, f"Не удалось прочитать файл: {exc}") from exc
    except Exception as exc:
        raise HTTPException(422, "Не удалось прочитать таблицу") from exc


def process_import(db, request):
    headers, rows = read_rows(request.filename, request.content)
    if request.action == "inspect":
        return {"headers": headers, "preview": rows[:8], "total": len(rows)}
    if request.action not in ("validate", "commit") or not request.mapping.get("name"):
        raise HTTPException(422, "Сопоставьте поле имени")
    if any(column not in headers for column in request.mapping.values() if column):
        raise HTTPException(422, "Неизвестная колонка")
    sources = {s.name for s in db.query(Source).filter_by(is_active=True)}
    seen_email, seen_phone = set(), set()
    valid, errors = [], []
    for number, row in enumerate(rows, 2):
        values = {field: row.get(column, "").strip() or None
                  for field, column in request.mapping.items() if field in IMPORT_FIELDS and column}
        values["service"] = values.get("service") or "Не указан"
        values["source"] = values.get("source") or request.default_source
        values["deal_value"] = values.get("deal_value") or 0
        try:
            data = LeadInput.model_validate(values)
            if not data.email and not data.phone:
                raise ValueError("Нужен email или телефон")
            if data.source not in sources:
                raise ValueError("Неизвестный или отключённый источник")
            if (data.email and data.email in seen_email) or (data.phone and data.phone in seen_phone) or find_contact(db, data.email, data.phone):
                raise ValueError("Возможный дубликат контакта")
            if data.email:
                seen_email.add(data.email)
            if data.phone:
                seen_phone.add(data.phone)
            valid.append(data)
        except ValueError as exc:
            errors.append({"row": number, "error": str(exc).split("\n")[0]})
    if request.action == "commit":
        for data in valid:
            save_lead(db, data, commit=False)
        db.commit()
    return {"valid": len(valid), "errors": errors, "total": len(rows),
            "imported": len(valid) if request.action == "commit" else 0}


def make_file(rows, columns, format_name):
    if format_name == "csv":
        output = StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(columns.values())
        writer.writerows([row.get(key) for key in columns] for row in rows)
        return output.getvalue().encode("utf-8-sig"), "text/csv; charset=utf-8"
    if format_name != "xlsx":
        raise HTTPException(422, "Неизвестный формат")
    book = Workbook()
    sheet = book.active
    sheet.append(list(columns.values()))
    for row in rows:
        sheet.append([row.get(key) for key in columns])
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    for cell in sheet[1]:
        from openpyxl.styles import Font, PatternFill
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1E293B")
    output = BytesIO()
    book.save(output)
    return output.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
