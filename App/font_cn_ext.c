/*
 * 中文字库扩展字形表（0x7F + 0x20+n 两字节编码，索引 128..223）
 *
 * 本表只在 ENABLE_FEAT_F4HWN_FW_ASSETS 下编译：FW_ASSET 把它放进
 * .fw_assets 段，由 UV Studio 写入外部 flash 资产区，不占内部 flash。
 * 渲染一律通过 FW_ASSETS_Read 取地址读取，绝不直接解引用。
 *
 * ⚠️ 字形数据由 tools/font-source/gen_cn_ext.py 从 wenquanyi_11pt.pcf
 * 生成（含「中」/「号」自检），不要手抄位图。未分配槽位保持全 0。
 */

#include "font_cn.h"

#ifdef ENABLE_FEAT_F4HWN_FW_ASSETS

#include "fw_assets.h"

/* 首批汉字写入前全部为空（渲染为空白字形）。保持 const PROGBITS，
 * 不要改成未初始化/BSS，否则零表不会进入资产包。 */
const uint8_t gFontCN_Ext[FONT_CN_EXT_COUNT][FONT_CN_GLYPH_BYTES] FW_ASSET =
{
    /* BEGIN GENERATED CN_EXT GLYPHS (tools/font-source/gen_cn_ext.py) */
    {0}
    /* END GENERATED CN_EXT GLYPHS */
};

_Static_assert(sizeof(gFontCN_Ext) ==
               FONT_CN_EXT_COUNT * FONT_CN_GLYPH_BYTES,
               "gFontCN_Ext size does not match FONT_CN_EXT_COUNT");

#endif
