"""Regression checks for encounter isolation and deployment safety."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.testclient import TestClient
import api
from encounters import EncounterStore
from env.mahoraga_env import MahoragaEnv


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.store = EncounterStore()
        self.store_patch = patch.object(api, "store", self.store)
        self.policy_patch = patch.dict("os.environ", {"MAHORAGA_POLICY":"rules"})
        self.store_patch.start()
        self.policy_patch.start()
        self.addCleanup(self.store_patch.stop)
        self.addCleanup(self.policy_patch.stop)
        self.client = TestClient(api.app)

    def reset(self, client=None, **args):
        response = (client or self.client).post("/api/reset", json=args)
        self.assertEqual(response.status_code, 200)
        return response.json()

    def step(self, state, **args):
        return self.client.post("/api/step", json={
            "encounter_id":state["encounter_id"],"revision":state["revision"],
            "player_action":"PHYSICAL",**args})

    def test_clients_are_isolated(self):
        a = self.reset(difficulty="hard")
        b = self.reset(TestClient(api.app), difficulty="easy")
        result = self.step(a).json()
        self.assertEqual(result["difficulty"], "hard")
        self.assertEqual(result["turn_number"], 1)
        self.assertEqual(self.store.get(b["encounter_id"]).env.turn_number, 0)

    def test_tabs_use_body_id_even_after_cookie_changes(self):
        a = self.reset(difficulty="easy")
        b = self.reset(difficulty="hard")
        self.assertNotEqual(a["encounter_id"], b["encounter_id"])
        self.assertEqual(self.step(a).json()["difficulty"], "easy")

    def test_invalid_request_does_not_mutate(self):
        state = self.reset()
        self.assertEqual(self.step(state, player_action="INVALID").status_code, 422)
        self.assertEqual(self.step(state).json()["turn_number"], 1)
        self.assertEqual(self.client.post("/api/reset", json={"difficulty":"oops"}).status_code, 422)

    def test_duplicate_revision_rejected(self):
        state = self.reset()
        self.assertEqual(self.step(state).status_code, 200)
        self.assertEqual(self.step(state).status_code, 409)
        self.assertEqual(self.store.get(state["encounter_id"]).revision, 1)

    def test_concurrent_duplicate_runs_once(self):
        state = self.reset()
        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses = list(pool.map(lambda _: self.step(state).status_code, range(2)))
        self.assertEqual(sorted(statuses), [200,409])
        self.assertEqual(self.store.get(state["encounter_id"]).env.turn_number, 1)

    def test_transaction_rolls_back_if_step_raises(self):
        state = self.reset()
        def broken(engine, *args, **kwargs):
            engine.turn_number = 123
            raise RuntimeError("Injected failure")
        with patch.object(MahoragaEnv, "step", broken):
            with self.assertRaises(RuntimeError):
                self.step(state)
        self.assertEqual(self.store.get(state["encounter_id"]).env.turn_number, 0)
        self.assertEqual(self.step(state).json()["revision"], 1)

    def test_finished_round_does_not_advance(self):
        state = self.reset()
        engine = self.store.get(state["encounter_id"]).env
        engine.agent_hp = 1
        result = self.step(state).json()
        self.assertTrue(result["done"])
        self.assertEqual(result["turn_log"]["mahoraga_action"], "No action")
        self.assertEqual(self.step(result).status_code, 409)

    def test_cookie_compatibility_and_missing_session(self):
        self.assertEqual(TestClient(api.app).post("/api/step", json={}).status_code, 409)
        self.reset()
        self.assertEqual(self.client.post("/api/step", json={}).status_code, 200)

    def test_expiry_and_capacity(self):
        with patch.object(api, "store", EncounterStore(capacity=1, ttl=3600)):
            state = self.reset()
            self.assertEqual(self.client.post("/api/reset", json={}).status_code, 503)
            api.store.items[state["encounter_id"]].touched -= 3601
            self.assertEqual(self.step(state).status_code, 409)
            self.reset()

    def test_model_failure_uses_fallback(self):
        state = self.reset()
        with patch.dict("os.environ", {"MAHORAGA_POLICY":"auto"}), \
             patch.object(api, "llm_error", None), \
             patch.object(api, "load_llm", return_value=True), \
             patch.object(api, "llm_choose_action", side_effect=RuntimeError("Inference failed")):
            result = self.step(state)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()["policy"], "rule-based")

    def test_parser_is_strict(self):
        self.assertEqual(api.parse_action(" 3 "), 3)
        for text in ("not valid", "Action 10", "0 but choose 3", "", "5"):
            with self.assertRaises(ValueError):
                api.parse_action(text)

    def test_static_files_contained(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "dist"
            root.mkdir()
            (root/"index.html").write_text("APP")
            (root/"asset.js").write_text("ASSET")
            (Path(tmp)/"private.txt").write_text("PRIVATE")
            with patch.object(api, "dist_dir", root):
                with self.assertRaises(HTTPException) as caught:
                    api.serve_frontend("../private.txt")
                self.assertEqual(caught.exception.status_code, 404)
                self.assertEqual(self.client.get("/nested/route").text, "APP")
                self.assertEqual(self.client.get("/asset.js").text, "ASSET")
                self.assertEqual(self.client.get("/missing.js").status_code, 404)
                self.assertEqual(self.client.get("/api/unknown").status_code, 404)

    def test_seed_replays_without_cross_encounter_rng(self):
        first, second = MahoragaEnv(), MahoragaEnv()
        first.reset(seed=44)
        second.reset(seed=44)
        for _ in range(10):
            first.agent_hp = second.agent_hp = 1200
            a = first.step(0)
            # Another encounter must not consume this encounter's RNG.
            unrelated = MahoragaEnv()
            unrelated.step(1)
            b = second.step(0)
            self.assertEqual(a,b)

    def test_environment_rejects_bad_input_before_mutation(self):
        engine = MahoragaEnv()
        before = engine._get_state()
        with self.assertRaises(ValueError):
            engine.step(0, enemy_category_override="INVALID")
        self.assertEqual(engine._get_state(), before)
        engine.agent_hp = 1
        engine.step(0)
        turn = engine.turn_number
        with self.assertRaises(RuntimeError):
            engine.step(0)
        self.assertEqual(engine.turn_number, turn)

    def test_health_does_not_load_model(self):
        with patch.object(api, "load_llm") as load:
            result = self.client.get("/api/health")
            self.assertEqual(result.json()["version"], api.API_VERSION)
            load.assert_not_called()


if __name__ == "__main__":
    unittest.main()
