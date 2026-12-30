"""Exercise link rejection without requiring administrator privileges on Windows."""

import os
import stat
import subprocess
from contextlib import contextmanager
from tempfile import TemporaryDirectory
from pathlib import Path


@contextmanager
def linked_entry(target, alias_name):
    if alias_name not in ("alias", "alias.rs"):
        raise ValueError("Unexpected fixture name")
    alias = target.parent / alias_name
    try:
        alias.symlink_to(target)
    except OSError as error:
        if os.name != "nt" or error.winerror != 1314:
            raise
    else:
        try:
            if not alias.is_symlink() or not alias.samefile(target):
                raise AssertionError("Expected a file symlink to the fixture")
            yield alias
        finally:
            alias.unlink()
        return

    with _junction(target, alias):
        yield alias


@contextmanager
def _junction(target, alias):
    # A junction exercises the native reparse-point guard on restricted Windows accounts.
    with TemporaryDirectory(dir=target.parent, prefix="linked-") as folder:
        payload = Path(folder) / target.name
        payload.write_bytes(target.read_bytes())
        subprocess.run(
            ["cmd.exe", "/d", "/c", "mklink", "/J", alias.name, Path(folder).name],
            cwd=target.parent,
            check=True,
            capture_output=True,
        )
        try:
            # Check the recorded destination without traversing the junction.
            flags = alias.lstat().st_file_attributes
            destination = Path(os.readlink(alias).removeprefix("\\\\?\\"))
            if (
                not flags & stat.FILE_ATTRIBUTE_REPARSE_POINT
                or destination != payload.parent.resolve()
            ):
                raise AssertionError("Expected a junction to the fixture directory")
            yield alias
        finally:
            alias.rmdir()
