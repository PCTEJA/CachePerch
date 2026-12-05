"""Exercise the client framing with in-memory streams, including incomplete replies."""
import io
import queue
import sys
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cacheperch import Engine, render


def engine_for(frames):
    engine = Engine.__new__(Engine)
    engine.proc = SimpleNamespace(stdin=io.BytesIO(), stdout=io.BytesIO(frames))
    engine.queue = queue.Queue()
    engine.finished = threading.Event()
    engine.timeout = 2
    engine.request_id = 0
    engine._read()
    return engine


class ClientProtocol(unittest.TestCase):
    def test_utf8_spans_two_frames(self):
        frames = (b"ACCEPT 1\nDATA 1 1\n\xe2\nDATA 1 2\n\x82\xac\n"
                  b"DONE 1 STAT 2 10.5 0 0 3 0\n")
        engine = engine_for(frames)
        chunks = []
        reply, stats = engine.ask("hello", 10, chunks.append)
        self.assertEqual((reply, chunks), ("\u20ac", ["\u20ac"]))
        self.assertEqual(stats["generated_tokens"], 2)
        self.assertTrue(engine.proc.stdin.getvalue().endswith(b"\nhello\n"))

    def test_incomplete_or_unrelated_reply(self):
        cases = (
            b"ACCEPT 1\nDATA 1 1\nx\n",
            b"ACCEPT 1\nDATA 1 3\nx",
            b"ACCEPT 2\n",
            b"DATA 1 1\nx\n",
            b"ERROR 1 refused\n",
            b"DONE 1 STAT 0 0 0 0 1 0\n",
        )
        for frames in cases:
            with self.subTest(frames=frames), self.assertRaises(RuntimeError):
                engine_for(frames).ask("hello", 4)

    def test_chat_history(self):
        prompt = render([("user", "one"), ("assistant", "two"), ("user", "three")])
        self.assertEqual(prompt, "<|im_start|>user\none<|im_end|>\n"
                         "<|im_start|>assistant\ntwo<|im_end|>\n"
                         "<|im_start|>user\nthree<|im_end|>\n<|im_start|>assistant\n")


if __name__ == "__main__":
    unittest.main()
