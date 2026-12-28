"""After all workflows the extracted installation must still match the ZIP."""
import hashlib
from pathlib import Path
import sys
from zipfile import ZipFile

folder = Path(sys.argv[2])
with ZipFile(sys.argv[1]) as z:
    expected = set(z.namelist())
    present = {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()}
    if present != expected:
        raise SystemExit(f"Installation changed: {len(expected-present)} missing, {len(present-expected)} added")
    for name in sorted(expected):
        item = folder / name
        if item.is_symlink() or hashlib.sha256(item.read_bytes()).digest() != hashlib.sha256(z.read(name)).digest():
            raise SystemExit(f"Changed packaged file: {name}")
    print("Unchanged installation after use:", len(expected), "files")
