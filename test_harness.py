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


def ask(agent, question="Is there a problem?"):
    return {"functionCall": {"name": "ask_agent", "args": {"agent": agent, "question": question}}}


def http_error(code, body):
    return urllib.error.HTTPError("url", code, "error", {}, io.BytesIO(body))


def sent(urlopen, index=-1):
    return json.loads(urlopen.call_args_list[index].args[0].data)


@patch.dict("os.environ", {"GEMINI_API_KEY": "fake\n"})
@patch("urllib.request.urlopen")
class HarnessTest(unittest.TestCase):
    def test_second_turn_resends_everything_unedited(self, urlopen):
        asks = call("no_such_tool", thoughtSignature="abc")
        urlopen.side_effect = [answer(asks), answer(text("one")), answer(asks), answer(text("two"))]
        history = []
        harness.run_turn(history, "first", harness.ORCHESTRATOR)
        reply, _ = harness.run_turn(history, "second", harness.ORCHESTRATOR)

        self.assertEqual(reply, "two")
        contents = sent(urlopen)["contents"]
        self.assertEqual([message["role"] for message in contents], ["user", "model", "user", "model"] + ["user", "model", "user"])
        self.assertEqual(contents[1]["parts"], [asks])

    def test_first_step_must_use_a_tool(self, urlopen):
        urlopen.side_effect = [answer(call("no_such_tool")), answer(text("done"))]
        harness.run_turn([], "hello", harness.ORCHESTRATOR)
        modes = [sent(urlopen, i)["toolConfig"]["functionCallingConfig"]["mode"] for i in (0, 1)]
        self.assertEqual(modes, ["ANY", "AUTO"])

    def test_out_of_scope_never_shows_the_models_words(self, urlopen):
        for parts in ([call("out_of_scope")], [text("Paris"), call("out_of_scope")], [text("Paris")]):
            urlopen.side_effect = [answer(*parts)]
            history = []
            reply, _ = harness.run_turn(history, "What is the capital of France?", harness.ORCHESTRATOR)
            self.assertEqual((reply, history), (harness.REFUSAL, []))

    def test_only_one_tool_runs_per_step(self, urlopen):
        urlopen.side_effect = [answer(call("check_memory"), call("check_cpu")), answer(text("done"))]
        ran = []
        with patch("harness.run_tool", side_effect=lambda c, agent: ran.append(c["name"]) or harness.respond(c, {"result": 1})):
            harness.run_turn([], "slow", harness.ORCHESTRATOR)
        self.assertEqual(ran, ["check_memory"])
        results = [part["functionResponse"] for part in sent(urlopen)["contents"][2]["parts"]]
        self.assertEqual([r["name"] for r in results], ["check_memory", "check_cpu"])  # every call gets an answer
        self.assertIn("error", results[1]["response"])

    def test_after_ten_steps_the_model_must_answer(self, urlopen):
        urlopen.side_effect = [answer(call("no_such_tool")) for _ in range(10)] + [answer(text("weak evidence"))]
        self.assertEqual(harness.run_turn([], "slow", harness.ORCHESTRATOR)[0], "weak evidence")
        modes = [sent(urlopen, i)["toolConfig"]["functionCallingConfig"]["mode"] for i in range(11)]
        self.assertEqual(modes, ["ANY"] + ["AUTO"] * 9 + ["NONE"])

    def test_report_is_saved_only_after_an_investigation(self, urlopen):
        with tempfile.TemporaryDirectory() as folder, patch("harness.REPORTS", Path(folder) / "reports"):
            files_only = [{"role": "user", "parts": [harness.respond({"name": "manage_files"}, {"result": []})]}]
            self.assertIsNone(harness.save_report("list files", files_only, "none"))
            found = {"agent": "memory", "summary": "RAM is full.", "clues": [{"tool": "check_memory", "result": {"free_gb": 1.5}}]}
            clue = [{"role": "user", "parts": [harness.respond({"name": "ask_agent"}, {"result": found})]}]
            report = harness.save_report("Why slow?", clue, "Likely cause: low RAM").read_text(encoding="utf-8")
        for expected in ("Why slow?", "Likely cause: low RAM", "memory agent", "RAM is full.", "check_memory", '"free_gb": 1.5'):
            self.assertIn(expected, report)

    def test_failed_turn_leaves_history_unchanged(self, urlopen):
        blocked = io.BytesIO(json.dumps({"promptFeedback": {"blockReason": "SAFETY"}}).encode())
        for bad in (blocked, answer(text("half an ans"), finish="MAX_TOKENS")):
            urlopen.side_effect = [bad]
            history = []
            with self.assertRaises(RuntimeError):
                harness.run_turn(history, "hello", harness.ORCHESTRATOR)
            self.assertEqual(history, [])

    def test_network_failure_is_reported(self, urlopen):
        for bad in (TimeoutError("timed out"), http.client.IncompleteRead(b""), io.BytesIO(b"<html>")):
            urlopen.side_effect = [bad]
            with self.assertRaisesRegex(RuntimeError, "Could not reach Gemini"):
                harness.run_turn([], "hello", harness.ORCHESTRATOR)

    def test_googles_error_message_is_shown(self, urlopen):
        urlopen.side_effect = [http_error(400, b"bad key")]
        with self.assertRaisesRegex(RuntimeError, "HTTP 400: bad key"):
            harness.run_turn([], "hello", harness.ORCHESTRATOR)

    def test_line_break_after_the_key_is_removed(self, urlopen):
        urlopen.side_effect = [answer(call("out_of_scope"))]
        harness.run_turn([], "hello", harness.ORCHESTRATOR)
        self.assertEqual(urlopen.call_args.args[0].get_header("X-goog-api-key"), "fake")

    def test_tool_result_goes_back_to_the_model(self, urlopen):
        asks = {"functionCall": {"name": "no_such_tool", "args": {}, "id": "7"}}
        urlopen.side_effect = [answer(asks), answer(text("Sorry"))]
        history = []
        self.assertEqual(harness.run_turn(history, "hello", harness.ORCHESTRATOR)[0], "Sorry")
        message = sent(urlopen)["contents"][2]
        result = message["parts"][0]["functionResponse"]
        self.assertEqual((message["role"], result["name"], result["id"]), ("user", "no_such_tool", "7"))
        self.assertIn("error", result["response"])
        self.assertEqual(len(history), 4)

    def test_endless_tool_calls_are_stopped(self, urlopen):
        urlopen.side_effect = lambda *args, **kwargs: answer(call("no_such_tool"))
        history = []
        with self.assertRaisesRegex(RuntimeError, "stopped after"):
            harness.run_turn(history, "hello", harness.ORCHESTRATOR)
        self.assertEqual((urlopen.call_count, history), (harness.ORCHESTRATOR.max_steps + 1, []))

    def test_specialist_has_its_own_memory_prompt_and_tools(self, urlopen):
        urlopen.side_effect = [answer(ask("memory", "How full is the RAM?")),  # orchestrator
                               answer(call("check_memory")), answer(text("RAM is fine.")),  # memory specialist
                               answer(text("All good."))]  # orchestrator again
        history = []
        harness.run_turn(history, "my private chat", harness.ORCHESTRATOR)

        first, special, back = sent(urlopen, 0), sent(urlopen, 1), sent(urlopen, 3)
        names = [[d["name"] for d in body["tools"][0]["functionDeclarations"]] for body in (first, special)]
        self.assertEqual(names, [["out_of_scope", "ask_agent", "manage_files"], ["check_memory", "list_top_programs"]])
        self.assertIn("memory specialist", special["systemInstruction"]["parts"][0]["text"])
        self.assertEqual(special["contents"], [{"role": "user", "parts": [text("How full is the RAM?")]}])
        result = back["contents"][2]["parts"][0]["functionResponse"]["response"]["result"]
        self.assertEqual((result["agent"], result["summary"]), ("memory", "RAM is fine."))
        self.assertIn("used_percent", result["clues"][0]["result"])  # the raw numbers travel with the summary
        self.assertEqual(len(history), 4)  # the specialist's own steps are not in the main history

    def test_failing_specialist_does_not_stop_the_orchestrator(self, urlopen):
        for bad in ([answer(ask("printer"))], [answer(ask("cpu")), http_error(400, b"broken")],
                    [answer(ask("cpu")), answer(text("CPU is fine, trust me."))]):
            urlopen.side_effect = bad + [answer(text("Could not check it."))]
            self.assertEqual(harness.run_turn([], "slow", harness.ORCHESTRATOR)[0], "Could not check it.")
            self.assertIn("error", sent(urlopen)["contents"][2]["parts"][0]["functionResponse"]["response"])

    def test_waits_when_the_free_limit_is_reached(self, urlopen):
        limit = b'{"quotaId": "RequestsPerMinute", "retryDelay": "54s"}'
        urlopen.side_effect = [http_error(429, limit), http_error(503, b"busy"), answer(call("out_of_scope"))]
        with patch("time.sleep") as sleep:
            harness.run_turn([], "hello", harness.ORCHESTRATOR)
        self.assertEqual([c.args[0] for c in sleep.call_args_list], [55, 5])

    def test_does_not_wait_forever(self, urlopen):
        day, long = b'{"quotaId": "RequestsPerDay", "retryDelay": "9s"}', b'{"retryDelay": "4000s"}'
        for errors, waits in (([http_error(429, day)], 0), ([http_error(429, long)], 0),
                              ([http_error(503, b"") for _ in range(9)], harness.MAX_TRIES - 1)):
            urlopen.side_effect = errors
            with patch("time.sleep") as sleep, self.assertRaises(RuntimeError):
                harness.run_turn([], "hello", harness.ORCHESTRATOR)
            self.assertEqual(sleep.call_count, waits)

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
