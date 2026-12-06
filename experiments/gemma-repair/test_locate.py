import tempfile
import unittest
from pathlib import Path
from locate import MAX_INPUT, locate


class LocateTests(unittest.TestCase):
    def test_local_frames_are_deduplicated_and_ordered(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "a.py").touch()
            trace = (
                f'  File "{root / "a.py"}", line 2, in start\n'
                '  File "a.py", line 5, in finish\n'
                '  File "a.py", line 5, in finish\n'
            )
            self.assertEqual(locate(root, trace), [
                {"path": "a.py", "line": 2, "function": "start"},
                {"path": "a.py", "line": 5, "function": "finish"},
            ])

    def test_external_hidden_and_aliased_files_are_excluded(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            root = base / "project"
            root.mkdir()
            (base / "outside.py").touch()
            (root / ".hidden.py").touch()
            (root / "link.py").symlink_to(base / "outside.py")
            trace = "".join(
                f'  File "{name}", line 2, in f\n'
                for name in (base / "outside.py", "link.py", "../outside.py", ".hidden.py")
            )
            self.assertEqual(locate(root, trace), [])

    def test_input_limit(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                locate(Path(d), "a" * (MAX_INPUT + 1))
