# 中文字库源字体

本目录存放 `font_cn.c` / `font_cn.h` 中文字库所用的源字体文件，
以及字形生成脚本 `gen_cn_ext.py`。

## 源文件

- `wenquanyi_11pt.pcf` — **文泉驿点阵宋体 11pt (15px)**
- 来源：Debian/Ubuntu 包 `xfonts-wqy`
- 已验证：用「号」(index 20) 和「中」(index 3) 数据对比确认 11pt 版本完美匹配

## 编码与容量

所有汉字统一为两字节 `<0x7F><0x20 + index>`，index = 0..127：

- 索引字节始终 ≥ 0x20，不会出现 NUL 或 `\n`，`strlen` 和菜单换行扫描安全；
- `0x80..0xFF` 不再单独表示字形；
- 字模表与英文字体一致：启用资产时随 `.fw_assets` 存外部 flash 资产区
  （`FW_ASSETS_Read` 读取），Custom 无资产时编入内部 flash；
- 索引 0..127 沿用旧字库顺序（视觉不变）；
- 当前 128 个槽位中 112 个已用，16 个已清零的空槽可复用（见下）。

## 存储格式（包围盒压缩）

`App/font_cn.c` 里的 128 行 32 字节字形只是源数据，包在 `#if 0` 内，不编入
固件。构建使用的是同文件里的两段 `FW_ASSET` 数组：

- `gFontCN_Data[]`：非空字形的记录串；
- `gFontCN_Offset[129]`：每个槽位在 `gFontCN_Data` 中的 `uint16` 字节偏移；
  `Offset[i] == Offset[i+1]` 表示空槽，`Offset[128] == sizeof(gFontCN_Data)`。

每条记录 = 2 字节包围盒头 + `w*h` 个列优先、LSB-first 的墨迹位：

- byte0 = `x0 | (y0 << 4)`，墨迹左上角；
- byte1 = `(w - 1) | ((h - 1) << 4)`，墨迹宽高；
- 只能经 `FONT_CN_LoadGlyph()` 读取；它解码成原来的 32 字节 column-major
  单元（前 16 字节 rows 0-7，后 16 字节 rows 8-15），两条渲染路径的像素
  语义不变。

实测（当前 128 槽、112 个已用）：4,096 B → 3,138 B（−23%），解码结果与源字形逐字节
一致。对比过的方案：逐字节 RLE/PackBits 对真实字形只能压到 ~91%；LZSS 可到
~48%，但必须从流起点解码，无法随机取字；包围盒 + 静态 Huffman 只再多省约
450 B，却要位流读取器和码表，不划算；12×12 降采样有损，不采用。

## 添加汉字（gen_cn_ext.py）

```bash
# 0) 需要 pcf2bdf（Windows 经 WSL；一次性安装）：
wsl -u root -e apt-get install -y pcf2bdf

# 1) 只验证转换管线（强制自检，不写任何文件）：
python tools/font-source/gen_cn_ext.py --check

# 2) 灌字（dry-run 打印；加 --write 落盘）：
#    优先复用已清零的空槽，例如：
python tools/font-source/gen_cn_ext.py --add 举=19 [--write]
#    128 个槽位全满时才需要同步增大脚本 COUNT 与 FONT_CN_COUNT，
#    并在源字形区追加带索引注释的空行 `{0},    // [128] empty`，
#    再指定新索引。
```

- 脚本每次运行都先把「中」(U+4E2D)、「号」(U+53F7) 与 `App/font_cn.c`
  逐字节比对，不一致直接退出——位序/列序/行偏移错误在本地就拦下。
- `--write` 更新 `App/font_cn.h` 的宏区和 `App/font_cn.c` 的源字形 +
  packed 区；产出 `#define CN_C<codepoint> FONT_CN_CHAR(<index>)` 与
  128 行字形表（未分配槽位为 `{0}`）。packed 区由脚本生成，不要手改。
- 不需要 PCF 的检查：`--verify` 校验 packed 表与源字形逐字节一致、每个
  `CN_C` 宏都不指向空槽且宏名对应的码位与字形行标签一致、没有带数据却无宏
  的孤儿字形；`--repack [--write]` 从源字形重生成 packed 区（`--write` 同时
  重写 `#if 0` 源字形行区域）。`--verify` 与 `--repack` / `--write` 互斥。
  CI 在构建前运行 `--verify`，并用主机 gcc 编译 `cn_decode_test.c` 校验
  C 解码器。
- 索引一经分配不要再改序号；同一索引已有其他字时会拒绝覆盖。
- 未使用槽位可直接复用：只要该索引没有 `CN_C` 宏（脚本里的 reverse
  映射为空），`--add 字=索引 --write` 就会覆盖原来的零行并生成新宏。
  当前可复用索引（已清零、无宏）：19、29、32、42、47、49、52、58、
  61、68、69、71、72、85、100、109；索引 0..127 之外没有额外槽位。
- 含汉字的菜单表行每个字占 **2 字节**（`CN_C*` 展开为两个初始化元素），
  `gSubMenu_*[][W]` 的行宽要相应加宽，别让 `FW_ASSETS_STRCPY` 截字。

## 位图规则（脚本已内置，手改 font_cn.c 时同样适用）

1. `pcf2bdf -o /tmp/char.bdf tools/font-source/wenquanyi_11pt.pcf`
2. 解析 BDF 中目标字符的 HEX 行数据
3. `cell_row = bdf_row_index + 0`（顶到 row 0，不要居中！）
4. `cell_col = bit_position + BBX_x`（不加额外偏移）
5. 每个 byte 代表一列 8 行，bit0=第一行(顶)，bit7=第八行(底)
6. 前 16 bytes = 上半段（rows 0-7），后 16 bytes = 下半段（rows 8-15）
7. 先拿「号」或「中」验证转换方法正确
8. 再生成新字数据

> ⚠️ 违反上述任何一条 = 白编 3 轮 CI，已经栽过四回了！
> 新增汉字请直接用 `gen_cn_ext.py`，不要手抄位图。
