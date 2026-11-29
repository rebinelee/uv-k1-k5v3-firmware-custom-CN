# 中文字库源字体

本目录存放 `font_cn.c` / `font_cn.h` 中文字库所用的源字体文件，
以及字形生成脚本 `gen_cn_ext.py`。

## 源文件

- `wenquanyi_11pt.pcf` — **文泉驿点阵宋体 11pt (15px)**
- 来源：Debian/Ubuntu 包 `xfonts-wqy`
- 已验证：用「号」(index 20) 和「中」(index 3) 数据对比确认 11pt 版本完美匹配

## 编码与容量

所有汉字统一为两字节 `<0x7F><0x20 + index>`，index = 0..191：

- 索引字节始终 ≥ 0x20，不会出现 NUL 或 `\n`，`strlen` 和菜单换行扫描安全；
- `0x80..0xFF` 不再单独表示字形；
- 字模表 `gFontCN[192][32]` 与英文字体一致：启用资产时随 `.fw_assets`
  存外部 flash 资产区（`FW_ASSETS_Read` 读取），Custom 无资产时编入
  内部 flash；索引 0..127 沿用旧字库顺序（视觉不变），128..191 为扩展槽位。

## 添加汉字（gen_cn_ext.py）

```bash
# 0) 需要 pcf2bdf（Windows 经 WSL；一次性安装）：
wsl -u root -e apt-get install -y pcf2bdf

# 1) 只验证转换管线（强制自检，不写任何文件）：
python tools/font-source/gen_cn_ext.py --check

# 2) 灌字（dry-run 打印；加 --write 落盘）：
python tools/font-source/gen_cn_ext.py --add 举=128 --add 测=129 [--write]
```

- 脚本每次运行都先把「中」(U+4E2D)、「号」(U+53F7) 与 `App/font_cn.c`
  逐字节比对，不一致直接退出——位序/列序/行偏移错误在本地就拦下。
- `--write` 只更新 `App/font_cn.h` / `App/font_cn.c` 的标记区，保留已有
  字形与宏；产出 `#define CN_C<codepoint> FONT_CN_CHAR(<index>)` 与
  192 行字形表（未分配槽位为 `{0}`）。
- 索引一经分配不要再改序号；同一索引已有其他字时会拒绝覆盖。
- 未使用槽位可直接复用：只要该索引没有 `CN_C` 宏（脚本里的 reverse
  映射为空），`--add 字=索引 --write` 就会覆盖原来的零行并生成新宏。
  当前可复用索引（已清零、无宏）：19、29、32、42、47、49、52、58、
  61、68、69、71、72、85、100、109；其余 128..191 为空槽。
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
