"""Run real controller logic with small HA API doubles (not HA integration tests)."""
import asyncio
import copy
import importlib
import pathlib
import sys
import time
import types
import unittest
from datetime import datetime, timezone
from enum import IntFlag, StrEnum
from unittest.mock import AsyncMock, Mock, patch
from test_card_resources import FakeResources

ROOT = pathlib.Path(__file__).resolve().parents[1] / "custom_components/heating_controller"
PKG = "hc_test_adapter"


def module(name, **attributes):
    obj = types.ModuleType(name)
    obj.__dict__.update(attributes)
    return obj


class FakeStore:
    def __init__(self, *_):
        self.data = None

    async def async_save(self, data):
        self.data = copy.deepcopy(data)

    async def async_load(self):
        return copy.deepcopy(self.data)


class FakeState:
    def __init__(self, state="off", target=5):
        self.state = state
        self.last_reported = datetime.now(timezone.utc)
        self.attributes = {
            "temperature": target, "target_temp_step": 1,
            "min_temp": 5, "max_temp": 40, "current_temperature": 20,
        }


class FakeServices:
    def __init__(self, states):
        self.states = states
        self.calls = []
        self.apply = True
        self.fail = False

    async def async_call(self, domain, service, data, blocking):
        self.calls.append((domain, service, dict(data), blocking))
        if self.fail:
            raise RuntimeError("mock failure")
        if not self.apply:
            return
        state = self.states[data["entity_id"]]
        state.state = data.get("hvac_mode", state.state)
        if state.state == "off":
            state.attributes["temperature"] = 5
        elif "temperature" in data:
            state.attributes["temperature"] = data["temperature"]


class FakeHVACMode(StrEnum):
    HEAT = "heat"
    OFF = "off"


class FakeHVACAction(StrEnum):
    OFF = "off"
    IDLE = "idle"
    HEATING = "heating"


class FakeClimateFeature(IntFlag):
    TARGET_TEMPERATURE = 1
    PRESET_MODE = 2
    TURN_ON = 4
    TURN_OFF = 8


class FakeHass:
    def __init__(self):
        self.resources = FakeResources()
        self.data = {"lovelace": types.SimpleNamespace(
            resources=self.resources, resource_mode="storage")}
        self.states = {"climate.room": FakeState()}
        self.services = FakeServices(self.states)
        self.config = types.SimpleNamespace(units=types.SimpleNamespace(temperature_unit="°C"))
        self.registered_paths = []
        self.registry = types.SimpleNamespace(entities={}, async_get_entity_id=lambda *args: None)
        self.http = types.SimpleNamespace(async_register_static_paths=self.register_paths)

    async def register_paths(self, paths):
        self.registered_paths.extend(paths)


async def fake_get_integration(hass, domain):
    import json
    assert domain == "heating_controller"
    manifest = json.loads((ROOT / "manifest.json").read_text())
    return types.SimpleNamespace(version=manifest["version"])


class ControllerTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        fake = {
            PKG: module(PKG, __path__=[str(ROOT)]),
            "homeassistant": module("homeassistant", __path__=[]),
            "homeassistant.core": module("homeassistant.core", callback=lambda fn: fn, HomeAssistant=FakeHass),
            "homeassistant.config_entries": module("homeassistant.config_entries", ConfigEntry=object),
            "homeassistant.exceptions": module("homeassistant.exceptions", HomeAssistantError=RuntimeError),
            "homeassistant.helpers": module("homeassistant.helpers", __path__=[]),
            "homeassistant.helpers.entity_registry": module("homeassistant.helpers.entity_registry", async_get=lambda hass: hass.registry),
            "homeassistant.helpers.event": module("homeassistant.helpers.event", async_track_state_change_event=lambda *a: lambda: None, async_track_time_interval=lambda *a: lambda: None),
            "homeassistant.helpers.storage": module("homeassistant.helpers.storage", Store=FakeStore),
            "homeassistant.helpers.entity": module("homeassistant.helpers.entity", Entity=type("Entity", (), {})),
            "homeassistant.helpers.device_registry": module("homeassistant.helpers.device_registry", DeviceInfo=dict),
            "homeassistant.components": module("homeassistant.components", __path__=[]),
            "homeassistant.components.lovelace": module(
                "homeassistant.components.lovelace", LOVELACE_DATA="lovelace", MODE_STORAGE="storage",
            ),
            "homeassistant.loader": module(
                "homeassistant.loader", async_get_integration=fake_get_integration,
            ),
            "homeassistant.components.http": module(
                "homeassistant.components.http",
                StaticPathConfig=lambda url_path, path, cache_headers: types.SimpleNamespace(
                    url_path=url_path, path=path, cache_headers=cache_headers),
            ),
            "homeassistant.components.climate": module(
                "homeassistant.components.climate", ClimateEntity=type("ClimateEntity", (), {}),
                ClimateEntityFeature=FakeClimateFeature,
                HVACMode=FakeHVACMode, HVACAction=FakeHVACAction,
            ),
            "homeassistant.components.number": module(
                "homeassistant.components.number", NumberEntity=type("NumberEntity", (), {}),
                NumberMode=types.SimpleNamespace(BOX="box"),
                NumberDeviceClass=types.SimpleNamespace(DURATION="duration"),
            ),
            "homeassistant.components.sensor": module(
                "homeassistant.components.sensor", SensorEntity=type("SensorEntity", (), {}),
                SensorDeviceClass=types.SimpleNamespace(DURATION="duration", ENUM="enum", TIMESTAMP="timestamp"),
            ),
            "homeassistant.components.select": module(
                "homeassistant.components.select", SelectEntity=type("SelectEntity", (), {
                    "options": property(lambda self: self._attr_options),
                }),
            ),
            "homeassistant.const": module("homeassistant.const", UnitOfTime=types.SimpleNamespace(MINUTES="min", HOURS="h"), ATTR_TEMPERATURE="temperature", EntityCategory=types.SimpleNamespace(DIAGNOSTIC="diagnostic")),
        }
        cls.patch = patch.dict(sys.modules, fake)
        cls.patch.start()
        cls.Controller = importlib.import_module(f"{PKG}.controller").Controller
        cls.TimerHours = importlib.import_module(f"{PKG}.number").TimerHours
        cls.VirtualClimate = importlib.import_module(f"{PKG}.climate").VirtualClimate
        sensors = importlib.import_module(f"{PKG}.sensor")
        cls.TimerEnd, cls.Phase, cls.Status = sensors.TimerEnd, sensors.Phase, sensors.Status
        selects = importlib.import_module(f"{PKG}.select")
        cls.PresetSelect, cls.MinutesSelect = selects.PresetSelect, selects.MinutesSelect
        cls.integration = importlib.import_module(f"{PKG}.__init__")
        cls.setup_integration = staticmethod(cls.integration.async_setup)


    @classmethod
    def tearDownClass(cls):
        cls.patch.stop()

    def setUp(self):
        self.hass = FakeHass()
        self.entry = types.SimpleNamespace(entry_id="test", unique_id="climate.room", data={"source_entity": "climate.room", "initial_target": 21})
        self.c = self.Controller(self.hass, self.entry)

    @property
    def calls(self):
        return self.hass.services.calls

    async def test_state_pictures_match_live_source_and_active_cycle(self):
        self.entry.title = "Room"
        e = self.VirtualClimate(self.c)
        self.assertEqual(e._attr_unique_id, "test_climate")
        self.assertTrue(e.entity_picture.endswith("/off.png"))
        await self.c.set_mode("heat")
        # Don't report the command as successful before the source shows heat.
        self.assertTrue(e.entity_picture.endswith("/off.png"))
        await self.c.reconcile()
        self.assertTrue(e.entity_picture.endswith("/heat.png"))
        await self.c.set_preset("cyclic")
        self.assertTrue(e.entity_picture.endswith("/cycle_heat.png"))
        self.c.program.anchor = time.time() - 20*60
        # Still shows heat if the original source has not stopped yet.
        self.assertTrue(e.entity_picture.endswith("/cycle_heat.png"))
        await self.c.reconcile()
        self.assertTrue(e.entity_picture.endswith("/cycle_rest.png"))
        self.assertEqual(self.c.display_mode, "heat")
        await self.c.set_mode("off")
        self.assertTrue(e.entity_picture.endswith("/off.png"))
        self.hass.states["climate.room"] = FakeState("unavailable")
        self.assertIsNone(e.entity_picture)

    async def test_icon_asset_route(self):
        self.assertTrue(await self.setup_integration(self.hass, {}))
        self.assertEqual(len(self.hass.registered_paths), 2)
        route = self.hass.registered_paths[0]
        self.assertEqual(route.url_path, "/heating_controller/state_icons/v0.1.3")
        folder = pathlib.Path(route.path)
        self.assertEqual(folder, ROOT / "state_icons")
        self.assertEqual({p.name for p in folder.iterdir()}, {
            "off.png", "heat.png", "cycle_heat.png", "cycle_rest.png"})
        import struct
        for p in folder.iterdir():
            data = p.read_bytes()
            self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
            self.assertEqual(struct.unpack(">II", data[16:24]), (256, 256))
        self.assertTrue(route.cache_headers)
        card = self.hass.registered_paths[1]
        self.assertEqual(card.url_path, "/heating_controller/frontend/heating-controller-card.js")
        self.assertTrue(pathlib.Path(card.path).is_file())
        self.assertFalse(card.cache_headers)

    async def test_integration_registers_card_for_successfully_loaded_entries(self):
        self.assertTrue(await self.setup_integration(self.hass, {}))
        self.assertFalse(self.hass.resources.items)
        self.hass.config_entries = types.SimpleNamespace(
            async_forward_entry_setups=AsyncMock(),
            async_unload_platforms=AsyncMock(return_value=True),
        )
        self.entry.entry_id = "one"
        other = types.SimpleNamespace(entry_id="two")
        controller = lambda: types.SimpleNamespace(
            load=AsyncMock(), start=Mock(), close=AsyncMock(),
        )
        one, two = controller(), controller()
        with patch.object(self.integration, "Controller", side_effect=[one, two]):
            self.assertTrue(await self.integration.async_setup_entry(self.hass, self.entry))
            self.assertTrue(await self.integration.async_setup_entry(self.hass, other))
        expected = {
            "/heating_controller/frontend/heating-controller-card.js?v="
            + (await fake_get_integration(self.hass, "heating_controller")).version
        }
        self.assertEqual({i["url"] for i in self.hass.resources.items}, expected)
        one.start.assert_called_once()
        two.start.assert_called_once()
        self.hass.config_entries.async_unload_platforms.return_value = False
        self.assertFalse(await self.integration.async_unload_entry(self.hass, self.entry))
        self.assertEqual({i["url"] for i in self.hass.resources.items}, expected)
        one.close.assert_not_awaited()
        self.hass.config_entries.async_unload_platforms.return_value = True
        self.assertTrue(await self.integration.async_unload_entry(self.hass, self.entry))
        self.assertEqual({i["url"] for i in self.hass.resources.items}, expected)
        self.assertTrue(await self.integration.async_unload_entry(self.hass, other))
        self.assertEqual({i["url"] for i in self.hass.resources.items}, expected)
        self.assertEqual(len(self.hass.resources.created), 1)
        one.close.assert_awaited_once()
        two.close.assert_awaited_once()

    async def test_card_entity_mapping_resolves_renamed_registry_ids(self):
        self.entry.title = "Room"
        mappings = {
            ("number", "heating_controller", "test_period"): "number.renamed_cycle",
            ("sensor", "heating_controller", "test_timer_end"): "sensor.renamed_deadline",
            ("button", "heating_controller", "test_stop"): "button.renamed_stop",
        }
        self.hass.registry.async_get_entity_id = lambda *args: mappings.get(args)
        climate = self.VirtualClimate(self.c)
        self.assertEqual(climate.extra_state_attributes["controller_entities"], {
            "period": "number.renamed_cycle", "timer_end": "sensor.renamed_deadline", "stop": "button.renamed_stop",
        })
        self.assertEqual(climate.extra_state_attributes["source_entity"], "climate.room")

    async def test_voice_options_are_opt_in_and_share_native_program(self):
        self.entry.title = "Room"
        mode = self.PresetSelect(self.c)
        period = self.MinutesSelect(self.c, "period", "Period", (15, 30, 60))
        heating = self.MinutesSelect(self.c, "on_minutes", "Time", (5, 10, 15, 60))
        timer = self.MinutesSelect(self.c, "timer_minutes", "Timer", (30, 60, 120))
        self.assertTrue(all(not item._attr_entity_registry_enabled_default for item in (mode, period, heating, timer)))
        await mode.async_select_option("cyclic")
        await period.async_select_option("30 min")
        await heating.async_select_option("5 min")
        await timer.async_select_option("0.5 h")
        self.assertEqual((self.c.program.preset, self.c.program.period, self.c.program.on_minutes, self.c.program.timer_minutes), ("cyclic", 30, 5, 30))
        self.assertEqual(self.calls, [])
        self.assertEqual(self.TimerHours(self.c).native_value, .5)
        self.assertNotIn("60 min", heating.options)
        with self.assertRaises(RuntimeError):
            await heating.async_select_option("60 min")
        await self.c.set_minutes("period", 43)
        self.assertEqual(period.current_option, "43 min")
        self.assertIn("43 min", period.options)
        await self.c.timer(True)
        deadline = self.c.program.deadline
        await timer.async_select_option("2 h")
        self.assertEqual(self.c.program.deadline, deadline)
        self.assertEqual(self.c.program.timer_minutes, 120)

    async def test_timer_number_hours_preserves_unique_id(self):
        self.entry.title = "Room"
        number = self.TimerHours(self.c)
        self.assertEqual(number._attr_unique_id, "test_timer_minutes")
        self.assertEqual(number._attr_native_unit_of_measurement, "h")
        self.assertEqual(number._attr_native_step, 0.5)
        self.assertEqual(number._attr_native_min_value, 0.5)
        self.assertEqual(number._attr_native_max_value, 24)
        self.assertEqual(number.native_value, 2)
        await number.async_set_native_value(1.5)
        self.assertEqual(self.c.program.timer_minutes, 90)
        self.assertEqual(self.c.store.data["timer_minutes"], 90)
        self.assertEqual(number.native_value, 1.5)
        with self.assertRaises(RuntimeError):
            await number.async_set_native_value(1.25)
        self.assertEqual(number.native_value, 1.5)
        self.assertEqual(self.calls, [])

    async def test_deadline_sensor_is_timezone_aware_and_tracks_actual_deadline(self):
        from datetime import timezone
        self.entry.title = "Room"
        sensor = self.TimerEnd(self.c)
        self.assertEqual(sensor._attr_unique_id, "test_timer_end")
        self.assertIsNone(sensor.native_value)
        await self.c.timer(True)
        deadline = self.c.program.deadline
        self.assertEqual(sensor.native_value.tzinfo, timezone.utc)
        self.assertAlmostEqual(sensor.native_value.timestamp(), deadline, places=5)
        await self.c.set_minutes("timer_minutes", 30)
        self.assertAlmostEqual(sensor.native_value.timestamp(), deadline, places=5)
        await self.c.timer(False)
        self.assertIsNone(sensor.native_value)
        self.assertEqual(self.calls, [])

    async def test_status_and_phase_translation_covers_all_values(self):
        import json
        self.entry.title = "Room"
        phase, status = self.Phase(self.c), self.Status(self.c)
        self.assertEqual(status._attr_entity_category, "diagnostic")
        self.assertEqual((phase._attr_unique_id, status._attr_unique_id), ("test_phase", "test_status"))
        for path in (ROOT / "strings.json", ROOT / "translations/en.json", ROOT / "translations/ko.json"):
            data = json.loads(path.read_text())["entity"]["sensor"]
            for entity in (phase, status):
                translated = data[entity._attr_translation_key]["state"]
                self.assertEqual(set(translated), set(entity._attr_options))

    async def test_restore_v010_timer_preserves_active_end(self):
        old = self.c.program.snapshot()
        old.update(timer_minutes=45, on_minutes=15, mode="heat", anchor=100, deadline=2800)
        self.c.store.data = old
        await self.c.load()
        self.assertEqual(self.c.program.timer_minutes, 30)
        self.assertEqual(self.c.program.deadline, 2800)
        self.assertEqual(self.c.program.on_minutes, 15)
        self.assertEqual(self.calls, [])

    async def test_install_and_passive_does_not_turn_off_current_heat(self):
        self.hass.states["climate.room"] = FakeState("heat", 23)
        await self.c.load()
        await self.c.reconcile()
        self.assertEqual(self.calls, [])
        self.assertEqual(self.c.display_mode, "heat")

    async def test_setpoint_while_off_saved_not_sent(self):
        await self.c.set_target(24)
        await self.c.reconcile()
        self.assertEqual(self.calls, [])
        await self.c.set_mode("heat")
        await self.c.reconcile()
        self.assertEqual(self.calls[0][2]["temperature"], 24)
        self.assertEqual(self.calls[0][2]["hvac_mode"], "heat")
        await self.c.reconcile()
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.c.status, "matched")

    async def test_start_cycle_preserves_existing_heat_setpoint(self):
        self.hass.states["climate.room"] = FakeState("heat", 23)
        await self.c.set_preset("cyclic")
        await self.c.reconcile()
        self.assertEqual(self.c.target, 23)
        self.assertEqual(self.calls, [])

    async def test_cycle_rest_and_restart(self):
        await self.c.set_preset("cyclic")
        await self.c.set_mode("heat")
        await self.c.reconcile()
        await self.c.reconcile()
        self.c.program.anchor = time.time() - 20*60
        await self.c.save()
        new = self.Controller(self.hass, self.entry)
        new.store.data = self.c.store.data
        await new.load()
        await new.reconcile()
        self.assertEqual(self.calls[-1][2]["hvac_mode"], "off")
        self.assertEqual(new.display_mode, "heat")

    async def test_shutdown_five_seconds_into_next_cycle_resists_late_heat(self):
        # 2026-12-29 incident: 30 minute cycle, seven minute heating window,
        # next cycle matched five seconds before the timer expired.
        clock = types.SimpleNamespace(now=10000)
        fake_time = types.SimpleNamespace(time=lambda: clock.now, monotonic=lambda: clock.now)
        with patch(f"{PKG}.controller.time", fake_time):
            await self.c.set_preset("cyclic")
            await self.c.set_minutes("period", 30)
            await self.c.set_minutes("on_minutes", 7)
            await self.c.set_minutes("timer_minutes", 30)
            await self.c.set_target(25)
            await self.c.set_mode("heat")
            anchor = self.c.program.anchor
            await self.c.reconcile()
            await self.c.reconcile()
            clock.now += 5
            await self.c.timer(True)
            self.assertEqual(self.c.program.deadline, anchor + 1805)
            clock.now = anchor + 420
            await self.c.reconcile()
            await self.c.reconcile()
            clock.now = anchor + 1800
            await self.c.reconcile()
            await self.c.reconcile()
            self.assertEqual(self.c.status, "matched")
            self.assertIsNone(self.c.pending)
            clock.now += 5
            await self.c.reconcile()
            await self.c.reconcile()
            self.assertEqual(self.c.program.mode, "off")
            self.assertEqual(self.c.status, "waiting_confirmation")
            self.assertIsNone(self.c.program.deadline)
            self.assertEqual(self.c.store.data["mode"], "off")
            # The optimistic OFF is followed by delayed HEAT.
            clock.now += 10
            self.reported("heat", 25, clock)
            await self.c.reconcile()
            self.assertEqual(self.c.display_mode, "off")
            self.assertEqual(self.c.program.mode, "off")
            self.assertEqual(len(self.calls), 4)
            clock.now += 35
            await self.c.reconcile()
            self.assertEqual(self.calls[-1][2]["hvac_mode"], "off")
            self.assertEqual(len(self.calls), 5)
            await self.c.reconcile()
            clock.now += 59
            await self.c.reconcile()
            self.assertEqual(self.c.program.mode, "off")
            clock.now += 1
            await self.c.reconcile()
            self.assertIsNone(self.c.program.mode)
            self.assertIsNone(self.c.store.data["mode"])
            self.assertEqual(self.c.target, 25)
            # After confirmation, genuine manual heating is respected.
            self.reported("heat", 24, clock)
            await self.c.reconcile()
            self.assertEqual(self.c.display_mode, "heat")
            self.assertEqual(len(self.calls), 5)

    async def test_expiry_at_cycle_boundary_explicitly_sends_off_while_resting(self):
        clock = types.SimpleNamespace(now=10000)
        fake_time = types.SimpleNamespace(time=lambda: clock.now, monotonic=lambda: clock.now)
        with patch(f"{PKG}.controller.time", fake_time):
            anchor, _ = await self.start_test_cycle(clock)
            clock.now = anchor + 300
            await self.c.reconcile()
            await self.c.reconcile()
            self.c.program.deadline = anchor + 1800
            clock.now = self.c.program.deadline
            await self.c.reconcile()
            self.assertEqual([call[2]["hvac_mode"] for call in self.calls], ["heat", "off", "off"])
            self.assertEqual(self.c.program.mode, "off")
            await self.c.reconcile()
            clock.now += 60
            await self.c.reconcile()
            self.assertIsNone(self.c.program.mode)

    async def test_deadline_elapsed_during_blocking_heat_call_stops_immediately(self):
        clock = types.SimpleNamespace(now=10000)
        fake_time = types.SimpleNamespace(time=lambda: clock.now, monotonic=lambda: clock.now)
        with patch(f"{PKG}.controller.time", fake_time):
            await self.c.timer(True)
            self.c.program.deadline = clock.now + 5
            original_call = self.hass.services.async_call

            async def slow_call(domain, service, data, blocking):
                if data.get("hvac_mode") == "heat":
                    clock.now += 6
                await original_call(domain, service, data, blocking)

            self.hass.services.async_call = slow_call
            await self.c.reconcile()
            self.assertEqual([call[2]["hvac_mode"] for call in self.calls], ["heat", "off"])
            self.assertEqual(self.c.actual, "off")
            self.assertEqual(self.c.store.data["mode"], "off")

    async def test_shutdown_reload_reasserts_off_and_loses_no_intent(self):
        clock = types.SimpleNamespace(now=10000)
        fake_time = types.SimpleNamespace(time=lambda: clock.now, monotonic=lambda: clock.now)
        with patch(f"{PKG}.controller.time", fake_time):
            await self.c.timer(True)
            await self.c.reconcile()
            await self.c.reconcile()
            clock.now = self.c.program.deadline
            await self.c.reconcile()
            clock.now += 40
            restored = self.Controller(self.hass, self.entry)
            restored.store.data = self.c.store.data
            await restored.load()
            await restored.reconcile()
            self.assertEqual([call[2]["hvac_mode"] for call in self.calls], ["heat", "off", "off"])
            clock.now += 20
            await restored.reconcile()
            self.assertEqual(restored.program.mode, "off")
            clock.now += 40
            await restored.reconcile()
            self.assertIsNone(restored.program.mode)

    async def test_shutdown_unavailable_restarts_confirmation(self):
        clock = types.SimpleNamespace(now=10000)
        fake_time = types.SimpleNamespace(time=lambda: clock.now, monotonic=lambda: clock.now)
        with patch(f"{PKG}.controller.time", fake_time):
            await self.c.set_mode("off")
            await self.c.reconcile()
            clock.now += 59
            self.reported("unavailable", 5, clock)
            await self.c.reconcile()
            clock.now += 1
            self.reported("off", 25, clock)
            await self.c.reconcile()
            self.assertEqual(len(self.calls), 2)
            self.assertEqual(self.c.program.mode, "off")
            clock.now += 60
            await self.c.reconcile()
            self.assertIsNone(self.c.program.mode)

    async def test_shutdown_failed_off_request_not_confirmed_by_cached_off(self):
        clock = types.SimpleNamespace(now=10000)
        fake_time = types.SimpleNamespace(time=lambda: clock.now, monotonic=lambda: clock.now)
        with patch(f"{PKG}.controller.time", fake_time):
            await self.c.set_mode("off")
            self.hass.services.fail = True
            with self.assertLogs(level="WARNING"):
                await self.c.reconcile()
            self.assertEqual(self.c.status, "command_failed")
            clock.now += 20
            await self.c.reconcile()
            self.assertEqual(len(self.calls), 1)
            self.assertEqual(self.c.program.mode, "off")
            self.hass.services.fail = False
            clock.now += 25
            await self.c.reconcile()
            self.assertEqual(len(self.calls), 2)
            clock.now += 60
            await self.c.reconcile()
            self.assertIsNone(self.c.program.mode)

    async def test_shutdown_unconfirmed_off_retries_without_releasing(self):
        clock = types.SimpleNamespace(now=10000)
        fake_time = types.SimpleNamespace(time=lambda: clock.now, monotonic=lambda: clock.now)
        with patch(f"{PKG}.controller.time", fake_time):
            self.reported("heat", 25, clock)
            self.hass.services.apply = False
            await self.c.set_mode("off")
            await self.c.reconcile()
            clock.now += 44
            await self.c.reconcile()
            self.assertEqual(len(self.calls), 1)
            clock.now += 1
            with self.assertLogs(level="WARNING"):
                await self.c.reconcile()
            self.assertEqual(len(self.calls), 2)
            self.assertEqual(self.c.error, "not_confirmed")
            self.assertEqual(self.c.store.data["mode"], "off")
            self.reported("off", 25, clock)
            await self.c.reconcile()
            clock.now += 60
            await self.c.reconcile()
            self.assertIsNone(self.c.program.mode)
            self.assertIsNone(self.c.error)

    async def test_explicit_heat_supersedes_shutdown_confirmation(self):
        clock = types.SimpleNamespace(now=10000)
        fake_time = types.SimpleNamespace(time=lambda: clock.now, monotonic=lambda: clock.now)
        with patch(f"{PKG}.controller.time", fake_time):
            await self.c.set_mode("off")
            await self.c.reconcile()
            clock.now += 45
            await self.c.set_mode("heat")
            await self.c.reconcile()
            await self.c.reconcile()
            self.assertEqual(self.c.program.mode, "heat")
            self.assertEqual(self.c.actual, "heat")
            self.assertEqual(self.c.status, "matched")
            clock.now += 60
            await self.c.reconcile()
            self.assertEqual([call[2]["hvac_mode"] for call in self.calls], ["off", "heat"])

    async def test_expired_timer_while_offline_persist_and_stop_after_return(self):
        await self.c.timer(True)
        await self.c.reconcile()
        await self.c.reconcile()
        self.c.program.deadline = time.time() - 1
        self.hass.states["climate.room"] = FakeState("unavailable")
        await self.c.reconcile()
        self.assertEqual(self.c.program.mode, "off")
        self.assertEqual(self.c.store.data["mode"], "off")
        self.assertEqual(len(self.calls), 1)
        self.hass.states["climate.room"] = FakeState("heat", 21)
        await self.c.reconcile()
        self.assertEqual(self.calls[-1][2]["hvac_mode"], "off")
        await self.c.reconcile()
        self.assertEqual(self.c.program.mode, "off")
        with patch(f"{PKG}.controller.time.monotonic", return_value=self.c.shutdown_off_since + 60):
            await self.c.reconcile()
        self.assertIsNone(self.c.program.mode)

    async def test_cyclic_timer_cancel_after_expiry_cannot_restart_cycle(self):
        # Last observed phase was resting; deadline and next heating
        # window coincide. Cancel arrives before the next reconcile tick.
        clock = types.SimpleNamespace(now=10000)
        fake_time = types.SimpleNamespace(time=lambda: clock.now, monotonic=lambda: clock.now)
        with patch(f"{PKG}.controller.time", fake_time):
            await self.c.set_preset("cyclic")
            await self.c.set_minutes("timer_minutes", 60)
            await self.c.timer(True)
            await self.c.reconcile()
            await self.c.reconcile()
            clock.now += 600
            await self.c.reconcile()
            await self.c.reconcile()
            self.assertEqual(self.c.actual, "off")
            clock.now = self.c.program.deadline + 1
            await self.c.timer(False)
            self.assertEqual(self.c.store.data["mode"], "off")
            await self.c.reconcile()
            clock.now += 3600
            await self.c.reconcile()
            self.assertEqual(self.c.actual, "off")
            self.assertIsNone(self.c.program.mode)
            self.assertEqual([call[2]["hvac_mode"] for call in self.calls], ["heat", "off", "off"])

    async def test_timer_cancel_at_expiry_persists_stop_even_if_source_unavailable(self):
        clock = types.SimpleNamespace(now=10000)
        fake_time = types.SimpleNamespace(time=lambda: clock.now, monotonic=lambda: clock.now)
        with patch(f"{PKG}.controller.time", fake_time):
            await self.c.timer(True)
            await self.c.reconcile()
            await self.c.reconcile()
            clock.now = self.c.program.deadline
            self.hass.states["climate.room"] = FakeState("unavailable")
            await self.c.timer(False)
            await self.c.reconcile()
            self.assertEqual(self.c.store.data["mode"], "off")
            restored = self.Controller(self.hass, self.entry)
            restored.store.data = self.c.store.data
            await restored.load()
            self.hass.states["climate.room"] = FakeState("heat", 21)
            await restored.reconcile()
            await restored.reconcile()
            self.assertEqual(restored.actual, "off")
            self.assertEqual(restored.program.mode, "off")
            clock.now += 60
            await restored.reconcile()
            self.assertIsNone(restored.program.mode)

    async def test_unavailable_never_sends_heat_or_initiates_timer(self):
        self.hass.states["climate.room"] = FakeState("unavailable")
        with self.assertRaises(RuntimeError):
            await self.c.timer(True)
        await self.c.set_mode("off")
        await self.c.reconcile()
        self.assertEqual(self.calls, [])
        self.assertEqual(self.c.program.mode, "off")

    async def start_test_cycle(self, clock):
        await self.c.set_preset("cyclic")
        await self.c.set_minutes("period", 30)
        await self.c.set_minutes("on_minutes", 5)
        await self.c.set_minutes("timer_minutes", 600)
        await self.c.timer(True)
        await self.c.reconcile()
        await self.c.reconcile()
        self.assertEqual(self.c.status, "matched")
        return self.c.program.anchor, self.c.program.deadline

    def reported(self, mode, target, clock):
        state = FakeState(mode, target)
        state.last_reported = datetime.fromtimestamp(clock.now, timezone.utc)
        self.hass.states["climate.room"] = state

    async def test_rest_transition_cloud_rollback_preserves_cycle_and_timer(self):
        # Reported OFF is optimistic; a cloud refresh briefly reports HEAT
        # with the OFF setpoint (5°C), then settles again after 30s.
        clock = types.SimpleNamespace(now=10000)
        fake_time = types.SimpleNamespace(time=lambda: clock.now, monotonic=lambda: clock.now)
        with patch(f"{PKG}.controller.time", fake_time):
            anchor, deadline = await self.start_test_cycle(clock)
            clock.now += 300
            await self.c.reconcile()
            await self.c.reconcile()
            self.assertEqual(self.c.actual, "off")
            self.reported("heat", 5, clock)
            await self.c.reconcile()
            self.assertEqual(self.c.status, "checking_override")
            self.assertEqual(self.c.store.data["override_expected"], "off")
            self.assertEqual(self.c.display_mode, "heat")
            self.assertEqual(self.c.target, 21)
            self.assertEqual(len(self.calls), 2)
            clock.now += 30
            self.reported("off", 5, clock)
            await self.c.reconcile()
            self.assertEqual(self.c.status, "matched")
            self.assertIsNone(self.c.override_expected)
            self.assertNotIn("override_expected", self.c.store.data)
            self.assertEqual((self.c.program.anchor, self.c.program.deadline), (anchor, deadline))
            self.assertEqual(self.c.target, 21)
            clock.now = anchor + 1800
            await self.c.reconcile()
            self.assertEqual([call[2]["hvac_mode"] for call in self.calls], ["heat", "off", "heat"])
            self.assertEqual(self.c.program.deadline, deadline)

    async def test_external_off_releases_session_only_after_confirmation_window(self):
        clock = types.SimpleNamespace(now=10000)
        fake_time = types.SimpleNamespace(time=lambda: clock.now, monotonic=lambda: clock.now)
        with patch(f"{PKG}.controller.time", fake_time):
            await self.c.timer(True)
            await self.c.reconcile()
            await self.c.reconcile()
            deadline = self.c.program.deadline
            self.reported("off", 5, clock)
            await self.c.reconcile()
            self.assertEqual(self.c.status, "checking_override")
            self.assertEqual(self.c.program.deadline, deadline)
            clock.now += 59
            await self.c.reconcile()
            self.assertEqual(self.c.program.mode, "heat")
            self.assertEqual(len(self.calls), 1)
            clock.now += 1
            self.reported("off", 5, clock)
            with self.assertLogs(level="WARNING"):
                await self.c.reconcile()
            self.assertEqual(self.c.status, "external_override")
            self.assertEqual(self.c.override_reason, "persistent_mode_conflict")
            self.assertIsNone(self.c.program.mode)
            self.assertIsNone(self.c.program.deadline)
            self.assertEqual(len(self.calls), 1)

    async def test_transient_off_during_heat_never_resends_heat(self):
        clock = types.SimpleNamespace(now=10000)
        fake_time = types.SimpleNamespace(time=lambda: clock.now, monotonic=lambda: clock.now)
        with patch(f"{PKG}.controller.time", fake_time):
            anchor, deadline = await self.start_test_cycle(clock)
            clock.now += 30
            self.reported("off", 5, clock)
            await self.c.reconcile()
            self.assertEqual(self.c.status, "checking_override")
            # A settings-only edit must not turn a suspect manual OFF into HEAT.
            await self.c.set_minutes("timer_minutes", 120)
            await self.c.reconcile()
            self.assertEqual(len(self.calls), 1)
            clock.now += 25
            self.reported("heat", 21, clock)
            await self.c.reconcile()
            self.assertEqual(self.c.status, "matched")
            self.assertEqual((self.c.program.anchor, self.c.program.deadline), (anchor, deadline))
            self.assertEqual(len(self.calls), 1)

    async def test_recovery_heat_with_stale_off_setpoint_does_not_send_temperature(self):
        clock = types.SimpleNamespace(now=10000)
        fake_time = types.SimpleNamespace(time=lambda: clock.now, monotonic=lambda: clock.now)
        with patch(f"{PKG}.controller.time", fake_time):
            _, deadline = await self.start_test_cycle(clock)
            clock.now += 10
            self.reported("off", 5, clock)
            await self.c.reconcile()
            clock.now += 15
            self.reported("heat", 5, clock)
            await self.c.reconcile()
            self.assertEqual(self.c.status, "checking_override")
            self.assertEqual(self.c.target, 21)
            self.assertEqual(len(self.calls), 1)
            clock.now += 15
            self.reported("heat", 21, clock)
            await self.c.reconcile()
            self.assertEqual(self.c.status, "matched")
            self.assertEqual(self.c.program.deadline, deadline)
            self.assertEqual(len(self.calls), 1)

    async def test_explicit_heat_can_take_back_control_during_check(self):
        clock = types.SimpleNamespace(now=10000)
        fake_time = types.SimpleNamespace(time=lambda: clock.now, monotonic=lambda: clock.now)
        with patch(f"{PKG}.controller.time", fake_time):
            anchor, deadline = await self.start_test_cycle(clock)
            clock.now += 10
            self.reported("off", 5, clock)
            await self.c.reconcile()
            await self.c.set_mode("heat")
            await self.c.reconcile()
            await self.c.reconcile()
            self.assertEqual(self.c.status, "matched")
            self.assertEqual(self.c.actual, "heat")
            self.assertEqual((self.c.program.anchor, self.c.program.deadline), (anchor, deadline))
            self.assertNotIn("override_expected", self.c.store.data)
            self.assertEqual(len(self.calls), 2)

    async def test_unresolved_conflict_at_phase_boundary_does_not_reheat(self):
        clock = types.SimpleNamespace(now=10000)
        fake_time = types.SimpleNamespace(time=lambda: clock.now, monotonic=lambda: clock.now)
        with patch(f"{PKG}.controller.time", fake_time):
            anchor, _ = await self.start_test_cycle(clock)
            clock.now = anchor + 295
            self.reported("off", 5, clock)
            await self.c.reconcile()
            clock.now = anchor + 300
            with self.assertLogs(level="WARNING"):
                await self.c.reconcile()
            self.assertEqual(self.c.override_reason, "phase_changed_during_check")
            clock.now = anchor + 1800
            await self.c.reconcile()
            self.assertEqual(len(self.calls), 1)
            self.assertIsNone(self.c.program.deadline)

    async def test_deadline_overrides_check_and_stops_source(self):
        clock = types.SimpleNamespace(now=10000)
        fake_time = types.SimpleNamespace(time=lambda: clock.now, monotonic=lambda: clock.now)
        with patch(f"{PKG}.controller.time", fake_time):
            anchor, _ = await self.start_test_cycle(clock)
            clock.now = anchor + 300
            await self.c.reconcile()
            await self.c.reconcile()
            self.c.program.deadline = clock.now + 15
            self.reported("heat", 5, clock)
            await self.c.reconcile()
            self.assertEqual(self.c.status, "checking_override")
            clock.now += 15
            await self.c.reconcile()
            await self.c.reconcile()
            self.assertEqual(self.c.actual, "off")
            self.assertEqual(self.calls[-1][2]["hvac_mode"], "off")
            self.assertIsNone(self.c.program.deadline)
            self.assertIsNone(self.c.override_expected)
            self.assertNotIn("override_expected", self.c.store.data)

    async def test_explicit_stop_overrides_check(self):
        clock = types.SimpleNamespace(now=10000)
        fake_time = types.SimpleNamespace(time=lambda: clock.now, monotonic=lambda: clock.now)
        with patch(f"{PKG}.controller.time", fake_time):
            anchor, _ = await self.start_test_cycle(clock)
            clock.now = anchor + 300
            await self.c.reconcile()
            await self.c.reconcile()
            self.reported("heat", 5, clock)
            await self.c.reconcile()
            await self.c.set_mode("off")
            await self.c.reconcile()
            await self.c.reconcile()
            self.assertEqual(self.c.actual, "off")
            self.assertEqual(self.c.program.mode, "off")
            clock.now += 60
            await self.c.reconcile()
            self.assertIsNone(self.c.program.mode)
            self.assertIsNone(self.c.override_expected)
            self.assertEqual(len(self.calls), 3)

    async def test_reload_during_conflict_does_not_reheat(self):
        clock = types.SimpleNamespace(now=10000)
        fake_time = types.SimpleNamespace(time=lambda: clock.now, monotonic=lambda: clock.now)
        with patch(f"{PKG}.controller.time", fake_time):
            _, deadline = await self.start_test_cycle(clock)
            self.reported("off", 5, clock)
            await self.c.reconcile()
            restored = self.Controller(self.hass, self.entry)
            restored.store.data = self.c.store.data
            await restored.load()
            await restored.reconcile()
            self.assertEqual(restored.status, "checking_override")
            self.assertEqual(restored.program.deadline, deadline)
            clock.now += 61
            with self.assertLogs(level="WARNING"):
                await restored.reconcile()
            self.assertEqual(restored.override_reason, "no_new_source_report")
            self.assertIsNone(restored.program.mode)
            self.assertEqual(len(self.calls), 1)

    async def test_source_unavailable_during_conflict_preserves_check(self):
        clock = types.SimpleNamespace(now=10000)
        fake_time = types.SimpleNamespace(time=lambda: clock.now, monotonic=lambda: clock.now)
        with patch(f"{PKG}.controller.time", fake_time):
            _, deadline = await self.start_test_cycle(clock)
            self.reported("off", 5, clock)
            await self.c.reconcile()
            self.reported("unavailable", 5, clock)
            await self.c.reconcile()
            self.assertEqual(self.c.status, "unavailable")
            self.assertEqual(self.c.override_expected, "heat")
            self.assertEqual(self.c.program.deadline, deadline)
            clock.now += 20
            self.reported("off", 5, clock)
            await self.c.reconcile()
            self.assertEqual(self.c.status, "checking_override")
            self.assertEqual(len(self.calls), 1)
            clock.now += 20
            self.reported("heat", 21, clock)
            await self.c.reconcile()
            self.assertEqual(self.c.status, "matched")
            self.assertEqual(self.c.program.deadline, deadline)

    async def test_failed_heat_bounded_and_off_supersedes(self):
        self.hass.services.apply = False
        await self.c.set_mode("heat")
        await self.c.reconcile()
        # Back-to-back reconcile is throttled.
        await self.c.reconcile()
        self.assertEqual(len(self.calls), 1)
        for _ in range(3):
            self.c.last_attempt = time.monotonic() - 100
            await self.c.reconcile()
        self.assertEqual(self.c.program.mode, "off")
        self.assertEqual(len(self.calls), 3)
        await self.c.reconcile()
        self.assertEqual(self.calls[-1][2]["hvac_mode"], "off")
        self.assertEqual(len(self.calls), 4)
        self.assertEqual(self.c.error, "heat_not_confirmed")

    async def test_pending_heat_then_stop_issues_off_even_if_reports_off(self):
        self.hass.services.apply = False
        await self.c.set_mode("heat")
        await self.c.reconcile()
        await self.c.set_mode("off")
        await self.c.reconcile()
        self.assertEqual(self.calls[-1][2]["hvac_mode"], "off")
        self.assertIsNotNone(self.c.program.mode)
        await self.c.reconcile()
        self.assertEqual(self.c.program.mode, "off")
        with patch(f"{PKG}.controller.time.monotonic", return_value=self.c.shutdown_off_since + 60):
            await self.c.reconcile()
        self.assertIsNone(self.c.program.mode)

    async def test_never_uses_off_target_to_overwrite_desired_target(self):
        await self.c.set_target(25)
        await self.c.set_mode("heat")
        await self.c.reconcile()
        await self.c.reconcile()
        await self.c.set_mode("off")
        await self.c.reconcile()
        await self.c.reconcile()
        self.assertEqual(self.c.program.target, 25)

    async def test_invalid_saved_state_passive(self):
        self.c.store.data = {"target": 21, "mode": "heat", "preset": "cyclic"}
        await self.c.load()
        await self.c.reconcile()
        self.assertEqual(self.calls, [])
        self.assertEqual(self.c.error, "invalid_saved_state")

    async def test_external_setpoint_adopted_without_resetting_timer(self):
        await self.c.timer(True)
        await self.c.reconcile()
        await self.c.reconcile()
        deadline = self.c.program.deadline
        self.hass.states["climate.room"].attributes["temperature"] = 22
        await self.c.reconcile()
        self.assertEqual(self.c.program.target, 22)
        self.assertEqual(self.c.program.deadline, deadline)
        self.assertEqual(len(self.calls), 1)
