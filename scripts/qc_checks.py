#!/usr/bin/env python3
"""Checklist trước khi gửi QC (bước 0 của /mo-checklist qc-docs), chỉ stdlib.

  qc_checks.py                 # kiểm repo hiện tại
  qc_checks.py --repo <dir> --fix

Kiểm:
  1. Workflow CI (.github/workflows) upload build cho QC lên địa chỉ máy local (127.0.0.1 / localhost): runner của
     GitHub Actions không có server đó → bước upload lỗi, QC không có link tải. --fix đổi
     `POST "http://127.0.0.1:8092` → `POST "https://share.allconverters.org` (user chốt 02/12/2026, A013 đã dùng).
  2. Room trong URL upload (/api/rooms/<room>/upload) khớp room trong URL tải (/api/rooms/<room>/files/…) và khớp mã
     app của repo (workflow chép từ app khác sang hay quên đổi room).

Mã thoát: 0 = đạt; 2 = còn lỗi (sau --fix vẫn còn, hoặc chưa --fix).
"""
import argparse
import glob
import os
import re
import sys

SHARE = "https://share.allconverters.org"
LOCAL_UPLOAD = re.compile(r'POST "http://127\.0\.0\.1:8092')
LOCAL_ANY = re.compile(r"https?://(?:127\.0\.0\.1|localhost)(?::\d+)?[^\s\"']*")
ROOM = re.compile(r"/api/rooms/([^/\s\"']+)/(upload|files)")


def app_code(repo):
    m = re.match(r"a0*(\d+)", os.path.basename(os.path.abspath(repo)).lower())
    return f"a{int(m.group(1)):03d}" if m else None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", default=".")
    ap.add_argument("--fix", action="store_true", help="sửa URL upload local sang share server")
    a = ap.parse_args()
    repo = os.path.abspath(a.repo)
    flows = sorted(glob.glob(os.path.join(repo, ".github", "workflows", "*.y*ml")))
    code = app_code(repo)
    problems, fixed, ok = [], [], []
    if not flows:
        print("Workflow CI: không có .github/workflows → bỏ qua")
        sys.exit(0)
    for f in flows:
        rel = os.path.relpath(f, repo)
        text = open(f, encoding="utf-8").read()
        if a.fix and LOCAL_UPLOAD.search(text):
            text = LOCAL_UPLOAD.sub(f'POST "{SHARE}', text)
            open(f, "w", encoding="utf-8").write(text)
            fixed.append(rel)
        for n, line in enumerate(text.splitlines(), 1):
            if line.lstrip().startswith("#"):
                continue
            for m in LOCAL_ANY.finditer(line):
                problems.append(f"{rel}:{n}: gọi địa chỉ máy local {m.group(0)} → runner CI không có server này")
        rooms = {}
        for m in ROOM.finditer(text):
            rooms.setdefault(m.group(2), set()).add(m.group(1))
        up, down = rooms.get("upload", set()), rooms.get("files", set())
        if up and down and up != down:
            problems.append(f"{rel}: room upload {sorted(up)} khác room tải {sorted(down)}")
        allrooms = up | down
        if code and allrooms and any(r.lower() != code and not r.lower().startswith(code) for r in allrooms):
            problems.append(f"{rel}: room {sorted(allrooms)} không khớp mã app {code} (workflow chép từ app khác?)")
        if (up or down) and not any(p.startswith(rel) for p in problems):
            ok.append(rel)
    print(f"Workflow CI ({len(flows)} file, app {code or '?'}):")
    for r in fixed:
        print(f"  ✎ đã sửa URL upload → {SHARE}: {r}")
    for r in ok:
        print(f"  ✓ {r}")
    for p in problems:
        print(f"  ✗ {p}")
    if problems and not a.fix and any("127.0.0.1:8092" in p for p in problems):
        print(f"  → chạy lại với --fix để đổi sang {SHARE}")
    sys.exit(2 if problems else 0)


if __name__ == "__main__":
    main()
