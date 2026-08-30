from __future__ import annotations

from html import escape
from typing import Any

from .domain import serial_to_setup_ssid
from .qr import qr_matrix_v4_l, wifi_payload


LABEL_WIDTH_MM = 50
LABEL_HEIGHT_MM = 30
SVG_WIDTH = 500
SVG_HEIGHT = 300
PT_PER_MM = 72 / 25.4
PDF_WIDTH_PT = LABEL_WIDTH_MM * PT_PER_MM
PDF_HEIGHT_PT = LABEL_HEIGHT_MM * PT_PER_MM


def generate_device_label_svg(device: Any) -> str:
    serial = str(device.serial_number)
    setup_ssid = serial_to_setup_ssid(serial)
    payload = wifi_payload(setup_ssid)
    qr_path = qr_svg_path(payload)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="50mm" height="30mm" viewBox="0 0 500 300" role="img" aria-label="Sentero Geräteetikett {escape(serial)}">
  <title>Sentero Geräteetikett {escape(serial)}</title>
  <desc>QR-Payload: {escape(payload)}</desc>
  <rect width="500" height="300" rx="18" fill="#ffffff"/>
  <rect x="20" y="20" width="460" height="260" rx="14" fill="#ffffff" stroke="#d9e2dc" stroke-width="3"/>
  <rect x="226" y="48" width="42" height="5" rx="2.5" fill="#2fa66a"/>
  <g transform="translate(26 45) scale(4.95)" shape-rendering="crispEdges">
    <rect width="41" height="41" fill="#ffffff"/>
    <path d="{qr_path}" fill="#000000"/>
  </g>
  <text x="226" y="88" fill="#17201b" font-family="Arial, Helvetica, sans-serif" font-size="31" font-weight="800" letter-spacing="0">SENTERO</text>
  <text x="228" y="119" fill="#5f6c64" font-family="Arial, Helvetica, sans-serif" font-size="20" font-weight="600">Setup</text>
  <text x="226" y="176" fill="#17201b" font-family="Arial, Helvetica, sans-serif" font-size="28" font-weight="800" letter-spacing="0">{escape(serial)}</text>
  <text x="226" y="219" fill="#17201b" font-family="Arial, Helvetica, sans-serif" font-size="21" font-weight="600" letter-spacing="0">{escape(setup_ssid)}</text>
</svg>
'''


def generate_device_label_pdf(device: Any) -> bytes:
    serial = str(device.serial_number)
    setup_ssid = serial_to_setup_ssid(serial)
    payload = wifi_payload(setup_ssid)
    commands = [
        "q",
        "1 1 1 rg",
        f"0 0 {PDF_WIDTH_PT:.4f} {PDF_HEIGHT_PT:.4f} re f",
        "Q",
        "q",
        "0.184 0.651 0.416 rg",
        f"{mm(22.6):.4f} {pdf_y(5.3):.4f} {mm(4.2):.4f} {mm(0.5):.4f} re f",
        "Q",
        *qr_pdf_commands(payload, x_mm=2.6, top_mm=4.5, size_mm=20.3),
        text_command("SENTERO", x_mm=22.6, baseline_mm=8.8, size=8.8, weight="bold"),
        text_command("Setup", x_mm=22.8, baseline_mm=11.9, size=5.7),
        text_command(serial, x_mm=22.6, baseline_mm=17.6, size=7.9, weight="bold"),
        text_command(setup_ssid, x_mm=22.6, baseline_mm=21.9, size=6.0),
    ]
    return build_pdf("\n".join(commands) + "\n")


def qr_svg_path(payload: str) -> str:
    matrix = bordered_matrix(payload)
    parts: list[str] = []
    for row, line in enumerate(matrix):
        for col, dark in enumerate(line):
            if dark:
                parts.append(f"M{col},{row}h1v1h-1z")
    return "".join(parts)


def bordered_matrix(payload: str) -> list[list[bool]]:
    matrix = qr_matrix_v4_l(payload)
    border = 4
    size = len(matrix) + border * 2
    bordered = [[False] * size for _ in range(size)]
    for row, line in enumerate(matrix):
        for col, dark in enumerate(line):
            bordered[row + border][col + border] = dark
    return bordered


def qr_pdf_commands(payload: str, *, x_mm: float, top_mm: float, size_mm: float) -> list[str]:
    matrix = bordered_matrix(payload)
    module_mm = size_mm / len(matrix)
    commands = ["q", "0 0 0 rg"]
    for row, line in enumerate(matrix):
        for col, dark in enumerate(line):
            if not dark:
                continue
            x = mm(x_mm + col * module_mm)
            y = mm(LABEL_HEIGHT_MM - top_mm - (row + 1) * module_mm)
            module = mm(module_mm)
            commands.append(f"{x:.4f} {y:.4f} {module:.4f} {module:.4f} re f")
    commands.append("Q")
    return commands


def text_command(text: str, *, x_mm: float, baseline_mm: float, size: float, weight: str = "regular") -> str:
    font = "/F2" if weight == "bold" else "/F1"
    color = "0.090 0.125 0.106 rg" if weight == "bold" else "0.373 0.424 0.392 rg"
    return f"BT {font} {size:.2f} Tf {color} {mm(x_mm):.4f} {pdf_y(baseline_mm):.4f} Td ({pdf_escape(text)}) Tj ET"


def mm(value: float) -> float:
    return value * PT_PER_MM


def pdf_y(value_from_top_mm: float) -> float:
    return mm(LABEL_HEIGHT_MM - value_from_top_mm)


def pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def build_pdf(content: str) -> bytes:
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PDF_WIDTH_PT:.4f} {PDF_HEIGHT_PT:.4f}] "
            "/Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R >>"
        ).encode("ascii"),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>",
        f"<< /Length {len(content.encode('utf-8'))} >>\nstream\n{content}endstream".encode("utf-8"),
    ]
    output = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for index, obj in enumerate(objects, start=1):
        offsets.append(len(output))
        output.extend(f"{index} 0 obj\n".encode("ascii"))
        output.extend(obj)
        output.extend(b"\nendobj\n")
    xref = len(output)
    output.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    output.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    output.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode("ascii")
    )
    return bytes(output)
