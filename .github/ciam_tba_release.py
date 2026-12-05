"""Preflight, wheel metadata, and PyPI checks for the CIAM TBA train."""

from concurrent.futures import ThreadPoolExecutor
import email
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import tomllib
from urllib.error import HTTPError
from urllib.request import urlopen
import zipfile

ROWS = json.loads(Path(".github/ciam-tba-release.json").read_text())


def normalize(req):
    constraint, separator, marker = req.partition(";")
    constraint = re.sub(r"[\s()]", "", constraint)
    specifier = re.search(r"[<>=!~]", constraint)
    if specifier:
        name = constraint[:specifier.start()]
        versions = sorted(constraint[specifier.start():].split(","))
        constraint = name + ",".join(versions)
    return constraint + separator + marker.strip()


def read_public(name, version):
    try:
        with urlopen(f"https://pypi.org/pypi/{name}/{version}/json", timeout=30) as response:
            body = json.load(response)
    except HTTPError as error:
        if error.code == 404:
            return None
        raise
    if not any(not f["yanked"] and f["packagetype"] == "bdist_wheel" for f in body["urls"]):
        raise SystemExit(f"No usable wheel for {name}=={version}")
    return body["info"]


def check_requirements(row, requirements):
    actual = sorted(normalize(req) for req in (requirements or []) if "extra ==" not in req)
    expected = sorted(map(normalize, row["requirements"]))
    if actual != expected:
        raise SystemExit(f"{row['name']}: expected {expected}, got {actual}")


def select():
    wave = os.environ["RELEASE_WAVE"]
    return [row for row in ROWS if row["wave"] == wave and row["publisher_workflow"] == os.environ["PUBLISHER_WORKFLOW"]]


def pending_packages():
    pending = []
    for row in select():
        package = tomllib.loads((Path(row["path"]) / "pyproject.toml").read_text())["project"]
        if (package["name"], package["version"]) != (row["name"], row["version"]):
            raise SystemExit(f"Unexpected package identity at {row['path']}")
        check_requirements(row, package.get("dependencies"))
        for dependency in row["prerequisites"]:
            name, version = dependency
            if read_public(name, version) is None:
                raise SystemExit(f"Publish {name}=={version} before {row['name']}.")
        public = read_public(row["name"], row["version"])
        if public is None:
            pending.append(row)
        else:
            check_requirements(row, public["requires_dist"])
    return pending


def plan():
    pending = [
        {key: row[key] for key in ("name", "path", "environment")}
        for row in pending_packages()
    ]
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as report:
        print(f"matrix={json.dumps(pending, separators=(',', ':'))}", file=report)
        print(f"count={len(pending)}", file=report)


def wheel():
    row = next(row for row in ROWS if row["name"] == os.environ["RELEASE_PACKAGE"])
    [path] = Path("dist").glob("*.whl")
    check_wheel(row, path)


def check_wheel(row, path):
    with zipfile.ZipFile(path) as archive:
        [metadata] = [n for n in archive.namelist() if n.endswith(".dist-info/METADATA")]
        package = email.message_from_bytes(archive.read(metadata))
    if (package["Name"], package["Version"]) != (row["name"], row["version"]):
        raise SystemExit(f"Unexpected distribution identity: {path}")
    check_requirements(row, package.get_all("Requires-Dist"))


def build_candidate(row):
    folder = Path("build") / row["name"]
    subprocess.run(
        ["uv", "build", "--no-sources", "--out-dir", str(folder), row["path"]],
        check=True,
    )
    [wheel_path] = folder.glob("*.whl")
    [sdist_path] = folder.glob("*.tar.gz")
    check_wheel(row, wheel_path)
    return row["environment"], (wheel_path, sdist_path)


def build_wave():
    pending = pending_packages()
    environments = set()
    with ThreadPoolExecutor(max_workers=5) as pool:
        for environment, outputs in pool.map(build_candidate, pending):
            environments.add(environment)
            target = Path("dist") / environment
            target.mkdir(parents=True, exist_ok=True)
            for entry in outputs:
                entry.rename(target / entry.name)
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as report:
        print(f"matrix={json.dumps(sorted(environments))}", file=report)
        print(f"count={len(pending)}", file=report)


def verify():
    targets = []
    for row in select():
        for _ in range(12):
            public = read_public(row["name"], row["version"])
            if public is not None:
                break
            time.sleep(5)
        else:
            raise SystemExit(f"No public release for {row['name']}=={row['version']}")
        check_requirements(row, public["requires_dist"])
        targets.append(f"{row['name']}=={row['version']}")
    Path("wave-requirements.txt").write_text("\n".join(targets) + "\n")


if __name__ == "__main__":
    {"plan": plan, "wheel": wheel, "build_wave": build_wave, "verify": verify}[sys.argv[1]]()

