# 中文字库源字体

本目录存放 `font_cn.c` / `font_cn.h` 中文字库所用的源字体文件，
以及扩展字形的生成脚本 `gen_cn_ext.py`。

## 源文件

- `wenquanyi_11pt.pcf` — **文泉驿点阵宋体 11pt (15px)**
- 来源：Debian/Ubuntu 包 `xfonts-wqy`
- 已验证：用「号」(index 20) 和「中」(index 3) 数据对比确认 11pt 版本完美匹配

## 编码与容量（两层）

- **base**：单字节 `0x80..0xFF`，索引 0..127（`gFontCN_Big`，内部 flash，
  `App/font_cn.c` 手工维护，索引与 `CN_Cxxxx` 宏绑定，不许重排）。
- **ext**：两字节 `0x7F + 0x20+n`，槽位 n = 0..95，总索引 128+n
  （`gFontCN_Ext`，外部 flash 资产区，`App/font_cn_ext.c` 生成区维护）。
- 总容量 **224 字**。新汉字一律走 ext 槽位，用 `gen_cn_ext.py` 生成。

## 添加扩展汉字（gen_cn_ext.py）

```bash
# 0) 需要 pcf2bdf（Windows 经 WSL；一次性安装）：
wsl -e sudo apt-get install -y pcf2bdf

# 1) 只验证转换管线（强制自检，不写任何文件）：
python tools/font-source/gen_cn_ext.py --check

# 2) 灌字（dry-run 打印；加 --write 落盘）：
python tools/font-source/gen_cn_ext.py --add U+4E2D=0 --add 举=1 [--write]
```

- 脚本每次运行都先把「中」(U+4E2D)、「号」(U+53F7) 与 `App/font_cn.c`
  逐字节比对，不一致直接退出——位序/列序/行偏移错误在本地就拦下。
- `--write` 只更新 `App/font_cn.h` / `App/font_cn_ext.c` 的标记区，
  产出 `#define CN_E<slot> CN_EXT(<slot>)` 与 96 行字形表（未分配槽位为 `{0}`）。
- 槽位一经分配不要再改序号；如需调整请连同使用处一起改。
- 含扩展字的菜单表行每个字占 **2 字节**（`CN_E*` 展开为两个初始化元素），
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
> 扩展字请直接用 `gen_cn_ext.py`，不要手抄位图。
