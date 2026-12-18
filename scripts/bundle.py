"""Pack source modules so the build host and runtime can use different Python versions."""

import sys
import zipfile
from pathlib import Path

stdlib, resources = map(Path, sys.argv[1:])
root = Path(__file__).resolve().parents[1]
packages = {
    "encodings",
    "collections",
    "concurrent",
    "re",
    "json",
    "sqlite3",
    "urllib",
    "importlib",
    "compression",
    "logging",
    "email",
    "pathlib",
    "tomllib",
    "zoneinfo",
}
exclude = {
    "turtle",
    "antigravity",
    "webbrowser",
    "ftplib",
    "socketserver",
    "ssl",
    "smtplib",
    "imaplib",
    "poplib",
    "pdb",
    "pydoc",
    "this",
}

with zipfile.ZipFile(resources / "runtime.zip", "w", zipfile.ZIP_DEFLATED) as archive:
    for path in sorted(stdlib.rglob("*.py")):
        relative = path.relative_to(stdlib)
        if len(relative.parts) > 1 and relative.parts[0] not in packages:
            continue
        if len(relative.parts) == 1 and path.stem in exclude:
            continue
        archive.write(path, relative)

with zipfile.ZipFile(resources / "monitor.zip", "w", zipfile.ZIP_DEFLATED) as archive:
    for path in sorted((root / "agents_watch").glob("*.py")):
        if path.is_symlink():
            raise ValueError(f"Refusing to bundle symlink {path}")
        archive.write(path, path.relative_to(root))
