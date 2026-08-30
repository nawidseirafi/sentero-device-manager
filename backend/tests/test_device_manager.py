from __future__ import annotations

import unittest
import re

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.domain import normalize_serial, serial_to_setup_ssid, validate_device_uuid
from app.label import PDF_HEIGHT_PT, PDF_WIDTH_PT, generate_device_label_pdf, generate_device_label_svg
from app.main import device_label_pdf, device_label_svg
from app.qr import setup_wifi_qr_svg, wifi_payload
from app import models  # noqa: F401
from app import service


class DeviceManagerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite:///:memory:", future=True)
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, future=True)

    def tearDown(self) -> None:
        self.engine.dispose()

    def test_serial_validation(self) -> None:
        self.assertEqual(normalize_serial("STB-00001234"), "STB-00001234")
        with self.assertRaises(ValueError):
            normalize_serial("STB-1234")
        with self.assertRaises(ValueError):
            normalize_serial("STB12345678")

    def test_next_serial_number_and_uniqueness(self) -> None:
        with self.Session() as db:
            self.assertEqual(service.next_serial_number(db), "STB-00000001")
            service.create_device(db, serial_number="STB-00000001", status="inventory", notes=None)
            self.assertEqual(service.next_serial_number(db), "STB-00000002")
            with self.assertRaises(ValueError):
                service.create_device(db, serial_number="STB-00000001", status="inventory", notes=None)

    def test_uuid_validation_requires_v4(self) -> None:
        self.assertEqual(validate_device_uuid("e7d8d57c-899a-45e6-a752-7321871a6a68"), "e7d8d57c-899a-45e6-a752-7321871a6a68")
        with self.assertRaises(ValueError):
            validate_device_uuid("550e8400-e29b-11d4-a716-446655440000")

    def test_uuid_uniqueness_and_immutability(self) -> None:
        with self.Session() as db:
            first = service.create_device(db, serial_number="STB-00000001", status="inventory", notes=None)
            second = service.create_device(db, serial_number="STB-00000002", status="inventory", notes=None)
            service.add_identity(db, first.id, "e7d8d57c-899a-45e6-a752-7321871a6a68")
            with self.assertRaises(ValueError):
                service.add_identity(db, first.id, "90f67060-7348-4c75-8f85-71d759808c62")
            with self.assertRaises(ValueError):
                service.add_identity(db, second.id, "e7d8d57c-899a-45e6-a752-7321871a6a68")

    def test_setup_ssid(self) -> None:
        self.assertEqual(serial_to_setup_ssid("STB-00001234"), "Sentero-Setup-1234")

    def test_identity_import(self) -> None:
        with self.Session() as db:
            device = service.create_device(db, serial_number="STB-00000001", status="inventory", notes=None)
            imported = service.import_identity(db, {
                "serial_number": "STB-00000001",
                "device_id": "e7d8d57c-899a-45e6-a752-7321871a6a68",
                "setup_ssid": "Sentero-Setup-0001",
            })
            self.assertEqual(imported.id, device.id)
            self.assertEqual(imported.device_id, "e7d8d57c-899a-45e6-a752-7321871a6a68")

    def test_identity_import_accepts_nested_json_object(self) -> None:
        with self.Session() as db:
            device = service.create_device(db, serial_number="STB-00000001", status="inventory", notes=None)
            imported = service.import_identity(db, {
                "device": {
                    "serialNumber": "STB-00000001",
                    "deviceUuid": "e7d8d57c-899a-45e6-a752-7321871a6a68",
                    "setupSsid": "Sentero-Setup-0001",
                }
            })
            self.assertEqual(imported.id, device.id)
            self.assertEqual(imported.device_id, "e7d8d57c-899a-45e6-a752-7321871a6a68")

    def test_identity_import_accepts_hyphenated_keys(self) -> None:
        with self.Session() as db:
            device = service.create_device(db, serial_number="STB-00000001", status="inventory", notes=None)
            imported = service.import_identity(db, {
                "serial-number": "STB-00000001",
                "device-id": "e7d8d57c-899a-45e6-a752-7321871a6a68",
                "setup-ssid": "Sentero-Setup-0001",
            })
            self.assertEqual(imported.id, device.id)
            self.assertEqual(imported.device_id, "e7d8d57c-899a-45e6-a752-7321871a6a68")

    def test_identity_import_conflicts(self) -> None:
        with self.Session() as db:
            service.create_device(db, serial_number="STB-00000001", status="inventory", notes=None)
            with self.assertRaises(LookupError):
                service.import_identity(db, {"serial_number": "STB-00000002", "device_id": "e7d8d57c-899a-45e6-a752-7321871a6a68"})
            with self.assertRaises(ValueError):
                service.import_identity(db, {"serial_number": "STB-00000001", "device_id": "e7d8d57c-899a-45e6-a752-7321871a6a68", "setup_ssid": "Sentero-Setup-9999"})

    def test_customer_assignment_history(self) -> None:
        with self.Session() as db:
            device = service.create_device(db, serial_number="STB-00000001", status="inventory", notes=None)
            first = service.create_customer(db, {"name": "Muster GmbH", "customer_number": "K-1042"})
            second = service.create_customer(db, {"name": "Beispiel AG", "customer_number": "K-2000"})

            service.assign_customer(db, device.id, first.id, "Erstzuordnung")
            service.assign_customer(db, device.id, second.id, "Kundenwechsel")
            updated = service.get_device(db, device.id)

            self.assertEqual(updated.current_customer_id, second.id)
            self.assertEqual(len(updated.assignments), 2)
            closed = [row for row in updated.assignments if row.customer_id == first.id][0]
            self.assertIsNotNone(closed.unassigned_at)

    def test_patch_and_delete_device(self) -> None:
        with self.Session() as db:
            device = service.create_device(db, serial_number="STB-00000001", status="inventory", notes=None)
            updated = service.patch_device(db, device.id, {
                "serial_number": "STB-00000002",
                "device_id": "e7d8d57c-899a-45e6-a752-7321871a6a68",
                "status": "active",
            })
            self.assertEqual(updated.serial_number, "STB-00000002")
            self.assertEqual(updated.device_id, "e7d8d57c-899a-45e6-a752-7321871a6a68")
            self.assertEqual(updated.status, "active")
            result = service.delete_device(db, updated.id)
            self.assertTrue(result["deleted"])
            with self.assertRaises(LookupError):
                service.get_device(db, updated.id)

    def test_delete_customer_rejects_assignment_history(self) -> None:
        with self.Session() as db:
            device = service.create_device(db, serial_number="STB-00000001", status="inventory", notes=None)
            customer = service.create_customer(db, {"name": "Muster GmbH", "customer_number": "K-1042"})
            service.assign_customer(db, device.id, customer.id)
            with self.assertRaises(ValueError):
                service.delete_customer(db, customer.id)
            service.unassign_customer(db, device.id)
            with self.assertRaises(ValueError):
                service.delete_customer(db, customer.id)

    def test_delete_customer_without_history(self) -> None:
        with self.Session() as db:
            customer = service.create_customer(db, {"name": "Muster GmbH", "customer_number": "K-1042"})
            result = service.delete_customer(db, customer.id)
            self.assertTrue(result["deleted"])

    def test_setup_qr_payload_and_svg(self) -> None:
        self.assertEqual(wifi_payload("Sentero-Setup-0002"), "WIFI:T:nopass;S:Sentero-Setup-0002;;")
        svg = setup_wifi_qr_svg("Sentero-Setup-0002")
        self.assertIn("<svg", svg)
        self.assertIn("Sentero Setup WLAN QR-Code", svg)
        self.assertIn("<path", svg)

    def test_device_label_svg(self) -> None:
        with self.Session() as db:
            device = service.create_device(db, serial_number="STB-00000001", status="inventory", notes=None)
            svg = generate_device_label_svg(device)
            self.assertIn('width="50mm"', svg)
            self.assertIn('height="30mm"', svg)
            self.assertIn('viewBox="0 0 500 300"', svg)
            self.assertIn("STB-00000001", svg)
            self.assertIn("Sentero-Setup-0001", svg)
            self.assertIn("WIFI:T:nopass;S:Sentero-Setup-0001;;", svg)
            self.assertNotIn("Scannen zum", svg)
            self.assertNotIn("Einrichten", svg)
            self.assertNotIn("e7d8d57c", svg)

    def test_device_label_setup_ssid_for_larger_serial(self) -> None:
        with self.Session() as db:
            device = service.create_device(db, serial_number="STB-00001234", status="inventory", notes=None)
            svg = generate_device_label_svg(device)
            self.assertIn("Sentero-Setup-1234", svg)
            self.assertIn("WIFI:T:nopass;S:Sentero-Setup-1234;;", svg)

    def test_device_label_pdf(self) -> None:
        with self.Session() as db:
            device = service.create_device(db, serial_number="STB-00000001", status="inventory", notes=None)
            pdf = generate_device_label_pdf(device)
            self.assertTrue(pdf.startswith(b"%PDF-1.4"))
            self.assertIn(b"/Type /Page", pdf)
            self.assertIn(b"STB-00000001", pdf)
            self.assertIn(b"Sentero-Setup-0001", pdf)
            match = re.search(rb"/MediaBox \[0 0 ([0-9.]+) ([0-9.]+)\]", pdf)
            self.assertIsNotNone(match)
            assert match is not None
            self.assertAlmostEqual(float(match.group(1)), PDF_WIDTH_PT, places=3)
            self.assertAlmostEqual(float(match.group(2)), PDF_HEIGHT_PT, places=3)

    def test_label_download_endpoints(self) -> None:
        with self.Session() as db:
            service.create_device(db, serial_number="STB-00000001", status="inventory", notes=None)
            svg_response = device_label_svg(1, db)
            self.assertIn("image/svg+xml", svg_response.media_type)
            self.assertEqual(svg_response.headers["content-disposition"], 'attachment; filename="sentero-STB-00000001-label.svg"')
            self.assertIn("STB-00000001", svg_response.body.decode("utf-8"))

            pdf_response = device_label_pdf(1, db)
            self.assertEqual(pdf_response.media_type, "application/pdf")
            self.assertEqual(pdf_response.headers["content-disposition"], 'attachment; filename="sentero-STB-00000001-label.pdf"')
            self.assertTrue(pdf_response.body.startswith(b"%PDF-1.4"))

            with self.assertRaises(Exception) as raised:
                device_label_svg(999, db)
            self.assertEqual(getattr(raised.exception, "status_code", None), 404)
            self.assertEqual(getattr(raised.exception, "detail", None), "Gerät nicht gefunden.")


if __name__ == "__main__":
    unittest.main()
