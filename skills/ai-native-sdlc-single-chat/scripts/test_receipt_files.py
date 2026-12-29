"""Tests for inspection and hashing of original receipt references."""

import errno
import hashlib
import os
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import receipt_files
from receipt_files import checked_root, verify_reference


class ReceiptFileTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.workspace = Path(scratch.name)
        root = self.workspace / "evidence"
        root.mkdir()
        self.root = checked_root(root)

    def receipt(self, reference, data=b""):
        return {"reference": reference, "reference_sha256": hashlib.sha256(data).hexdigest()}

    def existing_file(self, path, data=b""):
        path.write_bytes(data)
        return path

    def symlink(self, path, target, *, directory=False):
        try:
            path.symlink_to(target, target_is_directory=directory)
        except OSError as exc:
            if getattr(exc, "winerror", None) == 1314:
                self.skipTest("Windows symlink creation requires local privileges")
            if exc.errno in (errno.ENOSYS, errno.ENOTSUP):
                self.skipTest("filesystem does not support symlinks")
            raise

    def test_nested_unicode_name_and_original_binary_bytes(self):
        folder = self.root / "验收 1"
        folder.mkdir()
        data = b"\xef\xbb\xbfSTART\r\n" + bytes(range(256)) * 5000 + b"\r\nEND"
        source = self.existing_file(folder / "原件.py", data)
        receipt = self.receipt("验收 1/原件.py", data)
        expected = receipt["reference_sha256"]
        receipt["reference_sha256"] = expected.upper()
        self.assertEqual(verify_reference(self.root, receipt), expected)
        self.assertEqual(source.read_bytes(), data)

    def test_empty_regular_file_is_valid(self):
        self.existing_file(self.root / "empty.log")
        receipt = self.receipt("empty.log")
        self.assertEqual(verify_reference(self.root, receipt), receipt["reference_sha256"])

    def test_hash_mismatch_after_original_changes(self):
        self.existing_file(self.root / "output.log", b"new\r\n")
        with self.assertRaisesRegex(ValueError, "reference_sha256 mismatch"):
            verify_reference(self.root, self.receipt("output.log", b"new\n"))

    def test_missing_and_malformed_fields(self):
        valid = self.receipt("output.log")
        cases = (
            {},
            {"reference": valid["reference"]},
            {"reference_sha256": valid["reference_sha256"]},
            *({**valid, "reference": value} for value in (None, "", 1, ["log"])),
            *({**valid, "reference_sha256": value} for value in (
                None, 1, ["0" * 64], "0" * 63, "0" * 65, "g" * 64, "０" * 64, "0" * 64 + "\n",
            )),
        )
        with patch.object(receipt_files, "_entry_mode") as entry:
            for receipt in cases:
                with self.subTest(receipt=receipt), self.assertRaises(ValueError):
                    verify_reference(self.root, receipt)
            entry.assert_not_called()

    def test_nonportable_paths_rejected_before_lookup(self):
        paths = (
            "../outside.log", "logs/../../outside.log", "logs/../file.log", "./file.log", "logs/./file.log",
            "/tmp/file.log", "//host/share/file.log", "C:/file.log", "C:file.log", "logs/C:file.log",
            r"\file.log", r"logs\file.log", r"\\.\NUL", r"\\?\C:\file.log", "file.log:stream",
            "logs//file.log", "logs/file.log/", "logs./file.log", "logs /file.log", "file.log.", "file.log ",
            "file\x00.log", "file\x1f.log", "file\n.log", "file\ud800.log", "bad<name", "bad>name",
            'bad"name', "bad|name", "bad?name", "bad*name", "logs/CON", "nul .txt", "AUX.md", "PrN",
            "conin$.txt", "CONOUT$", "Lpt3.log", "COM¹.log", "logs/LPT³/file.log",
        )
        with patch.object(receipt_files, "_entry_mode") as entry:
            for path in paths:
                with self.subTest(path=path), self.assertRaises(ValueError):
                    verify_reference(self.root, self.receipt(path))
            entry.assert_not_called()

    def test_missing_root_and_regular_file_as_root_fail(self):
        with self.assertRaises(OSError):
            checked_root(self.workspace / "missing")
        ordinary = self.existing_file(self.workspace / "ordinary.log")
        with self.assertRaisesRegex(ValueError, "root must be a directory"):
            checked_root(ordinary)

    def test_missing_reference_and_wrong_component_types_fail_before_open(self):
        (self.root / "subdir").mkdir()
        self.existing_file(self.root / "ordinary")
        with patch.object(Path, "open") as opened:
            for reference in ("missing.log", "missing/result.log", "subdir", "ordinary/result.log"):
                with self.subTest(reference=reference), self.assertRaises((ValueError, OSError)):
                    verify_reference(self.root, self.receipt(reference))
            opened.assert_not_called()

    @unittest.skipUnless(hasattr(os, "mkfifo"), "POSIX FIFO fixture")
    def test_fifo_is_refused_before_open(self):
        os.mkfifo(self.root / "fifo")
        with patch.object(Path, "open") as opened:
            with self.assertRaisesRegex(ValueError, "regular file"):
                verify_reference(self.root, self.receipt("fifo"))
            opened.assert_not_called()

    def test_file_symlinks_to_in_root_outside_and_missing_targets_fail(self):
        inside = self.existing_file(self.root / "file.log")
        outside = self.existing_file(self.workspace / "outside.log")
        links = {
            "inside.log": inside,
            "outside.log": outside,
            "missing.log": self.workspace / "absent",
        }
        for name, target in links.items():
            self.symlink(self.root / name, target)
        for name in links:
            with self.subTest(link=name):
                with self.assertRaisesRegex(ValueError, "symbolic link|reparse point"):
                    verify_reference(self.root, self.receipt(name))

    def test_directory_symlinks_are_rejected_at_root_and_before_traversal(self):
        sibling = self.workspace / "evidence-sibling"
        sibling.mkdir()
        self.existing_file(sibling / "report.log")
        root_link = self.workspace / "root-link"
        self.symlink(root_link, self.root, directory=True)
        self.symlink(self.root / "alias", sibling, directory=True)
        with self.assertRaisesRegex(ValueError, "symbolic link|reparse point"):
            checked_root(root_link)
        with self.assertRaisesRegex(ValueError, "symbolic link|reparse point"):
            verify_reference(self.root, self.receipt("alias/report.log"))

    @unittest.skipUnless(os.name == "nt", "Windows NTFS junction fixture")
    def test_windows_directory_junctions_are_rejected(self):
        from _winapi import CreateJunction

        outside = self.workspace / "outside"
        outside.mkdir()
        self.existing_file(outside / "original.log")
        junction = self.root / "junction"
        CreateJunction(str(outside), str(junction))
        with self.assertRaisesRegex(ValueError, "reparse point"):
            checked_root(junction)
        with self.assertRaisesRegex(ValueError, "reparse point"):
            verify_reference(self.root, self.receipt("junction/original.log"))

    def test_windows_attribute_rejects_reparse_point_before_lstat(self):
        # Simulate a marked directory entry even if lstat would return the target's type.
        with patch.object(receipt_files, "_get_file_attributes", return_value=stat.FILE_ATTRIBUTE_REPARSE_POINT):
            with patch.object(Path, "lstat") as lstat:
                with self.assertRaisesRegex(ValueError, "reparse point"):
                    verify_reference(self.root, self.receipt("original.log"))
                lstat.assert_not_called()

    def test_posix_symlink_mode_rejects_before_open(self):
        with patch.object(receipt_files, "_get_file_attributes", None):
            with patch.object(Path, "lstat", return_value=SimpleNamespace(st_mode=stat.S_IFLNK)):
                with patch.object(Path, "open") as opened:
                    with self.assertRaisesRegex(ValueError, "symbolic link"):
                        verify_reference(self.root, self.receipt("original.log"))
                    opened.assert_not_called()


if __name__ == "__main__":
    unittest.main()
