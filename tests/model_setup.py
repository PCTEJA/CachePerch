"""Offline unit checks of the pinned-model installer."""
from hashlib import sha256
from http.client import IncompleteRead
from io import BytesIO
from pathlib import Path
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from io import StringIO
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import model_setup as model


class ModelSetup(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "model space" / "test.gguf"
        self.good = b"GGUF-test-checkpoint"
        expected = patch.multiple(model, BYTES=len(self.good), SHA256=sha256(self.good).hexdigest())
        expected.start()
        self.addCleanup(expected.stop)

    def test_explicit_fetch_and_offline_reverify(self):
        with patch.object(model, "urlopen", return_value=BytesIO(self.good)) as open_url:
            self.assertEqual(model.prepare(self.path, fetch=True), self.path.resolve())
            self.assertEqual(model.prepare(self.path), self.path.resolve())
            self.assertEqual(model.prepare(self.path, fetch=True), self.path.resolve())
            self.assertEqual(self.path.read_bytes(), self.good)
            open_url.assert_called_once()
            self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_verify_missing_does_not_download(self):
        with patch.object(model, "urlopen") as open_url:
            with self.assertRaisesRegex(ValueError, "No checkpoint"):
                model.prepare(self.path)
            open_url.assert_not_called()
            self.assertFalse(self.path.parent.exists())

    def test_corrupt_download_cannot_leave_an_installed_file(self):
        for body in (self.good[:-1], self.good + b"x", b"x" * len(self.good)):
            with patch.object(model, "urlopen", return_value=BytesIO(body)):
                with self.assertRaises(ValueError):
                    model.prepare(self.path, fetch=True)
            self.assertEqual(list(self.path.parent.iterdir()), [])

    def test_existing_file_is_not_replaced(self):
        self.path.parent.mkdir()
        corrupt = b"z" * len(self.good)
        self.path.write_bytes(corrupt)
        with patch.object(model, "urlopen") as open_url:
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                model.prepare(self.path, fetch=True)
            open_url.assert_not_called()
        self.assertEqual(self.path.read_bytes(), corrupt)

    def test_file_created_by_other_process_is_not_replaced(self):
        def late_file(*args, **kwargs):
            self.path.write_bytes(b"other")
            return BytesIO(self.good)
        with patch.object(model, "urlopen", side_effect=late_file):
            with self.assertRaisesRegex(ValueError, "Wrong size"):
                model.prepare(self.path, fetch=True)
        self.assertEqual(self.path.read_bytes(), b"other")
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_interrupted_http_transfer_is_cleaned_up_and_explained(self):
        class Interrupted(BytesIO):
            def read(self, size=-1):
                if self.tell():
                    raise IncompleteRead(b"fragment", 100)
                return super().read(4)

        with patch.object(model, "urlopen", return_value=Interrupted(self.good)), \
                patch.object(sys, "argv", ["model_setup.py", "--fetch", "--path", str(self.path)]), \
                redirect_stderr(StringIO()) as error, self.assertRaises(SystemExit) as status:
            model.main()
        self.assertEqual(status.exception.code, 1)
        self.assertIn("IncompleteRead", error.getvalue())
        self.assertEqual(list(self.path.parent.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
