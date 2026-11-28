#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""device_db.py — 设备数据历史版本管理

preview  : 列出 sheet/列名/每行参数，自动识别设备名称与KKS编码列
save     : 把指定行按"设备名称+KKS编码"写入 E:\9.Workbench\设备数据历史版本信息\
history  : 列出某台设备数据库
diff     : 同义字段对齐后对比某设备两个版本的参数变化
changedev: 全库对比两个版本，找设备类型/KKS编码不一致（设备本身变化）
tomd     : 把 Excel/CSV/Word/PDF 转成 Markdown 文档
         （save/preview 可直接读 .md，自动剔除签字/审批/图签等格式内容）的全部版本(sheet)

只用标准库 + openpyxl。
"""
import argparse
import csv
import os
import re
import sys
from datetime import datetime

try:
    import openpyxl
    from openpyxl import Workbook
except ImportError:
    sys.stderr.write("缺少 openpyxl，请用安装过 openpyxl 的 Python 运行。\n")
    sys.exit(2)

BASE_DIR = r"E:\9.Workbench\设备数据历史版本信息"
ILLEGAL = re.compile(r'[\\/:*?"<>|]')

NAME_KEYS = ["设备名称", "设备名", "名称", "name", "device"]
KKS_KEYS = ["kks编码", "kks", "kks码", "kks code", "设备编码"]


def norm(s):
    return str(s).strip().lower() if s is not None else ""


def sanitize(s):
    s = ILLEGAL.sub("_", str(s).strip())
    return s[:80] if s else "未命名"


def sheet_safe(s):
    s = ILLEGAL.sub("_", str(s).strip())
    return (s[:31] or "版本")


MD_BANNER = [
    re.compile(r"系统及子项(编码|名称)：\S+\s*"),   # 完整横幅（可能并了真表头）
    re.compile(r"^及子项(编码|名称)：\S+\s*"),       # "系统"二字被拆到前一格时的尾巴
    re.compile(r"^系统及\s+"),                        # 拆成"系统及|子项..."时的前半
    re.compile(r"^子项(编码|名称)：\S+\s*"),         # 拆成"系统及|子项..."时的后半
    re.compile(r"^系统\s+"),                          # 残留的"系统"前缀
]


def strip_banner(c):
    for rx in MD_BANNER:
        c = rx.sub("", c)
    c = c.strip()
    if re.match(r"^号\s*设备编码", c):
        c = "设备编码"          # “序号 设备编码”被拆成 序|号 设备编码
    elif c == "序":
        c = "序号"
    return c


def md_clean_cell(c):
    c = re.sub(r"<br\s*/?>", " ", c)
    c = c.replace("\\|", "|")
    return re.sub(r"\s+", " ", c).strip()


def load_md_rows(path):
    """解析 markdown：只保留同时含设备名称列和设备编码/KKS 列的表，
    签字/审批/图签/说明文字等格式无关内容自动剔除。返回 (headers, rows)。
    跨页 OCR 会让各页表头列的合并位置不同，因此每张表用各自表头，
    列名做并集（去内部空格归一），绝不按位置硬套多数表头。"""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    tables, cur = [], []
    for ln in text.splitlines():
        s = ln.strip()
        if s.startswith("|") and s.endswith("|") and s.count("|") >= 2:
            cur.append([md_clean_cell(c) for c in s.strip("|").split("|")])
        else:
            if cur:
                tables.append(cur)
                cur = []
    if cur:
        tables.append(cur)

    def is_sep(row):
        return all(set(c) <= set("-: ") and c for c in row)

    def norm_hdr(h):
        return re.sub(r"\s+", "", h)

    parsed, dropped = [], 0
    for t in tables:
        body = [r for r in t if not is_sep(r)]
        if len(body) < 2:
            dropped += 1
            continue
        hdr = [strip_banner(c) for c in body[0]]
        has_name = any(any(k in h for k in ("设备名称", "设备名")) for h in hdr)
        has_code = any(("设备编码" in h or "kks" in h.lower()) for h in hdr)
        if not (has_name and has_code):
            dropped += 1  # 签字/审批/图签/说明类表格
            continue
        # 拆“序号 设备编码”合并列（OCR 常把这两列并成一个单元格）
        rows = body[1:]
        if "序号" in hdr[0] and ("设备编码" in hdr[0] or "kks" in hdr[0].lower()):
            hdr = ["序号", "设备编码"] + hdr[1:]
            tmp = []
            for r in rows:
                first = r[0] if r else ""
                parts = first.split(None, 1)
                if len(parts) == 2:
                    tmp.append([parts[0], parts[1]] + r[1:])
                else:
                    tmp.append(["", first] + r[1:])
            rows = tmp
        parsed.append((hdr, rows))
    if not parsed:
        sys.exit("markdown 中没有设备数据表（需同时含设备名称列和设备编码/KKS 列）")

    # 并集表头（去空格归一，按首次出现排序）；每行用本表表头对齐
    canon, seen = [], {}
    for hdr, _ in parsed:
        for i, h in enumerate(hdr):
            k = norm_hdr(h) or f"列{i+1}"
            if k not in seen:
                seen[k] = h if h else k
                canon.append(seen[k])
    rows, skip_hdr, skip_ragged = [], 0, 0
    for hdr, body_rows in parsed:
        keys = [norm_hdr(h) or f"列{i+1}" for i, h in enumerate(hdr)]
        for r in body_rows:
            if len(r) < len(keys):
                r = r + [""] * (len(keys) - r.__len__())
            elif len(r) > len(keys):
                r = r[:len(keys) - 1] + [" ".join(r[len(keys) - 1:])]
                skip_ragged += 1
            if sum(1 for a, b in zip(r, keys) if norm_hdr(a) == b) >= len(keys) // 2 + 1:
                skip_hdr += 1  # 跨页重复表头行
                continue
            d = {}
            for k, v in zip(keys, r):
                kk = seen.get(k, k)
                if kk in d and d[kk]:
                    d[kk] = d[kk] + " " + v  # 同名列合并，不丢数据
                else:
                    d[kk] = v if not (kk in d) else d[kk] or v
            if any(str(v).strip() for v in d.values()):
                rows.append(d)
    print(f"MD解析: 共 {len(tables)} 个表格，保留设备数据表 {len(parsed)} 个，"
          f"剔除签字/审批/格式类表 {dropped} 个；"
          f"重复表头行 -{skip_hdr}，列数异常行 {skip_ragged}，"
          f"有效数据 {len(rows)} 行，并集列 {len(canon)} 个")
    return canon, rows


def load_rows(path, sheet=None, header_row=1):
    """返回 (headers, rows[list of dict], sheet_name)。header_row 为文件中的表头行号(1起)。"""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".md":
        headers, rows = load_md_rows(path)
        return headers, rows, "md"
    if ext == ".csv":
        with open(path, newline="", encoding="utf-8-sig") as f:
            rdr = list(csv.reader(f))
        if not rdr:
            sys.exit("CSV 为空")
        headers = [str(h).strip() for h in rdr[0]]
        rows = [dict(zip(headers, r)) for r in rdr[1:] if any(str(c).strip() for c in r)]
        return headers, rows, "csv"
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    if sheet is None:
        ws = wb[wb.sheetnames[0]]
    else:
        if isinstance(sheet, str) and not sheet.isdigit():
            if sheet not in wb.sheetnames:
                wb.close()
                sys.exit(f"sheet 不存在: {sheet}，可用: {wb.sheetnames}")
            ws = wb[sheet]
        else:
            i = int(sheet)
            if not (0 <= i < len(wb.sheetnames)):
                wb.close()
                sys.exit(f"sheet 序号越界: {i}，共 {len(wb.sheetnames)} 个")
            ws = wb[wb.sheetnames[i]]
    raw = list(ws.iter_rows(values_only=True))
    wb.close()
    if header_row < 1 or header_row > len(raw):
        sys.exit(f"header_row 越界: {header_row}，共 {len(raw)} 行")
    raw_headers = raw[header_row - 1]
    if not raw_headers:
        sys.exit("表头为空")
    headers = [str(h).strip() if h is not None else f"列{i+1}" for i, h in enumerate(raw_headers)]
    rows = []
    for r in raw[header_row:]:
        d = dict(zip(headers, ["" if v is None else v for v in r]))
        if any(str(v).strip() for v in d.values()):
            rows.append(d)
    return headers, rows, ws.title


def detect_cols(headers):
    name_col = kks_col = None
    for h in headers:
        n = norm(h)
        if name_col is None and any(k in n for k in NAME_KEYS):
            name_col = h
        if kks_col is None and any(k in n for k in KKS_KEYS):
            kks_col = h
    return name_col, kks_col


def device_file(name_col, kks_col, row):
    dev = sanitize(row.get(name_col, "")) if name_col else "未命名"
    kks = sanitize(row.get(kks_col, "")) if kks_col else "无KKS"
    if not dev:
        dev = "未命名"
    if not kks:
        kks = "无KKS"
    return dev, kks, os.path.join(BASE_DIR, f"{dev}+{kks}.xlsx")


def cmd_preview(a):
    headers, rows, sn = load_rows(a.file, a.sheet, a.header_row)
    name_col, kks_col = detect_cols(headers)
    if a.name_col: name_col = a.name_col
    if a.kks_col: kks_col = a.kks_col
    print(f"sheet: {sn}")
    print(f"列标题: {headers}")
    print(f"识别到 设备名称列: {name_col or '未识别'} | KKS编码列: {kks_col or '未识别'}")
    print(f"共 {len(rows)} 行数据\n")
    for i, row in enumerate(rows, 1):
        print(f"--- 行 {i} ---")
        for h in headers:
            if h not in row:
                continue
            print(f"  {h}: {row.get(h, '')}")


def base_dir(a):
    """数据文件夹：--dir 覆盖默认的 E:\\9.Workbench\\设备数据历史版本信息"""
    return getattr(a, "dir", None) or BASE_DIR


def cmd_save(a):
    if not a.version:
        sys.exit("必须提供 --version 版本号（先询问用户）")
    headers, rows, _ = load_rows(a.file, a.sheet, a.header_row)
    name_col, kks_col = detect_cols(headers)
    if a.name_col: name_col = a.name_col
    if a.kks_col: kks_col = a.kks_col
    if not name_col or not kks_col:
        sys.exit(f"未识别到必需的列（设备名称={name_col}, KKS编码={kks_col}），"
                 f"请用 --name-col/--kks-col 指定列名")
    idx = [int(x) - 1 for x in a.rows.split(",")]
    for i in idx:
        if not (0 <= i < len(rows)):
            sys.exit(f"行号越界: {i+1}，共 {len(rows)} 行")
    # 跳过重复出现的表头行（KKS列的值等于列名本身）
    skip = [i + 1 for i in idx if str(rows[i].get(kks_col, "")).strip() == kks_col]
    if skip:
        print(f"跳过重复表头行: {skip}")
        idx = [i for i in idx if (i + 1) not in skip]
    out_dir = base_dir(a)
    os.makedirs(out_dir, exist_ok=True)
    ver = sheet_safe(a.version)
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    for i in idx:
        row = rows[i]
        if not str(row.get(name_col, "")).strip() or not str(row.get(kks_col, "")).strip():
            print(f"跳过 行{i+1}（缺设备名称或KKS/设备编码，通常为换行碎片行）")
            continue
        dev, kks, path = device_file(name_col, kks_col, row)
        path = os.path.join(out_dir, os.path.basename(path))
        wb = openpyxl.load_workbook(path) if os.path.exists(path) else Workbook()
        if ver in wb.sheetnames:
            wb.close()
            if getattr(a, "skip_existing", False):
                print(f"跳过 行{i+1}: {os.path.basename(path)} 已有 sheet '{ver}'")
                continue
            sys.exit(f"{os.path.basename(path)} 已存在 sheet '{ver}'，"
                     f"请更换版本号或先删除该 sheet（批量续存可加 --skip-existing）")
        if len(wb.sheetnames) == 1 and wb.active.max_row == 1 and wb.active["A1"].value is None:
            ws = wb.active
            ws.title = ver
        else:
            ws = wb.create_sheet(ver)
        ws.append(["参数名", "参数值", "录入时间"])
        for h in headers:
            if h not in row:
                continue  # md 导入：行只含本表列，跳过其它表才有的列
            ws.append([h, str(row.get(h, "")), now])
        wb.save(path)
        wb.close()
        print(f"已保存 行{i+1}: {os.path.basename(path)} [sheet={ver}]")
        if a.csv:
            cpath = os.path.join(out_dir, f"{dev}+{kks}_{a.version}.csv")
            with open(cpath, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f)
                w.writerow(["参数名", "参数值", "录入时间"])
                for h in headers:
                    if h not in row:
                        continue
                    w.writerow([h, row.get(h, ""), now])
            print(f"  CSV: {cpath}")


def cmd_history(a):
    path = os.path.join(BASE_DIR, a.device if a.device.endswith(".xlsx") else a.device + ".xlsx")
    if not os.path.exists(path):
        sys.exit(f"文件不存在: {path}")
    wb = openpyxl.load_workbook(path, read_only=True)
    print(f"{os.path.basename(path)} 的版本(sheet): {wb.sheetnames}")
    for sn in wb.sheetnames:
        ws = wb[sn]
        print(f"  [{sn}] {ws.max_row - 1} 条参数")
    wb.close()


# 同义字段组：组内任意名字视为同一参数（跨版本字段改名时用）
SYNONYM_GROUPS = [
    ["阀门编码", "KKS编码", "KKS码", "FCA"],
    ["阀门名称", "设备名称", "设备名"],
    ["公称通径DN", "公称直径", "公称通径"],
    ["介质种类", "介质"],
    ["图册或技术规格书编码", "规格书编码", "技术规格书编码"],
    ["接管连接方式", "连接方式"],
    ["阀门位置（房间号）", "房间号", "阀门位置"],
    ["开启时间（s）", "关闭时间（s）", "启闭时间（s）", "启闭时间"],
    ["接管材料", "进口接管材料", "出口接管材料"],
    ["最大外泄漏率（Pa·m3/s）", "最大外泄漏率"],
    ["最大内泄漏率（Pa·m3/s）", "最大内泄漏率"],
    ["设备类型", "阀门类型", "设备种类", "设备类别"],
]
SYNONYM_OF = {}
for g in SYNONYM_GROUPS:
    for n in g:
        SYNONYM_OF[n] = g


def load_sheet_params(ws):
    """读 sheet -> 有序 dict，跳过表头行/空行/空参数名"""
    d = {}
    for r in ws.iter_rows(min_row=2, values_only=True):
        if not r or r[0] is None:
            continue
        k = str(r[0]).strip()
        if not k or k == "参数名":
            continue
        d[k] = "" if r[1] is None else r[1]
    return d


def cmd_diff(a):
    """同义字段对齐后，对比某台设备两个版本 sheet 的真实参数变化"""
    path = os.path.join(BASE_DIR, a.device if a.device.endswith(".xlsx") else a.device + ".xlsx")
    if not os.path.exists(path):
        sys.exit(f"文件不存在: {path}")
    wb = openpyxl.load_workbook(path)
    if a.ver_a not in wb.sheetnames or a.ver_b not in wb.sheetnames:
        wb.close()
        sys.exit(f"sheet 不存在。现有: {wb.sheetnames}")
    da = load_sheet_params(wb[a.ver_a])
    db = load_sheet_params(wb[a.ver_b])
    wb.close()

    # 建立规范名 -> 各版本参数名的映射
    def canon_map(d):
        m = {}
        for k in d:
            g = SYNONYM_OF.get(k, [k])
            canon = g[0]
            m.setdefault(canon, []).append(k)
        return m

    ma, mb = canon_map(da), canon_map(db)
    canons = list(dict.fromkeys(list(ma.keys()) + list(mb.keys())))

    def val(d, m, canon):
        """取该版本里该同义组的值；组内多个非空值不同则标记"""
        vals = []
        for k in m.get(canon, []):
            v = str(d.get(k, "")).strip()
            if v:
                vals.append((k, v))
        uniq = {v for _, v in vals}
        if len(uniq) > 1:
            return "MULTI:" + ";".join(f"{k}={v}" for k, v in vals)
        return vals[0][1] if vals else None

    real, structural, multi = [], [], []
    for c in canons:
        va, vb = val(da, ma, c), val(db, mb, c)
        if va is None and vb is None:
            continue
        if va and str(va).startswith("MULTI:") or vb and str(vb).startswith("MULTI:"):
            multi.append((c, va, vb))
            continue
        if va == vb:
            continue
        if va is None or vb is None:
            structural.append((c, va, vb))
        else:
            real.append((c, va, vb))

    print(f"设备: {os.path.basename(path)}")
    print(f"对比: {a.ver_a}({len(da)}参数) vs {a.ver_b}({len(db)}参数)\n")
    print(f"== 真实参数变化 ({len(real)} 项) ==")
    for c, va, vb in real:
        print(f"  【{c}】 {a.ver_a}: {va}  ->  {a.ver_b}: {vb}")
    print(f"\n== 字段增删/未填 (结构差异, {len(structural)} 项) ==")
    for c, va, vb in structural:
        side = a.ver_a if vb is None else a.ver_b
        v = va if vb is None else vb
        print(f"  【{c}】 仅{side}有值: {v if v else '(空)'}")
    if multi:
        print(f"\n== 需人工确认 (同义组内多值不一致, {len(multi)} 项) ==")
        for c, va, vb in multi:
            print(f"  【{c}】 {a.ver_a}: {va}  |  {a.ver_b}: {vb}")



# 设备本身变化要盯的三个字段（按同义名取第一个非空值）
CDEV_NAME = ["设备名称", "设备名", "阀门名称"]
CDEV_TYPE = ["设备类型", "阀门类型", "设备种类", "设备类别"]
CDEV_KKS = ["KKS编码", "KKS码", "阀门编码"]


def cdev_val(d, group):
    """同义组内取第一个非空值（含 SYNONYM_GROUPS 收录的别名）"""
    for k in group:
        v = str(d.get(k, "")).strip()
        if v:
            return v
    for k in group:
        for alias in SYNONYM_OF.get(k, [k]):
            v = str(d.get(alias, "")).strip()
            if v:
                return v
    return None


def cmd_changedev(a):
    """全库对比版本A/B：找同文件内设备类型/KKS编码不一致 + 两版各自的缺失文件"""
    out_dir = base_dir(a)
    if not os.path.isdir(out_dir):
        sys.exit(f"数据文件夹不存在: {out_dir}")
    xlsx = sorted(f for f in os.listdir(out_dir) if f.lower().endswith(".xlsx"))
    both = only_a = only_b = 0
    changed, unread = [], []
    for f in xlsx:
        p = os.path.join(out_dir, f)
        try:
            wb = openpyxl.load_workbook(p, read_only=True)
        except Exception as e:
            unread.append(f)
            continue
        has_a, has_b = a.ver_a in wb.sheetnames, a.ver_b in wb.sheetnames
        if has_a and has_b:
            both += 1
            da = load_sheet_params(wb[a.ver_a])
            db = load_sheet_params(wb[a.ver_b])
            for label, group in (("设备名称", CDEV_NAME),
                                 ("设备类型", CDEV_TYPE),
                                 ("KKS编码", CDEV_KKS)):
                va, vb = cdev_val(da, group), cdev_val(db, group)
                if va is not None and vb is not None and va != vb:
                    changed.append((f, label, va, vb))
        elif has_a:
            only_a += 1
        elif has_b:
            only_b += 1
        wb.close()

    print(f"数据文件夹: {out_dir}（共 {len(xlsx)} 个设备文件）")
    print(f"两版本都有的文件: {both} | 仅{a.ver_a}: {only_a} | 仅{a.ver_b}: {only_b}")
    if unread:
        print(f"无法读取(已跳过): {len(unread)} 个: {unread}")
    print()
    print(f"== 设备类型/KKS编码不一致（设备本身可能变化，{len(changed)} 项） ==")
    for f, label, va, vb in changed:
        print(f"  {f}  【{label}】 {a.ver_a}: {va}  ->  {a.ver_b}: {vb}")
    if not changed:
        print("  无")
    print()
    print("说明：上表为空时，设备变化只会表现为「某文件缺另一版本」。"
          f"请再核对仅{a.ver_a}有的 {only_a} 个文件（设备可能拆除/被替换）"
          f"与仅{a.ver_b}有的 {only_b} 个文件（可能为替换后的新设备），"
          "同名不同类型或 KKS 相邻的成对文件通常就是替换关系。")



def md_escape(s):
    return str(s).replace("|", "\\|").replace("\n", "<br>")


def md_table(rows):
    """rows: list[list]，第一行作表头；全空返回空串"""
    rows = [["" if c is None else str(c) for c in r] for r in rows]
    rows = [r for r in rows if any(c.strip() for c in r)]
    if not rows:
        return ""
    ncol = max(len(r) for r in rows)
    rows = [r + [""] * (ncol - len(r)) for r in rows]
    out = ["| " + " | ".join(md_escape(c) for c in rows[0]) + " |",
           "| " + " | ".join(["---"] * ncol) + " |"]
    for r in rows[1:]:
        out.append("| " + " | ".join(md_escape(c) for c in r) + " |")
    return "\n".join(out)


def xlsx_to_md(path):
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    parts = []
    for sn in wb.sheetnames:
        ws = wb[sn]
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
        t = md_table(rows)
        if t:
            parts.append(f"## {sn}\n\n{t}")
    wb.close()
    return "\n\n".join(parts)


def csv_to_md(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        return md_table(list(csv.reader(f)))


def docx_to_md(path):
    from docx import Document
    from docx.document import Document as Doc
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    doc = Document(path)
    out = []
    for child in doc.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            par = Paragraph(child, doc)
            text = par.text.strip()
            if not text:
                continue
            style = (par.style.name or "") if par.style else ""
            m = re.match(r"Heading (\d)", style) or (re.match(r"标题 (\d)", style))
            if m:
                out.append("#" * min(int(m.group(1)), 6) + " " + text)
            else:
                out.append(text)
        elif tag == "tbl":
            t = md_table([[c.text for c in r.cells] for r in Table(child, doc).rows])
            if t:
                out.append(t)
    return "\n\n".join(out)


def pdf_to_md(path):
    try:
        import pymupdf4llm
        return pymupdf4llm.to_markdown(path)
    except ImportError:
        sys.exit("PDF 转 Markdown 需要 pymupdf4llm：pip install pymupdf4llm")


def cmd_tomd(a):
    ext = os.path.splitext(a.file)[1].lower()
    if ext in (".xlsx", ".xlsm"):
        md = xlsx_to_md(a.file)
    elif ext == ".csv":
        md = csv_to_md(a.file)
    elif ext == ".docx":
        md = docx_to_md(a.file)
    elif ext == ".pdf":
        md = pdf_to_md(a.file)
    elif ext == ".xls":
        sys.exit("openpyxl 读不了老式 .xls，请先在 Excel 里另存为 .xlsx 再转")
    else:
        sys.exit(f"不支持的格式: {ext}（支持 xlsx/xlsm/csv/docx/pdf）")
    if not md.strip():
        sys.exit("未解析出任何内容，请检查文件")
    out = a.out or os.path.splitext(a.file)[0] + ".md"
    with open(out, "w", encoding="utf-8") as f:
        f.write(md)
    print(f"已生成 Markdown: {out}")
    print(f"  大小: {len(md)} 字符, {md.count(chr(10)) + 1} 行")


def main():
    p = argparse.ArgumentParser(description="设备数据历史版本管理")
    sub = p.add_subparsers(dest="cmd", required=True)

    pp = sub.add_parser("preview", help="预览表格")
    pp.add_argument("file")
    pp.add_argument("--sheet", default=None)
    pp.add_argument("--header-row", type=int, default=1, help="表头所在文件行号(1起)")
    pp.add_argument("--name-col", default=None, help="手动指定设备名称列名")
    pp.add_argument("--kks-col", default=None, help="手动指定KKS编码列名")
    pp.set_defaults(fn=cmd_preview)

    ps = sub.add_parser("save", help="保存指定行到设备数据库")
    ps.add_argument("file")
    ps.add_argument("--rows", required=True, help="行号列表，逗号分隔，1 起")
    ps.add_argument("--version", required=True, help="版本号（决定 sheet 名）")
    ps.add_argument("--sheet", default=None)
    ps.add_argument("--header-row", type=int, default=1, help="表头所在文件行号(1起)")
    ps.add_argument("--name-col", default=None, help="手动指定设备名称列名")
    ps.add_argument("--kks-col", default=None, help="手动指定KKS编码列名")
    ps.add_argument("--csv", action="store_true", help="同时导出 CSV")
    ps.add_argument("--dir", default=None, help="数据文件夹，默认 E:\\9.Workbench\\设备数据历史版本信息")
    ps.add_argument("--skip-existing", action="store_true", help="已有该版本 sheet 的设备跳过而不是中止（批量续存用）")
    ps.set_defaults(fn=cmd_save)

    ph = sub.add_parser("history", help="查看设备历史版本")
    ph.add_argument("device", help="文件名，如: 1号泵+10HVA11 或完整 xxx.xlsx")
    ph.set_defaults(fn=cmd_history)

    pd_ = sub.add_parser("diff", help="同义字段对齐后对比某设备两个版本的参数变化")
    pd_.add_argument("device", help="文件名，如: 1号泵+10HVA11 或完整 xxx.xlsx")
    pd_.add_argument("--a", dest="ver_a", required=True, help="版本A的sheet名")
    pd_.add_argument("--b", dest="ver_b", required=True, help="版本B的sheet名")
    pd_.set_defaults(fn=cmd_diff)

    pc = sub.add_parser("changedev", help="全库对比两个版本，找设备类型/KKS编码不一致（设备本身变化）")
    pc.add_argument("--a", dest="ver_a", required=True, help="版本A的sheet名")
    pc.add_argument("--b", dest="ver_b", required=True, help="版本B的sheet名")
    pc.add_argument("--dir", default=None, help="数据文件夹，默认 E:\\9.Workbench\\设备数据历史版本信息")
    pc.set_defaults(fn=cmd_changedev)

    pt = sub.add_parser("tomd", help="把 Excel/CSV/Word/PDF 转成 Markdown 文档")
    pt.add_argument("file")
    pt.add_argument("--out", default=None, help="输出路径，默认同目录同名 .md")
    pt.set_defaults(fn=cmd_tomd)

    a = p.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
