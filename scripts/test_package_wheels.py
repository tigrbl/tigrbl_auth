import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import package_wheels as wheels
from monorepo_release import Package


class PackageWheelTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.directory = self.root / "wheels"
        self.a, self.b, self.common = (Package(name, "1.0", Path(name), name) for name in ("a", "b", "common"))
        self.dependencies = {"a": [self.b, self.common], "b": [self.common]}
        self.enterContext(patch.object(wheels, "ROOT", self.root))
        self.enterContext(patch.object(wheels, "identity", return_value={"revision": "first"}))
        self.enterContext(patch.object(wheels, "isolated_dependencies", lambda package: self.dependencies[package.name]))
        self.run_test = self.enterContext(patch.object(wheels, "run_isolated_test"))
        self.build_one = self.enterContext(patch.object(wheels, "_build_wheel", side_effect=self.fake_build))
        wheels.build([self.a, self.b], self.directory)

    @staticmethod
    def fake_build(package, directory, *, target):
        wheel = directory / f"{package.name}-1.0-py3-none-any.whl"
        wheel.write_bytes(package.name.encode())
        return wheel

    def test_build_union_once_and_only_install_the_requested_closure(self):
        self.assertCountEqual(
            [(call.args[0].name, call.kwargs["target"]) for call in self.build_one.call_args_list],
            [("a", True), ("b", True), ("common", False)],
        )
        self.assertEqual(wheels.run_batch([self.a, self.b], self.directory, "3.11"), 0)
        first, second = self.run_test.call_args_list
        self.assertNotEqual(first.args[1], second.args[1])
        self.assertEqual(set(first.args[3]), {"b", "common"})
        self.assertEqual(set(second.args[3]), {"common"})
        self.assertEqual(first.args[3]["b"], second.args[2])
        self.assertEqual(self.build_one.call_count, 3)

    def test_wrong_revision_rejected_before_testing(self):
        with patch.object(wheels, "identity", return_value={"revision": "other"}):
            with self.assertRaisesRegex(ValueError, "mismatch"):
                wheels.run_batch([self.a], self.directory, "3.11")
        self.run_test.assert_not_called()

    def test_changed_or_missing_wheels_fail_without_rebuild_or_skipping_other_tests(self):
        wheel = next(self.directory.glob("a-*.whl"))
        wheel.write_bytes(b"changed")
        with patch.object(wheels.traceback, "print_exc"):
            self.assertEqual(wheels.run_batch([self.a, self.b], self.directory, "3.11"), 1)
            self.run_test.assert_called_once()
            self.assertEqual(self.run_test.call_args.args[0], self.b)
            wheel.unlink()
            self.assertEqual(wheels.run_batch([self.a], self.directory, "3.11"), 1)
        self.assertEqual(self.build_one.call_count, 3)
        self.run_test.assert_called_once()


if __name__ == "__main__":
    unittest.main()
