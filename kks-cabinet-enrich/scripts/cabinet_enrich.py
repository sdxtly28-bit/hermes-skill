# -*- coding: utf-8 -*-
"""cabinet_enrich.py -- backfill cabinet info into engdata workbench device files.

Usage:
  python cabinet_enrich.py SOURCE [SOURCE2 ...] [--data-dir DIR] [--apply]

Default is dry-run (print plan only). --apply writes the sheets.

ONLY format B (cabinet-device correspondence table, XLSX) is accepted.
Room-list CSVs (机柜序号/设备KKS编码) are REFUSED: their semantics are
"cabinet itself", not "device <-> cabinet", and they produced wrong sheets
once (2026-11-28, 电控设备间3B设备清单.csv).

Format B) Cabinet-device correspondence table, XLSX, header row with columns like:
     序号 | 机组 | 设备类别 | 设备编码 | 设备位置 | 电控柜编码 | 电控柜名称 | 电控柜房间号
   Match key = 设备编码 (device KKS); one device may appear on several rows
   (several cabinets) -> several rows in the new sheet.
   Rows where 设备编码 == 电控柜编码 (self-reference) are dropped with a warning.

For every device/valve xlsx under <data-dir>/设备清单 and .../阀门清单 whose KKS
(filename part after the last '+', fallback: 设备编码/阀门编码 row of the last
sheet) exactly matches a source record, append to a sheet named 电气柜对应关系.
Sheet layout: one section per version — a title row 对应关系版本：X版, the header
[设备类别, 机组, 位置信息, 电控柜名称, 电控柜编码, 电控柜房间号], then data rows.
No blank separator rows between sections. Every version writes a FULL snapshot:
rows identical to older versions are still written; dedup only against rows of
the SAME version label (idempotent re-run). Legacy 4-column sheets are upgraded
to a 未知（旧表） section first.
"""
import sys
sys.stdout.reconfigure(encoding='utf-8')
import argparse
import csv
import json
from pathlib import Path

import openpyxl

SHEET_NAME = '电气柜对应关系'
SHEET_HEADER = ['设备类别', '机组', '位置信息', '电控柜名称', '电控柜编码', '电控柜房间号']
TARGET_DIRS = ['设备清单', '阀门清单']


def rec(dev_kks, pos, cab_name, cab_kks, cab_room, unit='', category='',
        remark='', src=''):
    return dict(dev_kks=dev_kks.strip(), pos=str(pos or '').strip(),
                cab_name=str(cab_name or '').strip(), cab_kks=str(cab_kks or '').strip(),
                cab_room=str(cab_room or '').strip(), unit=str(unit or '').strip(),
                category=str(category or '').strip(),
                remark=str(remark or '').strip(), src=src)


def _col(header, *keys):
    for i, h in enumerate(header):
        if any(k in h for k in keys):
            return i
    return None


REJECT_MSG = (
    '拒绝接收：该文件不是「设备 ↔ 电控柜」对应关系表。\n'
    '  只接受含「设备编码」和「电控柜编码」列的对应关系表（xlsx 或 csv）。\n'
    '  房间清单（机柜序号/设备KKS编码 格式）的口径是柜子自身，不能作为对应关系来源，'
    '请更换为正确的对应关系文件。'
)


def _map_cols(header):
    """对应关系表列定位。房间号匹配必须同时含「柜」和「房间」，
    防止误中「设备位置（房间号…）」列。"""
    ci_croom = _col(header, '电控柜房间号', '电柜房间号')
    if ci_croom is None:
        ci_croom = next((i for i, h in enumerate(header)
                         if '柜' in h and '房间' in h), None)
    return dict(dev=_col(header, '设备编码'),
                pos=_col(header, '设备位置', '位置'),
                ckks=_col(header, '电控柜编码', '电柜编码'),
                cname=_col(header, '电控柜名称', '电柜名称'),
                croom=ci_croom,
                unit=_col(header, '机组'),
                cat=_col(header, '设备类别', '类别'))


def _collect(header, data_rows, src_tag):
    """按表头映射从数据行收集对应关系。返回 (recs, self_ref_list, n)。"""
    cm = _map_cols(header)
    recs, self_ref, n = [], [], 0
    for r in data_rows:
        def g(ci, _r=r):
            return _r[ci] if ci is not None and ci < len(_r) else None
        dk = g(cm['dev'])
        if dk is None or not str(dk).strip():
            continue
        ck = g(cm['ckks'])
        if ck is not None and str(ck).strip() and str(ck).strip() == str(dk).strip():
            self_ref.append(str(dk).strip())  # 设备编码==电控柜编码，自指行，丢弃
            continue
        recs.append(rec(
            dev_kks=str(dk), pos=g(cm['pos']), cab_name=g(cm['cname']),
            cab_kks=ck, cab_room=g(cm['croom']),
            unit=g(cm['unit']), category=g(cm['cat']), src=src_tag))
        n += 1
    return recs, self_ref, n


def read_source_csv(path):
    """CSV 对应关系表：前 8 行内需有同时含「设备编码」和「电控柜」的表头行，
    否则按房间清单拒绝。编码先试 utf-8-sig 再 gbk。"""
    raw = Path(path).read_bytes()
    for enc in ('utf-8-sig', 'gbk'):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError(f'cannot decode {path}')
    rows = [r for r in csv.reader(text.splitlines()) if any(c.strip() for c in r)]
    hi = None
    for i, r in enumerate(rows[:8]):
        hs = [h.strip() for h in r]
        if any('设备编码' in h for h in hs) and any('电控柜' in h for h in hs):
            hi, header = i, hs
            break
    if hi is None:
        raise ValueError(f'{path}: {REJECT_MSG}')
    recs, self_ref, n = _collect(header, rows[hi + 1:], f'{Path(path).stem}/csv')
    meta = f'csv: {n} 条对应关系'
    if self_ref:
        meta += (f'；警告：{len(self_ref)} 行设备编码==电控柜编码（自指），已丢弃: '
                 + ', '.join(sorted(set(self_ref))[:10]))
    return f'对应关系表 {Path(path).name}（{meta}）', recs


def read_source_xlsx(path):
    wb = openpyxl.load_workbook(path, read_only=True)
    recs = []
    meta = []
    self_ref = []
    found_header = False
    for sn in wb.sheetnames:
        ws = wb[sn]
        rows = list(ws.iter_rows(values_only=True))
        # locate header row: must contain 设备编码 and at least one 电控柜 column
        hi = None
        for i, r in enumerate(rows[:8]):
            hs = [str(c).strip() if c is not None else '' for c in r]
            if any('设备编码' in h for h in hs) and any('电控柜' in h for h in hs):
                hi = i
                header = hs
                break
        if hi is None:
            meta.append(f'{sn}: 未找到表头（需含 设备编码/电控柜 列），跳过')
            continue
        found_header = True
        r_new, sr_new, n = _collect(header, rows[hi + 1:], f'{Path(path).stem}/{sn}')
        recs.extend(r_new)
        self_ref.extend(sr_new)
        meta.append(f'{sn}: {n} 条对应关系')
    wb.close()
    if not found_header:
        raise ValueError(f'{path}: {REJECT_MSG}')
    if self_ref:
        meta.append(f'警告：{len(self_ref)} 行设备编码==电控柜编码（自指），已丢弃: '
                    + ', '.join(sorted(set(self_ref))[:10]))
    return f'对应关系表 {Path(path).name}（' + '；'.join(meta) + '）', recs


def read_source(path):
    if str(path).lower().endswith(('.xlsx', '.xlsm')):
        return read_source_xlsx(path)
    return read_source_csv(path)


def kks_of_device(path):
    """KKS from filename (after last '+'); fallback: read last sheet's 编码 row."""
    stem = Path(path).stem
    if '+' in stem:
        return stem.rsplit('+', 1)[1].strip()
    try:
        wb = openpyxl.load_workbook(path, read_only=True)
        ws = wb[wb.sheetnames[-1]]
        for row in ws.iter_rows(max_row=30, values_only=True):
            if row and row[0] and '编码' in str(row[0]) and len(row) > 1 and row[1]:
                wb.close()
                return str(row[1]).strip()
        wb.close()
    except Exception:
        pass
    return None


def collect_devices(data_dir):
    devs = {}
    for sub in TARGET_DIRS:
        d = Path(data_dir) / sub
        if not d.is_dir():
            continue
        for f in sorted(d.glob('*.xlsx')):
            k = kks_of_device(f)
            if k:
                devs.setdefault(k, []).append(f)
    return devs


VERSION_PREFIX = '对应关系版本：'
LEGACY_VERSION_LABEL = '未知（旧表）'
COL_WIDTHS = (22, 6, 14, 30, 18, 16)


def row_tuple(r):
    return (r['category'], r['unit'], r['pos'], r['cab_name'],
            r['cab_kks'], r['cab_room'])


def _is_version_row(vals):
    return vals and vals[0] and str(vals[0]).strip().startswith(VERSION_PREFIX)


def _is_header_row(vals):
    cells = [str(c).strip() for c in vals if c is not None]
    return '电控柜编码' in cells and '位置信息' in cells


def read_sheet_rows(ws):
    """读现有 sheet -> (sections, is_legacy)。
    sections: [(版本标签, [数据行tuple]), ...]，按出现顺序。
    旧 4 列格式（无版本标题行）判为 legacy，数据行左补两空列成 6 列。"""
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    is_legacy = not any(_is_version_row(r) for r in rows)
    sections = []
    cur = None
    for r in rows:
        if _is_version_row(r):
            cur = (str(r[0]).strip()[len(VERSION_PREFIX):], [])
            sections.append(cur)
            continue
        if _is_header_row(r):
            continue
        if not any(c is not None and str(c).strip() for c in r):
            continue
        vals = [(str(c).strip() if c is not None else '') for c in r]
        if is_legacy:
            vals = ['', ''] + vals          # 旧 4 列 -> 补 设备类别/机组
        t = tuple((vals + [''] * 6)[:6])
        if cur is None:
            cur = ('', [])
            sections.append(cur)
        cur[1].append(t)
    return sections, is_legacy


def compute_diff(xlsx_path, records, version):
    """dry-run/apply 共用：算出将追加的行。每个版本段都是完整快照：
    只与【同版本】段去重（重跑幂等），与其他版本重复的行照写。
    返回 dict(is_new, upgraded, add, skip)。"""
    new_rows = [row_tuple(r) for r in records]
    p = Path(xlsx_path)
    if not p.exists():
        return dict(is_new=True, upgraded=False, add=new_rows, skip=0)
    wb = openpyxl.load_workbook(p, read_only=True)
    if SHEET_NAME not in wb.sheetnames:
        wb.close()
        return dict(is_new=True, upgraded=False, add=new_rows, skip=0)
    sections, is_legacy = read_sheet_rows(wb[SHEET_NAME])
    wb.close()
    same_ver = set()
    for label, rows in sections:
        if label == version:
            same_ver.update(rows)
    add = [t for t in new_rows if t not in same_ver]
    return dict(is_new=False, upgraded=is_legacy, add=add,
                skip=len(new_rows) - len(add))


def apply_sheet(xlsx_path, records, version):
    """追加模式：旧版本段保留作历史，新版本作为新段落追加
    （版本标题行 + 表头 + 数据行，段间不隔空行）。重复行也照写（完整快照），
    仅与同名版本段去重。旧 4 列 sheet 先升级为带版本段格式。
    返回 (added, skipped, upgraded, is_new)。"""
    diff = compute_diff(xlsx_path, records, version)
    wb = openpyxl.load_workbook(xlsx_path)
    if diff['is_new']:
        if SHEET_NAME in wb.sheetnames:
            del wb[SHEET_NAME]
        ws = wb.create_sheet(SHEET_NAME)
        ws.append([f'{VERSION_PREFIX}{version}'])
        ws.append(SHEET_HEADER)
        for t in diff['add']:
            ws.append(list(t))
    else:
        ws = wb[SHEET_NAME]
        if diff['upgraded']:
            # 旧 4 列 sheet 重建为「未知（旧表）」版本段
            sections, _ = read_sheet_rows(ws)
            old_rows = [t for _, rows in sections for t in rows]
            del wb[SHEET_NAME]
            ws = wb.create_sheet(SHEET_NAME)
            ws.append([f'{VERSION_PREFIX}{LEGACY_VERSION_LABEL}'])
            ws.append(SHEET_HEADER)
            for t in old_rows:
                ws.append(list(t))
        if diff['add']:
            ws.append([f'{VERSION_PREFIX}{version}'])
            ws.append(SHEET_HEADER)
            for t in diff['add']:
                ws.append(list(t))
    for i, w in enumerate(COL_WIDTHS, 1):
        ws.column_dimensions[chr(64 + i)].width = w
    wb.save(xlsx_path)
    return len(diff['add']), diff['skip'], diff['upgraded'], diff['is_new']


def plan_token(sources, plan, version):
    """确认码：源文件内容 + 版本号 + 匹配计划的哈希。dry-run 打印，--apply 必须带
    --confirm 匹配，防止用户确认的是旧计划、写盘的是新计划。"""
    import hashlib
    h = hashlib.sha256()
    h.update(str(version).encode('utf-8'))
    for s in sorted(str(p) for p in sources):
        h.update(s.encode('utf-8'))
        h.update(Path(s).read_bytes())
    for f, recs, d in plan:
        h.update(str(f).encode('utf-8'))
        for t in d['add']:
            h.update('|'.join(t).encode('utf-8'))
    return h.hexdigest()[:8]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('sources', nargs='+')
    ap.add_argument('--data-dir', default=r'E:/9.Workbench/工程数据管理工作台/data')
    ap.add_argument('--apply', action='store_true')
    ap.add_argument('--confirm', default=None,
                    help='dry-run 输出的确认码；--apply 时必须提供且匹配，否则拒绝写盘')
    ap.add_argument('--version', default=None,
                    help='对应关系表版本号（由用户提供），写入 sheet 第 1 行标题；'
                         '--apply 时必填，且参与确认码计算')
    ap.add_argument('--report', default=None)
    args = ap.parse_args()

    src = {}
    src_meta = []
    for s in args.sources:
        try:
            m, recs = read_source(s)
        except ValueError as e:
            print(str(e))
            sys.exit(2)
        src_meta.append(m)
        for r in recs:
            src.setdefault(r['dev_kks'], []).append(r)

    devs = collect_devices(args.data_dir)

    plan = []
    src_no_target = []
    for kks, recs in sorted(src.items()):
        if kks in devs:
            for f in devs[kks]:
                plan.append((f, recs, compute_diff(f, recs, args.version or '')))
        else:
            r0 = recs[0]
            src_no_target.append((kks, r0['category'] or r0['cab_name'], r0['cab_room']))
    dev_no_src = len([k for k in devs if k not in src])

    print('== 源表 ==')
    for m in src_meta:
        print(' ', m)
    print(f'源表设备 KKS 去重后 {len(src)} 个')
    print(f'== 匹配计划: {len(plan)} 个设备文件将写入「{SHEET_NAME}」（追加模式） ==')
    show = plan if len(plan) <= 30 else plan[:30]
    for f, recs, d in show:
        if d['is_new']:
            how = f'新建 sheet，{len(d["add"])} 行'
        else:
            how = f'追加 {len(d["add"])} 行'
            if d['skip']:
                how += f'，跳过同版本重复 {d["skip"]} 行'
            if d['upgraded']:
                how += '，旧 4 列表将升级'
        print(f'  {Path(f).name}  <- {how}')
    if len(plan) > 30:
        print(f'  ... 其余 {len(plan)-30} 个见报告')
    print(f'== 源表有码但工作台无此设备: {len(src_no_target)} ==')
    for kks, name, room in src_no_target[:20]:
        print(f'  {kks}  {name}  ({room})')
    if len(src_no_target) > 20:
        print(f'  ... 其余 {len(src_no_target)-20} 个见报告')
    print(f'== 工作台有设备但源表无其码: {dev_no_src} 台（不处理） ==')
    print(f'== 对应关系版本: {args.version or "（未提供）"} ==')

    token = None
    if not args.version:
        print('未提供 --version：确认码暂不生成。请先向用户问清对应关系表版本号，'
              '带 --version 重新 dry-run。')
        if args.apply:
            print('拒绝写盘：--apply 必须带 --version。')
            sys.exit(2)
    else:
        token = plan_token(args.sources, plan, args.version)
        if args.apply:
            if args.confirm != token:
                print(f'拒绝写盘：--confirm 确认码缺失或不匹配（当前计划确认码 {token}）。')
                print('请先运行 dry-run 核对计划，再用输出的确认码执行 --apply。')
                sys.exit(2)
            results = []
            for f, recs, d in plan:
                added, skipped, upgraded, is_new = apply_sheet(f, recs, args.version)
                results.append(dict(file=str(f), added=added, skipped=skipped,
                                    upgraded=upgraded, new=is_new))
            total_add = sum(r['added'] for r in results)
            total_skip = sum(r['skipped'] for r in results)
            print(f'已写入 {len(plan)} 个文件（版本 {args.version}）：'
                  f'追加 {total_add} 行，跳过同版本重复 {total_skip} 行。')
        else:
            print(f'（dry-run，未写盘；确认计划无误后执行：'
                  f'--version {args.version} --apply --confirm {token}）')

    report = {
        'sources': src_meta,
        'version': args.version,
        'confirm_token': token,
        'applied': bool(args.apply),
        'filled': [{'file': str(f), 'rows_to_add': len(d['add']),
                    'rows_duplicate_skipped': d['skip'],
                    'legacy_upgrade': d['upgraded'], 'new_sheet': d['is_new']}
                   for f, r, d in plan],
        'source_without_device': [
            {'kks': k, '类别/名称': n, '电控柜房间号': rm} for k, n, rm in src_no_target],
        'devices_without_source': dev_no_src,
    }
    rp = args.report or str(Path(args.sources[0]).with_suffix('.enrich_report.json'))
    Path(rp).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    print('报告:', rp)


if __name__ == '__main__':
    main()
