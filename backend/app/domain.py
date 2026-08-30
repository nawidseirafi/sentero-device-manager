from __future__ import annotations

import re
import uuid
from enum import StrEnum


SERIAL_RE = re.compile(r"^STB-[0-9]{8}$")


class DeviceStatus(StrEnum):
    reserved = "reserved"
    production = "production"
    inventory = "inventory"
    assigned = "assigned"
    shipped = "shipped"
    active = "active"
    returned = "returned"
    repair = "repair"
    retired = "retired"


def normalize_serial(serial_number: str) -> str:
    value = (serial_number or "").strip().upper()
    if not SERIAL_RE.fullmatch(value):
        raise ValueError("Seriennummer muss dem Format STB-XXXXXXXX entsprechen.")
    return value


def serial_to_number(serial_number: str) -> int:
    return int(normalize_serial(serial_number).split("-", 1)[1])


def number_to_serial(value: int) -> str:
    if value < 1 or value > 99_999_999:
        raise ValueError("Seriennummer liegt außerhalb des gültigen Bereichs.")
    return f"STB-{value:08d}"


def serial_to_setup_ssid(serial_number: str) -> str:
    return f"Sentero-Setup-{normalize_serial(serial_number)[-4:]}"


def validate_device_uuid(value: str) -> str:
    raw = (value or "").strip().lower()
    try:
        parsed = uuid.UUID(raw)
    except ValueError as exc:
        raise ValueError("Geräte-ID muss eine gültige UUID sein.") from exc
    if parsed.version != 4:
        raise ValueError("Geräte-ID muss eine UUID Version 4 sein.")
    return str(parsed)

