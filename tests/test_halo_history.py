"""Run with python3 -B -m unittest discover -s tests."""
import asyncio
import json
import runpy
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "HomeAssistant/AppDaemon/apps/halo_sensor_history.py"
hass = MagicMock()
hass.plugins.hass.hassapi.Hass = object
http = MagicMock()
with patch.dict(sys.modules, {"appdaemon": hass, "appdaemon.plugins": hass.plugins,
                             "appdaemon.plugins.hass": hass.plugins.hass,
                             "appdaemon.plugins.hass.hassapi": hass.plugins.hass.hassapi,
                             "aiohttp": http}):
    mod = runpy.run_path(str(APP))

T = 1704067200
SENSORS = [("q", "halo:test", None), ("co", "halo:co", "ppm")]


class History(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "history.db"

    def test_split_hour_duplicate_null_and_zero(self):
        aggregate = mod["aggregate"]
        first = [{"ts": T, "q": 2, "co": None}, {"ts": T + 60, "q": 4}]
        second = [{"ts": T + 120, "q": 12, "co": 0}, {"ts": T + 3600, "q": 8}]
        self.assertNotIn("halo:co", aggregate(self.path, "a", first, SENSORS))
        aggregate(self.path, "b", [{"ts": T, "q": 99}], SENSORS)
        for _ in range(2):
            stats = aggregate(self.path, "a", second, SENSORS)
            values = stats["halo:test"][1]
            self.assertEqual([v["mean"] for v in values], [6, 8])
            self.assertEqual((values[0]["min"], values[0]["max"]), (2, 12))
            self.assertEqual(stats["halo:co"][1][0]["mean"], 0)

    async def test_recorder_verification_before_ack(self):
        app = mod["HaloSensorHistory"]()
        app._ws_url = "ws://example.invalid"
        app._ha_token = "unused"
        app._ack = "esphome.test_acknowledge_history"
        stats = mod["aggregate"](self.path, "a", [{"ts": T, "q": 7}], SENSORS)
        for mode in ("rejected", "missing", "ok"):
            ws = MagicMock()
            session = MagicMock()
            http.ClientSession.return_value.__aenter__.return_value = session
            session.ws_connect.return_value.__aenter__.return_value = ws
            ws.send_json = AsyncMock()
            replies = [{"type": "auth_required"}, {"type": "auth_ok"},
                       {"id": 1, "success": mode != "rejected"}]
            row = dict(stats["halo:test"][1][0])
            row["start"] = int(datetime.fromisoformat(row["start"]).timestamp()) * 1000
            for i in range(2, 5):
                replies.append({"id": i, "success": True, "result": {"halo:test": [row]} if mode == "ok" else {}})
            ws.receive_json = AsyncMock(side_effect=replies)
            with patch.object(asyncio, "sleep", AsyncMock()):
                if mode == "ok":
                    await app._import(stats, "test-id")
                else:
                    with self.assertRaises(RuntimeError):
                        await app._import(stats, "test-id")
            calls = [c.args[0] for c in ws.send_json.call_args_list if c.args[0]["type"] == "call_service"]
            self.assertEqual(len(calls), int(mode == "ok"))
            if calls:
                self.assertEqual(calls[0]["service_data"], {"batch_id": "test-id"})

    async def test_filter_and_invalid_batch(self):
        app = mod["HaloSensorHistory"]()
        app._device = "test"
        app.log = MagicMock()
        app._import = AsyncMock()
        for device in ("other", "test"):
            await app.handle_batch("", {"device": device, "batch_id": "1-2",
                                        "readings": json.dumps([{"ts": T}])}, {})
        app.log.assert_called_once()
        app._import.assert_not_awaited()
