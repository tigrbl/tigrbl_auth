"""Reject GNU tar headers in source distributions before uploading to PyPI."""

import argparse
import gzip
import tarfile
from pathlib import Path


def validate(path: Path) -> None:
    # Inspect physical headers, including extension records hidden by tarfile.
    with gzip.open(path, "rb") as stream:
        files = 0
        while True:
            header = stream.read(512)
            if header == bytes(512):
                if stream.read(512) != bytes(512):
                    raise ValueError("invalid tar end marker")
                break
            if len(header) != 512:
                raise ValueError("missing tar end marker")
            member = tarfile.TarInfo.frombuf(header, "utf-8", "strict")
            if header[257:265] != tarfile.POSIX_MAGIC or member.type not in (
                tarfile.REGTYPE,
                tarfile.AREGTYPE,
                tarfile.DIRTYPE,
                tarfile.XHDTYPE,
                tarfile.XGLTYPE,
            ):
                raise ValueError(
                    f"{member.name!r}: unsupported tar header. Rebuild the sdist "
                    "using POSIX pax format without GNU extensions."
                )
            if member.size < 0 or header[124] & 0x80:
                raise ValueError("invalid POSIX member size")
            files += member.isfile()
            stream.seek((member.size + 511) // 512 * 512, 1)
        if not files:
            raise ValueError("empty source distribution")
        while chunk := stream.read(65536):
            if chunk.strip(b"\0"):
                raise ValueError("unexpected data after tar end marker")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    directory = parser.parse_args().directory
    archives = sorted(directory.glob("*.tar.gz"))
    if not archives:
        parser.error(f"no .tar.gz source distribution in {directory}")
    for path in archives:
        try:
            validate(path)
        except (OSError, EOFError, tarfile.TarError, ValueError) as exc:
            parser.error(f"{path}: {exc}")
        print(f"Validated POSIX tar headers in {path}")


if __name__ == "__main__":
    main()
