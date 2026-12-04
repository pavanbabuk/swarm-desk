import asyncio
import json
import tempfile
import unittest
from pathlib import Path

from state_store import StateStore, state_persist_loop


class StateStoreTests(unittest.TestCase):
    def test_creates_parent_and_keeps_rolling_window(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nested" / "snapshots.json"
            store = StateStore(path, max_entries=2)
            store.append({"cycle": 1})
            store.append({"cycle": 2})
            store.append({"cycle": 3})

            self.assertEqual([2, 3], [item["cycle"] for item in store.get_all()])
            self.assertEqual([2, 3], [item["cycle"] for item in StateStore(path).get_all()])

    def test_ignores_corrupt_entries_in_existing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "snapshots.json"
            path.write_text(json.dumps([{"ts": 1, "cycle": 1}, {"cycle": 2}, "bad"]))

            store = StateStore(path)

            self.assertEqual([1], [item["cycle"] for item in store.get_all()])

    def test_persist_loop_accepts_sync_provider(self):
        async def run_once():
            with tempfile.TemporaryDirectory() as tmp:
                store = StateStore(Path(tmp) / "snapshots.json")
                task = asyncio.create_task(
                    state_persist_loop(store, lambda: {"cycle": 7}, interval=60)
                )
                await asyncio.sleep(0)
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
                return store.get_latest()

        latest = asyncio.run(run_once())
        self.assertEqual(7, latest["cycle"])


@unittest.skipUnless(__import__("app").HAS_FASTAPI, "FastAPI is not installed")
class ApiCommandTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        import app

        self.app_module = app
        app.init_bots()

    async def test_invalid_command_is_rejected(self):
        with self.assertRaises(self.app_module.HTTPException) as error:
            await self.app_module.post_bot_command("engineer", {"status": "unknown"})
        self.assertEqual(422, error.exception.status_code)

    async def test_unknown_bot_is_not_a_success_response(self):
        with self.assertRaises(self.app_module.HTTPException) as error:
            await self.app_module.get_bot("missing")
        self.assertEqual(404, error.exception.status_code)


if __name__ == "__main__":
    unittest.main()
