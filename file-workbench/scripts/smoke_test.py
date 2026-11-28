# -*- coding: utf-8 -*-
"""Workbench smoke test — run with PY312 while the server is up.

    C:/Users/LUH10/AppData/Local/Programs/Python/Python312/python.exe smoke_test.py

Creates fixtures in uploads/, exercises upload / add_by_path / text / compare /
export, then removes only the fixtures it created. Set BASE if the port differs.
"""
import io, json, os, sys, urllib.request, urllib.error

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
BASE = "http://127.0.0.1:7654"
WB = r"C:\Users\LUH10\Desktop\workbench"
UP = os.path.join(WB, "uploads")
FIXTURES = []   # ids/files this run created, cleaned up at the end

def post(path, obj):
    req = urllib.request.Request(BASE + path, data=json.dumps(obj).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        return json.loads(urllib.request.urlopen(req, timeout=60).read().decode())
    except urllib.error.HTTPError as e:
        return json.loads(e.read().decode())

def get(path):
    return json.loads(urllib.request.urlopen(BASE + path, timeout=30).read().decode())

def upload(path, fname):
    b = "----SMOKE"
    raw = open(path, "rb").read()
    body = (f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="{fname}"'
            f'\r\nContent-Type: application/octet-stream\r\n\r\n').encode() + raw + f"\r\n--{b}--\r\n".encode()
    req = urllib.request.Request(BASE + "/api/upload", data=body,
                                 headers={"Content-Type": f"multipart/form-data; boundary={b}"})
    return json.loads(urllib.request.urlopen(req, timeout=60).read().decode())

def main():
    import docx
    a = os.path.join(UP, "smoke_a.docx")
    d = docx.Document(); d.add_paragraph("smoke line one"); d.save(a)
    b = os.path.join(UP, "smoke_b.docx")
    d = docx.Document(); d.add_paragraph("smoke line onf"); d.save(b)  # near-duplicate line
    m1, m2 = upload(a, "smoke_a.docx"), upload(b, "smoke_b.docx")
    FIXTURES += [m1["id"], m2["id"]]

    t = get(f"/api/file/{m1['id']}/text")
    assert "smoke line one" in t["text"]
    print("ok: upload + text")

    r = post("/api/add_by_path", {"path": a})   # self-copy guard
    assert r.get("id") == m1["id"], r
    r = post("/api/add_by_path", {"path": r"C:\no\such.docx"})
    assert r.get("error"), r
    print("ok: add_by_path (in-place + missing-path error)")

    r = post("/api/compare", {"ids": [m1["id"], m2["id"]], "threshold": 0.6})
    assert r.get("diffs"), r
    print("ok: compare, diff groups:", len(r["diffs"]))

    r = post("/api/export/excel", {"rows": [["c1", "c2"], ["v1", "v2"]], "name": "smoke_out"})
    assert r.get("url"), r
    print("ok: export ->", r["url"])

if __name__ == "__main__":
    try:
        main()
        print("SMOKE OK")
    finally:
        for fid in FIXTURES:
            try: urllib.request.urlopen(urllib.request.Request(BASE + f"/api/files/{fid}", method="DELETE"), timeout=10)
            except Exception: pass
        for p in ("smoke_a.docx", "smoke_b.docx"):
            fp = os.path.join(UP, p)
            if os.path.exists(fp): os.remove(fp)
