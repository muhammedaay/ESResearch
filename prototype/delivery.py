"""Deliver exact archived bytes using only validated run IDs and session exports."""

import io
import os
import secrets
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from esresearch.adapters.records import sha
from fastapi.responses import JSONResponse, Response

import explore
import history

FIGURES = {"figure.pdf": 8 << 20, "figure.svg": 8 << 20, "manifest.json": 12 << 20}
TYPES = {
    "pdf": "application/pdf",
    "svg": "image/svg+xml",
    "md": "text/markdown",
    "zip": "application/zip",
}


@dataclass(frozen=True)
class Publication:
    directory: str
    hashes: dict[str, str]

    @classmethod
    def archive(cls, series):
        path = Path(explore.export(series))
        files = history.read_files(path, FIGURES)
        return cls(path.name, {name: sha(data) for name, data in files.items()})

    def read(self):
        path = explore.folder("Figures") / self.directory
        files = history.read_files(path, FIGURES)
        history.check(self.hashes == {name: sha(data) for name, data in files.items()})
        return path, files


def package(directory, files):
    buffer = io.BytesIO()
    with ZipFile(buffer, "w", compression=ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr(directory + "/" + name, data)
    return buffer.getvalue()


def open_folder(path):
    try:
        if not history.safe(path) or not path.is_dir():
            raise OSError
        if sys.platform == "darwin":
            subprocess.run(
                ["/usr/bin/open", "-a", "Finder", str(path.resolve(strict=True))],
                check=True,
                timeout=8,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        elif sys.platform == "win32":
            os.startfile(str(path.resolve(strict=True)), "explore")
        else:
            raise OSError
    except (OSError, subprocess.SubprocessError):
        return JSONResponse(
            {"error": "Could not open the folder. Use the displayed location."}, 409
        )
    return {"opened": True}


def deliver(path, files, action):
    if action == "folder":
        return open_folder(path)
    if action == "zip":
        data = package(path.name, files)
    else:
        data = files[
            {"md": "report.md", "pdf": "figure.pdf", "svg": "figure.svg"}[action]
        ]
    filename = f"ESResearch-{path.name}-{secrets.token_hex(6)}.{action}"
    return Response(
        data,
        media_type=TYPES[action],
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-SHA256": sha(data),
        },
    )
