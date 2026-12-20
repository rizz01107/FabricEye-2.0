"""Reproducible dataset acquisition.

Clones each included source's mirror repository (shallow) at the pinned
commit into datasets/raw/<source_id>/repo, then copies only the dataset
subdirectory into datasets/extracted/<source_id>. Records what was obtained
in datasets/metadata/acquisition.json.

    python -m training.dataset_downloader
"""
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "datasets" / "raw"
EXTRACTED = ROOT / "datasets" / "extracted"
META = ROOT / "datasets" / "metadata"
IMG_EXT = {".jpg", ".jpeg", ".png", ".bmp"}


def _run(cmd, **kw):
    return subprocess.run(cmd, check=True, capture_output=True, text=True, **kw)


def clone(repo: str, commit: str, dest: Path) -> str:
    env = {"GIT_TERMINAL_PROMPT": "0", "GIT_LFS_SKIP_SMUDGE": "1", "PATH": "/usr/bin:/bin:/usr/local/bin"}
    import os
    env = {**os.environ, **env}
    if not (dest / ".git").exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        _run(["git", "clone", "-q", "--depth", "1", repo, str(dest)], env=env, timeout=900)
    head = _run(["git", "-C", str(dest), "rev-parse", "HEAD"]).stdout.strip()
    if commit and head != commit:
        # Try to fetch the pinned commit for reproducibility.
        try:
            _run(["git", "-C", str(dest), "fetch", "-q", "--depth", "1", "origin", commit], env=env, timeout=900)
            _run(["git", "-C", str(dest), "checkout", "-q", commit])
            head = commit
        except subprocess.CalledProcessError:
            print(f"  warning: pinned commit {commit} unavailable, using {head}")
    return head


def is_real_image(p: Path) -> bool:
    with open(p, "rb") as f:
        sig = f.read(8)
    return sig[:2] == b"\xff\xd8" or sig[:8] == b"\x89PNG\r\n\x1a\n" or sig[:2] == b"BM"


def acquire(manifest_path: Path = ROOT / "training" / "sources.json") -> dict:
    manifest = json.loads(manifest_path.read_text())
    META.mkdir(parents=True, exist_ok=True)
    report = {"run_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "sources": []}
    for src in manifest["sources"]:
        entry = {k: src.get(k) for k in ("id", "name", "original_url", "mirror_repo", "license", "include")}
        if not src.get("include"):
            entry["status"] = "excluded"
            entry["reason"] = src.get("excluded_reason")
            report["sources"].append(entry)
            continue
        print(f"[{src['id']}] cloning {src['mirror_repo']}")
        repo_dir = RAW / src["mirror_repo"].rstrip("/").split("github.com/")[1].replace("/", "_").removesuffix(".git")
        try:
            head = clone(src["mirror_repo"], src.get("mirror_commit"), repo_dir)
        except Exception as e:  # network failure is reported, not hidden
            entry["status"] = "failed"
            entry["error"] = str(e)
            report["sources"].append(entry)
            continue
        out = EXTRACTED / src["id"]
        if out.exists():
            shutil.rmtree(out)
        shutil.copytree(repo_dir / src["subdir"], out)
        imgs = [p for p in out.rglob("*") if p.suffix.lower() in IMG_EXT]
        real = sum(is_real_image(p) for p in imgs)
        entry.update(status="ok", commit=head, subdir=src["subdir"], files_images=len(imgs),
                     real_images=real, lfs_pointers_or_invalid=len(imgs) - real)
        print(f"  {real}/{len(imgs)} real images")
        report["sources"].append(entry)
    (META / "acquisition.json").write_text(json.dumps(report, indent=2))
    return report


if __name__ == "__main__":
    r = acquire()
    sys.exit(0 if all(s["status"] in ("ok", "excluded") for s in r["sources"]) else 1)
