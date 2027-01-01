"""Check a parallel disk budget against explicit, stable local directories."""

import argparse
import ctypes
from ctypes import wintypes
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import stat
import sys


_LINUX_VOLUMES = set("ext2 ext3 ext4 xfs f2fs tmpfs vfat exfat ntfs3 udf iso9660".split())
_LINUX_ANCESTORS = _LINUX_VOLUMES | {"btrfs", "zfs", "overlay", "ramfs", "devtmpfs"}
_LINUX_REMOTE = set("autofs nfs nfs4 cifs smb3 ceph afs 9p fuse.sshfs".split())
_WINDOWS_LOCAL = {2, 3, 5, 6}  # Removable, fixed, optical and RAM disks.
_WINDOWS_DEVICE = re.compile(r"CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[1-9¹²³]", re.I)

if os.name == "nt":
    _KERNEL32 = ctypes.WinDLL("kernel32", use_last_error=True)


@dataclass(frozen=True)
class DiskSample:
    volume: str | None = None
    free_bytes: int | None = None
    reason: str | None = None


def byte_count(value):
    if not value.isascii() or not value.isdecimal():
        raise ValueError("byte counts must be nonnegative decimal integers")
    return int(value)


def local_path(raw):
    if not raw or "\x00" in raw or raw.startswith(("//", "\\\\")):
        raise ValueError(f"expected a local directory: {raw!r}")
    raw.encode("utf-8")
    path = Path(raw)
    if ".." in path.parts or (path.anchor and not path.is_absolute()):
        raise ValueError(f"ambiguous directory path: {raw!r}")
    if not path.is_absolute():
        path = Path.cwd() / path
    if os.name == "nt":
        if not re.fullmatch(r"[A-Za-z]:\\", path.anchor):
            raise ValueError(f"expected a local drive path: {raw!r}")
        for part in path.parts[1:]:
            base = part.partition(".")[0].rstrip(" ")
            if (part.endswith((" ", ".")) or re.search(r'[<>:"|?*\x00-\x1f]', part)
                    or _WINDOWS_DEVICE.fullmatch(base)):
                raise ValueError(f"ambiguous directory path: {raw!r}")
    return path


def directory_chain(path):
    return (*reversed(path.parents), path)


def linux_mounts(raw):
    """Index the visible mount namespace by mount point, preserving stacked mounts."""
    mounts = {}
    for line in raw.split("\n"):
        if not line:
            continue
        before, delimiter, after = line.partition(" - ")
        fields = before.split(" ")
        filesystem = after.partition(" ")[0]
        if not delimiter or len(fields) < 6 or not filesystem:
            raise ValueError("invalid mount table")
        point = re.sub(r"\\(040|011|012|134)", lambda m: chr(int(m[1], 8)), fields[4])
        mounts.setdefault(point, set()).add((fields[2], filesystem))
    return mounts


def linux_disk(path, mounts):
    mount = None
    for part in directory_chain(path):
        at_point = mounts.get(str(part))
        if at_point is not None:
            if len(at_point) != 1:
                return DiskSample(reason="stacked mounts have ambiguous identity")
            mount = next(iter(at_point))
        if mount is None:
            return DiskSample(reason="mount identity unavailable")
        device, filesystem = mount
        if filesystem in _LINUX_REMOTE:
            raise ValueError(f"target crosses a remote or automounted filesystem: {part}")
        if filesystem not in _LINUX_ANCESTORS:
            return DiskSample(reason=f"cannot verify local volume for filesystem {filesystem}")

        try:
            info = part.lstat()
        except (FileNotFoundError, NotADirectoryError) as exc:
            raise ValueError(f"target must be an existing directory: {path}") from exc
        except OSError:
            return DiskSample(reason=f"cannot verify directory: {part}")
        if not stat.S_ISDIR(info.st_mode):
            raise ValueError(f"target must use direct directories without symbolic links: {part}")
        if f"{os.major(info.st_dev)}:{os.minor(info.st_dev)}" != device:
            return DiskSample(reason="directory device differs from the mount table")

    if filesystem not in _LINUX_VOLUMES:
        return DiskSample(reason=f"volume identity unavailable for filesystem {filesystem}")
    volume = f"linux:{device}"
    try:
        usage = os.statvfs(path)
    except OSError:
        return DiskSample(volume, reason="disk availability could not be read")
    if usage.f_frsize <= 0 or not 0 <= usage.f_bavail <= usage.f_blocks:
        return DiskSample(volume, reason="disk availability is invalid")
    return DiskSample(volume, usage.f_bavail * usage.f_frsize)


def win_api(name, result_type, *argument_types):
    function = getattr(_KERNEL32, name)
    function.restype = result_type
    function.argtypes = argument_types
    return function


def windows_volume(mount_point):
    volume_name = win_api("GetVolumeNameForVolumeMountPointW", wintypes.BOOL,
                          wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD)
    buffer = ctypes.create_unicode_buffer(64)
    if volume_name(mount_point.rstrip("\\") + "\\", buffer, len(buffer)):
        return buffer.value.casefold()
    return None


def windows_disk(path):
    drive_type = win_api("GetDriveTypeW", wintypes.UINT, wintypes.LPCWSTR)
    root_type = drive_type(path.anchor)
    if root_type == 4:
        raise ValueError(f"target drive is remote: {path.anchor}")
    if root_type == 1:
        raise ValueError(f"target drive does not exist: {path.anchor}")
    if root_type not in _WINDOWS_LOCAL:
        return DiskSample(reason="target drive type is unknown")
    volume = windows_volume(path.anchor)
    if volume is None:
        return DiskSample(reason="drive volume identity unavailable")

    attributes = win_api("GetFileAttributesW", wintypes.DWORD, wintypes.LPCWSTR)
    for part in directory_chain(path)[1:]:
        flags = attributes(str(part))
        if flags == 0xFFFFFFFF:
            if ctypes.get_last_error() in {2, 3, 123, 161, 267}:
                raise ValueError(f"target must be an existing directory: {path}")
            return DiskSample(reason=f"cannot verify directory: {part}")
        if not flags & stat.FILE_ATTRIBUTE_DIRECTORY:
            raise ValueError(f"target must be a directory: {part}")
        if flags & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            # Only registered volume mount points are safe to traverse here.
            volume = windows_volume(str(part))
            if volume is None or drive_type(volume) not in _WINDOWS_LOCAL:
                return DiskSample(reason=f"cannot verify local volume at reparse point: {part}")

    counter = ctypes.POINTER(ctypes.c_ulonglong)
    disk_space = win_api("GetDiskFreeSpaceExW", wintypes.BOOL,
                         wintypes.LPCWSTR, counter, counter, counter)
    available = ctypes.c_ulonglong()
    if not disk_space(str(path), ctypes.byref(available), None, None):
        return DiskSample(volume, reason="disk availability could not be read")
    return DiskSample(volume, available.value)


def available_memory():
    if sys.platform.startswith("linux"):
        content = Path("/proc/meminfo").read_bytes()
        match = re.search(rb"^MemAvailable:[ \t]+([0-9]+)[ \t]+kB$", content, re.M)
        return int(match[1]) * 1024 if match else None
    if os.name == "nt":
        class MemoryStatus(ctypes.Structure):
            _fields_ = [("length", wintypes.DWORD), ("load", wintypes.DWORD)] + [
                (field, ctypes.c_ulonglong) for field in (
                    "total_physical", "available_physical", "total_page_file",
                    "available_page_file", "total_virtual", "available_virtual",
                    "available_extended_virtual",
                )
            ]

        memory_status = win_api("GlobalMemoryStatusEx", wintypes.BOOL, ctypes.POINTER(MemoryStatus))
        memory = MemoryStatus()
        memory.length = ctypes.sizeof(memory)
        return memory.available_physical if memory_status(ctypes.byref(memory)) else None
    return None


def budget_row(group, reserve):
    volume = group[0][2].volume
    extras = sum(extra for _, extra, _ in group)
    reasons = sorted({sample.reason for _, _, sample in group if sample.reason})
    samples = [sample.free_bytes for _, _, sample in group]
    free = remaining = None
    status = "unknown"
    if volume is not None and None not in samples:
        free = min(samples)
        remaining = free - extras - reserve
        status = "ready" if remaining >= 0 else "insufficient"
    return {
        "volume": volume,
        "status": status,
        "free_bytes": free,
        "extra_bytes": extras,
        "reserve_bytes": reserve,
        "remaining_bytes": remaining,
        "targets": [{"path": str(path), "extra_bytes": extra} for path, extra, _ in group],
        "reasons": reasons,
    }


def check_budget(targets, reserve):
    sampled_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    mounts = {}
    if sys.platform.startswith("linux"):
        try:
            mount_table = Path("/proc/self/mountinfo").read_bytes().decode("utf-8", "surrogateescape")
            mounts = linux_mounts(mount_table)
        except (OSError, ValueError):
            pass  # A missing or unusable mount table cannot establish local volume identity.

    groups = {}
    for index, (path, extra) in enumerate(targets):
        if os.name == "nt":
            sample = windows_disk(path)
        elif sys.platform.startswith("linux"):
            sample = linux_disk(path, mounts)
        else:
            sample = DiskSample(reason="local volume detection is unavailable on this platform")
        key = sample.volume if sample.volume is not None else index
        groups.setdefault(key, []).append((path, extra, sample))

    volumes = [budget_row(group, reserve) for group in groups.values()]
    statuses = {row["status"] for row in volumes}
    status = next((state for state in ("insufficient", "unknown") if state in statuses), "ready")
    try:
        memory = available_memory()
    except (OSError, ValueError):
        memory = None
    return {
        "sampled_at": sampled_at,
        "status": status,
        "volumes": volumes,
        "available_memory_bytes": memory,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(prog="sdlc.py resources", description=__doc__, allow_abbrev=False)
    parser.add_argument("--target", nargs=2, action="append", required=True, metavar=("DIR", "EXTRA_BYTES"))
    parser.add_argument("--reserve", action="append", required=True, metavar="BYTES")
    try:
        options = parser.parse_args(argv)
    except SystemExit as exc:
        return exc.code

    try:
        if len(options.reserve) != 1:
            raise ValueError("supply exactly one --reserve")
        reserve = byte_count(options.reserve[0])
        targets = [(local_path(path), byte_count(extra)) for path, extra in options.target]
        report = check_budget(targets, reserve)
        print(json.dumps(report, indent=2))
    except (OSError, ValueError) as exc:
        print(f"Input error: {exc}", file=sys.stderr)
        return 2
    return 0 if report["status"] == "ready" else 1


if __name__ == "__main__":
    sys.exit(main())
