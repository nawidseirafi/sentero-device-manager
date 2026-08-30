from __future__ import annotations


def wifi_payload(ssid: str) -> str:
    escaped = ''.join('\\' + ch if ch in r'\\;,:' + '"' else ch for ch in ssid)
    return f'WIFI:T:nopass;S:{escaped};;'


def qr_matrix_v4_l(text: str) -> list[list[bool]]:
    version = 4
    size = 17 + version * 4
    data_codewords = 80
    ecc_codewords = 20

    raw = text.encode('utf-8')
    if len(raw) > 78:
        raise ValueError('QR payload too large')

    bits: list[int] = []

    def append_bits(value: int, length: int) -> None:
        for i in range(length - 1, -1, -1):
            bits.append((value >> i) & 1)

    append_bits(0b0100, 4)
    append_bits(len(raw), 8)
    for byte in raw:
        append_bits(byte, 8)
    capacity = data_codewords * 8
    for _ in range(min(4, capacity - len(bits))):
        bits.append(0)
    while len(bits) % 8:
        bits.append(0)
    data = [sum(bits[i + j] << (7 - j) for j in range(8)) for i in range(0, len(bits), 8)]
    pad = [0xEC, 0x11]
    original_len = len(data)
    while len(data) < data_codewords:
        data.append(pad[(len(data) - original_len) & 1])

    def gf_mul(x: int, y: int) -> int:
        z = 0
        for i in range(7, -1, -1):
            z = (z << 1) ^ ((z >> 7) * 0x11D)
            if (y >> i) & 1:
                z ^= x
        return z & 0xFF

    divisor = [0] * (ecc_codewords - 1) + [1]
    root = 1
    for _ in range(ecc_codewords):
        for j in range(ecc_codewords):
            divisor[j] = gf_mul(divisor[j], root)
            if j + 1 < ecc_codewords:
                divisor[j] ^= divisor[j + 1]
        root = gf_mul(root, 0x02)
    rem = [0] * ecc_codewords
    for byte in data:
        factor = byte ^ rem.pop(0)
        rem.append(0)
        for i, coefficient in enumerate(divisor):
            rem[i] ^= gf_mul(coefficient, factor)
    codewords = data + rem
    data_bits = [(byte >> i) & 1 for byte in codewords for i in range(7, -1, -1)]

    modules = [[False] * size for _ in range(size)]
    function = [[False] * size for _ in range(size)]

    def set_function(row: int, col: int, dark: bool) -> None:
        if 0 <= row < size and 0 <= col < size:
            modules[row][col] = dark
            function[row][col] = True

    def finder(center_row: int, center_col: int) -> None:
        for dr in range(-4, 5):
            for dc in range(-4, 5):
                row, col = center_row + dr, center_col + dc
                if 0 <= row < size and 0 <= col < size:
                    dist = max(abs(dr), abs(dc))
                    set_function(row, col, dist != 2 and dist != 4)

    finder(3, 3)
    finder(3, size - 4)
    finder(size - 4, 3)
    for i in range(8, size - 8):
        set_function(6, i, i % 2 == 0)
        set_function(i, 6, i % 2 == 0)
    for dr in range(-2, 3):
        for dc in range(-2, 3):
            set_function(26 + dr, 26 + dc, max(abs(dr), abs(dc)) != 1)

    def format_bits(mask: int) -> None:
        value = (0b01 << 3) | mask
        remv = value
        for _ in range(10):
            remv = (remv << 1) ^ ((remv >> 9) * 0x537)
        value = ((value << 10) | remv) ^ 0x5412
        bit = lambda i: ((value >> i) & 1) != 0
        for i in range(6):
            set_function(i, 8, bit(i))
        set_function(7, 8, bit(6))
        set_function(8, 8, bit(7))
        set_function(8, 7, bit(8))
        for i in range(9, 15):
            set_function(8, 14 - i, bit(i))
        for i in range(8):
            set_function(8, size - 1 - i, bit(i))
        for i in range(8, 15):
            set_function(size - 15 + i, 8, bit(i))
        set_function(size - 8, 8, True)

    format_bits(0)
    bit_index = 0
    upward = True
    col = size - 1
    while col >= 1:
        if col == 6:
            col -= 1
        rows = range(size - 1, -1, -1) if upward else range(size)
        for row in rows:
            for current_col in (col, col - 1):
                if function[row][current_col]:
                    continue
                dark = bit_index < len(data_bits) and data_bits[bit_index] == 1
                bit_index += 1
                if (row + current_col) % 2 == 0:
                    dark = not dark
                modules[row][current_col] = dark
        upward = not upward
        col -= 2
    return modules


def setup_wifi_qr_svg(ssid: str) -> str:
    payload = wifi_payload(ssid)
    matrix = qr_matrix_v4_l(payload)
    border = 4
    size = len(matrix) + border * 2
    parts: list[str] = []
    for row, line in enumerate(matrix):
        for col, dark in enumerate(line):
            if dark:
                parts.append(f'M{col + border},{row + border}h1v1h-1z')
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" '
        'shape-rendering="crispEdges" role="img" aria-label="Sentero Setup WLAN QR-Code">'
        '<rect width="100%" height="100%" fill="white"/>'
        f'<path d="{"".join(parts)}" fill="black"/></svg>\n'
    )
