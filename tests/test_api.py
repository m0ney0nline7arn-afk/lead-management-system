from datetime import datetime, timedelta, timezone

import pytest

from src.models import Lead, Manager, Task


@pytest.fixture
def seed_data(db):
    managers = [
        Manager(name="Manager A", email="a@example.com"),
        Manager(name="Manager B", email="b@example.com"),
        Manager(name="Manager C", email="c@example.com"),
    ]
    db.add_all(managers)
    db.flush()

    leads = [
        Lead(
            name="Lead A",
            email="lead-a@example.com",
            service="Automation",
            source="website",
            status="new",
            assigned_to=managers[0].id,
            created_at=datetime(2026, 12, 1, 0, 0),
        ),
        Lead(
            name="Lead B",
            email="lead-b@example.com",
            service="Automation",
            source="website",
            status="won",
            assigned_to=managers[0].id,
            created_at=datetime(2026, 12, 31, 23, 59, 59),
        ),
        Lead(
            name="Lead C",
            email="lead-c@example.com",
            service="Analytics",
            source="telegram",
            status="lost",
            assigned_to=managers[1].id,
            created_at=datetime(2026, 11, 30, 23, 59, 59),
        ),
        Lead(
            name="Lead D",
            email="lead-d@example.com",
            service="Analytics",
            source="telegram",
            status="new",
            assigned_to=None,
            created_at=datetime(2027, 1, 1, 0, 0),
        ),
    ]
    db.add_all(leads)
    db.flush()

    now = datetime.now(timezone.utc).replace(tzinfo=None)

    db.add_all([
        Task(
            lead_id=leads[0].id,
            assigned_to=managers[0].id,
            title="Overdue task",
            status="pending",
            due_date=now - timedelta(days=2),
        ),
        Task(
            lead_id=leads[0].id,
            title="Completed task",
            status="completed",
            due_date=now - timedelta(days=1),
        ),
        Task(
            lead_id=leads[1].id,
            title="Future task",
            status="in_progress",
            due_date=now + timedelta(days=2),
        ),
        Task(
            lead_id=leads[2].id,
            title="No deadline",
            status="pending",
            due_date=None,
        ),
    ])
    db.commit()

    return {
        "manager_id": managers[0].id,
        "empty_manager_id": managers[2].id,
        "lead_id": leads[0].id,
    }

def test_empty_leads(client):
    response = client.get("/leads")

    assert response.status_code == 200
    assert response.json() == []


def test_empty_lead_analytics(client):
    response = client.get("/leads/analytics/overview")

    assert response.status_code == 200
    assert response.json()["total_leads"] == 0
    assert response.json()["unassigned_leads"] == 0


def test_empty_task_analytics(client):
    response = client.get("/leads/analytics/tasks")

    assert response.status_code == 200
    assert response.json()["total_tasks"] == 0
    assert response.json()["overdue_tasks"] == 0


def test_invalid_date_range(client):
    response = client.get(
        "/leads",
        params={
            "start_date": "2026-12-31",
            "end_date": "2026-12-01",
        },
    )

    assert response.status_code == 400


def test_invalid_lead_status(client):
    response = client.get(
        "/leads",
        params={"status": "unknown"},
    )

    assert response.status_code == 422


def test_invalid_pagination(client):
    response = client.get(
        "/leads",
        params={"limit": 0},
    )

    assert response.status_code == 422


def test_tasks_route(client):
    response = client.get(
        "/leads/tasks",
        params={"overdue": True},
    )

    assert response.status_code == 200
    assert response.json() == []


def test_lead_filters(client, seed_data):
    response = client.get("/leads", params={
        "manager_id": seed_data["manager_id"],
        "status": "new",
        "source": "website",
        "start_date": "2026-12-01",
        "end_date": "2026-12-31",
    })

    assert response.status_code == 200
    assert [lead["name"] for lead in response.json()] == ["Lead A"]


def test_lead_pagination(client, seed_data):
    first = client.get("/leads", params={"skip": 0, "limit": 2})
    second = client.get("/leads", params={"skip": 2, "limit": 2})
    full = client.get("/leads")

    assert first.status_code == second.status_code == full.status_code == 200

    first_ids = [lead["id"] for lead in first.json()]
    second_ids = [lead["id"] for lead in second.json()]
    all_ids = [lead["id"] for lead in full.json()]

    assert len(first_ids) == len(second_ids) == 2
    assert first_ids + second_ids == all_ids
    assert len(set(all_ids)) == 4


def test_overdue_tasks(client, seed_data):
    response = client.get("/leads/tasks", params={"overdue": True})

    assert response.status_code == 200
    assert [task["title"] for task in response.json()] == ["Overdue task"]

    response = client.get("/leads/tasks", params={"overdue": False})

    assert response.status_code == 200
    assert len(response.json()) == 3

def test_lead_analytics_period(client, seed_data):
    response = client.get("/leads/analytics/overview", params={
        "start_date": "2026-12-01",
        "end_date": "2026-12-31",
    })

    assert response.status_code == 200
    data = response.json()

    assert data["total_leads"] == 2
    assert data["unassigned_leads"] == 0

    counts = {
        row["status"]: row["count"]
        for row in data["leads_by_status"]
    }
    assert counts.get("new", 0) == 1
    assert counts.get("won", 0) == 1
    assert sum(counts.values()) == 2


def test_manager_analytics_period(client, seed_data):
    response = client.get("/leads/analytics/managers", params={
        "start_date": "2026-12-01",
        "end_date": "2026-12-31",
    })

    assert response.status_code == 200
    data = response.json()
    managers = {row["manager_id"]: row for row in data["managers"]}

    assert data["total_managers"] == 3

    manager = managers[seed_data["manager_id"]]
    assert manager["total_leads"] == 2
    assert manager["won_leads"] == 1
    assert manager["lost_leads"] == 0

    empty_manager = managers[seed_data["empty_manager_id"]]
    assert empty_manager["total_leads"] == 0


def test_task_analytics(client, seed_data):
    response = client.get("/leads/analytics/tasks")

    assert response.status_code == 200
    data = response.json()

    assert data["total_tasks"] == 4
    assert data["overdue_tasks"] == 1
    assert data["completed_tasks"] == 1
    assert data["unassigned_tasks"] == 3

def test_create_manager(client):
    response = client.post("/leads/managers", json={
        "name": "Test Manager",
        "email": "manager@example.com",
    })

    assert response.status_code == 201
    data = response.json()

    assert data["name"] == "Test Manager"
    assert data["email"] == "manager@example.com"
    assert data["is_active"] is True


def test_duplicate_manager(client):
    payload = {
        "name": "Manager",
        "email": "manager@example.com",
    }

    first = client.post("/leads/managers", json=payload)
    second = client.post("/leads/managers", json=payload)

    assert first.status_code == 201
    assert second.status_code == 409


def test_create_lead(client):
    response = client.post("/leads", json={
        "name": "Test Client",
        "email": "client@example.com",
        "service": "Business automation",
        "source": "website",
        "message": "Need CRM automation",
    })

    assert response.status_code == 201

    data = response.json()

    assert data["name"] == "Test Client"
    assert data["status"] == "new"
    assert data["assigned_to"] is None


def test_duplicate_lead(client):
    payload = {
        "name": "Client",
        "email": "client@example.com",
        "service": "Automation",
        "source": "website",
    }

    first = client.post("/leads", json=payload)
    second = client.post("/leads", json=payload)

    assert first.status_code == 201
    assert second.status_code == 409

def test_assign_lead(client):
    manager = client.post("/leads/managers", json={
        "name": "Manager",
        "email": "manager@example.com",
    }).json()

    lead = client.post("/leads", json={
        "name": "Client",
        "email": "client@example.com",
        "service": "Automation",
        "source": "website",
    }).json()

    response = client.patch(
        f"/leads/{lead['id']}/assign",
        json={"manager_id": manager["id"]},
    )

    assert response.status_code == 200
    assert response.json()["assigned_to"] == manager["id"]


def test_update_lead_status(client):
    lead = client.post("/leads", json={
        "name": "Client",
        "email": "client@example.com",
        "service": "Automation",
        "source": "website",
    }).json()

    response = client.patch(
        f"/leads/{lead['id']}/status",
        json={"status": "qualified"},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "qualified"


def test_assign_lead_to_inactive_manager(client):
    manager = client.post("/leads/managers", json={
        "name": "Inactive Manager",
        "email": "inactive@example.com",
    }).json()

    update_response = client.put(
        f"/leads/managers/{manager['id']}",
        json={"is_active": False},
    )
    assert update_response.status_code == 200
    assert update_response.json()["is_active"] is False

    lead = client.post("/leads", json={
        "name": "Client",
        "email": "client@example.com",
        "service": "Automation",
        "source": "website",
    }).json()

    response = client.patch(
        f"/leads/{lead['id']}/assign",
        json={"manager_id": manager["id"]},
    )

    assert response.status_code == 400

def test_create_task(client):
    lead = client.post("/leads", json={
        "name": "Client",
        "email": "client@example.com",
        "service": "Automation",
        "source": "website",
    }).json()

    response = client.post("/leads/tasks", json={
        "lead_id": lead["id"],
        "title": "Call client",
        "description": "Discuss requirements",
    })

    assert response.status_code == 201

    data = response.json()

    assert data["lead_id"] == lead["id"]
    assert data["title"] == "Call client"
    assert data["status"] == "pending"


def test_create_activity(client):
    lead = client.post("/leads", json={
        "name": "Client",
        "email": "client@example.com",
        "service": "Automation",
        "source": "website",
    }).json()

    response = client.post(
        f"/leads/{lead['id']}/activities",
        json={
            "activity_type": "call",
            "description": "Discussed project requirements",
        },
    )

    assert response.status_code == 201

    data = response.json()

    assert data["lead_id"] == lead["id"]
    assert data["activity_type"] == "call"

def test_create_task_for_missing_lead(client):
    response = client.post("/leads/tasks", json={
        "lead_id": 9999,
        "title": "Call client",
    })

    assert response.status_code == 404


def test_lead_activity_history(client):
    lead = client.post("/leads", json={
        "name": "Client",
        "email": "client@example.com",
        "service": "Automation",
        "source": "website",
    }).json()

    response = client.get(f"/leads/{lead['id']}/activities")

    assert response.status_code == 200

    activities = response.json()

    assert len(activities) == 1
    assert activities[0]["activity_type"] == "created"


def test_update_lead(client):
    lead = client.post("/leads", json={
        "name": "Old Name",
        "email": "old@example.com",
        "phone": "+998901111111",
        "service": "Automation",
        "source": "website",
    }).json()

    response = client.put(f"/leads/{lead['id']}", json={
        "name": "New Name",
        "email": "new@example.com",
        "phone": "+998902222222",
        "service": "Analytics",
        "source": "telegram",
    })

    assert response.status_code == 200
    assert response.json()["name"] == "New Name"
    assert response.json()["email"] == "new@example.com"
    assert response.json()["service"] == "Analytics"


def test_update_lead_duplicate_email(client):
    lead_a = client.post("/leads", json={
        "name": "Client A",
        "email": "a@example.com",
        "phone": "+998901111111",
        "service": "Automation",
        "source": "website",
    }).json()

    lead_b = client.post("/leads", json={
        "name": "Client B",
        "email": "b@example.com",
        "phone": "+998902222222",
        "service": "Automation",
        "source": "website",
    }).json()

    response = client.put(f"/leads/{lead_a['id']}", json={
        "name": "Client A",
        "email": "b@example.com",
        "phone": "+998901111111",
        "service": "Automation",
        "source": "website",
    })

    assert response.status_code == 409


def test_update_lead_duplicate_phone(client):
    lead_a = client.post("/leads", json={
        "name": "Client A",
        "email": "a@example.com",
        "phone": "+998901111111",
        "service": "Automation",
        "source": "website",
    }).json()

    lead_b = client.post("/leads", json={
        "name": "Client B",
        "email": "b@example.com",
        "phone": "+998902222222",
        "service": "Automation",
        "source": "website",
    }).json()

    response = client.put(f"/leads/{lead_a['id']}", json={
        "name": "Client A",
        "email": "a@example.com",
        "phone": "+998902222222",
        "service": "Automation",
        "source": "website",
    })

    assert response.status_code == 409


def test_delete_lead(client):
    lead = client.post("/leads", json={
        "name": "Client",
        "email": "client@example.com",
        "service": "Automation",
        "source": "website",
    }).json()

    response = client.delete(f"/leads/{lead['id']}")

    assert response.status_code == 200

    get_response = client.get(f"/leads/{lead['id']}")
    assert get_response.status_code == 404


def test_delete_missing_lead(client):
    response = client.delete("/leads/9999")

    assert response.status_code == 404


def test_update_lead_with_own_contacts(client):
    lead = client.post("/leads", json={
        "name": "Client",
        "email": "client@example.com",
        "phone": "+998901111111",
        "service": "Automation",
        "source": "website",
    }).json()

    response = client.put(f"/leads/{lead['id']}", json={
        "name": "Updated Client",
        "email": "client@example.com",
        "phone": "+998901111111",
        "service": "Analytics",
        "source": "telegram",
    })

    assert response.status_code == 200
    assert response.json()["name"] == "Updated Client"


def test_update_lead_creates_activity(client):
    lead = client.post("/leads", json={
        "name": "Client",
        "email": "client@example.com",
        "service": "Automation",
        "source": "website",
    }).json()

    client.put(f"/leads/{lead['id']}", json={
        "name": "Updated Client",
        "email": "client@example.com",
        "service": "Analytics",
        "source": "telegram",
    })

    response = client.get(f"/leads/{lead['id']}/activities")

    assert response.status_code == 200

    activities = response.json()
    assert len(activities) == 2
    assert any(
        activity["activity_type"] == "updated"
        for activity in activities
    )


def test_update_manager(client):
    manager = client.post("/leads/managers", json={
        "name": "Old Manager",
        "email": "manager@example.com",
    }).json()

    response = client.put(
        f"/leads/managers/{manager['id']}",
        json={
            "name": "New Manager",
            "email": "manager@example.com",
        },
    )

    assert response.status_code == 200
    assert response.json()["name"] == "New Manager"


def test_assign_and_unassign_lead(client):
    manager = client.post("/leads/managers", json={
        "name": "Manager",
        "email": "manager@example.com",
    }).json()

    lead = client.post("/leads", json={
        "name": "Client",
        "email": "client@example.com",
        "service": "Automation",
        "source": "website",
    }).json()

    assign_response = client.patch(
        f"/leads/{lead['id']}/assign",
        json={"manager_id": manager["id"]},
    )

    assert assign_response.status_code == 200
    assert assign_response.json()["assigned_to"] == manager["id"]

    unassign_response = client.patch(
        f"/leads/{lead['id']}/assign",
        json={"manager_id": None},
    )

    assert unassign_response.status_code == 200
    assert unassign_response.json()["assigned_to"] is None


def test_update_task(client):
    lead = client.post("/leads", json={
        "name": "Client",
        "email": "client@example.com",
        "service": "Automation",
        "source": "website",
    }).json()

    task = client.post("/leads/tasks", json={
        "lead_id": lead["id"],
        "title": "Initial task",
        "description": "Initial description",
    }).json()

    response = client.patch(
        f"/leads/tasks/{task['id']}",
        json={
            "title": "Updated task",
            "status": "in_progress",
        },
    )

    assert response.status_code == 200
    assert response.json()["title"] == "Updated task"
    assert response.json()["status"] == "in_progress"


def test_update_task_assign_to_inactive_manager(client):
    manager = client.post("/leads/managers", json={
        "name": "Manager",
        "email": "manager@example.com",
    }).json()

    client.put(
        f"/leads/managers/{manager['id']}",
        json={"is_active": False},
    )

    lead = client.post("/leads", json={
        "name": "Client",
        "email": "client@example.com",
        "service": "Automation",
        "source": "website",
    }).json()

    task = client.post("/leads/tasks", json={
        "lead_id": lead["id"],
        "title": "Task",
    }).json()

    response = client.patch(
        f"/leads/tasks/{task['id']}",
        json={"assigned_to": manager["id"]},
    )

    assert response.status_code == 400


def test_delete_task(client):
    lead = client.post("/leads", json={
        "name": "Client",
        "email": "client@example.com",
        "service": "Automation",
        "source": "website",
    }).json()

    task = client.post("/leads/tasks", json={
        "lead_id": lead["id"],
        "title": "Task",
    }).json()

    response = client.delete(f"/leads/tasks/{task['id']}")

    assert response.status_code == 200

    get_response = client.get(f"/leads/tasks/{task['id']}")
    assert get_response.status_code == 404


def test_update_missing_task(client):
    response = client.patch(
        "/leads/tasks/9999",
        json={"title": "Updated task"},
    )

    assert response.status_code == 404

def test_create_lead_without_contacts(client):
    response = client.post("/leads", json={
        "name": "Test Lead",
        "service": "Automation",
        "source": "website",
    })

    assert response.status_code == 422


def test_create_lead_with_invalid_email(client):
    response = client.post("/leads", json={
        "name": "Test Lead",
        "email": "not-an-email",
        "service": "Automation",
        "source": "website",
    })

    assert response.status_code == 422


def test_create_activity_with_invalid_type(client, seed_data):
    response = client.post(
        f"/leads/{seed_data['lead_id']}/activities",
        json={
            "activity_type": "invalid_type",
            "description": "Test activity",
        },
    )

    assert response.status_code == 422


def test_update_task_with_invalid_status(client, seed_data):
    response = client.post("/leads/tasks", json={
        "lead_id": seed_data["lead_id"],
        "title": "Test task",
    })

    task_id = response.json()["id"]

    response = client.patch(
        f"/leads/tasks/{task_id}",
        json={"status": "invalid_status"},
    )

    assert response.status_code == 422

def test_get_missing_lead(client):
    response = client.get("/leads/9999")

    assert response.status_code == 404


def test_get_missing_manager(client):
    response = client.get("/leads/managers/9999")

    assert response.status_code == 404


def test_create_activity_for_missing_lead(client):
    response = client.post("/leads/9999/activities", json={
        "activity_type": "note",
        "description": "Test activity",
    })

    assert response.status_code == 404


def test_create_task_for_missing_manager(client, seed_data):
    response = client.post("/leads/tasks", json={
        "lead_id": seed_data["lead_id"],
        "assigned_to": 9999,
        "title": "Test task",
    })

    assert response.status_code == 404

def test_delete_lead_cascades_activities_and_tasks(client, db, seed_data):
    from src.models import Activity, Task

    lead_id = seed_data["lead_id"]

    db.add(Activity(
        lead_id=lead_id,
        activity_type="note",
        description="Test activity",
    ))
    db.commit()

    assert db.query(Activity).filter(
        Activity.lead_id == lead_id
    ).count() > 0

    assert db.query(Task).filter(
        Task.lead_id == lead_id
    ).count() > 0

    response = client.delete(f"/leads/{lead_id}")

    assert response.status_code == 200

    assert db.query(Activity).filter(
        Activity.lead_id == lead_id
    ).count() == 0

    assert db.query(Task).filter(
        Task.lead_id == lead_id
    ).count() == 0


def test_delete_manager_unassigns_leads(db, seed_data):
    from src.models import Lead, Manager

    manager_id = seed_data["manager_id"]

    assigned_leads_before = db.query(Lead).filter(
        Lead.assigned_to == manager_id
    ).count()

    assert assigned_leads_before > 0

    manager = db.query(Manager).filter(
        Manager.id == manager_id
    ).first()

    db.delete(manager)
    db.commit()

    remaining_manager = db.query(Manager).filter(
        Manager.id == manager_id
    ).first()

    assert remaining_manager is None

    assigned_leads_after = db.query(Lead).filter(
        Lead.assigned_to == manager_id
    ).count()

    assert assigned_leads_after == 0


def test_foreign_key_rejects_missing_lead(db):
    from sqlalchemy.exc import IntegrityError
    from src.models import Activity

    db.add(Activity(
        lead_id=9999,
        activity_type="note",
        description="Invalid activity",
    ))

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


def test_foreign_key_rejects_missing_manager(db):
    from sqlalchemy.exc import IntegrityError
    from src.models import Task

    db.add(Task(
        lead_id=9999,
        assigned_to=9999,
        title="Invalid task",
    ))

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()

def test_delete_manager_unassigns_tasks(db, seed_data):
    from src.models import Manager, Task

    manager_id = seed_data["manager_id"]

    tasks_before = db.query(Task).filter(
        Task.assigned_to == manager_id
    ).count()

    assert tasks_before > 0

    manager = db.query(Manager).filter(
        Manager.id == manager_id
    ).first()

    db.delete(manager)
    db.commit()

    remaining_tasks = db.query(Task).filter(
        Task.assigned_to == manager_id
    ).count()

    assert remaining_tasks == 0

def test_delete_lead_preserves_manager(db, seed_data):
    from src.models import Lead, Manager

    lead_id = seed_data["lead_id"]
    manager_id = seed_data["manager_id"]

    lead = db.query(Lead).filter(
        Lead.id == lead_id
    ).first()

    db.delete(lead)
    db.commit()

    manager = db.query(Manager).filter(
        Manager.id == manager_id
    ).first()

    assert manager is not None

def test_delete_lead_preserves_other_leads(db, seed_data):
    from src.models import Lead

    lead_id = seed_data["lead_id"]

    other_leads_before = db.query(Lead).filter(
        Lead.id != lead_id
    ).count()

    lead = db.query(Lead).filter(
        Lead.id == lead_id
    ).first()

    db.delete(lead)
    db.commit()

    other_leads_after = db.query(Lead).filter(
        Lead.id != lead_id
    ).count()

    assert other_leads_after == other_leads_before

def test_sqlite_foreign_keys_enabled(db):
    result = db.execute(
        __import__("sqlalchemy").text("PRAGMA foreign_keys")
    ).scalar()

    assert result == 1

