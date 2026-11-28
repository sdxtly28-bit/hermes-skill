#!/usr/bin/env python3
"""全库校验：确认某版本已落到目标目录里每台设备的 xlsx，且 CSV 与一一对应。

用法:
  python scripts/verify_library.py V1
  python scripts/verify_library.py V1 --dir "D:\\其他文件夹"
  python scripts/verify_library.py V1 --no-csv        # 只校验 xlsx，不要求 CSV

逐文件检查：xlsx 含该版本 sheet；若存在对应 _<版本>.csv，则 CSV 表头为
参数名/参数值/录入时间 且参数条数与 xlsx 相等。异常逐条打印并以退出码 1 结束。
只用标准库 + openpyxl。
"""
import argparse
import csv
import os
import sys
from collections import Counter

import openpyxl

DEFAULT_DIR = r"E:\9.Workbench\设备数据历史版本信息"
HEADER = ["参数名", "参数值", "录入时间"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("version", help="要校验的版本（= 目标 xlsx 里的 sheet 名）")
    ap.add_argument("--dir", default=DEFAULT_DIR, help="数据文件夹，默认 %s" % DEFAULT_DIR)
    ap.add_argument("--no-csv", dest="want_csv", action="store_false", default=True,
                    help="不要求存在对应 CSV")
    a = ap.parse_args()

    d = a.dir
    ver = a.version
    if not os.path.isdir(d):
        sys.exit("目录不存在: %s" % d)

    names = os.listdir(d)
    xlsx = sorted(f for f in names if f.lower().endswith(".xlsx") and not f.startswith("~$"))
    csvs = set(f for f in names if f.lower().endswith(".csv"))

    bad = []
    counts = Counter()
    for x in xlsx:
        path = os.path.join(d, x)
        try:
            wb = openpyxl.load_workbook(path, read_only=True)
        except Exception as e:  # 损坏/被占用
            bad.append("%s: 打开失败 %s" % (x, e))
            continue
        try:
            if ver not in wb.sheetnames:
                bad.append("%s: 缺 sheet '%s'（现有 %s）" % (x, ver, wb.sheetnames))
                continue
            ws = wb[ver]
            vals = [r for r in ws.iter_rows(values_only=True)
                    if r and r[0] and r[0] != HEADER[0]]
        finally:
            wb.close()
        n = len(vals)
        counts[n] += 1

        cname = x[:-5] + "_%s.csv" % ver
        if not a.want_csv:
            continue
        if cname not in csvs:
            bad.append("%s: 缺 CSV %s" % (x, cname))
            continue
        with open(os.path.join(d, cname), encoding="utf-8-sig") as f:
            rows = list(csv.reader(f))
        if not rows or rows[0] != HEADER:
            bad.append("%s: CSV 表头异常 %s" % (cname, rows[0] if rows else None))
        elif len(rows) - 1 != n:
            bad.append("%s: CSV 参数 %d 条 != xlsx %d 条" % (cname, len(rows) - 1, n))

    print("目录: %s" % d)
    print("版本: %s   xlsx %d 个   csv %d 个" % (ver, len(xlsx), len(csvs)))
    print("每文件参数条数分布: %s" % dict(counts))
    if bad:
        print("异常 %d 项:" % len(bad))
        for b in bad[:50]:
            print("  -", b)
        if len(bad) > 50:
            print("  ... 其余 %d 项省略" % (len(bad) - 50))
        sys.exit(1)
    print("全部通过：每台设备的 xlsx 含该版本 sheet，参数条数一致，CSV 一一对应。")


if __name__ == "__main__":
    main()
