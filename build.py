#!/usr/bin/env python3
"""Builds one self-contained HTML page that browses a folder of source code.

    python3 build.py ROOT OUT.html

Reads only source files in four languages (C#, TypeScript, JavaScript, Rust) plus Markdown, and embeds them in the page.
The page loads nothing from the network. Folders that can hold language data or secrets are never read.
"""
import json, os, sys
from pathlib import Path

LANGUAGE_BY_EXTENSION = {
    ".cs": "cs", ".ts": "ts", ".tsx": "ts", ".js": "js", ".jsx": "js", ".mjs": "js", ".cjs": "js", ".rs": "rust", ".md": "text",
}
# Never walked into. Language data and corpora (this tool must not carry it), build output, and dependencies.
SKIPPED_FOLDERS = {
    ".git", "bin", "obj", "node_modules", "target", "dist", "build", ".vs", ".idea", ".next", ".venv", "__pycache__",
    "seeds", "data", "corpus", "corpora", "fixtures", "db",
}
SKIPPED_FILE_PARTS = (".env", "secret", "credential", ".key", ".pem", ".pfx")
LARGEST_FILE_BYTES = 300_000


def collect(root: Path):
    files, skipped = [], []
    for folder, names, filenames in os.walk(root):
        names[:] = sorted(n for n in names if n not in SKIPPED_FOLDERS)
        for filename in sorted(filenames):
            path = Path(folder) / filename
            language = LANGUAGE_BY_EXTENSION.get(path.suffix.lower())
            if language is None:
                continue
            if any(part in filename.lower() for part in SKIPPED_FILE_PARTS):
                skipped.append(f"{path.relative_to(root)} (name looks like a secret)")
                continue
            if path.stat().st_size > LARGEST_FILE_BYTES:
                skipped.append(f"{path.relative_to(root)} (over {LARGEST_FILE_BYTES // 1000} KB)")
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                skipped.append(f"{path.relative_to(root)} (not UTF-8)")
                continue
            files.append({"path": path.relative_to(root).as_posix(), "language": language, "text": text})
    return files, skipped


def render(root: Path):
    """The page as text, and the files and skipped notes it was made from."""
    files, skipped = collect(root)
    template = (Path(__file__).parent / "template.html").read_text(encoding="utf-8")
    payload = json.dumps({"root": root.name, "files": files}, ensure_ascii=False).replace("<", "\\u003c")
    return template.replace("/*__DATA__*/null", payload), files, skipped


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    root, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
    page, files, skipped = render(root)
    out.write_text(page, encoding="utf-8")
    counts = {}
    for f in files:
        counts[f["language"]] = counts.get(f["language"], 0) + 1
    print(f"{len(files)} files {counts} -> {out}")
    for line in skipped:
        print("  skipped:", line)


if __name__ == "__main__":
    main()
