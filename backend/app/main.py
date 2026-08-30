from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from .database import get_db
from .models import AuditLog
from .schemas import (
    AssignCustomerIn,
    CustomerCreate,
    CustomerPatch,
    DeviceCreate,
    DeviceIdentityIn,
    DevicePatch,
    UnassignCustomerIn,
)
from . import service
from .domain import serial_to_setup_ssid
from .label import generate_device_label_pdf, generate_device_label_svg
from .qr import setup_wifi_qr_svg


app = FastAPI(title="Sentero Device Manager", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5174", "http://127.0.0.1:5174", "http://localhost:8090"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def fail(exc: Exception) -> HTTPException:
    if isinstance(exc, LookupError):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, ValueError):
        return HTTPException(status_code=422, detail=str(exc))
    return HTTPException(status_code=500, detail="Interner Fehler.")


@app.get("/api/health")
def health() -> dict[str, bool]:
    return {"ok": True}


@app.get("/api/devices")
def list_devices(
    search: str = "",
    status: str = "",
    missing_device_id: bool = False,
    missing_customer: bool = False,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return service.list_devices(db, search=search, status=status, missing_device_id=missing_device_id, missing_customer=missing_customer, limit=limit, offset=offset)
    except Exception as exc:
        raise fail(exc) from exc


@app.post("/api/devices")
def create_device(payload: DeviceCreate, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        device = service.create_device(db, serial_number=payload.serial_number, status=payload.status, notes=payload.notes, manufactured_at=payload.manufactured_at)
        return service.serialize_device(device)
    except Exception as exc:
        raise fail(exc) from exc


@app.get("/api/devices/next-serial")
def next_serial(db: Session = Depends(get_db)) -> dict[str, str]:
    return {"serial_number": service.next_serial_number(db)}


@app.post("/api/devices/import-identity")
def import_identity(payload: dict[str, Any], db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        return service.serialize_device(service.import_identity(db, payload))
    except Exception as exc:
        raise fail(exc) from exc


@app.get("/api/devices/{device_id}")
def get_device(device_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        return service.serialize_device(service.get_device(db, device_id))
    except Exception as exc:
        raise fail(exc) from exc


@app.patch("/api/devices/{device_id}")
def patch_device(device_id: int, payload: DevicePatch, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        return service.serialize_device(service.patch_device(db, device_id, payload.dict(exclude_unset=True)))
    except Exception as exc:
        raise fail(exc) from exc


@app.delete("/api/devices/{device_id}")
def delete_device(device_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        return service.delete_device(db, device_id)
    except Exception as exc:
        raise fail(exc) from exc


@app.get("/api/devices/{device_id}/setup-qr.svg")
def device_setup_qr(device_id: int, db: Session = Depends(get_db)) -> Response:
    try:
        device = service.get_device(db, device_id)
        svg = setup_wifi_qr_svg(serial_to_setup_ssid(device.serial_number))
        return Response(content=svg, media_type="image/svg+xml; charset=utf-8", headers={"Cache-Control": "no-store"})
    except Exception as exc:
        raise fail(exc) from exc


@app.get("/api/devices/{device_id}/label.svg")
def device_label_svg(device_id: int, db: Session = Depends(get_db)) -> Response:
    try:
        device = service.get_device(db, device_id)
        svg = generate_device_label_svg(device)
        filename = f"sentero-{device.serial_number}-label.svg"
        return Response(
            content=svg,
            media_type="image/svg+xml; charset=utf-8",
            headers={"Cache-Control": "no-store", "Content-Disposition": f'attachment; filename="{filename}"'},
        )
    except Exception as exc:
        raise fail(exc) from exc


@app.get("/api/devices/{device_id}/label.pdf")
def device_label_pdf(device_id: int, db: Session = Depends(get_db)) -> Response:
    try:
        device = service.get_device(db, device_id)
        pdf = generate_device_label_pdf(device)
        filename = f"sentero-{device.serial_number}-label.pdf"
        return Response(
            content=pdf,
            media_type="application/pdf",
            headers={"Cache-Control": "no-store", "Content-Disposition": f'attachment; filename="{filename}"'},
        )
    except Exception as exc:
        raise fail(exc) from exc


@app.post("/api/devices/{device_id}/identity")
def add_identity(device_id: int, payload: DeviceIdentityIn, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        return service.serialize_device(service.add_identity(db, device_id, payload.device_id))
    except Exception as exc:
        raise fail(exc) from exc


@app.post("/api/devices/{device_id}/assign-customer")
def assign_customer(device_id: int, payload: AssignCustomerIn, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        return service.serialize_device(service.assign_customer(db, device_id, payload.customer_id, payload.note))
    except Exception as exc:
        raise fail(exc) from exc


@app.post("/api/devices/{device_id}/unassign-customer")
def unassign_customer(device_id: int, payload: UnassignCustomerIn, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        return service.serialize_device(service.unassign_customer(db, device_id, payload.note))
    except Exception as exc:
        raise fail(exc) from exc


@app.get("/api/customers")
def list_customers(search: str = "", db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return service.list_customers(db, search)


@app.post("/api/customers")
def create_customer(payload: CustomerCreate, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        return service.serialize_customer(service.create_customer(db, payload.dict()))
    except Exception as exc:
        raise fail(exc) from exc


@app.get("/api/customers/{customer_id}")
def get_customer(customer_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        return service.serialize_customer(service.get_customer(db, customer_id))
    except Exception as exc:
        raise fail(exc) from exc


@app.patch("/api/customers/{customer_id}")
def patch_customer(customer_id: int, payload: CustomerPatch, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        return service.serialize_customer(service.patch_customer(db, customer_id, payload.dict(exclude_unset=True)))
    except Exception as exc:
        raise fail(exc) from exc


@app.delete("/api/customers/{customer_id}")
def delete_customer(customer_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        return service.delete_customer(db, customer_id)
    except Exception as exc:
        raise fail(exc) from exc


@app.get("/api/audit")
def audit_log(limit: int = Query(100, ge=1, le=500), db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)).all()
    return [{"id": row.id, "entity_type": row.entity_type, "entity_id": row.entity_id, "action": row.action, "actor": row.actor, "details": row.details, "created_at": row.created_at} for row in rows]


@app.get("/api/export/devices.csv")
def export_csv(
    search: str = "",
    status: str = "",
    missing_device_id: bool = False,
    missing_customer: bool = False,
    db: Session = Depends(get_db),
) -> Response:
    content = service.export_devices_csv(db, search=search, status=status, missing_device_id=missing_device_id, missing_customer=missing_customer)
    return Response(content=content, media_type="text/csv; charset=utf-8", headers={"Content-Disposition": "attachment; filename=sentero-devices.csv"})


@app.get("/api/export/devices.json")
def export_json(db: Session = Depends(get_db)) -> dict[str, Any]:
    return service.export_devices_json(db)


@app.post("/api/backup")
def backup() -> dict[str, str]:
    try:
        path = service.create_sqlite_backup()
        return {"path": str(path)}
    except Exception as exc:
        raise fail(exc) from exc


frontend_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"


@app.get("/{path:path}", include_in_schema=False)
def spa(path: str) -> FileResponse:
    target = frontend_dist / path
    if path and target.is_file():
        return FileResponse(target)
    return FileResponse(frontend_dist / "index.html")
