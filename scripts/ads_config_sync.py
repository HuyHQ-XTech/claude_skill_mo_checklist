#!/usr/bin/env python3
"""Đồng bộ ads_config local với bản đang chạy trên Firebase trước khi gửi QC (chỉ stdlib).

Gộp 3 phía:
  base   = ads_config của bản trước (nhánh version trước: tự dò, hoặc --base <ref>)
  local  = file trong repo, gồm cả thay đổi chưa commit = phần version này sửa
  remote = ads_config đang chạy trên Firebase
Kết quả = remote + thay đổi của version này. Phần remote đã đổi mà version này không đụng thì giữ theo remote,
để file gửi QC / MO up lên không đè mất thay đổi đang có trên Firebase.

  ads_config_sync.py --device                                   # remote = cache RC của app trên máy (adb, build debug)
  ads_config_sync.py --device emulator-5554 --package com.x.y
  ads_config_sync.py --remote ~/Downloads/remote_config.json    # file tải từ Firebase console, file cache RC,
                                                                # hoặc chính JSON của ads_config
  ads_config_sync.py --remote f.json --condition "app v1.3.0"   # template có condition: lấy giá trị của condition đó
  ads_config_sync.py ... --write                                # ghi kết quả vào file local
  ads_config_sync.py ... --out /path/ads_config.json            # ghi ra file khác, không đụng repo
  ads_config_sync.py --base origin/v1.2.9 ...                   # chỉ định bản trước
  ads_config_sync.py                                            # không có remote: chỉ in version này sửa gì

Mã thoát: 0 = gộp sạch; 2 = có xung đột hoặc mục cần hỏi user; 1 = lỗi.
"""
import argparse
import datetime
import glob
import json
import os
import re
import subprocess
import sys

MISSING = object()
ID_FIELDS = ("nameSpace", "placement", "key", "name", "id")
TEST_ID_PREFIX = "ca-app-pub-3940256099942544"
DEFAULT_FILE = "app/config/ads_config.json"


def git(repo, *args):
    try:
        r = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, timeout=30)
        return r.stdout if r.returncode == 0 else None
    except Exception:
        return None


def die(msg):
    print(f"❌ {msg}", file=sys.stderr)
    sys.exit(1)


# ---------- so sánh / gộp ----------

def canon(x):
    return "∅" if x is MISSING else json.dumps(x, sort_keys=True, ensure_ascii=False)


def eq(a, b):
    return canon(a) == canon(b)


def ident_field(*values):
    lists = [v for v in values if v is not MISSING]
    if not lists or not all(isinstance(v, list) for v in lists) or not any(lists):
        return None
    for f in ID_FIELDS:
        ok = True
        for lst in lists:
            keys = [x.get(f) if isinstance(x, dict) else None for x in lst]
            if any(k is None or isinstance(k, (dict, list)) for k in keys) or len(set(map(str, keys))) != len(keys):
                ok = False
                break
        if ok:
            return f
    return None


def keyed(lst, f):
    return {} if lst is MISSING else {str(x[f]): x for x in lst}


def seg_key(path, k):
    return path + [f".{k}"]


def seg_item(path, k):
    return path + [f"[{k}]"]


def fmt_path(path):
    return "".join(path).lstrip(".") or "(gốc)"


def short(v, n=90):
    if v is MISSING:
        return "∅"
    s = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
    return s if len(s) <= n else s[: n - 1] + "…"


def diff_paths(a, b, path, out):
    """Các khác biệt ở mức lá giữa a → b."""
    if eq(a, b):
        return
    if a is MISSING:
        out.append((fmt_path(path), "thêm", MISSING, b))
        return
    if b is MISSING:
        out.append((fmt_path(path), "bỏ", a, MISSING))
        return
    if isinstance(a, dict) and isinstance(b, dict):
        for k in list(a) + [k for k in b if k not in a]:
            diff_paths(a.get(k, MISSING), b.get(k, MISSING), seg_key(path, k), out)
        return
    f = ident_field(a, b)
    if f:
        A, B = keyed(a, f), keyed(b, f)
        for k in list(A) + [k for k in B if k not in A]:
            diff_paths(A.get(k, MISSING), B.get(k, MISSING), seg_item(path, k), out)
        ra, rb = [k for k in A if k in B], [k for k in B if k in A]
        if ra != rb:
            out.append((fmt_path(path), "đổi thứ tự", ra, rb))
        return
    out.append((fmt_path(path), "đổi", a, b))


class Merger:
    def __init__(self, prefer="ours"):
        self.prefer = prefer
        self.local, self.remote, self.conflicts, self.local_removed, self.remote_removed = [], [], [], [], []

    @staticmethod
    def removed_entities(changes):
        # Phần tử của list có khoá (placement, nameSpace, unit…) bị bỏ hẳn.
        return [p for p, k, _, _ in changes if k == "bỏ" and p.endswith("]")]

    def merge(self, b, o, t, path):
        if eq(o, b):
            changes = []
            diff_paths(b, t, path, changes)
            self.remote += changes
            self.remote_removed += self.removed_entities(changes)
            return t
        if eq(t, b):
            changes = []
            diff_paths(b, o, path, changes)
            self.local += changes
            self.local_removed += self.removed_entities(changes)
            return o
        if eq(o, t):
            diff_paths(b, o, path, self.local)
            return o
        if MISSING not in (o, t):
            if isinstance(o, dict) and isinstance(t, dict) and (b is MISSING or isinstance(b, dict)):
                return self.merge_dict({} if b is MISSING else b, o, t, path)
            f = ident_field(b, o, t)
            if f:
                return self.merge_keyed(b, o, t, path, f)
        chosen = o if self.prefer == "ours" else t
        self.conflicts.append((fmt_path(path), b, o, t))
        return chosen

    def merge_dict(self, b, o, t, path):
        order = list(t) + [k for k in o if k not in t]
        out = {}
        for k in order:
            v = self.merge(b.get(k, MISSING), o.get(k, MISSING), t.get(k, MISSING), seg_key(path, k))
            if v is not MISSING:
                out[k] = v
        return out

    def merge_keyed(self, b, o, t, path, f):
        B, O, T = keyed(b, f), keyed(o, f), keyed(t, f)
        result = {}
        for k in list(T) + [k for k in O if k not in T] + [k for k in B if k not in T and k not in O]:
            v = self.merge(B.get(k, MISSING), O.get(k, MISSING), T.get(k, MISSING), seg_item(path, k))
            if v is not MISSING:
                result[k] = v
        bs, os_, ts = list(B), list(O), list(T)

        def rel(seq, other):
            return [k for k in seq if k in other]

        o_re = rel(os_, bs) != rel(bs, os_)
        t_re = rel(ts, bs) != rel(bs, ts)
        if o_re and t_re and rel(os_, ts) != rel(ts, os_):
            self.conflicts.append((fmt_path(path) + " (thứ tự)", rel(bs, os_), rel(os_, ts), rel(ts, os_)))
            primary = os_ if self.prefer == "ours" else ts
        elif o_re:
            primary = os_
        else:
            primary = ts
        other = ts if primary is os_ else os_
        order = [k for k in primary if k in result]
        # Phần tử chỉ bên kia có: đặt trước phần tử đứng sau nó ở bên kia; đứng cuối bên kia thì nối cuối
        # (unit thêm cuối waterfall vẫn ở cuối).
        for i, k in enumerate(other):
            if k in result and k not in order:
                nxt = next((p for p in other[i + 1:] if p in order), None)
                if nxt is None:
                    order.append(k)
                else:
                    order.insert(order.index(nxt), k)
        order += [k for k in result if k not in order]
        return [result[k] for k in order]


# ---------- đọc các phía ----------

def version_tuple(s):
    return tuple(int(x) for x in s.split("."))


def pick_base(repo):
    branch = (git(repo, "branch", "--show-current") or "").strip()
    m = re.search(r"(\d+(?:\.\d+)+)", branch)
    refs = (git(repo, "for-each-ref", "--format=%(refname:short)", "refs/heads", "refs/remotes") or "").split()
    if m:
        cur = version_tuple(m.group(1))
        cands = {}
        for r in refs:
            mm = re.fullmatch(r"(?:origin/)?(?:release/)?v?(\d+(?:\.\d+)+)", r)
            if mm and version_tuple(mm.group(1)) < cur:
                v = version_tuple(mm.group(1))
                if v not in cands or r.startswith("origin/"):
                    cands[v] = r
        if cands:
            v = max(cands)
            return cands[v], f"nhánh version liền trước {'.'.join(map(str, v))} (nhánh hiện tại {branch})"
    for d in ("origin/main", "origin/master", "main", "master"):
        if d in refs:
            mb = (git(repo, "merge-base", "HEAD", d) or "").strip()
            if mb:
                return mb[:10], f"merge-base với {d} (nhánh hiện tại '{branch}' không có số version)"
    die("không tự dò được bản trước: chạy lại với --base <ref>")


def detect_indent(text):
    m = re.search(r"\n( +)\"", text)
    return len(m.group(1)) if m else 2


def dump(obj, indent, nl):
    return json.dumps(obj, indent=indent, ensure_ascii=False) + ("\n" if nl else "")


# ---------- ghi giữ format: chỉ viết lại phần đổi, phần khác giữ nguyên từng ký tự ----------

_DEC = json.JSONDecoder()
_WS = " \t\r\n"


def _skip(t, i):
    while i < len(t) and t[i] in _WS:
        i += 1
    return i


def _members(t, i):
    """t[i] == '{' → [(key, key_start, value_start, value_end)], vị trí sau '}'."""
    out, j = [], _skip(t, i + 1)
    if t[j] == "}":
        return out, j + 1
    while True:
        ks = j
        key, j = _DEC.raw_decode(t, j)
        j = _skip(t, j)
        j = _skip(t, j + 1)  # qua ':'
        vs, ve = j, _DEC.raw_decode(t, j)[1]
        out.append((key, ks, vs, ve))
        j = _skip(t, ve)
        if t[j] == ",":
            j = _skip(t, j + 1)
            continue
        return out, j + 1


def _items(t, i):
    """t[i] == '[' → [(start, end)], vị trí sau ']'."""
    out, j = [], _skip(t, i + 1)
    if t[j] == "]":
        return out, j + 1
    while True:
        ve = _DEC.raw_decode(t, j)[1]
        out.append((j, ve))
        j = _skip(t, ve)
        if t[j] == ",":
            j = _skip(t, j + 1)
            continue
        return out, j + 1


def _col(t, i):
    return i - (t.rfind("\n", 0, i) + 1)


def _dump_at(v, col, step):
    s = json.dumps(v, indent=step, ensure_ascii=False)
    return s.replace("\n", "\n" + " " * col)


def _join(parts, seps, fallback):
    """parts = [(vị trí gốc hoặc None, text)]. Sau mỗi phần dùng đúng khoảng cách gốc đi sau nó (giữ dòng trống
    giữa các nhóm); phần mới hoặc phần vốn đứng cuối thì dùng khoảng cách hay gặp nhất."""
    common = max(set(seps), key=seps.count) if seps else fallback
    out = []
    for n, (i, txt) in enumerate(parts):
        out.append(txt)
        if n < len(parts) - 1:
            out.append(seps[i] if i is not None and i < len(seps) else common)
    return "".join(out)


def _new_item(t, its, v, step):
    """Phần tử mới của list: các phần tử cũ viết 1 dòng thì viết 1 dòng cùng kiểu, không thì xuống dòng chuẩn."""
    if isinstance(v, dict) and all("\n" not in t[a:b] for a, b in its):
        flat = json.dumps(v, ensure_ascii=False, separators=(", ", ": "))
        return "{ " + flat[1:-1] + " }" if t[its[0][0]:its[0][0] + 2] == "{ " else flat
    return _dump_at(v, _col(t, its[0][0]), step)


def _render(t, s, e, old, new, step):
    if eq(old, new):
        return t[s:e]
    if t[s] == "{" and isinstance(old, dict) and isinstance(new, dict):
        mem, _ = _members(t, s)
        if not mem:
            return _dump_at(new, _col(t, s), step)
        seps = [t[mem[i][3]:mem[i + 1][1]] for i in range(len(mem) - 1)]
        by = {m[0]: (i, m) for i, m in enumerate(mem)}
        parts = []
        for k, v in new.items():
            if k in by:
                i, (_, ks, vs, ve) = by[k]
                parts.append((i, t[ks:vs] + _render(t, vs, ve, old[k], v, step)))
            else:
                parts.append((None, json.dumps(k, ensure_ascii=False) + ": " + _dump_at(v, _col(t, mem[0][1]), step)))
        body = _join(parts, seps, "," + t[s + 1:mem[0][1]])
        return "{" + t[s + 1:mem[0][1]] + body + t[mem[-1][3]:e - 1] + "}"
    if t[s] == "[" and isinstance(old, list) and isinstance(new, list):
        its, _ = _items(t, s)
        if not its:
            return _dump_at(new, _col(t, s), step)
        seps = [t[its[i][1]:its[i + 1][0]] for i in range(len(its) - 1)]
        f = ident_field(old, new)
        parts = []
        if f:
            by = {str(o[f]): (i, span, o) for i, (span, o) in enumerate(zip(its, old))}
            for v in new:
                if str(v[f]) in by:
                    i, (a, b), o = by[str(v[f])]
                    parts.append((i, _render(t, a, b, o, v, step)))
                else:
                    parts.append((None, _new_item(t, its, v, step)))
        elif len(old) == len(new):
            parts = [(i, _render(t, a, b, o, v, step)) for i, ((a, b), o, v) in enumerate(zip(its, old, new))]
        else:
            return _dump_at(new, _col(t, s), step)
        body = _join(parts, seps, "," + t[s + 1:its[0][0]])
        return "[" + t[s + 1:its[0][0]] + body + t[its[-1][1]:e - 1] + "]"
    return _dump_at(new, _col(t, s), step)


def write_preserving(text, old, new, step):
    """Văn bản mới giữ nguyên format phần không đổi; None nếu không dựng được đúng."""
    try:
        s = _skip(text, 0)
        e = _DEC.raw_decode(text, s)[1]
        out = text[:s] + _render(text, s, e, old, new, step) + text[e:]
        return out if eq(json.loads(out), new) else None
    except Exception:
        return None


def parse_ads_json(raw, where):
    try:
        v = json.loads(raw)
        if isinstance(v, str):
            v = json.loads(v)
        return v
    except Exception as e:
        die(f"{where}: không đọc được JSON ({e})")


def from_remote_file(path, condition):
    raw = open(os.path.expanduser(path), encoding="utf-8").read()
    d = parse_ads_json(raw, path)
    info = {"source": f"file {path}"}
    if isinstance(d, dict) and ("parameters" in d or "parameterGroups" in d):
        params = dict(d.get("parameters") or {})
        for g in (d.get("parameterGroups") or {}).values():
            params.update(g.get("parameters") or {})
        p = params.get("ads_config")
        if not p:
            die(f"{path}: template Firebase không có parameter ads_config")
        conds = list((p.get("conditionalValues") or {}).keys())
        expr = {c["name"]: c.get("expression", "") for c in d.get("conditions") or [] if c.get("name") in conds}
        info.update(kind="template Firebase console", version=(d.get("version") or {}).get("versionNumber"),
                    conditions=[f"{c}: {expr.get(c, '?')}" for c in conds])
        if condition:
            if condition not in (p.get("conditionalValues") or {}):
                die(f"không có condition '{condition}' trên ads_config. Có: {', '.join(conds) or '(không có)'}")
            val, info["value_of"] = p["conditionalValues"][condition], f"condition '{condition}'"
        else:
            val, info["value_of"] = p.get("defaultValue") or {}, "giá trị mặc định (default)"
        if val.get("useInAppDefault"):
            die(f"ads_config ({info['value_of']}) đang để 'use in-app default' trên Firebase: app dùng file bundled")
        return parse_ads_json(val.get("value", ""), "ads_config trong template"), info
    if isinstance(d, dict) and "configs_key" in d:
        return remote_from_frc(d, info), info
    if isinstance(d, dict) and ("nameSpaces" in d or "placements" in d):
        info["kind"] = "JSON ads_config"
        return d, info
    die(f"{path}: không nhận ra định dạng (cần template Firebase, file frc_*_firebase_activate.json, hoặc JSON ads_config)")


def remote_from_frc(d, info):
    c = d.get("configs_key") or {}
    if "ads_config" not in c:
        die("cache RC không có ads_config (Firebase chưa có key này, hoặc app chưa fetch)")
    ft = d.get("fetch_time_key")
    info.update(kind="cache RC của app (frc_*_firebase_activate.json)", version=d.get("template_version_number_key"),
                fetched=datetime.datetime.fromtimestamp(ft / 1000).strftime("%Y-%m-%d %H:%M") if ft else None)
    return parse_ads_json(c["ads_config"], "ads_config trong cache RC")


def app_ids(repo):
    ids = []
    for g in glob.glob(os.path.join(repo, "app", "build.gradle*")):
        t = open(g, encoding="utf-8", errors="ignore").read()
        ids += re.findall(r"applicationId\s*=?\s*\"([^\"]+)\"", t)
    return list(dict.fromkeys(ids))


def adb(serial, *args, timeout=30):
    cmd = ["adb"] + (["-s", serial] if serial else []) + list(args)
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=timeout)
        return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")
    except Exception as e:
        return 1, "", str(e)


def from_device(repo, serial, package):
    code, out, _ = adb(None, "devices")
    serials = [l.split()[0] for l in out.splitlines()[1:] if l.strip().endswith("device")]
    if serial:
        serials = [serial]
    if not serials:
        die("không có máy nào qua adb")
    pkgs = [package] if package else app_ids(repo)
    if not pkgs:
        die("không đọc được applicationId: chạy lại với --package")
    tried = []
    for s in serials:
        _, listed, _ = adb(s, "shell", "pm", "list", "packages")
        installed = [l.replace("package:", "").strip() for l in listed.splitlines()]
        for base in pkgs:
            for pkg in [p for p in installed if p == base or p.startswith(base + ".")]:
                code, names, err = adb(s, "exec-out", "run-as", pkg, "ls", "files")
                files = [n for n in names.split() if n.endswith("_firebase_activate.json") and n.startswith("frc_")]
                tried.append(f"{s}/{pkg}: " + ("run-as lỗi (build không debuggable?)" if code else
                                                f"{len(files)} file cache RC"))
                for fn in files:
                    code, raw, _ = adb(s, "exec-out", "run-as", pkg, "cat", f"files/{fn}")
                    try:
                        d = json.loads(raw)
                    except Exception:
                        continue
                    if "ads_config" not in (d.get("configs_key") or {}):
                        continue
                    info = {"source": f"máy {s}, app {pkg}"}
                    remote = remote_from_frc(d, info)
                    _, dump_, _ = adb(s, "shell", "dumpsys", "package", pkg)
                    vn = re.search(r"versionName=(\S+)", dump_)
                    info["app_version"] = vn.group(1) if vn else None
                    return remote, info
    die("không đọc được cache RC trên máy: " + ("; ".join(tried) or f"không thấy app {', '.join(pkgs)} trên máy"))


# ---------- kiểm tra kết quả ----------

def code_placements(repo):
    found = {}
    for root, dirs, names in os.walk(os.path.join(repo, "app", "src")):
        dirs[:] = [d for d in dirs if d not in ("build", "test", "androidTest")]
        for n in names:
            if n.endswith((".kt", ".java")):
                p = os.path.join(root, n)
                for m in re.finditer(r"AdGroupUnit\.of\(\s*\"([^\"]+)\"", open(p, encoding="utf-8", errors="ignore").read()):
                    found.setdefault(m.group(1), os.path.relpath(p, repo))
    return found


def validate(cfg, used):
    warns = []
    if not isinstance(cfg, dict):
        return ["ads_config sau gộp không phải object JSON"]
    ns = {n.get("nameSpace"): n for n in cfg.get("nameSpaces") or [] if isinstance(n, dict)}
    pl = {p.get("placement"): p for p in cfg.get("placements") or [] if isinstance(p, dict)}
    for name, p in pl.items():
        if p.get("nameSpace") not in ns:
            warns.append(f"placement {name} trỏ tới nameSpace {p.get('nameSpace')} không có → vị trí đó tắt im lặng")
    ids = {}
    for name, n in ns.items():
        units = n.get("adunits") or []
        if n.get("isEnable", True) and not units:
            warns.append(f"nameSpace {name} đang bật nhưng không có adunit")
        for u in units:
            uid = str(u.get("id", ""))
            if n.get("isEnable", True) and uid.startswith(TEST_ID_PREFIX):
                warns.append(f"nameSpace {name}: unit {u.get('name')} còn ID test của Google")
            if uid:
                ids.setdefault(uid, set()).add(u.get("name"))
    for uid, names in ids.items():
        if len(names) > 1:
            warns.append(f"1 ID dùng cho nhiều unit khác tên: {', '.join(sorted(map(str, names)))} ({uid})")
    for name, f in sorted(used.items()):
        if name not in pl:
            warns.append(f"code gọi placement {name} ({f}) nhưng ads_config sau gộp không có → vị trí đó tắt im lặng")
    return warns


# ---------- main ----------

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", default=".")
    ap.add_argument("--file", help=f"đường dẫn ads_config trong repo (mặc định {DEFAULT_FILE})")
    ap.add_argument("--base", help="ref của bản trước (mặc định: tự dò nhánh version liền trước)")
    src = ap.add_mutually_exclusive_group()
    src.add_argument("--remote", help="file remote: template Firebase console / frc_*_firebase_activate.json / JSON ads_config")
    src.add_argument("--device", nargs="?", const="", help="đọc cache RC của app trên máy qua adb (tuỳ chọn serial)")
    ap.add_argument("--package", help="applicationId trên máy (mặc định đọc từ app/build.gradle*)")
    ap.add_argument("--condition", help="tên condition của ads_config trong template Firebase")
    ap.add_argument("--prefer", choices=("ours", "theirs"), default="ours",
                    help="khi xung đột lấy bên nào (mặc định ours = thay đổi của version này)")
    ap.add_argument("--write", action="store_true", help="ghi kết quả gộp vào file local")
    ap.add_argument("--allow-reformat", action="store_true", help="cho phép --write đổi format file (indent chuẩn)")
    ap.add_argument("--out", help="ghi kết quả gộp ra file này (không đụng repo)")
    ap.add_argument("--json", action="store_true", help="in kết quả dạng JSON")
    a = ap.parse_args()

    repo = os.path.abspath(a.repo)
    rel = a.file or DEFAULT_FILE
    path = os.path.join(repo, rel)
    if not os.path.isfile(path):
        hits = [p for p in glob.glob(os.path.join(repo, "**", "ads_config.json"), recursive=True) if "/build/" not in p]
        if len(hits) != 1:
            die(f"không thấy {rel}; dùng --file (tìm thấy: {', '.join(os.path.relpath(h, repo) for h in hits) or 'không có'})")
        path, rel = hits[0], os.path.relpath(hits[0], repo)
    text = open(path, encoding="utf-8").read()
    ours = parse_ads_json(text, rel)

    if a.base:
        base_ref, base_how = a.base, "chỉ định bằng --base"
    else:
        base_ref, base_how = pick_base(repo)
    base_raw = git(repo, "show", f"{base_ref}:{rel}")
    base = parse_ads_json(base_raw, f"{base_ref}:{rel}") if base_raw is not None else {}
    commits = (git(repo, "log", "--oneline", "--no-merges", f"{base_ref}..HEAD", "--", rel) or "").strip().splitlines()
    dirty = bool((git(repo, "status", "--porcelain", "--", rel) or "").strip())

    local_changes = []
    diff_paths(base, ours, [], local_changes)

    remote, rinfo = None, None
    if a.remote:
        remote, rinfo = from_remote_file(a.remote, a.condition)
    elif a.device is not None:
        remote, rinfo = from_device(repo, a.device or None, a.package)

    rep = {"file": rel, "base": base_ref, "base_how": base_how, "commits": commits, "uncommitted": dirty,
           "version_changes": [(p, k, short(x), short(y)) for p, k, x, y in local_changes], "remote": rinfo}

    exit_code = 0
    merged = None
    if remote is not None:
        m = Merger(a.prefer)
        merged = m.merge(base, ours, remote, [])
        to_upload = []
        diff_paths(remote, merged, [], to_upload)
        used = code_placements(repo)
        warns = validate(merged, used)
        bm = re.search(r"(\d+(?:\.\d+)+)", (git(repo, "branch", "--show-current") or ""))
        av = rinfo.get("app_version")
        if bm and av and not re.match(re.escape(bm.group(1)) + r"\b", av.lstrip("v")):
            warns.insert(0, f"app trên máy là {av}, version đang chuẩn bị là {bm.group(1)}: Firebase chia ads_config theo "
                            f"condition version thì máy đang đọc giá trị của {av} → cài build {bm.group(1)} (debug) rồi đọc "
                            f"lại, hoặc dùng template tải từ Firebase console + --condition")
            exit_code = 2
        removed_in_code = [p for p in m.remote_removed
                           if p.startswith("placements[") and p[len("placements["):-1] in used]
        rep.update(
            remote_kept=[(p, k, short(x), short(y)) for p, k, x, y in m.remote],
            conflicts=[(p, short(b), short(o), short(t)) for p, b, o, t in m.conflicts],
            local_removed=m.local_removed, remote_removed=m.remote_removed, remote_removed_used=removed_in_code,
            warnings=warns, upload_changes=[(p, k, short(x), short(y)) for p, k, x, y in to_upload],
            local_after_equals_current=eq(merged, ours))
        if m.conflicts or m.local_removed or removed_in_code:
            exit_code = 2

        indent, nl = detect_indent(text), text.endswith("\n")
        # Giữ format của file: phần không đổi giữ nguyên từng ký tự, chỉ viết lại phần đổi.
        new_text = write_preserving(text, ours, merged, indent)
        rep["format_preserved"] = new_text is not None
        if new_text is None and a.allow_reformat:
            new_text = dump(merged, indent, nl)
        if a.out:
            with open(os.path.expanduser(a.out), "w", encoding="utf-8") as f:
                f.write(new_text if new_text is not None else dump(merged, indent, nl))
            rep["out"] = a.out
        if a.write:
            if eq(merged, ours):
                rep["written"] = "không cần ghi: file local đã khớp kết quả gộp"
            elif new_text is None:
                rep["written"] = ("CHƯA GHI: không giữ được format của file khi ghi; ghi lại sẽ đổi format cả file → hỏi "
                                  "user rồi chạy thêm --allow-reformat, hoặc dùng --out")
                exit_code = 2
            else:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(new_text)
                rep["written"] = f"đã ghi {rel}"

    if a.json:
        print(json.dumps(rep, ensure_ascii=False, indent=1))
        sys.exit(exit_code)

    print(f"ads_config: {rel}")
    print(f"Bản trước: {base_ref} ({base_how})")
    if commits:
        print(f"Commit sửa file từ bản trước: {len(commits)}")
        for c in commits[:10]:
            print(f"  {c}")
    if dirty:
        print("  + thay đổi chưa commit")
    print(f"\n1. Version này sửa ads_config ({len(local_changes)} chỗ so với {base_ref}):")
    if not local_changes:
        print("   không sửa gì → không cần gửi lại ads_config cho QC")
    for p, k, x, y in local_changes[:60]:
        print(f"   - {p}: {k}" + ("" if k in ("thêm", "bỏ") else f" {short(x, 60)} → {short(y, 60)}"))
    if remote is None:
        print("\n(chưa có remote: thêm --device hoặc --remote <file> để gộp với bản trên Firebase)")
        sys.exit(exit_code)

    ri = rinfo
    print(f"\nRemote: {ri.get('kind')} · {ri.get('source')}"
          + (f" · template v{ri['version']}" if ri.get("version") else "")
          + (f" · fetch {ri['fetched']}" if ri.get("fetched") else "")
          + (f" · app trên máy {ri['app_version']}" if ri.get("app_version") else "")
          + (f" · lấy {ri['value_of']}" if ri.get("value_of") else ""))
    if ri.get("conditions"):
        print("   ads_config có condition: " + "; ".join(ri["conditions"]))
    print(f"\n2. Remote đã đổi mà version này không đụng → giữ theo remote ({len(rep['remote_kept'])}):")
    for p, k, x, y in rep["remote_kept"][:60]:
        print(f"   - {p}: {k}" + ("" if k in ("thêm", "bỏ") else f" {x} → {y}"))
    print(f"\n3. Xung đột: cả 2 bên sửa khác nhau → đang lấy {'local' if a.prefer == 'ours' else 'remote'}, "
          f"CẦN HỎI USER ({len(rep['conflicts'])}):")
    for p, b, o, t in rep["conflicts"]:
        print(f"   - {p}: bản trước {b} | local {o} | remote {t}")
    review = []
    for p in rep["local_removed"]:
        review.append(f"version này bỏ {p}; remote vẫn có. Bản cũ còn đọc chung giá trị RC này (không chia condition "
                      f"theo version) thì phải giữ → hỏi user")
    for p in rep["remote_removed_used"]:
        review.append(f"remote đã bỏ {p} (đang giữ theo remote) nhưng code vẫn gọi placement này → hỏi user")
    print(f"\n4. Cần xem ({len(review) + len(rep['warnings'])}):")
    for r in review + rep["warnings"]:
        print(f"   - {r}")
    print(f"\nKết quả gộp khác remote {len(rep['upload_changes'])} chỗ (= phần MO cần up lên Firebase):")
    for p, k, x, y in rep["upload_changes"][:60]:
        print(f"   - {p}: {k}" + ("" if k in ("thêm", "bỏ") else f" {x} → {y}"))
    print("\nFile local " + ("đã khớp kết quả gộp." if rep["local_after_equals_current"] else
                             "KHÁC kết quả gộp (cần ghi để up to date)."))
    if not rep["format_preserved"]:
        print("Lưu ý: không giữ được format của file khi ghi; --write cần thêm --allow-reformat (đổi format cả file).")
    if rep.get("written"):
        print(rep["written"])
    if rep.get("out"):
        print(f"Đã ghi kết quả ra {rep['out']}")
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
