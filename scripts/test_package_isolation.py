"""Exercise the same uv launcher used by every package batch."""

import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from package_isolation import isolated_command


class IsolationTests(unittest.TestCase):
    def test_fresh_runtime_cannot_import_previous_package(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            prefixes = []
            for name in ("first", "second"):
                directory = root / name
                directory.mkdir()
                output = subprocess.check_output([
                    *isolated_command(directory), "-c", """
import importlib.util, json, site, sys
from pathlib import Path
assert sys.prefix != sys.base_prefix
assert importlib.util.find_spec("tba_ci_leak_probe") is None
if sys.argv[1] == "first":
    (Path(site.getsitepackages()[-1]) / "tba_ci_leak_probe.py").write_text("value = 42")
    import tba_ci_leak_probe
    assert tba_ci_leak_probe.value == 42
else:
    try:
        import tba_ci_leak_probe
    except ModuleNotFoundError:
        pass
    else:
        raise AssertionError("undeclared import succeeded")
print(json.dumps([str(Path.cwd().resolve()), sys.prefix]))
""", name,
                ], text=True)
                cwd, prefix = json.loads(output)
                self.assertEqual(Path(cwd), directory.resolve())
                prefixes.append(prefix)
            self.assertNotEqual(*prefixes)
            print("Confirmed separate uv environments and rejected undeclared import")


if __name__ == "__main__":
    unittest.main()
