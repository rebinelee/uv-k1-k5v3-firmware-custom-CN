/*
 * ═════════════════════════════════════════════════════════════
 *  中文字库 — 统一两字节编码 & 添加新字必读警告
 * ═════════════════════════════════════════════════════════════
 *
 * 存储: gFontCN_Data[] + gFontCN_Offset[]（包围盒变长压缩，FW_ASSET），
 *   192 槽约 3.3–3.7 KB；只能经 FONT_CN_LoadGlyph() 解码读取。
 * 解码后的单元: 每字 32 字节
 *   前 16 bytes = 上半段 16 列（rows 0-7）
 *   后 16 bytes = 下半段 16 列（rows 8-15）
 *   每个 byte  = 一列 8 行, bit0=第1行(顶), bit7=第8行(底)
 *   Vertical column 格式（不是 alternating, 不是 left/right split）
 *
 * ⚠️⚠️⚠️  添加新汉字的四条戒律（已踩坑四次！）  ⚠️⚠️⚠️
 *
 * 1. 字体来源：必须从「文泉驿点阵宋体 11pt」(WenQuanYi Bitmap Song)
 *    wenquanyi_11pt.pcf 位图字库中提取，不要用其他尺寸的版本！
 *    已用「号」(index 20) 和「中」(index 3) 验证 11pt 版本完美匹配。
 *
 * 2. 格式验证：加新字前必须先用已知字符（「号」index 20
 *    或「中」index 3）验证 bit 顺序和 column 排布，
 *    确认 FONT_CN_LoadGlyph 解出的 32 字节单元正确再继续。
 *
 * 3. 纵向偏移：PCF 位图放入 16×16 格子时不许做居中处理。
 *    要用 row_off=0 (BDF 第1行 → 格子 row 0) 匹配现有字库。
 *
 * 4. 禁止自生成：直接从 PCF 文件 (.pcf) 经 pcf2bdf 转换后
 *    提取原始位图，不许用 PIL 或任何字体渲染引擎跑。
 *
 * 上述四条任意一条没做到 → 编出来字形不对 → 白等 3 轮 CI。
 * 不想再栽第五回的话，老老实实按步骤来。
 *
 * 编码：所有汉字统一两字节 <0x7F><0x20+index>，index = 0..191。
 *   索引字节始终 >= 0x20，不会出现 NUL 或 '\n'，strlen / 换行扫描安全；
 *   0x80..0xFF 不再单独表示字形。压缩字模表与英文字体一致：
 *   资产构建进外部 flash 资产区（FW_ASSETS_Read 读取），Custom 无资产时
 *   编入内部 flash。新增汉字用 tools/font-source/gen_cn_ext.py 生成，
 *   不要手写裸字节；生成后运行 --verify（或 --repack --write 重打包）。
 * ═════════════════════════════════════════════════════════════
 */

#ifndef FONT_CN_H
#define FONT_CN_H
#include <stdint.h>

#define FONT_CN_WIDTH       16
#define FONT_CN_GLYPH_BYTES 32u
#define FONT_CN_HALF_BYTES  16u
#define FONT_CN_COUNT       192u

#define FONT_CN_LEAD        0x7Fu
#define FONT_CN_INDEX_BASE  0x20u
#define FONT_CN_INDEX_END   (FONT_CN_INDEX_BASE + FONT_CN_COUNT)

#if FONT_CN_INDEX_END > 0x100
#error "FONT_CN_COUNT does not fit the single-byte index range"
#endif

/* 包围盒压缩字模：每条记录 2 字节 box 头 + w*h 个列优先位；
 * 空槽 Offset[i] == Offset[i+1]。与所有 FW_ASSET 表一样，禁止直接解引用，
 * 只能经 FONT_CN_LoadGlyph()（内部走 FW_ASSETS_Read）读取。 */
extern const uint8_t  gFontCN_Data[];
extern const uint16_t gFontCN_Offset[FONT_CN_COUNT + 1];

/* 把一个字形解码到 32 字节 column-major 单元（framebuffer 的两页）：
 * [0..15] = rows 0..7，[16..31] = rows 8..15。空槽/无效资产输出全 0。 */
void FONT_CN_LoadGlyph(uint8_t index, uint8_t out[FONT_CN_GLYPH_BYTES]);

/* 每个汉字 = 前导字节 + 索引字节，展开为两个 char 初始化元素。
 * 只能放在花括号初始化行里，不能当表达式/数组下标/函数参数使用，
 * 也不要给整体加括号（会变成逗号表达式）。
 *   {CN_C7528, CN_C6237, 0}
 *   -> {0x7F, 0x20+54, 0x7F, 0x20+38, 0}
 */
#define FONT_CN_CHAR(index) ((char)FONT_CN_LEAD), \
                            ((char)(FONT_CN_INDEX_BASE + (index)))

/* 汉字宏由 tools/font-source/gen_cn_ext.py 维护（索引 0..127 沿用旧字库
 * 顺序，视觉不变；128..191 为扩展槽位，暂空）。 */
/* BEGIN GENERATED CN MACROS (tools/font-source/gen_cn_ext.py) */
#define CN_C4E0A FONT_CN_CHAR(0)
#define CN_C4E0B FONT_CN_CHAR(1)
#define CN_C4E24 FONT_CN_CHAR(2)
#define CN_C4E2D FONT_CN_CHAR(3)
#define CN_C4E3B FONT_CN_CHAR(4)
#define CN_C4F4E FONT_CN_CHAR(5)
#define CN_C4F60 FONT_CN_CHAR(6)
#define CN_C4FE1 FONT_CN_CHAR(7)
#define CN_C5168 FONT_CN_CHAR(8)
#define CN_C5173 FONT_CN_CHAR(9)
#define CN_C5178 FONT_CN_CHAR(10)
#define CN_C5206 FONT_CN_CHAR(11)
#define CN_C5E94 FONT_CN_CHAR(12)
#define CN_C5355 FONT_CN_CHAR(13)
#define CN_C82F1 FONT_CN_CHAR(14)
#define CN_C538B FONT_CN_CHAR(15)
#define CN_C539F FONT_CN_CHAR(16)
#define CN_C53CC FONT_CN_CHAR(17)
#define CN_C53D1 FONT_CN_CHAR(18)
#define CN_C53F3 FONT_CN_CHAR(19)
#define CN_C53F7 FONT_CN_CHAR(20)
#define CN_C540D FONT_CN_CHAR(21)
#define CN_C54CD FONT_CN_CHAR(22)
#define CN_C56DE FONT_CN_CHAR(23)
#define CN_C5766 FONT_CN_CHAR(24)
#define CN_C589E FONT_CN_CHAR(25)
#define CN_C58F0 FONT_CN_CHAR(26)
#define CN_C590D FONT_CN_CHAR(27)
#define CN_C5927 FONT_CN_CHAR(28)
#define CN_C5B57 FONT_CN_CHAR(29)
#define CN_C5BBD FONT_CN_CHAR(30)
#define CN_C5C04 FONT_CN_CHAR(31)
#define CN_C5DE6 FONT_CN_CHAR(32)
#define CN_C5E26 FONT_CN_CHAR(33)
#define CN_C5E73 FONT_CN_CHAR(34)
#define CN_C5F00 FONT_CN_CHAR(35)
#define CN_C5F3A FONT_CN_CHAR(36)
#define CN_C606F FONT_CN_CHAR(37)
#define CN_C6237 FONT_CN_CHAR(38)
#define CN_C6309 FONT_CN_CHAR(39)
#define CN_C63A5 FONT_CN_CHAR(40)
#define CN_C6536 FONT_CN_CHAR(41)
#define CN_C653E FONT_CN_CHAR(42)
#define CN_C6587 FONT_CN_CHAR(43)
#define CN_C65E0 FONT_CN_CHAR(44)
#define CN_C6670 FONT_CN_CHAR(45)
#define CN_C6700 FONT_CN_CHAR(46)
#define CN_C6BB5 FONT_CN_CHAR(47)
#define CN_C6BD4 FONT_CN_CHAR(48)
#define CN_C6BD5 FONT_CN_CHAR(49)
#define CN_C6CE2 FONT_CN_CHAR(50)
#define CN_C6E05 FONT_CN_CHAR(51)
#define CN_C70B9 FONT_CN_CHAR(52)
#define CN_C7387 FONT_CN_CHAR(53)
#define CN_C7528 FONT_CN_CHAR(54)
#define CN_C7535 FONT_CN_CHAR(55)
#define CN_C767E FONT_CN_CHAR(56)
#define CN_C7801 FONT_CN_CHAR(57)
#define CN_C7981 FONT_CN_CHAR(58)
#define CN_C79F0 FONT_CN_CHAR(59)
#define CN_C7A84 FONT_CN_CHAR(60)
#define CN_C7AD9 FONT_CN_CHAR(61)
#define CN_C7ECF FONT_CN_CHAR(62)
#define CN_C7F57 FONT_CN_CHAR(63)
#define CN_C8005 FONT_CN_CHAR(64)
#define CN_C884C FONT_CN_CHAR(65)
#define CN_C89C6 FONT_CN_CHAR(66)
#define CN_C89C9 FONT_CN_CHAR(67)
#define CN_C89E3 FONT_CN_CHAR(68)
#define CN_C8BA4 FONT_CN_CHAR(69)
#define CN_C8D85 FONT_CN_CHAR(70)
#define CN_C8DE8 FONT_CN_CHAR(71)
#define CN_C8F93 FONT_CN_CHAR(72)
#define CN_C8FF7 FONT_CN_CHAR(73)
#define CN_C901A FONT_CN_CHAR(74)
#define CN_C9053 FONT_CN_CHAR(75)
#define CN_C90E8 FONT_CN_CHAR(76)
#define CN_C94C3 FONT_CN_CHAR(77)
#define CN_C9501 FONT_CN_CHAR(78)
#define CN_C9510 FONT_CN_CHAR(79)
#define CN_C952E FONT_CN_CHAR(80)
#define CN_C963F FONT_CN_CHAR(81)
#define CN_C97F3 FONT_CN_CHAR(82)
#define CN_C9891 FONT_CN_CHAR(83)
#define CN_C9AD8 FONT_CN_CHAR(84)
#define CN_C9ED8 FONT_CN_CHAR(85)
#define CN_C56FE FONT_CN_CHAR(86)
#define CN_C6807 FONT_CN_CHAR(87)
#define CN_C666E FONT_CN_CHAR(88)
#define CN_C5FEB FONT_CN_CHAR(89)
#define CN_C901F FONT_CN_CHAR(90)
#define CN_C675F FONT_CN_CHAR(91)
#define CN_C4EC5 FONT_CN_CHAR(92)
#define CN_C529F FONT_CN_CHAR(93)
#define CN_C53BB FONT_CN_CHAR(94)
#define CN_C542C FONT_CN_CHAR(95)
#define CN_C5DEE FONT_CN_CHAR(96)
#define CN_C5F0F FONT_CN_CHAR(97)
#define CN_C624B FONT_CN_CHAR(98)
#define CN_C626B FONT_CN_CHAR(99)
#define CN_C62A5 FONT_CN_CHAR(100)
#define CN_C63A7 FONT_CN_CHAR(101)
#define CN_C63CF FONT_CN_CHAR(102)
#define CN_C673A FONT_CN_CHAR(103)
#define CN_C6A21 FONT_CN_CHAR(104)
#define CN_C6E90 FONT_CN_CHAR(105)
#define CN_C76D1 FONT_CN_CHAR(106)
#define CN_C76D8 FONT_CN_CHAR(107)
#define CN_C526F FONT_CN_CHAR(108)
#define CN_C8B66 FONT_CN_CHAR(109)
#define CN_C9664 FONT_CN_CHAR(110)
#define CN_C9759 FONT_CN_CHAR(111)
#define CN_C5FD7 FONT_CN_CHAR(112)
#define CN_C9ED1 FONT_CN_CHAR(113)
#define CN_C5BA2 FONT_CN_CHAR(114)
#define CN_C5E1D FONT_CN_CHAR(115)
#define CN_C56FD FONT_CN_CHAR(116)
#define CN_C64CD FONT_CN_CHAR(117)
#define CN_C4F5C FONT_CN_CHAR(118)
#define CN_C65E5 FONT_CN_CHAR(119)
#define CN_C730E FONT_CN_CHAR(120)
#define CN_C72D0 FONT_CN_CHAR(121)
#define CN_C8C03 FONT_CN_CHAR(122)
#define CN_C547C FONT_CN_CHAR(123)
#define CN_C53EB FONT_CN_CHAR(124)
#define CN_C5C16 FONT_CN_CHAR(125)
#define CN_C59CB FONT_CN_CHAR(126)
#define CN_C9614 FONT_CN_CHAR(127)
/* END GENERATED CN MACROS */

#endif
