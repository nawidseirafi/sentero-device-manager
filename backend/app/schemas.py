from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class CustomerBase(BaseModel):
    name: str = Field(min_length=1, max_length=220)
    customer_number: str | None = Field(default=None, max_length=64)
    email: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=80)
    notes: str | None = None


class CustomerCreate(CustomerBase):
    pass


class CustomerPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=220)
    customer_number: str | None = Field(default=None, max_length=64)
    email: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=80)
    notes: str | None = None


class CustomerOut(CustomerBase):
    id: int
    created_at: datetime
    updated_at: datetime
    device_count: int = 0

    class Config:
        from_attributes = True


class DeviceCreate(BaseModel):
    serial_number: str | None = None
    status: str = "inventory"
    notes: str | None = None
    manufactured_at: datetime | None = None


class DevicePatch(BaseModel):
    serial_number: str | None = None
    device_id: str | None = None
    status: str | None = None
    notes: str | None = None
    manufactured_at: datetime | None = None
    shipped_at: datetime | None = None
    activated_at: datetime | None = None
    retired_at: datetime | None = None


class DeviceIdentityIn(BaseModel):
    device_id: str


class IdentityImportIn(BaseModel):
    serial_number: str
    device_id: str
    setup_ssid: str | None = None


class AssignCustomerIn(BaseModel):
    customer_id: int
    note: str | None = None


class UnassignCustomerIn(BaseModel):
    note: str | None = None


class CustomerMini(BaseModel):
    id: int
    name: str
    customer_number: str | None = None

    class Config:
        from_attributes = True


class AssignmentOut(BaseModel):
    id: int
    customer_id: int
    customer: CustomerMini
    assigned_at: datetime
    unassigned_at: datetime | None = None
    note: str | None = None

    class Config:
        from_attributes = True


class DeviceOut(BaseModel):
    id: int
    serial_number: str
    device_id: str | None
    setup_ssid: str
    status: str
    current_customer_id: int | None
    current_customer: CustomerMini | None = None
    notes: str | None
    created_at: datetime
    updated_at: datetime
    manufactured_at: datetime | None
    shipped_at: datetime | None
    activated_at: datetime | None
    retired_at: datetime | None
    assignments: list[AssignmentOut] = []

    class Config:
        from_attributes = True


class DeviceListOut(BaseModel):
    items: list[DeviceOut]
    total: int
    next_serial_number: str
    summary: dict[str, int]


class AuditLogOut(BaseModel):
    id: int
    entity_type: str
    entity_id: int
    action: str
    actor: str | None
    details: dict[str, Any]
    created_at: datetime

    class Config:
        from_attributes = True
