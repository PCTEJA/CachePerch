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
from lookup import LookupError, encode, exact_lookup
from benchmark import score, summarize
from prefix_benchmark import score_trial


class TestExperiment(unittest.TestCase):
    def test_exact_lookup_does_not_coerce_type_or_round(self):
        rows = ('[{"id":"001","answer":"zero"},{"id":"1","answer":"text"},'
                '{"id":1,"answer":9007199254740993456789},{"id":true,"answer":null},'
                '{"id":"float","answer":0.123456789012345678901}]')
        cases = [('"001"', '"zero"'), ('"1"', '"text"'), ('1', '9007199254740993456789'),
                 ('true', 'null'), ('"float"', '0.123456789012345678901')]
        for needle, answer in cases:
            self.assertEqual(encode(exact_lookup(rows, "id", needle, "answer")["value"]), answer)
        for needle, code in [('1.0', 'unsupported_key_type'), ('2', 'record_not_found')]:
            with self.assertRaisesRegex(LookupError, code):
                exact_lookup(rows, "id", needle, "answer")
        with self.assertRaisesRegex(LookupError, 'field_type_mismatch'):
            exact_lookup(rows, "id", '"float"', "answer", "integer")

    def test_exact_lookup_abstains_on_bad_tail_or_ambiguous_id(self):
        for source, expected in [('[{"id":1,"x":"a"},{} trailing]', 'invalid_json'),
                                 ('[{"id":1,"x":"a"},{"id":1}]','ambiguous_key'),
                                 ('[{"id":1,"id":2}]','invalid_json'),
                                 ('[{"id":1}]','field_not_found')]:
            with self.assertRaisesRegex(LookupError, expected):
                exact_lookup(source, "id", "1", "x")

    def test_batch_overflow_keeps_worker_and_timeout_stops_batch(self):
        runner = Mock()
        def ask(question, attachment, cap, emit):
            self.assertEqual(attachment, 'fixed context')
            if question == 'long':
                raise cpu.ContextOverflow('overflow')
            if question == 'hang':
                raise TimeoutError('timeout')
            emit(question)
            return {"finish_reason": "stop"}
        runner.ask.side_effect = ask
        result = list(cpu.run_batch(runner, [('1','long'), ('2','go'), ('3','hang'), ('4','skip')],
                                    'fixed context', 16))
        self.assertEqual([r['status'] for r in result], ['context_overflow', 'ok', 'timeout', 'unrun'])
        self.assertEqual(result[1]['answer'], 'go')
        self.assertEqual(runner.ask.call_count, 3)

    def test_benchmark_never_promotes_an_incorrect_faster_answer(self):
        gold = context._decode('{"answer":1,"record_id":"F"}')
        wrong = {"status":"ok","answer":'{"answer":true,"record_id":"F"}'}
        self.assertFalse(score(wrong, gold))
        self.assertTrue(score(dict(wrong, answer='{"record_id":"F","answer":1}'), gold))
        self.assertFalse(score(dict(wrong, status='nonstop_finish',
                                    answer='{"record_id":"F","answer":1}'), gold))
        trials = [{"mode":mode, "pair":1,
                   "records":[{"id":"id", "correct":correct, "metrics":{"request_ttft_s":ttft}}],
                   "preparation":{"compression_s":0.01}}
                  for mode, correct, ttft in [('off',True,2), ('headroom',False,1)]]
        self.assertEqual(summarize(trials, ['id'], 1)['timing_gate'], 'blocked_by_quality')
        trials[1]['records'][0]['correct'] = True
        self.assertEqual(summarize(trials, ['id'], 1)['timing_gate'], 'eligible_for_followup')
        trials[1]['records'][0]['metrics']['request_ttft_s'] = float('nan')
        self.assertEqual(summarize(trials, ['id'], 1)['timing_gate'], 'incomplete_timing')
        self.assertEqual(summarize(trials[:1], ['id'], 1)['quality_gate'], 'failed')
        self.assertEqual(summarize(trials + trials[:1], ['id'], 1)['quality_gate'], 'failed')
        self.assertTrue(score(dict(wrong, answer='{"answer":{"b":2,"a":1},"record_id":"F"}'),
                              context._decode('{"answer":{"a":1,"b":2},"record_id":"F"}')))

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

    def test_prefix_mode_uses_same_layout_and_rejects_changed_attachment(self):
        lazy = cpu.LocalServer(Path("unused"), Path("unused"), reuse_prefix=True)
        control = cpu.LocalServer(Path("unused"), Path("unused"), attachment_first=True)
        response = Mock(status=200)
        client = Mock()
        client.getresponse.return_value = response
        request_bodies = []
        for runner in (lazy, control):
            runner.load_s = 0
            response.readline = io.BytesIO(
                b'data: {"choices":[{"delta":{"content":"ok"},"finish_reason":"stop"}],'
                b'"timings":{"cache_n":12,"prompt_n":3}}\ndata: [DONE]\n').readline
            with patch.object(runner, "connect", return_value=client):
                metrics = runner.ask("Which value?", "A fixed artifact", 8, lambda _: None)
            request_bodies.append(json.loads(client.request.call_args.args[2]))
            self.assertEqual(metrics["cached_prompt_tokens"], 12)
            self.assertEqual(metrics["evaluated_prompt_tokens"], 3)
        self.assertEqual(request_bodies[0]["messages"], request_bodies[1]["messages"])
        self.assertTrue(request_bodies[0]["cache_prompt"])
        self.assertFalse(request_bodies[1]["cache_prompt"])
        self.assertLess(request_bodies[0]["messages"][0]["content"].index("A fixed artifact"),
                        request_bodies[0]["messages"][0]["content"].index("Which value?"))
        with patch.object(lazy, "connect") as connect:
            with self.assertRaisesRegex(ValueError, "fixed nonempty attachment"):
                lazy.ask("Which value?", "a different artifact", 8, lambda _: None)
            connect.assert_not_called()

    def test_prefix_gate_preserves_strict_format_and_canary(self):
        trial = {"label": "Maple", "records": [
            {"id": "attachment", "status": "ok", "answer": "Maple"},
            {"id": "python", "status": "ok", "answer": "3"},
            {"id": "math", "status": "ok", "answer": "2 + 3 = 5"},
        ]}
        score_trial(trial)
        self.assertTrue(trial["answers_correct"])
        self.assertFalse(trial["format_correct"])
        trial["records"][2]["answer"] = "5"
        score_trial(trial)
        self.assertTrue(trial["format_correct"])
        trial["records"][0]["answer"] = "Cedar"
        score_trial(trial)
        self.assertFalse(trial["answers_correct"])

    def test_server_child_does_not_inherit_flags(self):
        with patch.dict(cpu.os.environ, {"LLAMA_ARG_AGENT":"1", "HTTP_PROXY":"http://example.org",
                                         "HF_TOKEN":"credential"}):
            self.assertTrue({"LLAMA_ARG_AGENT", "HTTP_PROXY", "HF_TOKEN"}.isdisjoint(cpu.process_env()))


if __name__ == "__main__":
    unittest.main()
