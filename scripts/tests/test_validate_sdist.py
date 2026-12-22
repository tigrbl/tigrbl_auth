import gzip
import tarfile
import tempfile
import unittest
from pathlib import Path

from scripts.validate_sdist import validate


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "example.tar.gz"

    def test_pax_and_short_posix_paths(self):
        for fmt, length in [(tarfile.USTAR_FORMAT, 10), (tarfile.PAX_FORMAT, 200)]:
            with self.subTest(fmt=fmt):
                with tarfile.open(self.path, "w:gz", format=fmt) as archive:
                    archive.addfile(tarfile.TarInfo("example/" + "a" * length))
                validate(self.path)

    def test_gnu_even_after_valid_header(self):
        for prefix in (b"", tarfile.TarInfo("first").tobuf(tarfile.USTAR_FORMAT)):
            with self.subTest(prefix_length=len(prefix)):
                gnu = tarfile.TarInfo("second").tobuf(tarfile.GNU_FORMAT)
                self.path.write_bytes(gzip.compress(prefix + gnu + bytes(1024)))
                with self.assertRaisesRegex(ValueError, "GNU"):
                    validate(self.path)

    def test_missing_end_marker_or_hidden_second_archive(self):
        header = tarfile.TarInfo("first").tobuf(tarfile.PAX_FORMAT)
        for tail in (bytes(512), bytes(1024) + header + bytes(1024)):
            with self.subTest(length=len(tail)):
                self.path.write_bytes(gzip.compress(header + tail))
                with self.assertRaisesRegex(ValueError, "end marker"):
                    validate(self.path)

    def test_empty_archive(self):
        self.path.write_bytes(gzip.compress(bytes(1024)))
        with self.assertRaisesRegex(ValueError, "empty"):
            validate(self.path)
