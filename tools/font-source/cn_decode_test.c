/* Host-only check for the packed Chinese font decoder.
 *
 * CI compiles this together with App/font_cn.c WITHOUT
 * ENABLE_FEAT_F4HWN_FW_ASSETS, so FW_ASSETS_Read() is the inline memcpy
 * from the packed arrays. It prints one 64-hex-digit line per slot; the
 * Python side (gen_cn_ext.py --verify --dump-cells) writes the reference
 * cells and CI diffs the two. Not part of the firmware build.
 */

#include <stdint.h>
#include <stdio.h>

#include "font_cn.h"

int main(void)
{
    for (unsigned int i = 0; i < FONT_CN_COUNT; i++) {
        uint8_t cell[FONT_CN_GLYPH_BYTES];

        if (gFontCN_Offset[i] > gFontCN_Offset[i + 1]) {
            fprintf(stderr, "offsets not monotonic at glyph %u\n", i);
            return 1;
        }

        FONT_CN_LoadGlyph((uint8_t)i, cell);
        for (unsigned int b = 0; b < FONT_CN_GLYPH_BYTES; b++)
            printf("%02X", (unsigned)cell[b]);
        putchar('\n');
    }
    return 0;
}
