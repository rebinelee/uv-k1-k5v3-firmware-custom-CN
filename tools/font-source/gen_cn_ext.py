# -*- coding: utf-8 -*-
r"""Generate Chinese glyphs for the unified two-byte font table.

Encoding (see App/font_cn.h): every Chinese glyph is two bytes,
  <0x7F><0x20 + index>,  index = 0..127 (FONT_CN_COUNT = 128).
The packed tables gFontCN_Data / gFontCN_Offset are FW_ASSET like the
English fonts: they live in the external asset zone in asset builds
(Fusion) and in internal flash in Custom (no assets).

Pipeline: wenquanyi_11pt.pcf --pcf2bdf--> BDF --this script--> C data.

The four rules from App/font_cn.h are enforced mechanically:
 1. source font is wenquanyi_11pt.pcf (11pt / 15px), converted by pcf2bdf;
 2. before anything else the script re-derives 中 (U+4E2D, index 3) and
    号 (U+53F7, index 20) and compares them byte-for-byte with
    App/font_cn.c -- a mismatch aborts;
 3. no vertical centering: cell row = BDF row index (row_off = 0);
 4. no PIL / font renderer: raw pcf2bdf bitmap rows only.

Cell layout (16x16, 32 bytes, column-major):
  upper 16 bytes = rows 0..7,  one byte per column, bit0 = top row
  lower 16 bytes = rows 8..15, one byte per column, bit0 = row 8

Storage: the source rows in App/font_cn.c are under #if 0 and are not
compiled. The build uses a bounding-box packed table (gFontCN_Data +
gFontCN_Offset, ~3.5 KB for 128 slots instead of 4 KB), decoded by
FONT_CN_LoadGlyph(). Each record is a 2-byte box header plus w*h
column-major bits; empty slots have Offset[i] == Offset[i+1].

Usage:
  python tools/font-source/gen_cn_ext.py --check
      validate the pipeline against 中/号 only (writes nothing)
  python tools/font-source/gen_cn_ext.py --verify [--dump-cells FILE]
      validate the checked-in packed table against the source rows and
      the CN_C macros (each macro must name its row's character); no
      pcf2bdf needed (CI uses this)
  python tools/font-source/gen_cn_ext.py --repack [--write]
      regenerate the packed table from the source rows; no pcf2bdf
  python tools/font-source/gen_cn_ext.py --add 举=128 [--write]
      fill index 128 with 举 (dry-run prints C code). All 128 slots
      0..127 are occupied, so this first requires raising COUNT and
      FONT_CN_COUNT and appending an indexed empty row such as
      `{0},    // [128] empty`. --write updates
      the marker regions in App/font_cn.h (CN_C macros) and
      App/font_cn.c (source rows + packed table). Unassigned slots stay
      {0}. Existing rows/macros are preserved; re-running is idempotent.

pcf2bdf: taken from PATH, otherwise via WSL ("wsl pcf2bdf"). Debian/Ubuntu:
  wsl -u root -e apt-get install -y pcf2bdf
"""

import argparse
import random
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent

COUNT = 128
GLYPH_BYTES = 32
HALF_BYTES = 16
CELL_SIZE = 16

CHECK_GLYPHS = ((0x4E2D, 3, "中"), (0x53F7, 20, "号"))   # must match font_cn.c

HEADER_PATH = REPO / "App" / "font_cn.h"
TABLE_PATH = REPO / "App" / "font_cn.c"

HEADER_BEGIN = "/* BEGIN GENERATED CN MACROS (tools/font-source/gen_cn_ext.py) */"
HEADER_END = "/* END GENERATED CN MACROS */"
TABLE_BEGIN = "/* BEGIN GENERATED CN GLYPHS (tools/font-source/gen_cn_ext.py) */"
TABLE_END = "/* END GENERATED CN GLYPHS */"
PACKED_BEGIN = "/* BEGIN GENERATED CN PACKED DATA (tools/font-source/gen_cn_ext.py) */"
PACKED_END = "/* END GENERATED CN PACKED DATA */"
MAX_RECORD = 2 + (CELL_SIZE * CELL_SIZE + 7) // 8


# ---------------------------------------------------------------- BDF input

def wslpath(win_path):
    # wslpath mangles backslashes passed through the Windows->WSL argv
    # boundary, so always hand it a forward-slash path.
    win_path = str(win_path).replace("\\", "/")
    out = subprocess.run(["wsl", "wslpath", "-u", win_path],
                         capture_output=True, text=True, check=True)
    return out.stdout.strip()


def ensure_bdf(args):
    if args.bdf:
        return Path(args.bdf)
    pcf = Path(args.pcf)
    if not pcf.is_file():
        raise SystemExit("PCF not found: %s" % pcf)
    out = Path(tempfile.gettempdir()) / "wenquanyi_11pt.bdf"
    exe = shutil.which("pcf2bdf")
    if exe:
        subprocess.run([exe, "-o", str(out), str(pcf)], check=True)
    else:
        try:
            subprocess.run(["wsl", "pcf2bdf", "-o", wslpath(out), wslpath(pcf)],
                           check=True)
        except (FileNotFoundError, subprocess.CalledProcessError):
            raise SystemExit("pcf2bdf not found. Install it (WSL: "
                             "wsl -u root -e apt-get install -y pcf2bdf) or "
                             "pass --bdf with a preconverted file.")
    return out


def parse_bdf(path):
    """Return {codepoint: (bbx_w, bbx_h, bbx_x, bbx_y, [hex row strings])}."""
    glyphs = {}
    encoding = None
    bbx = None
    rows = None
    in_bitmap = False
    for raw in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if in_bitmap:
            if line == "ENDCHAR":
                if encoding is not None:
                    glyphs[encoding] = (bbx[0], bbx[1], bbx[2], bbx[3], rows)
                in_bitmap = False
                encoding = bbx = rows = None
            elif line:
                rows.append(line)
            continue
        if line.startswith("ENCODING "):
            encoding = int(line.split()[1])
        elif line.startswith("BBX "):
            parts = line.split()
            bbx = (int(parts[1]), int(parts[2]), int(parts[3]), int(parts[4]))
        elif line == "BITMAP":
            rows = []
            in_bitmap = True
    return glyphs


def glyph_bytes(glyph):
    """BDF glyph -> 32 column-major bytes, bit0 = top of each 8-row band."""
    w, h, xoff, _yoff, rows = glyph
    data = [0] * GLYPH_BYTES
    for r, rowhex in enumerate(rows):
        value = int(rowhex, 16)
        width_bits = len(rowhex) * 4
        if width_bits < w:
            raise SystemExit("short BITMAP row (width %d, got %d bits)"
                             % (w, width_bits))
        for b in range(w):
            if (value >> (width_bits - 1 - b)) & 1:
                col = xoff + b
                if 0 <= r < CELL_SIZE and 0 <= col < CELL_SIZE:
                    half = r // 8
                    data[half * HALF_BYTES + col] |= 1 << (r & 7)
    return data


# --------------------------------------------------- existing table / macros

ROW_RE = re.compile(
    r"\{\s*([^{}]*?)\s*\}\s*,\s*//\s*\[(\d+)\]\s*(\S*)")


def extract_region(text, begin, end):
    """Text between two markers, excluding the markers themselves."""
    start = text.index(begin) + len(begin)
    return text[start:text.index(end, start)]


def parse_rows(path):
    """{index: (32-byte list, name)} from App/font_cn.c marker region.

    Only the glyph marker region is scanned: the packed data region also
    contains braces, and a stray '// [n]' there must never be read as a row.
    """
    text = Path(path).read_text(encoding="utf-8")
    rows = {}
    for match in ROW_RE.finditer(extract_region(text, TABLE_BEGIN, TABLE_END)):
        index = int(match.group(2))
        if index in rows:
            raise SystemExit("duplicate glyph row [%d] in %s" % (index, path))
        inner = match.group(1).strip()
        if inner == "0":
            data = [0] * GLYPH_BYTES
        else:
            data = [int(b, 16) for b in re.findall(r"0x[0-9A-Fa-f]{1,2}",
                                                   inner)]
        if len(data) != GLYPH_BYTES:
            raise SystemExit("row %d has %d bytes (expected %d)"
                             % (index, len(data), GLYPH_BYTES))
        rows[index] = (data, match.group(3))
    if sorted(rows) != list(range(COUNT)):
        raise SystemExit("glyph rows must be exactly [0..%d], got %d rows"
                         % (COUNT - 1, len(rows)))
    return rows


MACRO_RE = re.compile(r"#define\s+(CN_C[0-9A-F]{4})\s+FONT_CN_CHAR\((\d+)\)")


def parse_macros(path):
    return {m.group(1): int(m.group(2))
            for m in MACRO_RE.finditer(Path(path).read_text(encoding="utf-8"))}


COUNT_RE = re.compile(r"#define\s+FONT_CN_COUNT\s+(\d+)u?\b")


def parse_count(path):
    """FONT_CN_COUNT declared in App/font_cn.h (must match COUNT)."""
    match = COUNT_RE.search(Path(path).read_text(encoding="utf-8"))
    if not match:
        raise SystemExit("FONT_CN_COUNT not found in %s" % path)
    return int(match.group(1))


def self_check(glyphs, rows):
    ok = True
    for cp, index, name in CHECK_GLYPHS:
        if index not in rows:
            raise SystemExit("cannot read glyph %d (%s) from font_cn.c"
                             % (index, name))
        if cp not in glyphs:
            raise SystemExit("codepoint U+%04X (%s) missing from the BDF"
                             % (cp, name))
        generated = glyph_bytes(glyphs[cp])
        expected = rows[index][0]
        if generated == expected:
            print("self-check OK: %s (U+%04X, index %d) matches byte-for-byte"
                  % (name, cp, index))
        else:
            ok = False
            print("self-check FAILED for %s (U+%04X, index %d):"
                  % (name, cp, index))
            print("  expected: %s" % " ".join("%02X" % b for b in expected))
            print("  generated: %s" % " ".join("%02X" % b for b in generated))
    if not ok:
        raise SystemExit("self-check failed: bit order / column layout / row "
                         "offset do not match the existing font; do not use "
                         "the output")


# ------------------------------------------------------------------ output

def parse_add(spec):
    """'U+4E2D=<index>' or '中=<index>' -> (codepoint, index)."""
    key, _, slot_text = spec.partition("=")
    slot = int(slot_text)
    if not 0 <= slot < COUNT:
        raise SystemExit("index %d out of range 0..%d in %r"
                         % (slot, COUNT - 1, spec))
    if key.upper().startswith("U+"):
        cp = int(key[2:], 16)
    else:
        cp = ord(key)
    if not 0 < cp <= 0xFFFF:
        raise SystemExit("bad codepoint in %r" % spec)
    return cp, slot


def render_table(rows):
    lines = []
    for index in range(COUNT):
        if index in rows and any(rows[index][0]):
            data, name = rows[index]
            cells = ", ".join("0x%02X" % b for b in data)
            lines.append("    {%s},    // [%d] %s" % (cells, index, name))
        elif index in rows:
            name = rows[index][1]
            lines.append("    {0},    // [%d] %s"
                         % (index, name if name else "empty"))
        else:
            lines.append("    {0},    // [%d] empty" % index)
    return "\n".join(lines)


def render_macros(macros):
    lines = []
    for name, index in sorted(macros.items(), key=lambda kv: (kv[1], kv[0])):
        lines.append("#define %s FONT_CN_CHAR(%d)" % (name, index))
    return "\n".join(lines)


def replace_region(text, begin, end, content):
    start = text.index(begin) + len(begin)
    stop = text.index(end)
    return text[:start] + "\n" + content + "\n" + text[stop:]


# ------------------------------------------------- packed bounding-box format
#
# Each non-empty glyph is one record:
#   byte0 = x0 | (y0 << 4)          ink left/top, 0..15
#   byte1 = (w - 1) | ((h - 1) << 4) ink width/height, 1..16
#   payload = w*h ink bits, column-major, LSB-first:
#             for col in x0..x0+w-1 { for row in y0..y0+h-1 { bit } }
# Empty slots have no record; Offset[i] == Offset[i+1].
# Offset[COUNT] is sizeof(gFontCN_Data).

def cell_bbox(cell):
    """(x0, y0, w, h) of the ink in a 32-byte cell, or None if empty."""
    xs = [c for c in range(CELL_SIZE) if cell[c] or cell[HALF_BYTES + c]]
    if not xs:
        return None
    ys = [r for r in range(CELL_SIZE)
          if any((cell[:HALF_BYTES] if r < 8 else cell[HALF_BYTES:])[c]
                 >> (r & 7) & 1 for c in range(CELL_SIZE))]
    x0, y0 = min(xs), min(ys)
    return x0, y0, max(xs) - x0 + 1, max(ys) - y0 + 1


def encode_cell(cell):
    """32-byte cell -> bbox record (empty string for an empty cell)."""
    box = cell_bbox(cell)
    if box is None:
        return b""
    x0, y0, w, h = box
    rec = bytearray(((x0 & 0x0F) | ((y0 & 0x0F) << 4),
                     ((w - 1) & 0x0F) | (((h - 1) & 0x0F) << 4)))
    acc = 0
    nbits = 0
    for col in range(x0, x0 + w):
        for row in range(y0, y0 + h):
            bit = (cell[:HALF_BYTES] if row < 8 else cell[HALF_BYTES:])[col]
            if (bit >> (row & 7)) & 1:
                acc |= 1 << nbits
            nbits += 1
            if nbits == 8:
                rec.append(acc)
                acc = 0
                nbits = 0
    if nbits:
        rec.append(acc)
    if len(rec) > MAX_RECORD:
        raise SystemExit("internal error: record is %d bytes" % len(rec))
    return bytes(rec)


def decode_cell(rec):
    """bbox record -> 32-byte cell, for the Python-side round-trip check."""
    out = [0] * GLYPH_BYTES
    if not rec:
        return out
    x0, y0 = rec[0] & 0x0F, rec[0] >> 4
    w, h = (rec[1] & 0x0F) + 1, (rec[1] >> 4) + 1
    if x0 + w > CELL_SIZE or y0 + h > CELL_SIZE:
        raise SystemExit("record box %r does not fit the 16x16 cell"
                         % ((x0, y0, w, h),))
    if len(rec) != 2 + (w * h + 7) // 8:
        raise SystemExit("record length %d does not match box %r"
                         % (len(rec), (x0, y0, w, h)))
    k = 0
    for col in range(x0, x0 + w):
        for row in range(y0, y0 + h):
            if (rec[2 + (k >> 3)] >> (k & 7)) & 1:
                out[(row >> 3) * CELL_SIZE + col] |= 1 << (row & 7)
            k += 1
    return out


def pack_rows(rows):
    """(offsets, data) for all COUNT slots; rows maps index -> (cell, name)."""
    data = bytearray()
    offsets = []
    for index in range(COUNT):
        offsets.append(len(data))
        data += encode_cell(rows[index][0])
    offsets.append(len(data))
    if len(data) > 0xFFFF:
        raise SystemExit("packed font is %d bytes; uint16 offsets cannot "
                         "address it" % len(data))
    return offsets, bytes(data)


def render_packed(offsets, data):
    lines = [
        "/* GENERATED - do not edit. Change the source rows above, then run",
        " * tools/font-source/gen_cn_ext.py --repack --write. */",
        "#define FONT_CN_PACKED_COUNT %du" % COUNT,
        "",
        "const uint8_t gFontCN_Data[] FW_ASSET = {",
    ]
    for i in range(0, len(data), 16):
        lines.append("    " + ", ".join("0x%02X" % b for b in data[i:i + 16])
                     + ",")
    lines.append("};")
    lines.append("")
    lines.append("const uint16_t gFontCN_Offset[FONT_CN_COUNT + 1] FW_ASSET = {")
    for i in range(0, len(offsets), 12):
        lines.append("    " + ", ".join("%d" % v for v in offsets[i:i + 12])
                     + ",")
    lines.append("};")
    return "\n".join(lines)


def parse_packed(text):
    """(offsets, data) from the packed marker region of App/font_cn.c."""
    region = extract_region(text, PACKED_BEGIN, PACKED_END)
    match = re.search(r"gFontCN_Data[^=]*=\s*\{(.*?)\};", region, re.S)
    if not match:
        raise SystemExit("gFontCN_Data not found between the packed markers")
    data = bytes(int(v, 16)
                 for v in re.findall(r"0x([0-9A-Fa-f]{2})", match.group(1)))

    match = re.search(r"gFontCN_Offset[^=]*=\s*\{(.*?)\};", region, re.S)
    if not match:
        raise SystemExit("gFontCN_Offset not found between the packed markers")
    offsets = [int(v, 10) for v in re.findall(r"\b\d+\b", match.group(1))]
    return offsets, data


def dump_cells(rows, path):
    """Write one 64-hex-digit line per slot (for the host-side C test)."""
    lines = []
    for index in range(COUNT):
        cell = rows[index][0]
        lines.append("".join("%02X" % b for b in cell))
    with open(path, "w", encoding="ascii", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")
    print("dumped %d reference cells to %s" % (COUNT, path))


def self_test_codec():
    """Round-trip synthetic cells, including the 16x16 and corner cases."""
    rng = random.Random(0xC0FFEE)
    cells = [[0xFF] * GLYPH_BYTES]
    for col, row in ((0, 0), (CELL_SIZE - 1, 0),
                     (0, CELL_SIZE - 1), (CELL_SIZE - 1, CELL_SIZE - 1)):
        cell = [0] * GLYPH_BYTES
        cell[(row // 8) * CELL_SIZE + col] = 1 << (row & 7)
        cells.append(cell)
    cells.extend([rng.randrange(256) for _ in range(GLYPH_BYTES)]
                 for _ in range(500))
    for cell in cells:
        if decode_cell(encode_cell(cell)) != cell:
            raise SystemExit("internal codec self-test failed for %r" % cell)


def validate(rows, offsets, data, macros, require_macros=False):
    """Check packing invariants, source round-trip and macro targets."""
    if len(offsets) != COUNT + 1:
        raise SystemExit("expected %d offsets, got %d"
                         % (COUNT + 1, len(offsets)))
    if offsets[0] != 0 or offsets[-1] != len(data):
        raise SystemExit("offset range [%d..%d] does not match data size %d"
                         % (offsets[0], offsets[-1], len(data)))
    for index in range(COUNT):
        if offsets[index] > offsets[index + 1]:
            raise SystemExit("offsets are not monotonic at glyph %d" % index)
        delta = offsets[index + 1] - offsets[index]
        if delta and not 3 <= delta <= MAX_RECORD:
            raise SystemExit("glyph %d has an invalid record length %d"
                             % (index, delta))
        expected = rows[index][0]
        got = decode_cell(data[offsets[index]:offsets[index + 1]])
        if got != expected:
            raise SystemExit("glyph %d mismatch: expected %s, decoded %s"
                             % (index,
                                " ".join("%02X" % b for b in expected),
                                " ".join("%02X" % b for b in got)))
        if (delta == 0) != (not any(expected)):
            raise SystemExit("glyph %d empty/non-empty state disagrees with "
                             "the offset table" % index)

    owned = set()
    for name, index in macros.items():
        if not 0 <= index < COUNT:
            raise SystemExit("%s points to index %d outside 0..%d"
                             % (name, index, COUNT - 1))
        if offsets[index] == offsets[index + 1]:
            raise SystemExit("%s points to empty slot %d" % (name, index))
        expected = chr(int(name[4:], 16))
        actual = rows[index][1]
        if actual != expected:
            raise SystemExit("%s points to slot %d, which is labelled %r, "
                             "not %r" % (name, index, actual, expected))
        owned.add(index)
    for index in range(COUNT):
        if offsets[index] != offsets[index + 1] and index not in owned:
            message = ("glyph %d has data but no CN_C macro; it costs "
                       "%d bytes and is unreachable"
                       % (index, offsets[index + 1] - offsets[index]))
            if require_macros:
                raise SystemExit(message)
            print("warning: " + message)

    self_test_codec()
    used = sum(1 for i in range(COUNT) if offsets[i] != offsets[i + 1])
    print("packed font OK: %d used, %d empty; data %d B + offsets %d B = "
          "%d B (was %d B)"
          % (used, COUNT - used, len(data), 2 * len(offsets),
             len(data) + 2 * len(offsets), COUNT * GLYPH_BYTES))


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--pcf", default=str(HERE / "wenquanyi_11pt.pcf"))
    ap.add_argument("--bdf", help="use a preconverted BDF instead of the PCF")
    ap.add_argument("--check", action="store_true",
                    help="validate the pipeline against 中/号 and exit "
                         "(the default when no --add is given)")
    ap.add_argument("--verify", action="store_true",
                    help="validate the packed table in App/font_cn.c without "
                         "pcf2bdf (used by CI)")
    ap.add_argument("--repack", action="store_true",
                    help="regenerate the packed table from the source rows "
                         "without pcf2bdf (combine with --write)")
    ap.add_argument("--dump-cells", metavar="PATH",
                    help="with --verify, write one 64-hex-digit line per slot")
    ap.add_argument("--add", action="append", default=[],
                    help="fill a glyph index, e.g. 举=128 or U+4E3E=128 "
                         "(requires growing COUNT first)")
    ap.add_argument("--write", action="store_true",
                    help="update App/font_cn.h and App/font_cn.c "
                         "(default: dry-run to stdout)")
    ap.add_argument("--header", default=str(HEADER_PATH))
    ap.add_argument("--table", default=str(TABLE_PATH))
    args = ap.parse_args()

    table_path = Path(args.table)
    header_path = Path(args.header)

    if (args.verify or args.repack) and args.add:
        raise SystemExit("--verify/--repack cannot be combined with --add")
    if args.verify and (args.repack or args.write):
        raise SystemExit("--verify cannot be combined with --repack or --write")
    if args.dump_cells and not args.verify:
        raise SystemExit("--dump-cells requires --verify")

    declared = parse_count(header_path)
    if declared != COUNT:
        raise SystemExit("%s declares FONT_CN_COUNT %d but this script "
                         "generates %d slots; update COUNT and the glyph rows, "
                         "then run --repack --write"
                         % (header_path, declared, COUNT))

    if args.verify:
        rows = parse_rows(table_path)
        offsets, data = parse_packed(table_path.read_text(encoding="utf-8"))
        validate(rows, offsets, data, parse_macros(header_path),
                 require_macros=True)
        if args.dump_cells:
            dump_cells(rows, args.dump_cells)
        return

    if args.repack:
        rows = parse_rows(table_path)
        offsets, data = pack_rows(rows)
        validate(rows, offsets, data, parse_macros(header_path))
        if not args.write:
            print("--- App/font_cn.c (packed region) ---")
            print(render_packed(offsets, data))
            print("dry run: pass --write to repack")
            return
        text = table_path.read_text(encoding="utf-8")
        for begin, end in ((TABLE_BEGIN, TABLE_END),
                           (PACKED_BEGIN, PACKED_END)):
            if begin not in text or end not in text:
                raise SystemExit("marker %r / %r missing from %s"
                                 % (begin, end, table_path))
        text = replace_region(text, TABLE_BEGIN, TABLE_END, render_table(rows))
        text = replace_region(text, PACKED_BEGIN, PACKED_END,
                              render_packed(offsets, data))
        table_path.write_text(text, encoding="utf-8")
        print("repacked: %d B" % (len(data) + 2 * len(offsets)))
        return

    glyphs = parse_bdf(ensure_bdf(args))
    rows = parse_rows(table_path)
    macros = parse_macros(header_path)
    self_check(glyphs, rows)

    if not args.add:
        print("no --add given: pipeline validated, nothing to generate")
        return

    reverse = {index: name for name, index in macros.items()}

    for spec in args.add:
        cp, slot = parse_add(spec)
        name = "CN_C%04X" % cp
        if name in macros and macros[name] != slot:
            raise SystemExit("%s already mapped to index %d, refusing to "
                             "move it to %d" % (name, macros[name], slot))
        if slot in reverse and reverse[slot] != name:
            raise SystemExit("index %d already belongs to %s, refusing to "
                             "overwrite it with %s"
                             % (slot, reverse[slot], name))
        if cp not in glyphs:
            raise SystemExit("codepoint U+%04X missing from the BDF" % cp)
        data = glyph_bytes(glyphs[cp])
        if len(data) != GLYPH_BYTES:
            raise SystemExit("internal error: glyph size")
        rows[slot] = (data, chr(cp))
        macros[name] = slot
        reverse[slot] = name
        print("assign %s -> index %d (trail 0x%02X)"
              % (chr(cp), slot, 0x20 + slot))

    offsets, data = pack_rows(rows)
    validate(rows, offsets, data, macros)
    table_code = render_table(rows)
    packed_code = render_packed(offsets, data)
    macro_code = render_macros(macros)

    if not args.write:
        print("--- App/font_cn.c (glyph region) ---")
        print(table_code)
        print("--- App/font_cn.c (packed region) ---")
        print(packed_code)
        print("--- App/font_cn.h (marker region) ---")
        print(macro_code)
        print("dry run: pass --write to apply")
        return

    text = table_path.read_text(encoding="utf-8")
    for begin, end in ((TABLE_BEGIN, TABLE_END),
                       (PACKED_BEGIN, PACKED_END)):
        if begin not in text or end not in text:
            raise SystemExit("marker %r / %r missing from %s"
                             % (begin, end, table_path))
    text = replace_region(text, TABLE_BEGIN, TABLE_END, table_code)
    text = replace_region(text, PACKED_BEGIN, PACKED_END, packed_code)
    table_path.write_text(text, encoding="utf-8")
    header_text = header_path.read_text(encoding="utf-8")
    header_path.write_text(
        replace_region(header_text, HEADER_BEGIN, HEADER_END, macro_code),
        encoding="utf-8")
    assigned = sum(1 for r in rows.values() if any(r[0]))
    print("written: %d glyph(s) assigned, %d empty"
          % (assigned, COUNT - assigned))


if __name__ == "__main__":
    main()
