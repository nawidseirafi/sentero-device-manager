from __future__ import annotations

from .database import SessionLocal
from . import models  # noqa: F401
from . import service


def main() -> None:
    with SessionLocal() as db:
        if service.list_devices(db)["total"]:
            print("Seed data already exists.")
            return
        customer = service.create_customer(db, {"name": "Muster GmbH", "customer_number": "K-1042", "email": "technik@muster.example"})
        first = service.create_device(db, serial_number="STB-00000001", status="active", notes="Demo: produktive Box")
        service.add_identity(db, first.id, "e7d8d57c-899a-45e6-a752-7321871a6a68")
        service.assign_customer(db, first.id, customer.id)
        service.create_device(db, serial_number="STB-00000002", status="inventory", notes="Demo: Lager ohne Geräte-ID")
        print("Seed data created.")


if __name__ == "__main__":
    main()
