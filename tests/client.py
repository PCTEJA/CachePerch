"""Exercise the client framing with in-memory streams, including incomplete replies."""
import io
import queue
import sys
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cacheperch import ContextExceeded, Engine, conversation, render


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


    def test_native_context_refusal_leaves_next_request_readable(self):
        frames = (b"ERROR 1 CONTEXT_EXCEEDED prompt_tokens=90 requested=4 capacity=80\n"
                  b"ACCEPT 2\nDATA 2 1\ny\nDONE 2 STAT 1 10 0 0 4 0\n")
        engine = engine_for(frames)
        with self.assertRaisesRegex(ContextExceeded, "prompt_tokens=90"):
            engine.ask("first", 4)
        self.assertEqual(engine.ask("second", 4)[0], "y")

    def test_oversized_prompt_is_not_written(self):
        engine = engine_for(b"")
        with self.assertRaisesRegex(ContextExceeded, "1 MiB"):
            engine.ask("x" * (1024 * 1024 + 1), 4)
        self.assertEqual(engine.proc.stdin.getvalue(), b"")

    def test_context_error_after_accept_is_not_recoverable(self):
        engine = engine_for(b"ACCEPT 1\nERROR 1 CONTEXT_EXCEEDED\n")
        with self.assertRaises(RuntimeError) as caught:
            engine.ask("first", 4)
        self.assertNotIsInstance(caught.exception, ContextExceeded)

    def run_chat(self, inputs, keep_turns=None):
        prompts = []

        def fake_ask(prompt, cap, emit):
            prompts.append(prompt)
            if "oversize" in prompt:
                raise ContextExceeded("Too long.")
            emit("ok")
            return "ok", {}

        stderr = io.StringIO()
        with patch("builtins.input", side_effect=inputs), redirect_stdout(io.StringIO()), redirect_stderr(stderr):
            conversation(SimpleNamespace(ask=fake_ask), cap=10, interactive=True, keep_turns=keep_turns)
        return prompts, stderr.getvalue()

    def test_refusal_drop_and_reset_are_transactional(self):
        prompts, stderr = self.run_chat(["one", "two", "oversize", "three", "/drop", "four",
                                         "/reset", "/drop", "five", "/exit"])
        self.assertIn("Use /drop or /reset", stderr)
        self.assertIn("no saved exchanges", stderr)
        self.assertEqual(prompts[3], render([("user", "one"), ("assistant", "ok"),
                                          ("user", "two"), ("assistant", "ok"), ("user", "three")]))
        self.assertEqual(prompts[4], render([("user", "two"), ("assistant", "ok"),
                                          ("user", "three"), ("assistant", "ok"), ("user", "four")]))
        self.assertEqual(prompts[5], render([("user", "five")]))

    def test_history_windows(self):
        for limit in (0, 1, 2):
            with self.subTest(limit=limit):
                prompts, stderr = self.run_chat(["one", "two", "three", "four", "/exit"], limit)
                prior = [turn for name in ["one", "two", "three"][3-limit:]
                         for turn in [("user", name), ("assistant", "ok")]]
                self.assertEqual(prompts[-1], render(prior + [("user", "four")]))
                self.assertEqual(stderr, "")

    def test_noninteractive_refusal_is_not_swallowed(self):
        with self.assertRaises(ContextExceeded), patch.object(Engine, "ask", side_effect=ContextExceeded):
            conversation(Engine.__new__(Engine), cap=4, interactive=False, question="hello")


if __name__ == "__main__":
    unittest.main()
