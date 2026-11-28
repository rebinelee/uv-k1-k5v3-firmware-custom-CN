# -*- coding: utf-8 -*-
r"""Generate Chinese extension glyphs (slots 0..95, glyph index 128..223).

Pipeline: wenquanyi_11pt.pcf --pcf2bdf--> BDF --this script--> C data.

The four rules from App/font_cn.h are enforced mechanically:
 1. source font is wenquanyi_11pt.pcf (11pt / 15px), converted by pcf2bdf;
 2. before anything else the script re-derives 中 (U+4E2D, base index 3) and
    号 (U+53F7, base index 20) and compares them byte-for-byte with
    App/font_cn.c -- a mismatch aborts;
 3. no vertical centering: cell row = BDF row index (row_off = 0);
 4. no PIL / font renderer: raw pcf2bdf bitmap rows only.

Cell layout (16x16, 32 bytes, column-major):
  upper 16 bytes = rows 0..7,  one byte per column, bit0 = top row
  lower 16 bytes = rows 8..15, one byte per column, bit0 = row 8

Usage:
  python tools/font-source/gen_cn_ext.py --check
      validate the pipeline against 中/号 only (writes nothing)
  python tools/font-source/gen_cn_ext.py --add U+4E2D=0 --add 举=1 [--write]
      dry-run (stdout) assignment of codepoints to slots 0..95;
      with --write, update the marker regions in App/font_cn.h (CN_E macros)
      and App/font_cn_ext.c (glyph table). Re-running with the same
      assignment is idempotent.

pcf2bdf: taken from PATH, otherwise via WSL ("wsl pcf2bdf"). Debian/Ubuntu:
  wsl -e sudo apt-get install -y pcf2bdf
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

EXT_COUNT = 96
GLYPH_BYTES = 32
HALF_BYTES = 16
CELL_SIZE = 16

CHECK_GLYPHS = ((0x4E2D, 3, "中"), (0x53F7, 20, "号"))   # must match font_cn.c

HEADER_PATH = REPO / "App" / "font_cn.h"
TABLE_PATH = REPO / "App" / "font_cn_ext.c"
BASE_C_PATH = REPO / "App" / "font_cn.c"

HEADER_BEGIN = "/* BEGIN GENERATED CN_E MACROS (tools/font-source/gen_cn_ext.py) */"
HEADER_END = "/* END GENERATED CN_E MACROS */"
TABLE_BEGIN = "/* BEGIN GENERATED CN_EXT GLYPHS (tools/font-source/gen_cn_ext.py) */"
TABLE_END = "/* END GENERATED CN_EXT GLYPHS */"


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
                             "wsl -e sudo apt-get install -y pcf2bdf) or pass "
                             "--bdf with a preconverted file.")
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


# ------------------------------------------------------- base table ground truth

def parse_base_table(path):
    """{base index: 32 bytes} from App/font_cn.c rows like '{0x..,}, // [3] 中'."""
    table = {}
    pattern = re.compile(
        r"\{\s*((?:0x[0-9A-Fa-f]{1,2}\s*,\s*)*0x[0-9A-Fa-f]{1,2})\s*\}\s*,\s*"
        r"//\s*\[(\d+)\]")
    for match in pattern.finditer(Path(path).read_text(encoding="utf-8")):
        index = int(match.group(2))
        if index in table:
            raise SystemExit("duplicate base index %d in %s" % (index, path))
        table[index] = [int(b, 16) for b in re.findall(r"0x[0-9A-Fa-f]{1,2}",
                                                       match.group(1))]
    return table


def self_check(glyphs, base_table):
    ok = True
    for cp, index, name in CHECK_GLYPHS:
        if index not in base_table or len(base_table[index]) != GLYPH_BYTES:
            raise SystemExit("cannot read base glyph %d (%s) from font_cn.c"
                             % (index, name))
        if cp not in glyphs:
            raise SystemExit("codepoint U+%04X (%s) missing from the BDF"
                             % (cp, name))
        generated = glyph_bytes(glyphs[cp])
        expected = base_table[index]
        if generated == expected:
            print("self-check OK: %s (U+%04X, base index %d) matches "
                  "byte-for-byte" % (name, cp, index))
        else:
            ok = False
            print("self-check FAILED for %s (U+%04X, base index %d):"
                  % (name, cp, index))
            print("  expected: %s" % " ".join("%02X" % b for b in expected))
            print("  generated: %s" % " ".join("%02X" % b for b in generated))
    if not ok:
        raise SystemExit("self-check failed: bit order / column layout / row "
                         "offset do not match the existing font; do not use "
                         "the output")
    return True


# ------------------------------------------------------------------ output

def parse_add(spec):
    """'U+4E2D=0' or '中=0' -> (codepoint, slot)."""
    key, _, slot_text = spec.partition("=")
    slot = int(slot_text)
    if not 0 <= slot < EXT_COUNT:
        raise SystemExit("slot %d out of range 0..%d in %r" % (slot, EXT_COUNT - 1, spec))
    if key.upper().startswith("U+"):
        cp = int(key[2:], 16)
    else:
        cp = ord(key)
    if not 0 < cp <= 0xFFFF:
        raise SystemExit("bad codepoint in %r" % spec)
    return cp, slot


def render_table(assigns):
    """96 rows: assigned slots carry their glyph, the rest stay {0}."""
    lines = []
    for slot in range(EXT_COUNT):
        if slot in assigns:
            cp = assigns[slot][0]
            data = assigns[slot][2]
            char = assigns[slot][3]
            cells = ", ".join("0x%02X" % b for b in data)
            lines.append("    {%s},    // [ext %d] U+%04X %s"
                         % (cells, slot, cp, char))
        else:
            lines.append("    {0},                         // [ext %d] empty" % slot)
    return "\n".join(lines)


def render_macros(assigns):
    lines = []
    for slot in sorted(assigns):
        cp = assigns[slot][0]
        char = assigns[slot][3]
        lines.append("#define CN_E%d CN_EXT(%d)    /* [ext %d] U+%04X %s */"
                     % (slot, slot, slot, cp, char))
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
                    help="assign a codepoint to a slot, e.g. U+4E2D=0 or 中=0")
    ap.add_argument("--write", action="store_true",
                    help="update App/font_cn.h and App/font_cn_ext.c "
                         "(default: dry-run to stdout)")
    ap.add_argument("--header", default=str(HEADER_PATH))
    ap.add_argument("--table", default=str(TABLE_PATH))
    ap.add_argument("--base-c", default=str(BASE_C_PATH))
    args = ap.parse_args()

    glyphs = parse_bdf(ensure_bdf(args))
    base_table = parse_base_table(args.base_c)
    self_check(glyphs, base_table)

    assigns = {}
    for spec in args.add:
        cp, slot = parse_add(spec)
        if slot in assigns:
            raise SystemExit("slot %d assigned twice" % slot)
        if any(a[0] == cp for a in assigns.values()):
            raise SystemExit("codepoint U+%04X assigned twice" % cp)
        if cp not in glyphs:
            raise SystemExit("codepoint U+%04X missing from the BDF" % cp)
        data = glyph_bytes(glyphs[cp])
        if len(data) != GLYPH_BYTES:
            raise SystemExit("internal error: glyph size")
        assigns[slot] = (cp, slot, data, chr(cp))

    if not assigns:
        print("no --add given: pipeline validated, nothing to generate")
        return

    table_code = render_table(assigns)
    macro_code = render_macros(assigns)

    if not args.write:
        print("--- App/font_cn_ext.c (marker region) ---")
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
    print("written: %d assigned slot(s), %d empty"
          % (len(assigns), EXT_COUNT - len(assigns)))


if __name__ == "__main__":
    main()
