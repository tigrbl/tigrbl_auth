import base64
import email
import json
import os
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

REPO = "tigrbl/tigrbl_auth"
CONTROL_REF = "release/scoped-identity-wave-1-serial-control-20261207"
CONTROL_PATH = ".github/tba-wave-1-approved.json"


def approved_names():
    content = subprocess.check_output(
        ["gh", "api", f"repos/{REPO}/contents/{CONTROL_PATH}?ref={CONTROL_REF}", "--jq", ".content"]
    )
    names = json.loads(base64.b64decode(content))
    if not isinstance(names, list) or not all(isinstance(name, str) for name in names):
        raise ValueError("Invalid approval list")
    return names


def public_files(name, version):
    endpoint = f"https://pypi.org/simple/{name}/"
    request = urllib.request.Request(endpoint, headers={"Accept": "application/vnd.pypi.simple.v1+json"})
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            files = json.load(response)["files"]
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return False
        raise
    prefix = f"{name.replace('-', '_')}-{version}"
    available = [row["filename"] for row in files if not row["yanked"]]
    return prefix + ".tar.gz" in available and any(
        asset.startswith(prefix + "-") and asset.endswith(".whl") for asset in available
    )


def publish(name, row):
    version = row["version"]
    if public_files(name, version):
        print(f"{name}=={version} already verified on public PyPI", flush=True)
        return
    with tempfile.TemporaryDirectory() as directory:
        folder = Path(directory)
        subprocess.run(
            ["gh", "run", "download", row["run_id"], "--repo", REPO,
             "--name", f"python-dist-{name}", "--dir", directory],
            check=True,
        )
        prefix = f"{name.replace('-', '_')}-{version}"
        [wheel] = list(folder.glob(f"{prefix}-*.whl"))
        [sdist] = list(folder.glob(f"{prefix}.tar.gz"))
        if sorted(folder.iterdir()) != sorted([wheel, sdist]):
            raise ValueError(f"Unexpected contents of artifact for {name}")
        with zipfile.ZipFile(wheel) as archive:
            [entry] = [value for value in archive.namelist() if value.endswith(".dist-info/METADATA")]
            metadata = email.message_from_bytes(archive.read(entry))
        if metadata["Name"].lower().replace("_", "-") != name or metadata["Version"] != version:
            raise ValueError(f"Incorrect wheel identity for {name}")
        subprocess.run(
            ["uv", "--no-config", "publish", "--trusted-publishing", "always",
             "--check-url", "https://pypi.org/simple/", str(wheel), str(sdist)],
            check=True,
        )
    for _ in range(30):
        if public_files(name, version):
            print(f"{name}=={version} verified on public PyPI", flush=True)
            return
        time.sleep(3)
    raise RuntimeError(f"Public PyPI did not list both artifacts for {name}=={version}")


def main():
    selection = json.loads(Path(".github/tba-wave-1-serial.json").read_text())
    ordered = list(selection)
    if len(ordered) != 26:
        raise ValueError("Unexpected Wave 1 scope")
    for index, name in enumerate(ordered):
        print(f"Waiting for authorization marker for {name}", flush=True)
        deadline = time.monotonic() + 480
        while time.monotonic() < deadline:
            approved = approved_names()
            if approved != ordered[:len(approved)] or len(approved) > index + 1:
                raise ValueError("Release approvals must follow the verified package sequence")
            if len(approved) == index + 1:
                break
            time.sleep(5)
        else:
            raise TimeoutError(f"No authorization marker for {name}")
        publish(name, selection[name])


if __name__ == "__main__":
    main()
