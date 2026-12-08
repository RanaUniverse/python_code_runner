"""
app/shared/archive.py

Here i will do zip unzip like things
"""

from pathlib import Path
import stat
import tomllib
import zipfile


from app.shared.utils import MB
from config import settings

#


def safe_extract(
    zip_path: Path,
    dest: Path,
) -> None:
    """
    Extract with zip-slip, symlink, and size checks.
    Raises: ValueError if any problem
    """

    dest.mkdir(parents=True, exist_ok=True)
    dest = dest.resolve()
    with zipfile.ZipFile(zip_path) as zf:
        infos = zf.infolist()

        if len(infos) > settings.max_files_in_zip:
            raise ValueError("Zip has too many files.")

        if sum(i.file_size for i in infos) > settings.max_unzipped_mb * MB:
            raise ValueError(
                f"Zip is too big when unzipped, crossed the {settings.max_unzipped_mb} MB."
            )

        for info in infos:
            if stat.S_ISLNK(info.external_attr >> 16):
                raise ValueError(f"Symlinks are not allowed: {info.filename}")

            target = (dest / info.filename).resolve()
            if not target.is_relative_to(dest):  # zip-slip check
                raise ValueError(f"Unsafe path in zip: {info.filename}")
        zf.extractall(dest)


def find_project_root(src: Path) -> Path:
    if (src / "main.py").is_file():
        return src
    entries = [p for p in src.iterdir() if p.name != "__MACOSX"]
    if len(entries) == 1 and entries[0].is_dir() and (entries[0] / "main.py").is_file():
        return entries[0]  # zip made as "myproject/..." (one top folder)
    raise ValueError("main.py not found at the zip root (or in a single top folder).")


def read_dependencies(project: Path) -> list[str]:
    """
    Return the dependency strings from pyproject.toml, or [] if unreadable.
    """
    try:
        data = tomllib.loads((project / "pyproject.toml").read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return []
    return list(data.get("project", {}).get("dependencies", []))
