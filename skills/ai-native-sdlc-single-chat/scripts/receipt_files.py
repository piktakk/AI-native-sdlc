"""Read referenced evidence files under a trusted, stable local directory."""

import hashlib
import os
from pathlib import Path
import re
import stat


if os.name == "nt":
    import ctypes
    from ctypes import wintypes

    _get_file_attributes = ctypes.WinDLL("kernel32", use_last_error=True).GetFileAttributesW
    _get_file_attributes.argtypes = [wintypes.LPCWSTR]
    _get_file_attributes.restype = wintypes.DWORD
else:
    _get_file_attributes = None


_INVALID_CHARS = re.compile(r'[\x00-\x1f<>:"\\|?*\ud800-\udfff]')
_DEVICE_NAME = re.compile(r"CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[1-9¹²³]")
_SHA256 = re.compile(r"[0-9a-fA-F]{64}")


def _entry_mode(path: Path) -> int:
    if _get_file_attributes is not None:
        # Windows lstat may follow non-name-surrogate reparse points.
        attributes = _get_file_attributes(str(path))
        if attributes == 0xFFFFFFFF:
            raise ctypes.WinError(ctypes.get_last_error())
        if attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError(f"evidence path uses a reparse point: {path}")
    mode = path.lstat().st_mode
    if stat.S_ISLNK(mode):
        raise ValueError(f"evidence path uses a symbolic link: {path}")
    return mode


def checked_root(path: Path) -> Path:
    """Check the root entry itself before resolving trusted ancestors."""
    if not stat.S_ISDIR(_entry_mode(path)):
        raise ValueError("evidence root must be a directory")
    return path.resolve(strict=True)


def verify_reference(root: Path, receipt: dict) -> str:
    """Verify a receipt's reference against a root returned by checked_root."""
    reference = receipt.get("reference")
    if not isinstance(reference, str) or not reference:
        raise ValueError("reference must be a nonempty root-relative path")
    parts = reference.split("/")
    for part in parts:
        if not part or part.endswith((".", " ")) or _INVALID_CHARS.search(part):
            raise ValueError(f"invalid reference path: {reference!r}")
        if _DEVICE_NAME.fullmatch(part.partition(".")[0].rstrip(" ").upper()):
            raise ValueError(f"reserved device name in reference: {reference!r}")

    expected = receipt.get("reference_sha256")
    if not isinstance(expected, str) or not _SHA256.fullmatch(expected):
        raise ValueError("reference_sha256 must be 64 hexadecimal characters")

    # Every component is a single portable name, and every directory is
    # checked before traversing it. The tree must remain stable for the read.
    path = root
    for part in parts[:-1]:
        path /= part
        if not stat.S_ISDIR(_entry_mode(path)):
            raise ValueError(f"reference component must be a directory: {path}")
    path /= parts[-1]
    if not stat.S_ISREG(_entry_mode(path)):
        raise ValueError(f"reference must point to a regular file: {path}")

    digest = hashlib.sha256()
    with path.open("rb") as evidence:
        for chunk in iter(lambda: evidence.read(1024 * 1024), b""):
            digest.update(chunk)
    actual = digest.hexdigest()
    if actual != expected.lower():
        raise ValueError(f"reference_sha256 mismatch: {reference!r}")
    return actual
