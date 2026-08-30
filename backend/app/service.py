from __future__ import annotations

import csv
import json
import shutil
from datetime import datetime, timezone
from io import StringIO
from pathlib import Path
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from .config import settings
from .domain import DeviceStatus, number_to_serial, normalize_serial, serial_to_number, serial_to_setup_ssid, validate_device_uuid
from .models import AuditLog, Customer, Device, DeviceAssignment


def audit(db: Session, entity_type: str, entity_id: int, action: str, details: dict[str, Any] | None = None) -> None:
    db.add(AuditLog(entity_type=entity_type, entity_id=entity_id, action=action, details=details or {}))


def serialize_device(device: Device, include_assignments: bool = True) -> dict[str, Any]:
    return {
        "id": device.id,
        "serial_number": device.serial_number,
        "device_id": device.device_id,
        "setup_ssid": serial_to_setup_ssid(device.serial_number),
        "status": device.status,
        "current_customer_id": device.current_customer_id,
        "current_customer": serialize_customer_mini(device.current_customer) if device.current_customer else None,
        "notes": device.notes,
        "created_at": device.created_at,
        "updated_at": device.updated_at,
        "manufactured_at": device.manufactured_at,
        "shipped_at": device.shipped_at,
        "activated_at": device.activated_at,
        "retired_at": device.retired_at,
        "assignments": [serialize_assignment(row) for row in sorted(device.assignments, key=lambda item: item.assigned_at, reverse=True)] if include_assignments else [],
    }


def serialize_customer_mini(customer: Customer | None) -> dict[str, Any] | None:
    if customer is None:
        return None
    return {"id": customer.id, "name": customer.name, "customer_number": customer.customer_number}


def serialize_customer(customer: Customer) -> dict[str, Any]:
    return {
        "id": customer.id,
        "name": customer.name,
        "customer_number": customer.customer_number,
        "email": customer.email,
        "phone": customer.phone,
        "notes": customer.notes,
        "created_at": customer.created_at,
        "updated_at": customer.updated_at,
        "device_count": len(customer.devices),
    }


def serialize_assignment(row: DeviceAssignment) -> dict[str, Any]:
    return {
        "id": row.id,
        "customer_id": row.customer_id,
        "customer": serialize_customer_mini(row.customer),
        "assigned_at": row.assigned_at,
        "unassigned_at": row.unassigned_at,
        "note": row.note,
    }


def next_serial_number(db: Session) -> str:
    values = db.scalars(select(Device.serial_number)).all()
    highest = 0
    for value in values:
        try:
            highest = max(highest, serial_to_number(value))
        except ValueError:
            continue
    return number_to_serial(highest + 1)


def validate_status(status: str) -> str:
    value = (status or "").strip()
    allowed = {item.value for item in DeviceStatus}
    if value not in allowed:
        raise ValueError("Unbekannter Gerätestatus.")
    return value


def device_query(db: Session):
    return select(Device).options(
        selectinload(Device.current_customer),
        selectinload(Device.assignments).selectinload(DeviceAssignment.customer),
    )


def list_devices(
    db: Session,
    *,
    search: str = "",
    status: str = "",
    missing_device_id: bool = False,
    missing_customer: bool = False,
    limit: int = 100,
    offset: int = 0,
) -> dict[str, Any]:
    stmt = device_query(db)
    count_stmt = select(func.count(Device.id))
    filters = []
    if status:
        filters.append(Device.status == validate_status(status))
    if missing_device_id:
        filters.append(Device.device_id.is_(None))
    if missing_customer:
        filters.append(Device.current_customer_id.is_(None))
    term = search.strip()
    if term:
        like = f"%{term}%"
        stmt = stmt.outerjoin(Customer, Device.current_customer_id == Customer.id)
        count_stmt = count_stmt.outerjoin(Customer, Device.current_customer_id == Customer.id)
        filters.append(or_(
            Device.serial_number.ilike(like),
            Device.device_id.ilike(like),
            Device.notes.ilike(like),
            Customer.name.ilike(like),
            Customer.customer_number.ilike(like),
        ))
    for condition in filters:
        stmt = stmt.where(condition)
        count_stmt = count_stmt.where(condition)
    total = int(db.scalar(count_stmt) or 0)
    items = db.scalars(stmt.order_by(Device.serial_number.desc()).limit(min(limit, 500)).offset(max(offset, 0))).all()
    return {
        "items": [serialize_device(row, include_assignments=False) for row in items],
        "total": total,
        "next_serial_number": next_serial_number(db),
        "summary": summary(db),
    }


def summary(db: Session) -> dict[str, int]:
    total = int(db.scalar(select(func.count(Device.id))) or 0)
    active = int(db.scalar(select(func.count(Device.id)).where(Device.status == DeviceStatus.active.value)) or 0)
    inventory = int(db.scalar(select(func.count(Device.id)).where(Device.status == DeviceStatus.inventory.value)) or 0)
    repair = int(db.scalar(select(func.count(Device.id)).where(Device.status == DeviceStatus.repair.value)) or 0)
    missing_uuid = int(db.scalar(select(func.count(Device.id)).where(Device.device_id.is_(None))) or 0)
    customers = int(db.scalar(select(func.count(Device.id)).where(Device.current_customer_id.is_not(None))) or 0)
    return {"total": total, "active": active, "inventory": inventory, "repair": repair, "missing_device_id": missing_uuid, "customers": customers}


def create_device(db: Session, *, serial_number: str | None, status: str, notes: str | None, manufactured_at: datetime | None = None) -> Device:
    serial = normalize_serial(serial_number or next_serial_number(db))
    device = Device(serial_number=serial, status=validate_status(status), notes=notes, manufactured_at=manufactured_at)
    db.add(device)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ValueError("Diese Seriennummer existiert bereits.") from exc
    audit(db, "device", device.id, "device_created", {"serial_number": serial})
    db.commit()
    return get_device(db, device.id)


def get_device(db: Session, device_pk: int) -> Device:
    device = db.scalar(device_query(db).where(Device.id == device_pk))
    if not device:
        raise LookupError("Gerät nicht gefunden.")
    return device


def patch_device(db: Session, device_pk: int, values: dict[str, Any]) -> Device:
    device = get_device(db, device_pk)
    changes: dict[str, Any] = {}
    if "serial_number" in values and values["serial_number"] is not None:
        next_serial = normalize_serial(values["serial_number"])
        if device.serial_number != next_serial:
            changes["serial_number"] = {"from": device.serial_number, "to": next_serial}
            device.serial_number = next_serial
    if "device_id" in values:
        raw_device_id = str(values["device_id"] or "").strip()
        next_device_id = validate_device_uuid(raw_device_id) if raw_device_id else None
        if next_device_id:
            owner = db.scalar(select(Device).where(Device.device_id == next_device_id, Device.id != device.id))
            if owner:
                raise ValueError(f"Diese Geräte-ID gehört bereits zu {owner.serial_number}.")
        if device.device_id != next_device_id:
            changes["device_id"] = {"from": device.device_id, "to": next_device_id}
            device.device_id = next_device_id
    for field in ("notes", "manufactured_at", "shipped_at", "activated_at", "retired_at"):
        if field in values:
            setattr(device, field, values[field])
            changes[field] = str(values[field])
    if "status" in values and values["status"] is not None:
        next_status = validate_status(values["status"])
        if device.status != next_status:
            changes["status"] = {"from": device.status, "to": next_status}
            device.status = next_status
    if changes:
        audit(db, "device", device.id, "device_updated", changes)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ValueError("Diese Seriennummer oder Geräte-ID existiert bereits.") from exc
    return get_device(db, device.id)


def delete_device(db: Session, device_pk: int) -> dict[str, Any]:
    device = get_device(db, device_pk)
    serial = device.serial_number
    audit(db, "device", device.id, "device_deleted", {"serial_number": serial, "device_id": device.device_id})
    db.delete(device)
    db.commit()
    return {"deleted": True, "id": device_pk, "serial_number": serial}


def add_identity(db: Session, device_pk: int, raw_uuid: str) -> Device:
    device = get_device(db, device_pk)
    incoming = validate_device_uuid(raw_uuid)
    if device.device_id and device.device_id != incoming:
        raise ValueError("Dieses Gerät besitzt bereits eine andere Geräte-ID. Automatisches Überschreiben ist nicht erlaubt.")
    owner = db.scalar(select(Device).where(Device.device_id == incoming, Device.id != device.id))
    if owner:
        raise ValueError(f"Diese Geräte-ID gehört bereits zu {owner.serial_number}.")
    if not device.device_id:
        device.device_id = incoming
        audit(db, "device", device.id, "device_identity_added", {"device_id": incoming})
    db.commit()
    return get_device(db, device.id)


def import_identity(db: Session, payload: dict[str, Any]) -> Device:
    normalized = normalize_identity_payload(payload)
    serial = normalize_serial(normalized["serial_number"])
    incoming_uuid = validate_device_uuid(normalized["device_id"])
    setup_ssid = normalized["setup_ssid"].strip()
    expected_ssid = serial_to_setup_ssid(serial)
    if setup_ssid and setup_ssid != expected_ssid:
        raise ValueError(f"Setup-WLAN passt nicht zur Seriennummer. Erwartet: {expected_ssid}.")
    device = db.scalar(device_query(db).where(Device.serial_number == serial))
    if not device:
        raise LookupError("Seriennummer ist im Device Manager nicht angelegt.")
    return add_identity(db, device.id, incoming_uuid)


def normalize_identity_payload(payload: dict[str, Any]) -> dict[str, str]:
    if not isinstance(payload, dict):
        raise ValueError("Import muss ein JSON-Objekt sein.")
    candidates = [payload]
    for key in ("device", "identity", "device_identity", "sentero_device_identity", "box"):
        nested = payload.get(key)
        if isinstance(nested, dict):
            candidates.append(nested)
    merged: dict[str, Any] = {}
    for candidate in candidates:
        merged.update({key: value for key, value in candidate.items() if value not in (None, "")})
    serial = first_value(merged, "serial_number", "serialNumber", "serial-number", "serial", "box_serial", "boxSerial", "box-serial")
    device_id = first_value(merged, "device_id", "deviceId", "device-id", "device_uuid", "deviceUuid", "device-uuid", "uuid", "id")
    setup_ssid = first_value(merged, "setup_ssid", "setupSsid", "setup-ssid", "setup_wifi_ssid", "setupWifiSsid", "setup-wifi-ssid", "ssid")
    return {
        "serial_number": str(serial or ""),
        "device_id": str(device_id or ""),
        "setup_ssid": str(setup_ssid or ""),
    }


def first_value(values: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in values and values[key] not in (None, ""):
            return values[key]
    return None


def create_customer(db: Session, values: dict[str, Any]) -> Customer:
    customer = Customer(**clean_customer_values(values))
    db.add(customer)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ValueError("Diese Kundennummer existiert bereits.") from exc
    audit(db, "customer", customer.id, "customer_created", {"name": customer.name})
    db.commit()
    return get_customer(db, customer.id)


def clean_customer_values(values: dict[str, Any]) -> dict[str, Any]:
    cleaned = dict(values)
    for key in ("customer_number", "email", "phone", "notes"):
        if key in cleaned and isinstance(cleaned[key], str):
            cleaned[key] = cleaned[key].strip() or None
    if "name" in cleaned:
        cleaned["name"] = str(cleaned["name"]).strip()
        if not cleaned["name"]:
            raise ValueError("Kundenname ist erforderlich.")
    return cleaned


def get_customer(db: Session, customer_pk: int) -> Customer:
    customer = db.scalar(select(Customer).options(selectinload(Customer.devices)).where(Customer.id == customer_pk))
    if not customer:
        raise LookupError("Kunde nicht gefunden.")
    return customer


def list_customers(db: Session, search: str = "") -> list[dict[str, Any]]:
    stmt = select(Customer).options(selectinload(Customer.devices))
    term = search.strip()
    if term:
        like = f"%{term}%"
        stmt = stmt.where(or_(Customer.name.ilike(like), Customer.customer_number.ilike(like), Customer.notes.ilike(like)))
    rows = db.scalars(stmt.order_by(Customer.name.asc()).limit(500)).all()
    return [serialize_customer(row) for row in rows]


def patch_customer(db: Session, customer_pk: int, values: dict[str, Any]) -> Customer:
    customer = get_customer(db, customer_pk)
    cleaned = clean_customer_values({key: value for key, value in values.items() if value is not None})
    for key, value in cleaned.items():
        setattr(customer, key, value)
    if cleaned:
        audit(db, "customer", customer.id, "customer_updated", cleaned)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ValueError("Diese Kundennummer existiert bereits.") from exc
    return get_customer(db, customer.id)


def delete_customer(db: Session, customer_pk: int) -> dict[str, Any]:
    customer = get_customer(db, customer_pk)
    if customer.devices or customer.assignments:
        raise ValueError("Kunde hat noch Geräte oder Zuordnungshistorie und kann nicht gelöscht werden.")
    name = customer.name
    audit(db, "customer", customer.id, "customer_deleted", {"name": name, "customer_number": customer.customer_number})
    db.delete(customer)
    db.commit()
    return {"deleted": True, "id": customer_pk, "name": name}


def assign_customer(db: Session, device_pk: int, customer_pk: int, note: str | None = None) -> Device:
    device = get_device(db, device_pk)
    customer = get_customer(db, customer_pk)
    if device.current_customer_id == customer.id:
        return device
    now = datetime.now(timezone.utc)
    if device.current_customer_id:
        open_assignment = db.scalar(select(DeviceAssignment).where(DeviceAssignment.device_id == device.id, DeviceAssignment.unassigned_at.is_(None)))
        if open_assignment:
            open_assignment.unassigned_at = now
    assignment = DeviceAssignment(device_id=device.id, customer_id=customer.id, assigned_at=now, note=note)
    db.add(assignment)
    device.current_customer_id = customer.id
    if device.status in {DeviceStatus.inventory.value, DeviceStatus.reserved.value, DeviceStatus.production.value}:
        device.status = DeviceStatus.assigned.value
    audit(db, "device", device.id, "customer_assigned", {"customer_id": customer.id, "customer": customer.name})
    db.commit()
    return get_device(db, device.id)


def unassign_customer(db: Session, device_pk: int, note: str | None = None) -> Device:
    device = get_device(db, device_pk)
    if not device.current_customer_id:
        return device
    now = datetime.now(timezone.utc)
    open_assignment = db.scalar(select(DeviceAssignment).where(DeviceAssignment.device_id == device.id, DeviceAssignment.unassigned_at.is_(None)))
    if open_assignment:
        open_assignment.unassigned_at = now
        if note:
            open_assignment.note = note
    old_customer = device.current_customer_id
    device.current_customer_id = None
    audit(db, "device", device.id, "customer_unassigned", {"customer_id": old_customer})
    db.commit()
    return get_device(db, device.id)


def export_devices_json(db: Session) -> dict[str, Any]:
    devices = db.scalars(device_query(db).order_by(Device.serial_number.asc())).all()
    customers = db.scalars(select(Customer).order_by(Customer.name.asc())).all()
    audit_rows = db.scalars(select(AuditLog).order_by(AuditLog.created_at.asc())).all()
    return {
        "schema_version": 1,
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "devices": [serialize_device(row) for row in devices],
        "customers": [serialize_customer(row) for row in customers],
        "audit": [{"id": row.id, "entity_type": row.entity_type, "entity_id": row.entity_id, "action": row.action, "details": row.details, "created_at": row.created_at.isoformat()} for row in audit_rows],
    }


def export_devices_csv(db: Session, *, status: str = "", missing_device_id: bool = False, missing_customer: bool = False, search: str = "") -> str:
    rows = list_devices(db, status=status, missing_device_id=missing_device_id, missing_customer=missing_customer, search=search, limit=100_000)["items"]
    output = StringIO()
    writer = csv.DictWriter(output, fieldnames=["serial_number", "device_id", "setup_ssid", "status", "customer_number", "customer_name", "created_at", "manufactured_at", "shipped_at", "activated_at"])
    writer.writeheader()
    for row in rows:
        customer = row["current_customer"] or {}
        writer.writerow({
            "serial_number": row["serial_number"],
            "device_id": row["device_id"] or "",
            "setup_ssid": row["setup_ssid"],
            "status": row["status"],
            "customer_number": customer.get("customer_number") or "",
            "customer_name": customer.get("name") or "",
            "created_at": row["created_at"].isoformat(),
            "manufactured_at": row["manufactured_at"].isoformat() if row["manufactured_at"] else "",
            "shipped_at": row["shipped_at"].isoformat() if row["shipped_at"] else "",
            "activated_at": row["activated_at"].isoformat() if row["activated_at"] else "",
        })
    return output.getvalue()


def create_sqlite_backup() -> Path:
    if not settings.database_url.startswith("sqlite:///"):
        raise ValueError("Automatisches Datei-Backup ist nur für SQLite-Dateien verfügbar.")
    source = Path(settings.database_url.removeprefix("sqlite:///"))
    if not source.exists():
        raise LookupError("SQLite-Datenbank existiert noch nicht.")
    settings.backup_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d-%H%M%S")
    target = settings.backup_dir / f"sentero-devices-{timestamp}.sqlite"
    tmp = target.with_suffix(".tmp")
    shutil.copy2(source, tmp)
    tmp.replace(target)
    return target


def parse_identity_json(raw: str) -> dict[str, str]:
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError("Import muss gültiges JSON enthalten.") from exc
    if not isinstance(data, dict):
        raise ValueError("Import muss ein JSON-Objekt sein.")
    return normalize_identity_payload(data)
