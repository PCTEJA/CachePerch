"""No checkpoints, downloads or optional dependencies required."""
from hashlib import sha256
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments"))
import context
import qwen4_cpu as cpu


class TestExperiment(unittest.TestCase):
    def test_context_preserves_records_and_order(self):
        rows = [{"case_identifier": i, "region_name": "東京"} for i in range(80)]
        source = json.dumps(rows, ensure_ascii=False, indent=2)
        calls = []

        def transform(raw):
            batch = json.loads(raw)
            self.assertLessEqual(len(raw.encode("utf-8")), 1024)
            calls.extend(batch)
            return json.dumps(f"[{len(batch)}]{{case_identifier:int,region_name:string}}\n"
                              + "\n".join(f"{x['case_identifier']},東京" for x in batch))

        result, count = context.prepare(source, transform, 1024)
        self.assertGreater(count, 1)
        self.assertEqual(calls, rows)
        blocks = json.loads(result)
        self.assertEqual(len(blocks), count)
        self.assertTrue(all(b["format"] == "typed-csv" for b in blocks))
        self.assertIn("79,東京", blocks[-1]["data"])
        self.assertLess(len(result.encode()), len(source.encode()))

    def test_invalid_or_unsafe_falls_back(self):
        source = '[ {"id":9007199254740993, "val":"literal"} ]'
        for candidate in ('"[1]{id:int,val:string}\\n9007199254740992,literal"',
                          '"[0]{id:int,val:string}\\n"',
                          '"<<ccr:sentinel>>"', '"[1]{id:int,val:string}\\n9007199254740993,altered"'):
            self.assertEqual(context.prepare(source, lambda _: candidate), (source, 0))
        for text in ('[{"dup":1,"dup":2}]', '[{"x":NaN}]', '{broken',
                     '[{"long":"' + "界" * 1024 + '"}]', '["not objects"]'):
            self.assertEqual(context.prepare(text, lambda _: self.fail("unsafe transform called"), 1024),
                             (text, 0))
        def fail(_):
            raise RuntimeError("optional engine failed")
        self.assertEqual(context.prepare(source, fail), (source, 0))

    def test_table_parser(self):
        self.assertEqual(context._verified_table('[{"col":"x,y","ok":true}]',
                         '"[1]{col:string,ok:bool}\\n\\"x,y\\",true"'),
                         '[1]{col:string,ok:bool}\n"x,y",true')
        self.assertIsNone(context._verified_table('[{"col":"123"}]', '"[1]{col:int}\\n123"'))

    def test_pinned_shard_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.gguf"
            spec = {"files": [["x.gguf", 4, sha256(b"GGUF").hexdigest()]]}
            with patch.dict(cpu.LOCK, spec):
                with self.assertRaisesRegex(ValueError, "wrong-size"):
                    cpu.model_path(Path(tmp))
                path.write_bytes(b"GGUF")
                self.assertEqual(cpu.model_path(Path(tmp), True), path.resolve())
                path.write_bytes(b"FAKE")
                with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                    cpu.model_path(Path(tmp), True)

    def test_stream_records_token_limit_and_requires_finish_reason(self):
        runner = cpu.LocalServer(Path("unused"), Path("unused"))
        runner.load_s = 0
        response = Mock(status=200)
        client = Mock()
        client.getresponse.return_value = response
        payload = {"choices": [{"delta": {"content": "token"}, "finish_reason": None}]}
        end = {"choices": [{"delta": {}, "finish_reason": "length"}],
               "usage": {"prompt_tokens": 5, "completion_tokens": 1}}
        def stream(events):
            return io.BytesIO(b"".join(b"data: " + json.dumps(e).encode() + b"\n"
                                      for e in events) + b"data: [DONE]\n")
        with patch.object(runner, "connect", return_value=client):
            response.readline = stream([payload, end]).readline
            got = []
            stats = runner.ask("question", "attachment", 1, got.append)
            self.assertEqual(got, ["token"])
            self.assertEqual(stats["finish_reason"], "length")
            self.assertEqual(stats["prompt_tokens"], 5)
            response.readline = stream([payload]).readline
            with self.assertRaisesRegex(RuntimeError, "Incomplete"):
                runner.ask("question", "", 1, got.append)

    def test_server_child_does_not_inherit_flags(self):
        with patch.dict(cpu.os.environ, {"LLAMA_ARG_AGENT":"1", "HTTP_PROXY":"http://example.org",
                                         "HF_TOKEN":"credential"}):
            self.assertTrue({"LLAMA_ARG_AGENT", "HTTP_PROXY", "HF_TOKEN"}.isdisjoint(cpu.process_env()))


if __name__ == "__main__":
    unittest.main()
