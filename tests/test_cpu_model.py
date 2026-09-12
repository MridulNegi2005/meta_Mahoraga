"""CPU inference must use the trained adapter and report fallback honestly."""
import tempfile
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

import api
from cpu_model import CpuModel
from env.mahoraga_env import MahoragaEnv


class CpuModelTests(unittest.TestCase):
    def test_missing_adapter_does_not_start_base_only_model(self):
        model = CpuModel()
        with tempfile.TemporaryDirectory() as tmp, patch("cpu_model.subprocess.Popen") as launch:
            model.base = Path(tmp) / "base.gguf"
            model.base.touch()
            model.adapter = Path(tmp) / "absent.gguf"
            with self.assertRaises(FileNotFoundError):
                model.load()
            launch.assert_not_called()

    def test_disabled_adapter_is_rejected_and_process_stopped(self):
        model = CpuModel()
        process = Mock()
        process.poll.return_value = None
        with tempfile.TemporaryDirectory() as tmp:
            model.base = model.adapter = Path(tmp) / "fixture.gguf"
            model.base.touch()
            with patch("cpu_model.subprocess.Popen", return_value=process), \
                 patch.object(model, "request", side_effect=[{"status":"ok"}, [{"scale":0}]]):
                with self.assertRaisesRegex(RuntimeError, "not activated"):
                    model.load()
        self.assertFalse(model.loaded)
        process.terminate.assert_called_once()
        model.process = None

    def test_cpu_action_is_constrained_and_parsed(self):
        model = CpuModel()
        model.loaded = True
        model.process = Mock()
        model.process.poll.return_value = None
        response = {"choices":[{"message":{"content":"3"}}]}
        with patch.object(model, "request", return_value=response) as request:
            self.assertEqual(model.choose("state"), "3")
        body = request.call_args.args[1]
        self.assertEqual(body["grammar"], "root ::= [0-4]")
        self.assertEqual(body["max_tokens"], 1)
        self.assertTrue(body["cache_prompt"])
        model.process = None

    def test_api_calls_cpu_adapter_and_returns_llm_policy(self):
        engine = MahoragaEnv(difficulty="hard")
        engine.reset(seed=44)
        with patch.dict("os.environ", {"MAHORAGA_LLM_BACKEND":"llama-cpp", "MAHORAGA_POLICY":"auto"}), \
             patch.object(api, "llm_loaded", False), patch.object(api, "llm_error", None), \
             patch.object(api.cpu_model, "load", return_value=True), \
             patch.object(api.cpu_model, "choose", return_value="3") as choose:
            self.assertEqual(api.choose_action(engine), (3, "llm", "3"))
            self.assertIn("Enemy HP: 1000", choose.call_args.args[0])

    def test_static_prompt_precedes_changing_state_for_cache(self):
        engine = MahoragaEnv()
        first = api.build_prompt(engine._get_state())
        engine.step(0)
        second = api.build_prompt(engine._get_state())
        self.assertEqual(first.split("Current State:")[0], second.split("Current State:")[0])
        self.assertNotEqual(first, second)


if __name__ == "__main__":
    unittest.main()
