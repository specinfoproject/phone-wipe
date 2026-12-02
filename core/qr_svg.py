"""
Zero-dependency ISO/IEC 18004 QR Code SVG generator (Pure Python 3 standard library).
Supports Byte Mode (UTF-8), Error Correction Level L, Versions 1..6 (up to 134 bytes),
automatic mask selection, and crisp 4-module quiet zone for instant smartphone scanning.
"""

from __future__ import annotations

from typing import List, Optional, Tuple

# (version: (size, data_codewords, ec_codewords_per_block, num_blocks, alignment_centers))
# Versions 1-L .. 5-L use a single Reed-Solomon block; 6-L uses 2 interleaved blocks.
_VERSION_SPECS = {
    1: (21, 19, 7, 1, []),
    2: (25, 34, 10, 1, [6, 18]),
    3: (29, 55, 15, 1, [6, 22]),
    4: (33, 80, 20, 1, [6, 26]),
    5: (37, 108, 26, 1, [6, 30]),
    6: (41, 136, 18, 2, [6, 34]),
}

# Precompute GF(256) log/antilog tables with primitive polynomial 0x11D
_GF_EXP = [0] * 512
_GF_LOG = [0] * 256
_val = 1
for _i in range(255):
    _GF_EXP[_i] = _val
    _GF_LOG[_val] = _i
    _val <<= 1
    if _val & 0x100:
        _val ^= 0x11D
for _i in range(255, 512):
    _GF_EXP[_i] = _GF_EXP[_i - 255]


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _rs_generator_poly(degree: int) -> List[int]:
    poly = [1]
    for i in range(degree):
        next_poly = [0] * (len(poly) + 1)
        factor = _GF_EXP[i]
        for j, coef in enumerate(poly):
            next_poly[j] ^= coef
            next_poly[j + 1] ^= _gf_mul(coef, factor)
        poly = next_poly
    return poly


def _rs_remainder(data: List[int], ec_len: int) -> List[int]:
    gen = _rs_generator_poly(ec_len)
    rem = [0] * ec_len
    for byte in data:
        factor = byte ^ rem[0]
        rem = rem[1:] + [0]
        if factor != 0:
            for i in range(ec_len):
                rem[i] ^= _gf_mul(gen[i + 1], factor)
    return rem


def _encode_codewords(payload_bytes: bytes) -> Tuple[int, List[int]]:
    length = len(payload_bytes)
    chosen_ver = None
    for ver, (_, data_cw, _, _, _) in _VERSION_SPECS.items():
        # Byte mode: 4-bit mode (0100) + 8-bit length (for V1..9) = 12 bits overhead
        max_bytes = data_cw - 2
        if length <= max_bytes:
            chosen_ver = ver
            break
    if chosen_ver is None:
        payload_bytes = payload_bytes[:130]
        length = len(payload_bytes)
        chosen_ver = 6

    _, total_data_cw, ec_per_block, num_blocks, _ = _VERSION_SPECS[chosen_ver]

    bits: List[int] = [0, 1, 0, 0]  # Byte mode indicator (0100)
    for shift in range(7, -1, -1):
        bits.append((length >> shift) & 1)
    for b in payload_bytes:
        for shift in range(7, -1, -1):
            bits.append((b >> shift) & 1)

    max_bits = total_data_cw * 8
    terminator = min(4, max_bits - len(bits))
    bits.extend([0] * terminator)
    while len(bits) % 8 != 0:
        bits.append(0)

    data_codewords: List[int] = []
    for i in range(0, len(bits), 8):
        val = 0
        for bit in bits[i : i + 8]:
            val = (val << 1) | bit
        data_codewords.append(val)

    pad_bytes = (0xEC, 0x11)
    pad_idx = 0
    while len(data_codewords) < total_data_cw:
        data_codewords.append(pad_bytes[pad_idx % 2])
        pad_idx += 1

    if num_blocks == 1:
        ec = _rs_remainder(data_codewords, ec_per_block)
        return chosen_ver, data_codewords + ec

    block_size = total_data_cw // num_blocks
    data_blocks = [
        data_codewords[i * block_size : (i + 1) * block_size] for i in range(num_blocks)
    ]
    ec_blocks = [_rs_remainder(blk, ec_per_block) for blk in data_blocks]

    interleaved: List[int] = []
    for col in range(block_size):
        for b in range(num_blocks):
            interleaved.append(data_blocks[b][col])
    for col in range(ec_per_block):
        for b in range(num_blocks):
            interleaved.append(ec_blocks[b][col])
    return chosen_ver, interleaved


def _format_bits_level_l(mask: int) -> int:
    # Error correction level L = 01
    data = (0b01 << 3) | (mask & 0b111)
    rem = data << 10
    for shift in range(14, 9, -1):
        if (rem >> shift) & 1:
            rem ^= 0x537 << (shift - 10)
    return ((data << 10) | rem) ^ 0x5412


def _place_finder(grid: List[List[Optional[int]]], reserved: List[List[bool]], r0: int, c0: int) -> None:
    size = len(grid)
    for dr in range(-1, 8):
        for dc in range(-1, 8):
            r, c = r0 + dr, c0 + dc
            if 0 <= r < size and 0 <= c < size:
                in_outer = 0 <= dr <= 6 and 0 <= dc <= 6
                is_border = dr in (0, 6) or dc in (0, 6)
                is_center = 2 <= dr <= 4 and 2 <= dc <= 4
                grid[r][c] = 1 if (in_outer and (is_border or is_center)) else 0
                reserved[r][c] = True


def _place_alignment(grid: List[List[Optional[int]]], reserved: List[List[bool]], rc: int, cc: int) -> None:
    for dr in range(-2, 3):
        for dc in range(-2, 3):
            r, c = rc + dr, cc + dc
            dark = max(abs(dr), abs(dc)) in (0, 2)
            grid[r][c] = 1 if dark else 0
            reserved[r][c] = True


def _write_format_bits(grid: List[List[int]], size: int, mask: int) -> None:
    fmt = _format_bits_level_l(mask)
    # Around top-left finder
    tl_coords = [
        (8, 0), (8, 1), (8, 2), (8, 3), (8, 4), (8, 5), (8, 7), (8, 8),
        (7, 8), (5, 8), (4, 8), (3, 8), (2, 8), (1, 8), (0, 8),
    ]
    for i, (r, c) in enumerate(tl_coords):
        grid[r][c] = (fmt >> (14 - i)) & 1

    # Split between bottom-left and top-right finders
    for i in range(7):
        grid[size - 1 - i][8] = (fmt >> (14 - i)) & 1
    for i in range(7, 15):
        grid[8][size - 15 + i] = (fmt >> (14 - i)) & 1


def _mask_cond(mask: int, r: int, c: int) -> bool:
    if mask == 0:
        return (r + c) % 2 == 0
    if mask == 1:
        return r % 2 == 0
    if mask == 2:
        return c % 3 == 0
    if mask == 3:
        return (r + c) % 3 == 0
    if mask == 4:
        return ((r // 2) + (c // 3)) % 2 == 0
    if mask == 5:
        return ((r * c) % 2 + (r * c) % 3) == 0
    if mask == 6:
        return (((r * c) % 2 + (r * c) % 3) % 2) == 0
    return (((r + c) % 2 + (r * c) % 3) % 2) == 0


def _penalty_score(grid: List[List[int]]) -> int:
    n = len(grid)
    score = 0
    # Rule 1: adjacent runs >= 5
    for r in range(n):
        run_len = 1
        for c in range(1, n):
            if grid[r][c] == grid[r][c - 1]:
                run_len += 1
            else:
                if run_len >= 5:
                    score += 3 + (run_len - 5)
                run_len = 1
        if run_len >= 5:
            score += 3 + (run_len - 5)

    for c in range(n):
        run_len = 1
        for r in range(1, n):
            if grid[r][c] == grid[r - 1][c]:
                run_len += 1
            else:
                if run_len >= 5:
                    score += 3 + (run_len - 5)
                run_len = 1
        if run_len >= 5:
            score += 3 + (run_len - 5)

    # Rule 2: 2x2 blocks
    for r in range(n - 1):
        for c in range(n - 1):
            v = grid[r][c]
            if v == grid[r][c + 1] == grid[r + 1][c] == grid[r + 1][c + 1]:
                score += 3
    return score


def generate_qr_matrix(text: str) -> List[List[int]]:
    """Generate a standard-compliant ISO/IEC 18004 QR matrix (1=dark, 0=light)."""
    ver, codewords = _encode_codewords(text.encode("utf-8"))
    size, _, _, _, align_centers = _VERSION_SPECS[ver]

    base: List[List[Optional[int]]] = [[None] * size for _ in range(size)]
    reserved: List[List[bool]] = [[False] * size for _ in range(size)]

    _place_finder(base, reserved, 0, 0)
    _place_finder(base, reserved, 0, size - 7)
    _place_finder(base, reserved, size - 7, 0)

    for r in align_centers:
        for c in align_centers:
            if (r == 6 and c == 6) or (r == 6 and c == size - 7) or (r == size - 7 and c == 6):
                continue
            _place_alignment(base, reserved, r, c)

    # Timing patterns
    for i in range(8, size - 8):
        bit = 1 if i % 2 == 0 else 0
        if not reserved[6][i]:
            base[6][i] = bit
            reserved[6][i] = True
        if not reserved[i][6]:
            base[i][6] = bit
            reserved[i][6] = True

    # Dark module + reserve format areas
    base[size - 8][8] = 1
    reserved[size - 8][8] = True
    for i in range(9):
        reserved[8][i] = True
        reserved[i][8] = True
    for i in range(8):
        reserved[8][size - 1 - i] = True
        reserved[size - 1 - i][8] = True

    # Bit stream including remainder bits (7 remainder bits for V2..V6, 0 for V1)
    bit_stream: List[int] = []
    for cw in codewords:
        for shift in range(7, -1, -1):
            bit_stream.append((cw >> shift) & 1)
    if ver >= 2:
        bit_stream.extend([0] * 7)

    # Upward/downward 2-column zigzag placement
    bit_idx = 0
    col = size - 1
    upward = True
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(size - 1, -1, -1) if upward else range(size)
        for r in rows:
            for dc in (0, -1):
                c = col + dc
                if not reserved[r][c]:
                    base[r][c] = bit_stream[bit_idx] if bit_idx < len(bit_stream) else 0
                    bit_idx += 1
        upward = not upward
        col -= 2

    best_grid: Optional[List[List[int]]] = None
    best_score = 10**9
    for mask in range(8):
        candidate = [[int(base[r][c] or 0) for c in range(size)] for r in range(size)]
        for r in range(size):
            for c in range(size):
                if not reserved[r][c] and _mask_cond(mask, r, c):
                    candidate[r][c] ^= 1
        _write_format_bits(candidate, size, mask)
        sc = _penalty_score(candidate)
        if sc < best_score:
            best_score = sc
            best_grid = candidate

    assert best_grid is not None
    return best_grid


def generate_qr_rows(text: str) -> List[str]:
    """Return QR matrix as compact list of '0'/'1' strings (1=dark, 0=light)."""
    return ["".join("1" if cell else "0" for cell in row) for row in generate_qr_matrix(text)]


def render_qr_svg(text: str, quiet_zone: int = 4) -> str:
    """Render a scannable vector SVG QR code with white quiet zone and merged row runs."""
    matrix = generate_qr_matrix(text)
    n = len(matrix)
    total = n + quiet_zone * 2
    rects = [f'<rect width="{total}" height="{total}" fill="#ffffff"/>']
    for r, row in enumerate(matrix):
        y = r + quiet_zone
        c = 0
        while c < n:
            if row[c]:
                start = c
                while c < n and row[c]:
                    c += 1
                rects.append(
                    f'<rect x="{start + quiet_zone}" y="{y}" width="{c - start}" height="1" fill="#000000"/>'
                )
            else:
                c += 1
    return (
        f'<svg viewBox="0 0 {total} {total}" shape-rendering="crispEdges" '
        f'xmlns="http://www.w3.org/2000/svg">{"".join(rects)}</svg>'
    )
