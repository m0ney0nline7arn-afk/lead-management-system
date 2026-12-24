from sqlalchemy import create_engine, event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.database import Base
from src.models import Lead, Manager, Task


def main() -> None:
    engine = create_engine("sqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, connection_record):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)

    with Session(engine) as db:
        manager = Manager(name="Test Manager", email="manager@example.com")
        lead = Lead(
            name="Test Client",
            service="Repair",
            source="website",
            manager=manager,
        )
        db.add(lead)
        db.commit()

        assert lead.manager.name == "Test Manager"
        assert lead in manager.leads
        print("OK: lead-manager relationship")

        db.add(Task(lead_id=999999, assigned_to=manager.id,
                    due_date=lead.created_at))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            print("OK: nonexistent lead rejected")
        else:
            raise AssertionError("Foreign key check failed")

    engine.dispose()


if __name__ == "__main__":
    main()