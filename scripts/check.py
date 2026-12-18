"""Validate the packaged collector and both slices of all native binaries."""

import json
import subprocess
import sys
from pathlib import Path

app, snapshot = map(Path, sys.argv[1:])
data = json.loads(snapshot.read_bytes())
if data["warning"] or data["hasFactory"] or not isinstance(data["sessions"], list):
    raise SystemExit("Unexpected result from isolated profile")
for directory in ("MacOS", "Frameworks"):
    for path in (app / "Contents" / directory).iterdir():
        slices = subprocess.check_output(["xcrun", "lipo", "-archs", path], text=True)
        if set(slices.split()) != {"arm64", "x86_64"}:
            raise SystemExit(f"Missing architecture in {path}")
        deps = subprocess.check_output(["xcrun", "otool", "-L", path], text=True)
        for line in deps.splitlines():
            if line.startswith("\t") and not line.strip().startswith(
                ("/System/", "/usr/lib/", "@executable_path/../Frameworks/", "@rpath/libswift")
            ):
                raise SystemExit(f"Unexpected dependency in {path}: {line}")
