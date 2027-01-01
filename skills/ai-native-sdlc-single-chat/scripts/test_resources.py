"""Verify resource budget exit codes, volume detection and unavailable readings."""

from contextlib import redirect_stderr, redirect_stdout
import ctypes
from datetime import datetime, timedelta
from io import StringIO
import json
from pathlib import Path, PurePosixPath, PureWindowsPath
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest import mock

import resources
from resources import DiskSample


class BudgetTests(unittest.TestCase):
    def invoke(self, argv, *samples, memory=123):
        out, err = StringIO(), StringIO()
        disk = mock.Mock(side_effect=samples)
        memory_probe = mock.Mock(side_effect=[memory])
        with mock.patch.multiple(resources, windows_disk=disk, linux_disk=disk, available_memory=memory_probe):
            with redirect_stdout(out), redirect_stderr(err):
                code = resources.main(argv)
        return code, json.loads(out.getvalue()) if out.getvalue() else None, err.getvalue()

    def test_same_volume_adds_concurrent_estimates_including_repeated_path(self):
        code, report, err = self.invoke(
            ["--target", "输出 与缓存", "50", "--target", "输出 与缓存", "40", "--reserve", "20"],
            DiskSample("same", 100), DiskSample("same", 100),
        )
        self.assertEqual((code, err, report["status"]), (1, "", "insufficient"))
        self.assertEqual(len(report["volumes"]), 1)
        row = report["volumes"][0]
        self.assertEqual((row["extra_bytes"], row["reserve_bytes"], row["remaining_bytes"]), (90, 20, -10))
        self.assertEqual(row["targets"], [
            {"path": str(Path.cwd() / "输出 与缓存"), "extra_bytes": 50},
            {"path": str(Path.cwd() / "输出 与缓存"), "extra_bytes": 40},
        ])

    def test_different_volumes_each_reserve_the_requested_space(self):
        code, report, err = self.invoke(
            ["--target", "one", "50", "--target", "two", "40", "--reserve", "20"],
            DiskSample("vol-a", 100), DiskSample("vol-b", 100),
        )
        self.assertEqual((code, err, report["status"]), (0, "", "ready"))
        self.assertEqual([v["remaining_bytes"] for v in report["volumes"]], [30, 40])
        self.assertEqual(report["available_memory_bytes"], 123)
        self.assertEqual(datetime.fromisoformat(report["sampled_at"]).utcoffset(), timedelta(0))

    def test_minimum_sample_zero_boundary_and_observational_memory(self):
        argv = ["--target", "one", "60", "--target", "two", "20", "--reserve", "20"]
        for memory in (0, None, OSError("memory not supported")):
            with self.subTest(memory=memory):
                code, report, err = self.invoke(argv, DiskSample("vol", 100), DiskSample("vol", 120), memory=memory)
                self.assertEqual((code, err), (0, ""))
                row = report["volumes"][0]
                self.assertEqual((row["free_bytes"], row["remaining_bytes"], row["status"]), (100, 0, "ready"))
                self.assertEqual(report["available_memory_bytes"], memory if memory == 0 else None)
        code, report, _ = self.invoke(argv, DiskSample("vol", 120), DiskSample("vol", 99))
        self.assertEqual((code, report["volumes"][0]["remaining_bytes"]), (1, -1))

    def test_unknown_identity_stays_separate_and_unknown_availability_is_not_ignored(self):
        code, report, err = self.invoke(
            ["--target", "a", "0", "--target", "b", "0", "--target", "c", "0", "--target", "d", "0",
             "--reserve", "0"],
            DiskSample(free_bytes=100, reason="unknown volume a"), DiskSample(reason="unknown volume b"),
            DiskSample("vol", 100), DiskSample("vol", reason="unavailable reading"),
        )
        self.assertEqual((code, err, report["status"]), (1, "", "unknown"))
        rows = report["volumes"]
        self.assertEqual([row["volume"] for row in rows], [None, None, "vol"])
        self.assertTrue(all(row["status"] == "unknown" and row["remaining_bytes"] is None for row in rows))
        self.assertEqual(rows[-1]["reasons"], ["unavailable reading"])

    def test_known_shortfall_stays_visible_when_another_volume_is_unknown(self):
        code, report, _ = self.invoke(
            ["--target", "a", "1", "--target", "b", "0", "--reserve", "0"],
            DiskSample("vol", 0), DiskSample(reason="unknown volume"),
        )
        self.assertEqual((code, report["status"]), (1, "insufficient"))
        self.assertEqual([row["status"] for row in report["volumes"]], ["insufficient", "unknown"])

    def test_bad_cli_arguments_produce_only_stderr(self):
        malformed = [
            [], ["--target", ".", "3"], ["--reserve", "0"], ["--target", ".", "--reserve", "0"],
            ["--target", ".", "1", "--reserve", "0", "--reserve", "0"],
            ["--target", ".", "1", "--res", "0"], ["--target", ".", "1", "--reserve", "3e2"],
        ]
        malformed += [["--target", ".", item, "--reserve", "0"] for item in ("-1", "1.5", "NaN", "１", " 0")]
        malformed += [["--target", item, "0", "--reserve", "0"] for item in (
            "", "child/..", "a\x00b", "//server/share", "\\\\server\\share", "\\\\?\\C:\\",
        )]
        for argv in malformed:
            with self.subTest(argv=argv):
                code, report, err = self.invoke(argv)
                self.assertEqual((code, report), (2, None))
                self.assertTrue(err)

    def test_directory_error_is_not_budget_json(self):
        code, report, err = self.invoke(["--target", "missing", "0", "--reserve", "0"], ValueError("not a directory"))
        self.assertEqual((code, report), (2, None))
        self.assertIn("not a directory", err)


class LinuxProbeTests(unittest.TestCase):
    def test_mount_escapes_and_volume_switch_with_caller_available_blocks(self):
        mounts = resources.linux_mounts(
            "1 0 8:1 / / rw - ext4 /dev/a rw\n"
            "2 1 8:2 / /test\\040dir\\134name rw - xfs /dev/b rw\n"
        )
        path = PurePosixPath("/test dir\\name/subdir")
        modes = [SimpleNamespace(st_mode=stat.S_IFDIR, st_dev=value) for value in (1, 2, 2)]
        stats = SimpleNamespace(f_bavail=2, f_blocks=9, f_frsize=4096)
        with mock.patch.object(PurePosixPath, "lstat", create=True, side_effect=modes):
            with mock.patch.multiple(resources.os, create=True, major=lambda _dev: 8, minor=lambda dev: dev,
                                     statvfs=mock.Mock(return_value=stats)):
                self.assertEqual(resources.linux_disk(path, mounts), DiskSample("linux:8:2", 8192))

    def test_remote_or_automounted_target_is_rejected_before_touching_it(self):
        path = PurePosixPath("/network/path")
        root_stat = SimpleNamespace(st_mode=stat.S_IFDIR, st_dev=1)
        for filesystem in ("nfs4", "autofs"):
            mounts = {"/": {("8:1", "ext4")}, "/network": {("0:34", filesystem)}}
            with mock.patch.object(PurePosixPath, "lstat", create=True, return_value=root_stat) as lstat:
                with mock.patch.multiple(resources.os, create=True, major=lambda _dev: 8, minor=lambda dev: dev):
                    with self.assertRaisesRegex(ValueError, "remote or automounted"):
                        resources.linux_disk(path, mounts)
            self.assertEqual(lstat.call_count, 1)

    def test_link_and_unverified_mount_identity_never_reach_statvfs(self):
        path = PurePosixPath("/dir")
        root = SimpleNamespace(st_mode=stat.S_IFDIR, st_dev=1)
        mounts = {"/": {("8:1", "ext4")}}
        with mock.patch.multiple(resources.os, create=True, major=lambda _dev: 8, minor=lambda dev: dev,
                                 statvfs=mock.Mock()):
            link = SimpleNamespace(st_mode=stat.S_IFLNK, st_dev=1)
            with mock.patch.object(PurePosixPath, "lstat", create=True, side_effect=[root, link]):
                with self.assertRaisesRegex(ValueError, "symbolic links"):
                    resources.linux_disk(path, mounts)
            with mock.patch.object(PurePosixPath, "lstat", create=True, side_effect=[root, root]):
                overlay = {"/": {("8:1", "overlay")}}
                self.assertIn("identity unavailable", resources.linux_disk(path, overlay).reason)
            with mock.patch.object(PurePosixPath, "lstat", create=True, return_value=root):
                mismatch = {"/": {("8:2", "ext4")}}
                self.assertIn("differs", resources.linux_disk(path, mismatch).reason)
            self.assertIsNone(resources.linux_disk(path, {}).volume)
            resources.os.statvfs.assert_not_called()

    def test_invalid_availability_does_not_turn_into_a_large_positive_budget(self):
        path = PurePosixPath("/")
        info = SimpleNamespace(st_mode=stat.S_IFDIR, st_dev=1)
        usage = SimpleNamespace(f_frsize=4096, f_bavail=2**64 - 1, f_blocks=10)
        with mock.patch.object(PurePosixPath, "lstat", create=True, return_value=info):
            with mock.patch.multiple(resources.os, create=True, major=lambda _dev: 8, minor=lambda dev: dev,
                                     statvfs=mock.Mock(return_value=usage)):
                sample = resources.linux_disk(path, {"/": {("8:1", "ext4")}})
        self.assertEqual(sample, DiskSample("linux:8:1", reason="disk availability is invalid"))


class WindowsProbeTests(unittest.TestCase):
    def test_local_mounted_directory_uses_its_volume_guid_and_caller_availability(self):
        path = PureWindowsPath("C:/mount/cache")
        root_guid = "\\\\?\\Volume{00000000-0000-0000-0000-000000000001}\\"
        mounted_guid = "\\\\?\\Volume{00000000-0000-0000-0000-000000000002}\\"

        def get_volume(point, buffer, _length):
            buffer.value = {"C:\\": root_guid, "C:\\mount\\": mounted_guid}[point]
            return True

        def disk_space(directory, available, _total, _free):
            self.assertEqual(directory, str(path))
            ctypes.cast(available, ctypes.POINTER(ctypes.c_ulonglong)).contents.value = 99
            return True

        apis = {
            "GetDriveTypeW": mock.Mock(return_value=3), "GetVolumeNameForVolumeMountPointW": get_volume,
            "GetFileAttributesW": mock.Mock(side_effect=[0x410, 0x10]), "GetDiskFreeSpaceExW": disk_space,
        }
        with mock.patch.object(resources, "win_api", side_effect=lambda name, *_signature: apis[name]):
            self.assertEqual(resources.windows_disk(path), DiskSample(mounted_guid.casefold(), 99))

    def test_remote_drive_rejected_without_checking_its_target(self):
        with mock.patch.object(resources, "win_api", return_value=lambda _root: 4) as api:
            with self.assertRaisesRegex(ValueError, "remote"):
                resources.windows_disk(PureWindowsPath("X:/example"))
        self.assertEqual(api.call_count, 1)

    def test_unregistered_reparse_point_never_reaches_the_child_or_disk_usage(self):
        apis = {
            "GetDriveTypeW": mock.Mock(return_value=3),
            "GetFileAttributesW": mock.Mock(return_value=0x410),
        }
        with mock.patch.object(resources, "win_api", side_effect=lambda name, *_signature: apis[name]):
            with mock.patch.object(resources, "windows_volume", side_effect=["volume", None]):
                sample = resources.windows_disk(PureWindowsPath("C:/unverified/child"))
        self.assertIsNone(sample.volume)
        self.assertIn("reparse point", sample.reason)
        self.assertEqual(apis["GetFileAttributesW"].call_count, 1)


class NativeResourcesTests(unittest.TestCase):
    def test_public_cli_repeated_native_directory_and_no_writes(self):
        script = Path(__file__).resolve().with_name("sdlc.py")
        with TemporaryDirectory(prefix="sdlc-resources-") as directory:
            path = Path(directory).resolve(strict=True)
            sentinel = path / "样本 空格.txt"
            sentinel.write_bytes(b"resource preflight fixture\n")
            snapshot = (sentinel.read_bytes(), sentinel.stat().st_mtime_ns, list(path.iterdir()))

            def invoke(first, second):
                result = subprocess.run(
                    [sys.executable, "-B", str(script), "resources", "--target", str(path), str(first),
                     "--target", ".", str(second), "--reserve", "0"],
                    cwd=path, capture_output=True, text=True, encoding="utf-8", timeout=30, check=False,
                )
                self.assertEqual(result.stderr, "")
                self.assertEqual((sentinel.read_bytes(), sentinel.stat().st_mtime_ns, list(path.iterdir())), snapshot)
                return result.returncode, json.loads(result.stdout)

            code, report = invoke(0, 0)
            if report["status"] == "unknown":
                self.assertEqual(code, 1)
                for row in report["volumes"]:
                    self.assertEqual((row["status"], row["remaining_bytes"]), ("unknown", None))
                    self.assertTrue(row["reasons"])
                reason = report["volumes"][0]["reasons"][0]
                self.skipTest(f"native temporary filesystem capacity is unknown: {reason}")
            self.assertEqual((code, report["status"], len(report["volumes"])), (0, "ready", 1))
            measured = report["volumes"][0]["free_bytes"]
            estimate = measured + (1 << 40)
            code, report = invoke(estimate, 1)
            self.assertEqual((code, report["status"], len(report["volumes"])), (1, "insufficient", 1))
            row = report["volumes"][0]
            self.assertEqual(row["extra_bytes"], estimate + 1)
            self.assertEqual([target["path"] for target in row["targets"]], [str(path), str(path)])
            self.assertEqual(row["remaining_bytes"], row["free_bytes"] - estimate - 1)


if __name__ == "__main__":
    unittest.main()
