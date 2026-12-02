#!/usr/bin/env python3
"""Xác định version hiện tại, bản trước (base) và phạm vi thay đổi của version; dò Review Kit (chỉ đọc, stdlib).

Dùng chung cho `/mo-checklist qc-docs` và `/mo-checklist review` (review version hiện tại).

  version_base.py                 # repo = thư mục hiện tại
  version_base.py --repo <dir> --json

Bản trước = nhánh version liền trước (origin/vX.Y.Z hoặc vX.Y.Z, ưu tiên origin), so theo số version của nhánh hiện
tại. Nhánh không có số version thì lấy merge-base với nhánh mặc định.
"""
import argparse
import glob
import json
import os
import re
import subprocess

KIT_DIR_HINT = "Review Kit"


def git(repo, *args):
    try:
        r = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, timeout=30)
        return r.stdout if r.returncode == 0 else None
    except Exception:
        return None


def version_tuple(s):
    return tuple(int(x) for x in s.split("."))


def pick_base(repo):
    """(ref, giải thích) hoặc (None, lý do)."""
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
    return None, "không tự dò được bản trước: hỏi user nhánh base"


def default_branch(repo):
    head = (git(repo, "symbolic-ref", "--short", "refs/remotes/origin/HEAD") or "").strip()
    if head:
        return head
    for d in ("origin/main", "origin/master"):
        if git(repo, "rev-parse", "--verify", "--quiet", d) is not None:
            return d
    return None


def find_self_review(repo):
    """Đường dẫn skill self-review của Review Kit nếu đã cài."""
    cands = [os.path.join(repo, ".claude", "skills", "self-review"),
             os.path.join(os.path.dirname(repo), ".claude", "skills", "self-review"),
             os.path.expanduser("~/.claude/skills/self-review")]
    return next((c for c in cands if os.path.isfile(os.path.join(c, "SKILL.md"))), None)


def find_kit(skill_root):
    """Thư mục Review Kit (chưa cài) để review theo checklist tay: local.json → tìm nông ở Documents / Downloads / Desktop."""
    try:
        p = json.load(open(os.path.join(skill_root, "local.json"), encoding="utf-8")).get("review_kit")
        if p and os.path.isfile(os.path.join(os.path.expanduser(p), "CHECKLIST-TU-REVIEW.md")):
            return os.path.expanduser(p)
    except Exception:
        pass
    for root in ("~/Documents", "~/Downloads", "~/Desktop"):
        for d in sorted(glob.glob(os.path.join(os.path.expanduser(root), "*", "")) +
                        glob.glob(os.path.join(os.path.expanduser(root), "*", "*", ""))):
            if KIT_DIR_HINT.lower() in os.path.basename(d.rstrip("/")).lower() \
                    and os.path.isfile(os.path.join(d, "CHECKLIST-TU-REVIEW.md")):
                return d.rstrip("/")
    return None


def app_agent(repo, kit, self_review):
    """File agent review theo app: bản đã cài (<thư mục chứa repo>/.claude/agents) → bản trong thư mục kit.
    Không có agent riêng thì review-demo.md (đổi tên app / package / thư mục khi dùng)."""
    name = os.path.basename(repo).lower()
    keys = []
    m = re.match(r"a0*(\d+)", name)
    if m:
        keys.append(f"review-a{int(m.group(1)):03d}.md")
    keys += [f"review-{k}.md" for k in ("gpslocation", "ai-photo-video") if k.replace("-", "") in name.replace("-", "")]
    dirs = [os.path.join(os.path.dirname(repo), ".claude", "agents")]
    if kit:
        dirs.append(os.path.join(kit, "claude", "agents"))
    for k in keys:
        for d in dirs:
            if os.path.isfile(os.path.join(d, k)):
                return os.path.join(d, k), True
    for d in dirs:
        if os.path.isfile(os.path.join(d, "review-demo.md")):
            return os.path.join(d, "review-demo.md"), False
    return None, False


def info(repo):
    repo = os.path.abspath(repo)
    branch = (git(repo, "branch", "--show-current") or "").strip()
    base, how = pick_base(repo)
    out = {"repo": repo, "branch": branch, "base": base, "base_how": how}
    if base:
        out["commits"] = len((git(repo, "log", "--oneline", "--no-merges", f"{base}..HEAD") or "").splitlines())
        out["files"] = len((git(repo, "diff", "--name-only", f"{base}...HEAD") or "").splitlines())
        d = default_branch(repo)
        if d and re.search(r"\d+\.\d+", base):
            merged = subprocess.run(["git", "-C", repo, "merge-base", "--is-ancestor", base, d]).returncode == 0
            out["base_merged_into"] = {"branch": d, "merged": merged}
    out["uncommitted"] = len([l for l in (git(repo, "status", "--porcelain") or "").splitlines() if l.strip()])
    base_name = re.sub(r"^origin/", "", base) if base and re.search(r"\d+\.\d+", base) else None
    sr = find_self_review(repo)
    out["self_review"] = sr
    out["self_review_cmd"] = f"/self-review base {base_name}" if base_name else "/self-review"
    kit = None if sr else find_kit(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    out["review_kit"] = kit
    out["review_mode"] = "installed" if sr else ("kit-folder" if kit else None)
    agent, own = app_agent(repo, kit, sr)
    out["app_agent"], out["app_agent_own"] = agent, own
    out["pool"] = os.path.dirname(repo)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", default=".")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    r = info(a.repo)
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
        return
    print(f"Repo: {r['repo']} · nhánh {r['branch'] or '(detached)'}")
    print(f"Bản trước: {r['base'] or '?'} ({r['base_how']})")
    if r.get("base_merged_into"):
        m = r["base_merged_into"]
        print(f"  {r['base']} {'đã' if m['merged'] else 'CHƯA'} merge vào {m['branch']}"
              + ("" if m["merged"] else " → nhánh stacked: chỉ review phần mới so với bản trước"))
    if r["base"]:
        print(f"Phạm vi: {r['commits']} commit, {r['files']} file ({r['base']}...HEAD) + {r['uncommitted']} file chưa commit")
    if r["self_review"]:
        print(f"Review Kit: đã cài ({r['self_review']}) → gọi {r['self_review_cmd']}")
    elif r["review_kit"]:
        print(f"Review Kit: chưa cài; chạy self-review thẳng từ thư mục kit {r['review_kit']}")
    else:
        print("Review Kit: chưa cài, không thấy thư mục kit → hỏi user đường dẫn kit (zip của lead)")
    if r["app_agent"]:
        print(f"Agent review của app: {r['app_agent']}" + ("" if r["app_agent_own"] else
                                                          " (app chưa có agent riêng: dùng làm khuôn, đổi tên app / package / thư mục)"))


if __name__ == "__main__":
    main()
