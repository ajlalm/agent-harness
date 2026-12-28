"""Runs without a key or network: the HTTP call is faked. Run: python -m unittest -b"""
import http.client
import io
import json
import os
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

import harness


def answer(*parts, finish="STOP"):
    data = {"candidates": [{"content": {"role": "model", "parts": list(parts)}, "finishReason": finish}]}
    return io.BytesIO(json.dumps(data).encode())


def text(words):
    return {"text": words}


def call(name, **fields):
    return {"functionCall": {"name": name, "args": {}}, **fields}


def sent(urlopen, index=-1):
    return json.loads(urlopen.call_args_list[index].args[0].data)


@patch.dict("os.environ", {"GEMINI_API_KEY": "fake\n"})
@patch("urllib.request.urlopen")
class HarnessTest(unittest.TestCase):
    def test_second_turn_resends_everything_unedited(self, urlopen):
        asks = call("no_such_tool", thoughtSignature="abc")
        urlopen.side_effect = [answer(asks), answer(text("one")), answer(asks), answer(text("two"))]
        history = []
        harness.run_turn(history, "first")
        reply, _ = harness.run_turn(history, "second")

        self.assertEqual(reply, "two")
        contents = sent(urlopen)["contents"]
        self.assertEqual([message["role"] for message in contents], ["user", "model", "user", "model"] + ["user", "model", "user"])
        self.assertEqual(contents[1]["parts"], [asks])

    def test_first_step_must_use_a_tool(self, urlopen):
        urlopen.side_effect = [answer(call("no_such_tool")), answer(text("done"))]
        harness.run_turn([], "hello")
        modes = [sent(urlopen, i)["toolConfig"]["functionCallingConfig"]["mode"] for i in (0, 1)]
        self.assertEqual(modes, ["ANY", "AUTO"])

    def test_out_of_scope_never_shows_the_models_words(self, urlopen):
        for parts in ([call("out_of_scope")], [text("Paris"), call("out_of_scope")], [text("Paris")]):
            urlopen.side_effect = [answer(*parts)]
            history = []
            reply, _ = harness.run_turn(history, "What is the capital of France?")
            self.assertEqual((reply, history), (harness.REFUSAL, []))

    def test_only_one_tool_runs_per_step(self, urlopen):
        urlopen.side_effect = [answer(call("check_memory"), call("check_cpu")), answer(text("done"))]
        ran = []
        with patch("harness.run_tool", side_effect=lambda c: ran.append(c["name"]) or harness.respond(c, {"result": 1})):
            harness.run_turn([], "slow")
        self.assertEqual(ran, ["check_memory"])
        results = [part["functionResponse"] for part in sent(urlopen)["contents"][2]["parts"]]
        self.assertEqual([r["name"] for r in results], ["check_memory", "check_cpu"])  # every call gets an answer
        self.assertIn("error", results[1]["response"])

    def test_after_ten_steps_the_model_must_answer(self, urlopen):
        urlopen.side_effect = [answer(call("no_such_tool")) for _ in range(10)] + [answer(text("weak evidence"))]
        self.assertEqual(harness.run_turn([], "slow")[0], "weak evidence")
        modes = [sent(urlopen, i)["toolConfig"]["functionCallingConfig"]["mode"] for i in range(11)]
        self.assertEqual(modes, ["ANY"] + ["AUTO"] * 9 + ["NONE"])

    def test_report_is_saved_only_after_an_investigation(self, urlopen):
        with tempfile.TemporaryDirectory() as folder, patch("harness.REPORTS", Path(folder) / "reports"):
            files_only = [{"role": "user", "parts": [harness.respond({"name": "manage_files"}, {"result": []})]}]
            self.assertIsNone(harness.save_report("list files", files_only, "none"))
            clue = [{"role": "user", "parts": [harness.respond({"name": "check_memory"}, {"result": {"free_gb": 1.5}})]}]
            report = harness.save_report("Why slow?", clue, "Likely cause: low RAM").read_text(encoding="utf-8")
        for expected in ("Why slow?", "Likely cause: low RAM", "check_memory", '"free_gb": 1.5'):
            self.assertIn(expected, report)

    def test_failed_turn_leaves_history_unchanged(self, urlopen):
        blocked = io.BytesIO(json.dumps({"promptFeedback": {"blockReason": "SAFETY"}}).encode())
        for bad in (blocked, answer(text("half an ans"), finish="MAX_TOKENS")):
            urlopen.side_effect = [bad]
            history = []
            with self.assertRaises(RuntimeError):
                harness.run_turn(history, "hello")
            self.assertEqual(history, [])

    def test_network_failure_is_reported(self, urlopen):
        for bad in (TimeoutError("timed out"), http.client.IncompleteRead(b""), io.BytesIO(b"<html>")):
            urlopen.side_effect = [bad]
            with self.assertRaisesRegex(RuntimeError, "Could not reach Gemini"):
                harness.run_turn([], "hello")

    def test_googles_error_message_is_shown(self, urlopen):
        urlopen.side_effect = urllib.error.HTTPError("url", 503, "Unavailable", {}, io.BytesIO(b"high demand"))
        with self.assertRaisesRegex(RuntimeError, "HTTP 503: high demand"):
            harness.run_turn([], "hello")

    def test_line_break_after_the_key_is_removed(self, urlopen):
        urlopen.side_effect = [answer(call("out_of_scope"))]
        harness.run_turn([], "hello")
        self.assertEqual(urlopen.call_args.args[0].get_header("X-goog-api-key"), "fake")

    def test_tool_result_goes_back_to_the_model(self, urlopen):
        asks = {"functionCall": {"name": "no_such_tool", "args": {}, "id": "7"}}
        urlopen.side_effect = [answer(asks), answer(text("Sorry"))]
        history = []
        self.assertEqual(harness.run_turn(history, "hello")[0], "Sorry")
        message = sent(urlopen)["contents"][2]
        result = message["parts"][0]["functionResponse"]
        self.assertEqual((message["role"], result["name"], result["id"]), ("user", "no_such_tool", "7"))
        self.assertIn("error", result["response"])
        self.assertEqual(len(history), 4)

    def test_endless_tool_calls_are_stopped(self, urlopen):
        urlopen.side_effect = lambda *args, **kwargs: answer(call("no_such_tool"))
        history = []
        with self.assertRaisesRegex(RuntimeError, "Stopped after"):
            harness.run_turn(history, "hello")
        self.assertEqual((urlopen.call_count, history), (harness.MAX_STEPS + 1, []))

    def test_ctrl_c_cancels_the_reply_but_not_the_chat(self, urlopen):
        urlopen.side_effect = KeyboardInterrupt
        with patch("builtins.input", side_effect=["hello", "exit"]) as typed, patch("sys.argv", ["harness.py"]):
            harness.main()
        self.assertEqual(typed.call_count, 2)


class LoadEnvTest(unittest.TestCase):
    def test_reads_values_and_keeps_existing_variables(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict("os.environ", {"ALREADY_SET": "shell"}, clear=True):
            path = Path(folder) / ".env"
            harness.load_env(path)  # a missing file is fine
            path.write_text('PLAIN=a=b \n# OLD=no\n\nQUOTED = "c d"\nALREADY_SET=file\n', encoding="utf-8-sig")
            harness.load_env(path)
            self.assertEqual(dict(os.environ), {"PLAIN": "a=b", "QUOTED": "c d", "ALREADY_SET": "shell"})


if __name__ == "__main__":
    unittest.main()
