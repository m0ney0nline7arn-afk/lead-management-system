
# Lead Management System

Backend-система для приёма и обработки заявок малого бизнеса.

## Локальный запуск

Требуется Python 3.12.

1. Создать окружение: `py -3.15 -m venv .venv`
2. Активировать: `.\.venv\Scripts\Activate.ps1`
3. Установить зависимости: `python -m pip install -r requirements.txt`
4. Скопировать настройки: `Copy-Item .env.example .env`
5. Запустить: `python -m uvicorn src.main:app --reload`

Swagger: http://127.0.0.1:8000/docs
