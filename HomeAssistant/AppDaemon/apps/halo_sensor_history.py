"""Import offline Halo samples as dedicated hourly Home Assistant statistics."""

from __future__ import annotations

import asyncio
import json
import math
import re
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path

import aiohttp
import appdaemon.plugins.hass.hassapi as hass


DEFAULT_SENSORS = [
    # (json_key, config_arg_for_statistic_id, unit)
    ("q", "statistic_id_aqi", None),
    ("c2", "statistic_id_co2", "ppm"),
    ("n2", "statistic_id_no2", "ppm"),
    ("co", "statistic_id_co", "ppm"),
    ("h2", "statistic_id_h2", "ppm"),
    ("c4", "statistic_id_ch4", "ppm"),
    ("et", "statistic_id_ethanol", "ppm"),
    ("n3", "statistic_id_nh3", "ppm"),
    ("p1", "statistic_id_pm1", "µg/m³"),
    ("p25", "statistic_id_pm25", "µg/m³"),
    ("p4", "statistic_id_pm4", "µg/m³"),
    ("p10", "statistic_id_pm10", "µg/m³"),
    ("tm", "statistic_id_temp", "°C"),
    ("vc", "statistic_id_voc", ""),
    ("rh", "statistic_id_humidity", "%"),
    ("nx", "statistic_id_nox", ""),
]


def aggregate(path, device, rows, sensors):
    """Commit samples once, then recompute affected UTC hours across retries."""
    now = time.time()
    samples = []
    hours = set()
    for row in rows:
        ts = row["ts"]
        if type(ts) is not int or not 1609459200 <= ts <= now + 300:
            raise ValueError("Invalid sample time")
        hours.add(ts - ts % 3600)
        for key, statistic_id, unit in sensors:
            value = row.get(key)
            if value is None:
                continue
            if type(value) not in (int, float) or not math.isfinite(value):
                raise ValueError("Invalid sensor reading")
            samples.append((device, statistic_id, ts, value))
    result = {}
    db = sqlite3.connect(path)
    try:
        with db:
            db.execute("""CREATE TABLE IF NOT EXISTS samples (
                device TEXT, statistic TEXT, ts INTEGER, value REAL,
                PRIMARY KEY(device, statistic, ts))""")
            db.executemany("INSERT OR IGNORE INTO samples VALUES (?,?,?,?)", samples)
            # Retain overlap for backlogs spanning multiple reconnects.
            db.execute("DELETE FROM samples WHERE ts < ?", (min(hours) - 14 * 86400,))
            for key, statistic_id, unit in sensors:
                stats = []
                for start in sorted(hours):
                    mean, low, high = db.execute(
                        """SELECT avg(value), min(value), max(value) FROM samples
                           WHERE device=? AND statistic=? AND ts>=? AND ts<?""",
                        (device, statistic_id, start, start + 3600),
                    ).fetchone()
                    if mean is not None:
                        stats.append({
                            "start": datetime.fromtimestamp(start, timezone.utc).isoformat(),
                            "mean": mean, "min": low, "max": high,
                        })
                if stats:
                    result[statistic_id] = (unit, stats)
    finally:
        db.close()
    return result


class HaloSensorHistory(hass.Hass):
    def initialize(self):
        self._device = self.args["device_filter"]
        self._ack = self.args["ack_service"]
        if not self._device or not re.fullmatch(r"esphome\.[a-z0-9_]+_acknowledge_history", self._ack):
            raise ValueError("Set device_filter and the matching ESPHome acknowledgment service")
        self._path = Path(self.args["history_db"])
        self._lock = asyncio.Lock()
        self._sensors = []
        for key, arg, unit in DEFAULT_SENSORS:
            entity = self.args.get(arg) or (self.args.get("statistic_id") if key == "q" else None)
            if entity:
                if not re.fullmatch(r"halo:[a-z0-9_]+", entity):
                    raise ValueError("Use dedicated halo: statistic IDs for offline history")
                self._sensors.append((key, entity, unit))
        if not self._sensors or len({s[1] for s in self._sensors}) != len(self._sensors):
            raise ValueError("Configure at least one statistic and use distinct IDs")
        self._ha_token = self.args["ha_token"]
        self._ws_url = self.args["ha_url"].rstrip("/").replace("https://", "wss://", 1).replace("http://", "ws://", 1) + "/api/websocket"
        self.listen_event(self.handle_batch, "esphome.halo_history_v2")

    async def handle_batch(self, event_name, data, kwargs):
        if data.get("device") != self._device:
            return
        try:
            token = data["batch_id"]
            rows = json.loads(data["readings"])
            if not isinstance(rows, list) or not 1 <= len(rows) <= 24:
                raise ValueError("Invalid batch size")
            if not re.fullmatch(r"[0-9]+-[0-9]+", token) or token.split("-")[0] != str(rows[0]["ts"]):
                raise ValueError("Invalid batch identifier")
            async with self._lock:
                stats = await asyncio.to_thread(aggregate, self._path, self._device, rows, self._sensors)
                await asyncio.wait_for(self._import(stats, token), timeout=25)
        except Exception as exc:
            self.log(f"History import unconfirmed ({type(exc).__name__}), awaiting retry", level="ERROR")

    async def _import(self, stats, token):
        async with aiohttp.ClientSession() as session:
            async with session.ws_connect(self._ws_url) as ws:
                if (await ws.receive_json()).get("type") != "auth_required":
                    raise RuntimeError("Unexpected WebSocket handshake")
                await ws.send_json({"type": "auth", "access_token": self._ha_token})
                if (await ws.receive_json()).get("type") != "auth_ok":
                    raise RuntimeError("Authentication failed")

                msg_id = 0

                async def request(command, **payload):
                    nonlocal msg_id
                    msg_id += 1
                    await ws.send_json({"id": msg_id, "type": command, **payload})
                    reply = await ws.receive_json()
                    if reply.get("id") != msg_id or reply.get("success") is not True:
                        raise RuntimeError("Request rejected")
                    return reply.get("result")

                for statistic_id, (unit, values) in stats.items():
                    await request("recorder/import_statistics", metadata={
                        "statistic_id": statistic_id, "source": "halo",
                        "name": statistic_id.split(":")[1].replace("_", " "),
                        "unit_of_measurement": unit, "unit_class": None,
                        "mean_type": 1, "has_sum": False,
                    }, stats=values)

                # Recorder enqueues imports asynchronously. Verify before releasing PSRAM.
                if stats:
                    starts = [v["start"] for _, values in stats.values() for v in values]
                    for delay in (0.25, 1, 3):
                        await asyncio.sleep(delay)
                        actual = await request(
                            "recorder/statistics_during_period", start_time=min(starts),
                            statistic_ids=list(stats), period="hour", types=["mean", "min", "max"],
                        )
                        if verified(stats, actual):
                            break
                    else:
                        raise RuntimeError("Recorder verification failed")
                await request("call_service", domain="esphome", service=self._ack.split(".")[1],
                              service_data={"batch_id": token})


def verified(expected, actual):
    for statistic_id, (_, values) in expected.items():
        by_time = {row["start"]: row for row in actual.get(statistic_id, [])}
        for value in values:
            milliseconds = int(datetime.fromisoformat(value["start"]).timestamp()) * 1000
            row = by_time.get(milliseconds)
            if not row or any(row.get(k) is None or not math.isclose(row[k], value[k], abs_tol=1e-6)
                              for k in ("mean", "min", "max")):
                return False
    return True
