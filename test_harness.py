"""Runs without a key or network: the HTTP call is faked. Run: python -m unittest -v"""
import http.client
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import harness


def reply(text, finish="STOP", **part_fields):
    part = {"text": text, **part_fields}
    return {"candidates": [{"content": {"role": "model", "parts": [part]}, "finishReason": finish}]}


@patch.dict("os.environ", {"GEMINI_API_KEY": "fake"})
@patch("urllib.request.urlopen")
class HarnessTest(unittest.TestCase):
    def test_second_turn_resends_everything_unedited(self, urlopen):
        urlopen.side_effect = [
            io.BytesIO(json.dumps(reply("Hi Sam", thoughtSignature="abc")).encode()),
            io.BytesIO(json.dumps(reply("Sam")).encode()),
        ]
        history = []
        harness.run_turn(history, "I am Sam")
        text, _ = harness.run_turn(history, "Who am I?")

        self.assertEqual(text, "Sam")
        sent = json.loads(urlopen.call_args.args[0].data)["contents"]
        self.assertEqual([message["role"] for message in sent], ["user", "model", "user"])
        self.assertEqual(sent[1]["parts"][0], {"text": "Hi Sam", "thoughtSignature": "abc"})

    def test_failed_turn_leaves_history_unchanged(self, urlopen):
        blocked = {"promptFeedback": {"blockReason": "SAFETY"}}
        for bad in (blocked, reply("half an ans", finish="MAX_TOKENS")):
            urlopen.side_effect = [io.BytesIO(json.dumps(bad).encode())]
            history = []
            with self.assertRaises(RuntimeError):
                harness.run_turn(history, "hello")
            self.assertEqual(history, [])

    def test_network_failure_is_reported(self, urlopen):
        for bad in (TimeoutError("timed out"), http.client.IncompleteRead(b""), io.BytesIO(b"<html>")):
            urlopen.side_effect = [bad]
            with self.assertRaisesRegex(RuntimeError, "Could not reach Gemini"):
                harness.run_turn([], "hello")

    def test_tool_result_goes_back_to_the_model(self, urlopen):
        call = {"functionCall": {"name": "no_such_tool", "args": {}, "id": "7"}, "thoughtSignature": "abc"}
        asks = {"candidates": [{"content": {"role": "model", "parts": [call]}, "finishReason": "STOP"}]}
        urlopen.side_effect = [io.BytesIO(json.dumps(data).encode()) for data in (asks, reply("Sorry"))]
        history = []
        text, _ = harness.run_turn(history, "hello")

        self.assertEqual(text, "Sorry")
        sent = json.loads(urlopen.call_args.args[0].data)["contents"]
        self.assertEqual(sent[1]["parts"], [call])
        result = sent[2]["parts"][0]["functionResponse"]
        self.assertEqual((sent[2]["role"], result["name"], result["id"]), ("user", "no_such_tool", "7"))
        self.assertIn("error", result["response"])
        self.assertEqual(len(history), 4)

    def test_endless_tool_calls_are_stopped(self, urlopen):
        call = {"functionCall": {"name": "no_such_tool"}}
        asks = {"candidates": [{"content": {"role": "model", "parts": [call]}, "finishReason": "STOP"}]}
        urlopen.side_effect = lambda *args, **kwargs: io.BytesIO(json.dumps(asks).encode())
        history = []
        with self.assertRaisesRegex(RuntimeError, "Stopped after"):
            harness.run_turn(history, "hello")
        self.assertEqual((urlopen.call_count, history), (harness.MAX_STEPS, []))

    def test_ctrl_c_cancels_the_reply_but_not_the_chat(self, urlopen):
        urlopen.side_effect = KeyboardInterrupt
        self.addCleanup(os.chdir, os.getcwd())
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
