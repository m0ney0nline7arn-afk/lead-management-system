
# Lead Management System

Backend-система для управления клиентскими заявками малого бизнеса. Позволяет регистрировать лиды, назначать ответственных менеджеров, вести задачи и историю взаимодействий, анализировать работу отдела продаж и экспортировать отчёты в Excel.

## Возможности

- **Лиды:** создание, просмотр, обновление и удаление; поиск, фильтрация и пагинация; изменение статуса и назначение менеджера; валидация и нормализация контактных данных.
- **Менеджеры:** создание, просмотр и обновление профилей; просмотр закреплённых лидов.
- **Задачи:** создание, просмотр, обновление и удаление; привязка к лидам.
- **Активности:** запись взаимодействий с клиентами и просмотр истории.
- **Аналитика:** общая статистика по лидам, аналитика задач и эффективности менеджеров.
- **Экспорт:** отчёты по лидам, менеджерам и задачам в формате Excel.

## Скриншоты

### Swagger UI

![Маршруты API в Swagger UI](screenshots/01_swagger.png)

### Список лидов

![Список лидов — часть 1](screenshots/02_leads_a.png)

![Список лидов — часть 2](screenshots/02_leads_b.png)

## Технологический стек

- Python 3.15.2
- FastAPI, Uvicorn
- SQLAlchemy 2, SQLite
- Pydantic v2
- OpenPyXL
- Pytest, HTTPX

## Структура проекта

```text
04_lead_management_system/
├── src/
│   ├── __init__.py
│   ├── config.py
│   ├── crud.py
│   ├── database.py
│   ├── excel_export.py
│   ├── logging_config.py
│   ├── main.py
│   ├── models.py
│   ├── routes.py
│   ├── schemas.py
│   └── validators.py
├── tests/
│   ├── conftest.py
│   └── test_api.py
├── screenshots/
│   ├── 01_swagger.png
│   ├── 02_leads_a.png
│   └── 02_leads_b.png
├── .env.example
├── .gitignore
├── migrate_tasks.py
├── README.md
├── requirements.txt
└── requirements-dev.txt
```

## Установка и запуск

Инструкция для Windows 11 и PowerShell. Проект проверен на Python 3.15.2.

1. Клонируйте репозиторий.

   ```powershell
   git clone https://github.com/m0ney0nline7arn-afk/lead-management-system.git
   cd lead_management_system
   ```
2. Создайте и активируйте виртуальное окружение.

   ```powershell
   py -3.15 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
3. Установите зависимости.

   ```powershell
   python -m pip install -r requirements.txt
   ```
4. Создайте файл конфигурации.

   ```powershell
   Copy-Item .env.example .env
   ```
5. Запустите сервер.

   ```powershell
   python -m uvicorn src.main:app --reload
   ```

После запуска доступны:

- [API](http://127.0.0.1:8000)
- [Swagger UI](http://127.0.0.1:8000/docs)
- [ReDoc](http://127.0.0.1:8000/redoc)
- [Health check](http://127.0.0.1:8000/health)

## Конфигурация

Настройки приложения хранятся в файле `.env`. Пример:

```env
APP_NAME=Lead Management System
APP_VERSION=0.1.0
LOG_LEVEL=INFO
```

Файл `.env` не должен попадать в репозиторий. Для настройки окружения используйте `.env.example`.

## API

Основные бизнес-маршруты находятся под префиксом `/leads`.

### Лиды

| Метод | Endpoint                    | Назначение                    |
| ---------- | --------------------------- | --------------------------------------- |
| POST       | `/leads`                  | Создание лида               |
| GET        | `/leads`                  | Список лидов                 |
| GET        | `/leads/{lead_id}`        | Получение лида             |
| PUT        | `/leads/{lead_id}`        | Обновление лида           |
| DELETE     | `/leads/{lead_id}`        | Удаление лида               |
| PATCH      | `/leads/{lead_id}/assign` | Назначение менеджера |
| PATCH      | `/leads/{lead_id}/status` | Изменение статуса       |

### Менеджеры

| Метод | Endpoint                               | Назначение                    |
| ---------- | -------------------------------------- | --------------------------------------- |
| POST       | `/leads/managers`                    | Создание менеджера     |
| GET        | `/leads/managers`                    | Список менеджеров       |
| GET        | `/leads/managers/{manager_id}`       | Получение менеджера   |
| PUT        | `/leads/managers/{manager_id}`       | Обновление менеджера |
| GET        | `/leads/managers/{manager_id}/leads` | Лиды менеджера             |

### Задачи

| Метод | Endpoint                   | Назначение              |
| ---------- | -------------------------- | --------------------------------- |
| POST       | `/leads/tasks`           | Создание задачи     |
| GET        | `/leads/tasks`           | Список задач           |
| GET        | `/leads/tasks/{task_id}` | Получение задачи   |
| PATCH      | `/leads/tasks/{task_id}` | Обновление задачи |
| DELETE     | `/leads/tasks/{task_id}` | Удаление задачи     |

### Активности

| Метод | Endpoint                            | Назначение                        |
| ---------- | ----------------------------------- | ------------------------------------------- |
| POST       | `/leads/{lead_id}/activities`     | Создание активности       |
| GET        | `/leads/{lead_id}/activities`     | История взаимодействий |
| GET        | `/leads/activities/{activity_id}` | Получение активности     |

### Аналитика

| Метод | Endpoint                      | Назначение                    |
| ---------- | ----------------------------- | --------------------------------------- |
| GET        | `/leads/analytics/overview` | Общая аналитика           |
| GET        | `/leads/analytics/tasks`    | Аналитика задач           |
| GET        | `/leads/analytics/managers` | Аналитика менеджеров |

### Экспорт

| Метод | Endpoint                        | Назначение                 |
| ---------- | ------------------------------- | ------------------------------------ |
| GET        | `/leads/export/{report_type}` | Экспорт отчёта в Excel |

Поддерживаемые типы отчётов: `leads`, `managers`, `tasks`.

Полные схемы запросов и ответов доступны в Swagger UI.

## База данных

Приложение использует SQLite и SQLAlchemy ORM.

Основные сущности:

- `Lead` — клиентская заявка.
- `Manager` — ответственный менеджер.
- `Task` — задача, связанная с лидом.
- `Activity` — запись в истории взаимодействий с клиентом.

Таблицы создаются при запуске приложения. Локальная база данных не хранится в репозитории.

## Тестирование

Установите зависимости для разработки и запустите тесты:

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest -v
```

Тесты используют Pytest и HTTPX для проверки API.

## Назначение проекта

Проект демонстрирует автоматизацию обработки клиентских заявок: от регистрации лида и назначения менеджера до ведения задач, анализа работы и формирования отчётов.
