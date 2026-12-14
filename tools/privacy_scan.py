# Dependency-free privacy & secret scanner for the WaxGraph repository.
# Fails (exit 1) when any private/sensitive pattern is found in files meant to be published.
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SKIP_DIRS = {".git", ".demo-out", ".tmp-demo-out", "__pycache__", ".pytest_cache", "build", "dist", ".venv", "*.egg-info"}
TEXT_EXT = {".py", ".md", ".html", ".json", ".toml", ".yml", ".yaml", ".txt", ".cfg", ".ini", ".js", ".css"}

PATTERNS = {
    "private IPv4": re.compile(r"\b(?:10\.\d{1,3}\.\d{1,3}\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3})\b"),
    "Windows user path": re.compile(r"[A-Za-z]:\\Users\\[^\s\"'<>|]+", re.I),
    "home dir path": re.compile(r"/home/[A-Za-z0-9._-]+/"),
    "Feishu/Lark open_id": re.compile(r"\bou_[0-9a-f]{24,}\b"),
    "Feishu app_token": re.compile(r"\b[A-Za-z0-9]{20,30}\b(?=.*(?:app_token|tbls|bitable))"),
    "bearer/API token": re.compile(r"(?i)\b(?:gho|ghp|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b|\bsk-[A-Za-z0-9]{20,}\b|\bAKIA[0-9A-Z]{16}\b"),
    "Hermes cron job id": re.compile(r"\b[0-9a-f]{12}(?=/)"),
    "personal repo topics": re.compile(r"588000|宝华|句容|南京早报|外包降薪|知识库/劳务|知识库/赛道|why-lx"),
    "old internal project alias": re.compile(r"kb-hive|kbhive|kb_graph\.db|kb_graph\.py|hive_sleep\.py|a2a-bridge"),
}

ALLOW = {
    # GitHub owner id is public by design (repository URL in pyproject / README)
    "pyproject.toml": ["61321001"],
    "README.md": ["61321001"],
    "README.zh-CN.md": ["61321001"],
}


def main() -> int:
    findings, scanned = [], 0
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.endswith(".egg-info")]
        for fn in filenames:
            ext = os.path.splitext(fn)[1].lower()
            if ext not in TEXT_EXT and fn not in {"LICENSE", ".gitignore"}:
                continue
            p = os.path.join(dirpath, fn)
            rel = os.path.relpath(p, ROOT).replace("\\", "/")
            try:
                txt = open(p, encoding="utf-8", errors="ignore").read()
            except OSError:
                continue
            scanned += 1
            for name, rx in PATTERNS.items():
                for m in rx.finditer(txt):
                    frag = m.group(0)
                    if rel == "tools/privacy_scan.py":
                        continue  # the scanner's own pattern list is the only legit place for these strings
                    if any(a in frag or a in rel for a in ALLOW.get(os.path.basename(rel), [])):
                        continue
                    findings.append((rel, name, frag[:80]))
    for f in findings[:80]:
        print(f"  {f[0]} :: [{f[1]}] {f[2]}")
    print(f"\nscanned {scanned} files; findings: {len(findings)}")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
