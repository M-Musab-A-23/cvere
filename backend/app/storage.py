"""Where uploaded CVs and generated offer letters are written (OWASP A01, A04, A05).

- The folders are made readable by the server's own user only (0700) and every file is written
  as 0600: nothing in them is executable, and no other local user can read candidate data.
- A file's name is made here, from a random UUID or a fixed pattern; nothing a person typed,
  such as the original file name of an upload, ever becomes part of a path.
- `check_storage_paths` refuses to start when a storage folder is inside a folder the app serves
  (the built front end), so a stored file can never be fetched by URL; the CV and the letters
  are served only by the protected endpoints.

Windows ignores the permission bits; there the folders inherit the ACL of their parent.
"""

import os
import re
import uuid
from pathlib import Path

from .config import settings

SAFE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}")
REPOSITORY = Path(__file__).resolve().parents[2]


def private_dir(folder: str | Path) -> Path:
    path = Path(folder)
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        path.chmod(0o700)
    except OSError:  # a folder the server user does not own; its permissions stay as they are
        pass
    return path


def write_private_file(folder: str | Path, data: bytes, name: str | None = None, suffix="") -> Path:
    """Write `data` to a new file in `folder` and return its path. The name is a random UUID plus
    `suffix` unless the caller gives a fixed `name` (never one a person chose)."""
    name = name or f"{uuid.uuid4()}{suffix}"
    if not SAFE_NAME.fullmatch(name) or ".." in name:
        raise ValueError("Unsafe file name")
    path = private_dir(folder) / name
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0)
    descriptor = os.open(path, flags, 0o600)
    with os.fdopen(descriptor, "wb") as handle:
        handle.write(data)
    try:
        path.chmod(0o600)  # O_CREAT keeps the mode of a file that already existed
    except OSError:
        pass
    return path


def served_folders() -> list[Path]:
    """The folders whose files can be fetched by URL."""
    folders = [REPOSITORY / "frontend" / "public", REPOSITORY / "frontend" / "dist"]
    if settings.frontend_dist:
        folders.append(Path(settings.frontend_dist))
    return [folder.resolve() for folder in folders]


def check_storage_paths() -> None:
    """Raise RuntimeError when the upload or offer folder is inside a served folder."""
    for setting in ("upload_dir", "offer_dir"):
        stored = Path(getattr(settings, setting)).resolve()
        for served in served_folders():
            if stored == served or served in stored.parents:
                raise RuntimeError(
                    f"{setting.upper()} must not be inside a folder the app serves ({served.name})"
                )
