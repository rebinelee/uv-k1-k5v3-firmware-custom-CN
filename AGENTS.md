# AGENTS.md

## Project
- Bare-metal firmware for Quansheng UV-K1 / UV-K5 V3 (PY32F071, Cortex-M0+). This fork is the Chinese-localized F4HWN firmware; UV-K5 V1 (DP32G030) is a different MCU and is not supported.
- Linker limits: 118 KB internal flash from `0x08002800` (bootloader reserved) and 16 KB RAM (`Core/py32f071xb.ld`); since v7.0.0 read-only UI data (menu names, English small fonts, bitmaps, QR codes) may live in an external-flash asset zone (16 KB per slot) instead. The 128-slot CN font is bounding-box packed (`gFontCN_Data` + `gFontCN_Offset`, about 3.5 KB instead of a 4 KB fixed table) and follows the other fonts: `FW_ASSET` (asset zone) when `ENABLE_FEAT_F4HWN_FW_ASSETS` is on, internal flash otherwise (Custom); decode only through `FONT_CN_LoadGlyph()`. Check the linker report before adding features.

## Documentation
- User-facing docs (the Chinese README section, release notes, PR descriptions) use plain Markdown: no decorative emoji in headings, bullets or links. The upstream English section of `README.md`, including its donation thanks, is kept as-is.
- Release assets follow upstream naming and include the version: `f4hwn.<edition>.<version>.bin`, for example `f4hwn.fusion.v8.0.0-cn.bin`. Build outputs stay `f4hwn.fusion.bin`; rename only when uploading a release.
- Release notes are written in Chinese and follow the existing structure: summary, change list, verification results (CI build and flash/RAM use), and artifact names.

## Build and verification
- Compilation is normally done by the GitHub Actions workflow `Build Firmware` (`.github/workflows/main.yml`), not in the local workspace.
- The workflow triggers on push/PR to `main`, runs `./compile-firmware.sh Fusion`, and uploads artifact `f4hwn-fusion-cn-firmware` containing `f4hwn.fusion.bin` and `f4hwn.fusion.hex`.
- Download a run's artifact from the Actions page or with `gh run download <run-id> -n f4hwn-fusion-cn-firmware`.
- There are no unit tests or test target. CI is the verification: `gen_cn_ext.py --verify --dump-cells`, the host `gcc` build/run/diff of `tools/font-source/cn_decode_test.c` against `App/font_cn.c`, the Fusion firmware build, and the asset-pack budget check (`f4hwn.fusion.assets.bin` <= 13,384 B). `compile-firmware.sh` runs only the firmware build.
- Local reproduction: `./compile-firmware.sh Fusion` (Docker + Bash, ARM GCC 13.3.rel1; first run builds image `uvk1-uvk5v3`). The old `compile-with-docker.sh` only forwards to the new script.
- Presets: `Custom`, `Fusion`, `All` (upstream v8.0.0 removed the Service edition; `All` currently builds `Fusion` only). `Fusion` is the default and the release build.
- Outputs are `build/<Preset>/<TARGET>.{elf,image.bin,assets.bin,bin,hex,map}`. With assets enabled, the release `.bin` = firmware image + asset pack (`-R .fw_assets` objcopy plus `cmake/pack_fw_assets.py`); `.hex` is the internal image ONLY (no text assets — flashing it alone gives blank menus). Users must flash the `.bin` with UV Studio, which writes the asset zone too.
- Direct CMake works only with `arm-none-eabi-gcc` on `PATH` (`cmake/gcc-arm-none-eabi.cmake`); GitHub Actions is the authoritative build.
- `compile-app.sh` builds the overlay apps under `App/apps/`; Fusion loads them from the external-flash app pool, so building the firmware release does not link them in.

## Code layout
- Reset entry `Core/Src/main.c` calls `Main()` in `App/main.c`, which initializes hardware/settings and runs the `APP_Update` / `APP_TimeSlice10ms` / `APP_TimeSlice500ms` loop. `App/app/main.c` is the main-VFO screen, not the entry point.
- `App/app/` holds behavior/state; `App/ui/` holds rendering/strings. Menu IDs are in `App/ui/menu.h`, menu names/submenu strings/category view in `App/ui/menu.c`, key handling/value application in `App/app/menu.c`.
- Simple persistent byte settings are declared in `App/app/menu_settings.def` (included by `App/app/menu.c`); add new ones there and in the matching load/save code.
- `App/CMakeLists.txt` is the complete build source list; a new `.c` file does nothing until added there, normally via `enable_feature(FLAG ...)`. Preset defaults are in `CMakePresets.json`.
- `App/driver/bk4829.c` (sic) is the live BK4819 driver. `App/driver/bk4819.c`, `adc.c`, `aes.c`, `eeprom.c`, `flash.c`, and `spi.c` are unbuilt DP32-era leftovers; editing them has no effect. Live storage paths are `py25q16.c`, `eeprom_compat.c`, and `mb_flash.c` (Multiboot).
- `App/apps/` contains overlay applications loaded from the external-flash app pool by Fusion; do not wire them into the firmware build by accident.

## Chinese UI / font
- Chinese text is two bytes per glyph: `<0x7F><0x20 + index>`, index `0..127`. The renderer does not decode UTF-8, so raw Chinese in a string literal renders as garbage. UI strings must use the generated `CN_C<codepoint>` macros (e.g. `CN_C4E2D` = 中); each expands to TWO char initializer elements.
- The 128-slot CN font is stored bounding-box packed: `gFontCN_Data` (records) plus `gFontCN_Offset` (`uint16[129]`) are tagged `FW_ASSET`, like the English fonts. In asset builds they are copied to the external flash asset zone and must only be read through `FW_ASSETS_Read`, wrapped in `FONT_CN_LoadGlyph()` which decodes the 32-byte cell; in Custom (no assets) they are internal `const` arrays read with `memcpy`. Never dereference the packed arrays directly. The 128 source rows in `font_cn.c` are text only (inside `#if 0`) and are not compiled. Index bytes are always `>= 0x20`, so `strlen` and the menu line scanners (`String[i] >= 32`) stay valid; `0x80..0xFF` no longer mean anything on their own.
- A Chinese glyph occupies two bytes in a row: grow fixed-width `gSubMenu_*[][W]` tables and any `char buf[sizeof(row)]` accordingly. Never hand-type the `0x7F`/index pair; never use `CN_C*` as an expression, array index or function argument (initializer rows only, and do not wrap the macro in parentheses).
- Never put glyph index bytes in channel names or other byte-scanned fields (`rxtx_log.c`, `app_overlay.c` truncate on bytes `< 127`); menu tables only.
- Treat `App/font_cn.h` / `font_cn.c` as the glyph source of truth and `tools/font-source/gen_cn_ext.py` as the generator. Read the four rules at the top of `font_cn.h` and `tools/font-source/README.md` before adding or changing a glyph: extract from `tools/font-source/wenquanyi_11pt.pcf` via `pcf2bdf`, never render with PIL/another engine, and do not vertically center. The generator's `--check`/`--add` paths refuse to proceed unless its 中/号 byte-for-byte self-check passes; `--repack` validates source rows, packed data and macros without `pcf2bdf`. After changing source rows, regenerate the packed region with `--repack --write`; `--verify` (CI runs it) round-trips the packed table against the source rows, checks that every `CN_C` macro points at a non-empty slot holding the character its name encodes, and rejects glyph data with no macro.
- Glyph indices are encoded in the `CN_Cxxxx` macros: adding a glyph assigns a new index; never reorder or renumber existing ones casually.
- Main menu names and category names stay English; submenu values are Chinese. Since v7.0.0 menu names come from `App/ui/menu_list.def` (included twice by `ui/menu.c` to build `MenuListId[]` and the asset-backed `MenuListName[][MENU_NAME_SIZE]`, `MENU_NAME_SIZE` 7); `\n` in submenu strings means a new display line.
- **Small-font UI stays ASCII, permanently.** Anything drawn with `UI_PrintStringSmall*`, `GUI_DisplaySmallest` (3x5) or the 8 px status line cannot show a 16x16 CN glyph readably (top half clipped or out of bounds), and this is not fixed by moving it: VFO status texts, scan prompts, `Press EXIT`/`SURE?`/`WAIT!`, `items`/`SELECTED`, status-line `MIX`/`ALL`, SysInf badges and multiboot banners remain English. Chinese is only allowed where the big font is used (regular submenu values, action picker).
- **Factory / hidden Service menus stay English.** `gSubMenu_F_LOCK` (F Lock) and its values (`DEFAULT+`, band plans, `DISABLE ALL` / `UNLOCK ALL`) are deliberately not translated, like the upstream factory menus; only the regular user menu's submenu values are Chinese. Do not re-localize F Lock rows.
- Keyboard/key names (`KEY_MENU`, `KEY_UP`, ...) stay English so they match the physical key legends.
- Submenu value tables are fixed-width 2D arrays tagged `FW_ASSET` (read via `FW_ASSETS_STRCPY`, never dereferenced directly). A Chinese entry must be an **inline brace row** of `CN_C` macros (`{CN_C7528, CN_C6237, 0}`) inside the table — separate `_XXX[]` arrays can't be referenced, and any pointer into internal flash would be unreadable once the table lives in external flash.
- The side-function label table (`gSubMenu_SIDEFUNCTIONS`) is built from the `SIDEFUNCTION_NAMES` macro: each Chinese row must be wrapped in a single-token macro (e.g. `#define SIDE_NAME_FLASHLIGHT {CN_C624B, CN_C7535, 0}`) because commas inside braces would split the macro's arguments.
- The side-function action picker renders labels with the big font because Chinese glyphs need two framebuffer rows.
- `MyCall` is a text editor, not a translated submenu value: the callsign itself stays ASCII; the empty value is shown as `无` through an asset string table (`gMyCallNone`). `AprsRx`, `AprsAk`, `AprsBn` and `RfLog` use the English `OFF`/`ON` table; their menu names and `CAL` stay English.
- Small-font 3x5 output (including the main-screen RX audio-profile badge in `App/ui/main.c`) must use ASCII tables such as `gSubMenu_SET_AUD_FM_STATUS` / `gSubMenu_SET_AUD_AM_STATUS`; never pass Chinese asset tables to `GUI_DisplaySmallest`, because `gFont3x5` only covers ASCII (0x7F is the plus-minus glyph).

## Persistence
- `App/settings.c` manually packs/unpacks settings into fixed PY25Q16 flash addresses; it is not a raw struct dump. Adding a setting means updating both the load and save paths; use `App/app/menu_settings.def` for simple byte settings.
- Changing `VERSION_STRING_2` triggers the boot-time migration/reset in `SETTINGS_InitEEPROM()`.
- Multiboot/Multiconfig banks live in external flash and are managed by `mb_flash.c` / `ui/multiboot.c`; do not treat them as ordinary EEPROM settings.
