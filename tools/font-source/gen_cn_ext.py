# -*- coding: utf-8 -*-
r"""Generate Chinese glyphs for the unified two-byte font table.

Encoding (see App/font_cn.h): every Chinese glyph is two bytes,
  <0x7F><0x20 + index>,  index = 0..191 (FONT_CN_COUNT = 192).
The table gFontCN is FW_ASSET like the English fonts: it lives in the
external asset zone in asset builds (Fusion/Service) and in internal
flash in Custom (no assets).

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

Usage:
  python tools/font-source/gen_cn_ext.py --check
      validate the pipeline against 中/号 only (writes nothing)
  python tools/font-source/gen_cn_ext.py --add 举=128 [--write]
      fill index 128 with 举 (dry-run prints C code); --write updates
      the marker regions in App/font_cn.h (CN_C macros) and
      App/font_cn.c (glyph table). Unassigned slots stay {0}.
      Existing rows/macros are preserved; re-running is idempotent.

pcf2bdf: taken from PATH, otherwise via WSL ("wsl pcf2bdf"). Debian/Ubuntu:
  wsl -u root -e apt-get install -y pcf2bdf
"""

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent

COUNT = 192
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


def parse_rows(path):
    """{index: (32-byte list, name)} from App/font_cn.c marker region."""
    rows = {}
    for match in ROW_RE.finditer(Path(path).read_text(encoding="utf-8")):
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
    return rows


MACRO_RE = re.compile(r"#define\s+(CN_C[0-9A-F]{4})\s+FONT_CN_CHAR\((\d+)\)")


def parse_macros(path):
    return {m.group(1): int(m.group(2))
            for m in MACRO_RE.finditer(Path(path).read_text(encoding="utf-8"))}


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
    """'U+4E2D=128' or '中=128' -> (codepoint, index)."""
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
    ap.add_argument("--add", action="append", default=[],
                    help="fill a glyph index, e.g. 举=128 or U+4E3E=128")
    ap.add_argument("--write", action="store_true",
                    help="update App/font_cn.h and App/font_cn.c "
                         "(default: dry-run to stdout)")
    ap.add_argument("--header", default=str(HEADER_PATH))
    ap.add_argument("--table", default=str(TABLE_PATH))
    args = ap.parse_args()

    glyphs = parse_bdf(ensure_bdf(args))
    rows = parse_rows(args.table)
    if len(rows) != COUNT:
        raise SystemExit("expected %d glyph rows in %s, parsed %d; fix the "
                         "marker region or the row comments before writing"
                         % (COUNT, args.table, len(rows)))
    macros = parse_macros(args.header)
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

    table_code = render_table(rows)
    macro_code = render_macros(macros)

    if not args.write:
        print("--- App/font_cn.c (marker region) ---")
        print(table_code)
        print("--- App/font_cn.h (marker region) ---")
        print(macro_code)
        print("dry run: pass --write to apply")
        return

    table_path = Path(args.table)
    table_path.write_text(
        replace_region(table_path.read_text(encoding="utf-8"),
                       TABLE_BEGIN, TABLE_END, table_code),
        encoding="utf-8")
    header_path = Path(args.header)
    header_path.write_text(
        replace_region(header_path.read_text(encoding="utf-8"),
                       HEADER_BEGIN, HEADER_END, macro_code),
        encoding="utf-8")
    assigned = sum(1 for r in rows.values() if any(r[0]))
    print("written: %d glyph(s) assigned, %d empty"
          % (assigned, COUNT - assigned))


if __name__ == "__main__":
    main()
