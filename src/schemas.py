from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator, EmailStr

from src.validators import normalize_email, normalize_phone

from typing import Literal

class LeadCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=40)
    service: str = Field(min_length=1, max_length=150)
    message: str | None = None
    source: str = Field(min_length=1, max_length=50)
    
    @model_validator(mode="after")
    def normalize_contacts(self):
        self.email = normalize_email(self.email)
        self.phone = normalize_phone(self.phone)
        return self
    
    @model_validator(mode="after")
    def require_contact(self):
        if not self.email and not self.phone:
            raise ValueError("Укажите email или телефон")
        return self


class LeadUpdate(LeadCreate):
    pass


class LeadRead(LeadCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: str
    assigned_to: int | None
    created_at: datetime
    next_follow_up: datetime | None


class ManagerCreate(BaseModel):
    name: str
    email: EmailStr


class ManagerRead(BaseModel):
    id: int
    name: str
    email: str
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


class ManagerUpdate(BaseModel):
    name: str | None = None
    email: EmailStr | None = None
    is_active: bool | None = None


class LeadAssign(BaseModel):
    manager_id: int | None


class LeadStatusUpdate(BaseModel):
    status: Literal[
        "new",
        "contacted",
        "qualified",
        "proposal",
        "negotiation",
        "won",
        "lost",
    ]

class LeadStatusCount(BaseModel):
    status: str
    count: int


class ManagerLeadCount(BaseModel):
    manager_id: int
    manager_name: str
    is_active: bool
    leads_count: int


class LeadAnalyticsOverview(BaseModel):
    total_leads: int
    unassigned_leads: int
    leads_by_status: list[LeadStatusCount]
    leads_by_manager: list[ManagerLeadCount]


class TaskAnalyticsOverview(BaseModel):
    total_tasks: int
    tasks_by_status: list[dict[str, int | str]]
    overdue_tasks: int
    unassigned_tasks: int
    completed_tasks: int


class ManagerPerformance(BaseModel):
    manager_id: int
    manager_name: str
    is_active: bool
    total_leads: int
    won_leads: int
    lost_leads: int
    conversion_rate: float


class ManagerAnalyticsOverview(BaseModel):
    total_managers: int
    managers: list[ManagerPerformance]


class ActivityCreate(BaseModel):
    activity_type: Literal[
        "call",
        "email",
        "meeting",
        "message",
        "note",
    ]
    description: str


class ActivityRead(BaseModel):
    id: int
    lead_id: int
    activity_type: str
    description: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TaskCreate(BaseModel):
    lead_id: int
    assigned_to: int | None = None
    title: str
    description: str | None = None
    due_date: datetime | None = None


class TaskUpdate(BaseModel):
    assigned_to: int | None = None
    title: str | None = None
    description: str | None = None
    due_date: datetime | None = None
    status: Literal[
        "pending",
        "in_progress",
        "completed",
        "cancelled",
    ] | None = None


class TaskRead(BaseModel):
    id: int
    lead_id: int
    assigned_to: int | None
    title: str
    description: str | None
    due_date: datetime | None
    status: str

    model_config = ConfigDict(from_attributes=True)
