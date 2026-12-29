"""HA lifecycle / serialized reconciliation and persistence."""
import asyncio
import logging
import math
import time
from datetime import timedelta

from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.storage import Store

from .const import (
    DOMAIN, CONF_SOURCE, CONF_TARGET, TICK_SECONDS, RETRY_SECONDS,
    COMMAND_TIMEOUT, OVERRIDE_CONFIRM_SECONDS, SHUTDOWN_CONFIRM_SECONDS,
)
from .scheduler import Program, next_command

_LOGGER = logging.getLogger(__name__)


def numeric(value, default=None):
    try:
        value = float(value)
        return value if math.isfinite(value) else default
    except (ValueError, TypeError):
        return default


class Controller:
    def __init__(self, hass, entry):
        self.hass, self.entry = hass, entry
        self.source_id = entry.data[CONF_SOURCE]
        self.store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}")
        self.program = Program(target=float(entry.data[CONF_TARGET]))
        self.lock = asyncio.Lock()
        self.listeners = set()
        self.unsubscribers = []
        self.task = None
        self.closed = False
        self.pending = None
        self.last_attempt = 0.0
        self.attempt_count = 0
        self.failure_latched = False
        self.external_override = False
        # A reported mode reversal is not necessarily a physical user action.
        # Keep the program and deadline intact while observing the source.
        self.override_expected = None
        self.override_since = 0.0
        self.override_report = None
        self.override_reason = None
        self.off_guard_until = 0.0
        # A completed service call or a single optimistic OFF report is not
        # enough to relinquish a stop. Program.mode == "off" persists the
        # intent; these transient confirmation clocks restart after reload.
        self.reset_shutdown()
        self.stable = None
        self.status = "manual"
        self.error = None
        self.wake = asyncio.Event()

    @property
    def source(self):
        # Do not control a new device that reuses an old entity ID after rename.
        if self.entry.unique_id != self.entry.data[CONF_SOURCE]:
            registered = er.async_get(self.hass).async_get(self.source_id)
            if registered is None or registered.id != self.entry.unique_id:
                return None
        return self.hass.states.get(self.source_id)

    @property
    def available(self):
        s = self.source
        return s is not None and s.state in ("off", "heat")

    @property
    def actual(self):
        return self.source.state if self.available else None

    def attribute(self, key, default=None):
        return self.source.attributes.get(key, default) if self.source else default

    @property
    def min_temp(self):
        return numeric(self.attribute("min_temp"), 5.0)

    @property
    def max_temp(self):
        return numeric(self.attribute("max_temp"), 40.0)

    @property
    def temp_step(self):
        return numeric(self.attribute("target_temp_step"), 1.0) or 1.0

    @property
    def target(self):
        return self.program.target

    @property
    def display_mode(self):
        return self.program.mode or self.actual or "off"

    async def load(self):
        # Follow registry rename at startup when a stable source ID exists.
        registry = er.async_get(self.hass)
        # Registry entry.id is stable; scan only at startup, not at every tick.
        for entity in registry.entities.values():
            if entity.id == self.entry.unique_id and entity.entity_id.startswith("climate."):
                self.source_id = entity.entity_id
                break
        data = await self.store.async_load()
        if data is not None:
            try:
                snapshot = dict(data)
                expected = snapshot.pop("override_expected", None)
                restored = Program.from_snapshot(snapshot)
                if expected is not None and (
                    expected not in ("off", "heat") or restored.mode != "heat"
                ):
                    raise ValueError("Invalid saved override check")
                self.program = restored
                if expected is not None:
                    # Do not silently resume heating across a reload while a
                    # potentially manual OFF is still being investigated.
                    self.override_expected = expected
                    self.override_since = time.monotonic()
                    self.override_report = getattr(self.source, "last_reported", None)
                    self.status = "checking_override"
            except (TypeError, ValueError):
                _LOGGER.error("Invalid persisted heating program for %s; no commands will be sent", self.source_id)
                self.error = "invalid_saved_state"

    async def save(self):
        snapshot = self.program.snapshot()
        if self.override_expected is not None:
            snapshot["override_expected"] = self.override_expected
        await self.store.async_save(snapshot)

    def clear_override_check(self):
        self.override_expected = None
        self.override_since = 0.0
        self.override_report = None

    def reset_shutdown(self):
        self.shutdown_sent = False
        self.shutdown_last_attempt = None
        self.shutdown_off_since = None

    async def expire_timer(self, now):
        if not self.program.expire(now):
            return False
        self.clear_override_check()
        self.reset_shutdown()
        self.stable = None
        await self.save()
        _LOGGER.info("%s: shutdown timer expired; confirming OFF", self.source_id)
        return True

    async def reconcile_shutdown(self):
        """Keep the persisted OFF intent until an explicit OFF has settled."""
        self.stable = None
        if not self.available:
            self.shutdown_sent = False
            self.shutdown_off_since = None
            self.status = "unavailable"
            return

        now = time.monotonic()
        if self.shutdown_sent and self.actual == "off":
            if not self.failure_latched:
                self.error = None
            if self.shutdown_off_since is None:
                self.shutdown_off_since = now
            if now - self.shutdown_off_since < SHUTDOWN_CONFIRM_SECONDS:
                self.status = "waiting_confirmation"
                return
            # Release only after a full uninterrupted OFF observation window.
            # A failed storage write must not discard the shutdown intent.
            self.program.release()
            try:
                await self.save()
            except Exception:
                self.program.stop()
                raise
            self.pending = None
            self.attempt_count = 0
            self.off_guard_until = 0.0
            self.reset_shutdown()
            if not self.failure_latched:
                self.error = None
            self.status = "heat_failed_stopped" if self.failure_latched else "manual"
            _LOGGER.info("%s: shutdown OFF confirmed; control released", self.source_id)
            return

        # A late HEAT report or unavailable source restarts confirmation.
        # Always send an explicit OFF on entry, even in a resting window.
        self.shutdown_off_since = None
        if (
            self.shutdown_last_attempt is not None
            and now - self.shutdown_last_attempt < RETRY_SECONDS
        ):
            self.status = "waiting_confirmation"
            return
        if self.shutdown_last_attempt is not None:
            if not self.failure_latched:
                self.error = "not_confirmed"
            _LOGGER.warning("%s: shutdown OFF not confirmed; retrying", self.source_id)
        self.shutdown_sent = False
        self.shutdown_last_attempt = now
        self.pending = ("off", "set_hvac_mode", (("hvac_mode", "off"),))
        self.last_attempt = now
        self.status = "waiting_confirmation"
        if await self.send_command("set_hvac_mode", {"hvac_mode": "off"}):
            self.shutdown_sent = True
            if self.actual == "off":
                self.shutdown_off_since = time.monotonic()

    async def check_override(self, desired, actual, actual_target, tolerance):
        """Return True while control must be withheld or has been released."""
        if self.override_expected is None:
            if self.stable != (desired, desired) or self.pending is not None or actual == desired:
                return False
            self.override_expected = desired
            self.override_since = time.monotonic()
            self.override_report = getattr(self.source, "last_reported", None)
            self.stable = None
            await self.save()
            _LOGGER.info(
                "%s: checking reported mode reversal (expected=%s, observed=%s, phase=%s)",
                self.source_id, desired, actual, self.program.phase(time.time()),
            )

        expected = self.override_expected
        elapsed = time.monotonic() - self.override_since
        # A transient HEAT report can carry the old OFF setpoint. Do not
        # turn that into a corrective temperature command during recovery.
        target_matches = expected == "off" or (
            actual_target is not None and abs(actual_target - self.target) <= tolerance
        )
        if desired == expected and actual == expected and target_matches:
            # No new command, timer start or cycle anchor change is needed.
            self.clear_override_check()
            self.override_reason = None
            await self.save()
            _LOGGER.info("%s: source mode recovered after %.1fs; program retained", self.source_id, elapsed)
            return False

        # Do not let a phase boundary silently authorize heating after a
        # possible manual OFF (or suppress a possible manual HEAT).
        # A deadline may have elapsed while saving the conflict check.
        # Do not release a now-expired program as an external override.
        if self.program.deadline is not None and time.time() >= self.program.deadline:
            return True
        if desired != expected or elapsed >= OVERRIDE_CONFIRM_SECONDS:
            if desired != expected:
                reason = "phase_changed_during_check"
            elif actual == expected and not target_matches:
                reason = "recovery_target_conflict"
            else:
                reason = "persistent_mode_conflict"
            report = getattr(self.source, "last_reported", None)
            fresh = report is not None and self.override_report is not None and report > self.override_report
            if reason == "persistent_mode_conflict" and not fresh:
                reason = "no_new_source_report"
            self.override_reason = reason
            self.program.release()
            self.clear_override_check()
            self.stable = None
            self.external_override = True
            self.status = "external_override"
            await self.save()
            _LOGGER.warning(
                "%s: released program after mode conflict (reason=%s, expected=%s, observed=%s, "
                "desired=%s, elapsed=%.1fs, newer_report=%s); possible external control, timer cancelled",
                self.source_id, reason, expected, actual, desired, elapsed, fresh,
            )
            return True

        # Observe passively: never countermand a potential external action.
        self.status = "checking_override"
        return True

    @callback
    def subscribe(self, writer):
        self.listeners.add(writer)
        return lambda: self.listeners.discard(writer)

    @callback
    def notify(self):
        for writer in tuple(self.listeners):
            writer()

    @callback
    def request(self, *_):
        if not self.closed:
            self.wake.set()

    @callback
    def start(self):
        self.unsubscribers = [
            async_track_state_change_event(self.hass, [self.source_id], self.request),
            async_track_time_interval(self.hass, self.request, timedelta(seconds=TICK_SECONDS)),
        ]
        self.task = self.entry.async_create_background_task(
            self.hass, self.run(), f"{DOMAIN}-{self.entry.entry_id}"
        )
        self.request()

    async def close(self):
        self.closed = True
        for unsub in self.unsubscribers:
            unsub()
        self.unsubscribers.clear()
        if self.task:
            self.task.cancel()
            try:
                await self.task
            except asyncio.CancelledError:
                pass
        # Unload/reload is not an OFF request. User must explicitly stop before removal.
        self.listeners.clear()

    async def change(self, mutate, *, take_control=False):
        """Persist intent before making changes to hardware."""
        async with self.lock:
            previous = self.program.snapshot()
            previous_check = (self.override_expected, self.override_since, self.override_report)
            try:
                mutate(self.program, time.time())
                self.program.validate()
                if take_control or self.program.mode != "heat":
                    self.clear_override_check()
                await self.save()
            except (ValueError, TypeError) as exc:
                self.program = Program(**previous)
                self.override_expected, self.override_since, self.override_report = previous_check
                raise HomeAssistantError(str(exc)) from exc
            except Exception:
                self.program = Program(**previous)
                self.override_expected, self.override_since, self.override_report = previous_check
                raise
            if previous["mode"] != self.program.mode:
                self.reset_shutdown()
            # A new user command can supersede a previous desired state.
            # Keep existing retry timestamp to avoid back-to-back bus writes.
            self.stable = None
            self.error = None
            self.failure_latched = False
            self.external_override = False
            self.override_reason = None
            self.attempt_count = 0
            self.request()
            self.notify()

    def takeover(self, p, now):
        if p.mode is None and self.actual == "heat":
            observed = numeric(self.attribute("temperature"))
            if observed is not None and self.min_temp <= observed <= self.max_temp:
                p.target = observed
        p.heat(now)

    async def set_mode(self, mode):
        if mode == "heat" and not self.available:
            raise HomeAssistantError("Source thermostat is unavailable")
        if mode not in ("heat", "off"):
            raise HomeAssistantError("Only heat and off are supported")
        await self.change(lambda p, now: self.takeover(p, now) if mode == "heat" else p.stop(), take_control=True)

    async def set_target(self, target, mode=None):
        target = numeric(target)
        if target is None or not self.min_temp <= target <= self.max_temp:
            raise HomeAssistantError("Target temperature outside source bounds")
        step = self.temp_step
        target = self.min_temp + round((target - self.min_temp) / step) * step
        target = min(self.max_temp, max(self.min_temp, target))

        def mutate(p, now):
            p.target = target
            if mode == "off":
                p.stop()
            elif mode == "heat":
                p.heat(now)
            elif p.mode is None and self.actual == "heat":
                p.heat(now)
        if mode == "heat" and not self.available:
            raise HomeAssistantError("Source thermostat is unavailable")
        if mode not in (None, "heat", "off"):
            raise HomeAssistantError("Unsupported HVAC mode")
        await self.change(mutate, take_control=mode is not None)

    async def set_preset(self, preset):
        def mutate(p, now):
            # Selecting a preset while passive and source is heating is an explicit takeover.
            if p.mode is None and self.actual == "heat":
                self.takeover(p, now)
            p.set_preset(preset, now)
        await self.change(mutate)

    async def set_minutes(self, key, minutes):
        await self.change(lambda p, _: p.set_minutes(key, minutes))

    async def timer(self, enabled):
        if enabled and not self.available:
            raise HomeAssistantError("Source thermostat is unavailable")
        def mutate(p, now):
            if enabled:
                self.takeover(p, now)
                p.start_timer(now)
            else:
                p.cancel_timer(now)
        await self.change(mutate, take_control=enabled)

    async def run(self):
        while not self.closed:
            await self.wake.wait()
            self.wake.clear()
            try:
                async with self.lock:
                    await self.reconcile()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                self.error = "reconcile_error"
                _LOGGER.warning("Reconcile failed for %s: %s", self.source_id, type(exc).__name__)
            self.notify()

    async def reconcile(self):
        now = time.time()
        await self.expire_timer(now)
        if self.program.mode == "off":
            await self.reconcile_shutdown()
            return
        self.reset_shutdown()
        desired = self.program.desired(now)
        if desired is None:
            self.clear_override_check()
            self.pending = self.stable = None
            self.status = ("heat_failed_stopped" if self.failure_latched else "external_override" if self.external_override else "manual") if self.available else "unavailable"
            return
        if not self.available:
            self.status = "unavailable"
            self.stable = None
            return

        actual = self.actual
        actual_target = numeric(self.attribute("temperature"))
        target = self.program.target
        if desired == "heat" and not self.min_temp <= target <= self.max_temp:
            self.failure_latched = True
            self.error = "target_outside_source_range"
            self.program.stop()
            self.clear_override_check()
            self.stable = None
            await self.save()
            await self.reconcile_shutdown()
            return
        tolerance = self.temp_step / 10
        # Explicit stop and an expired timer bypass conflict observation.
        if self.program.mode == "heat":
            checking = await self.check_override(desired, actual, actual_target, tolerance)
            if await self.expire_timer(time.time()):
                await self.reconcile_shutdown()
                return
            if checking:
                return
        command = next_command(desired, target, actual, actual_target, tolerance)
        # A prior HEAT request may still arrive even if OFF is observed now.
        # Supersede it explicitly and keep an OFF confirmation guard.
        if desired == "off" and self.pending is not None and self.pending[0] == "heat":
            command = ("set_hvac_mode", {"hvac_mode": "off"})
            self.off_guard_until = time.monotonic() + RETRY_SECONDS
        if desired == "off" and command is None and time.monotonic() < self.off_guard_until:
            self.status = "waiting_confirmation"
            return
        # A settled source temperature change can still be adopted.
        if self.stable is not None and self.pending is None:
            old_desired, old_actual = self.stable
            if old_desired == desired == actual == "heat" and actual_target is not None:
                # A settled source temperature changed outside our controller.
                # Adopt the value rather than fighting a wallpad temperature edit.
                if self.min_temp <= actual_target <= self.max_temp and abs(actual_target - target) > tolerance:
                    self.program.target = actual_target
                    await self.save()
                    command = None
        if command is None:
            if not self.failure_latched:
                self.error = None
            self.pending = None
            self.attempt_count = 0
            self.stable = (desired, actual)
            self.status = "matched"
            self.off_guard_until = 0.0
            return

        self.stable = None
        service, data = command
        key = (desired, service, tuple(data.items()))
        since = time.monotonic() - self.last_attempt
        # OFF can supersede pending HEAT; otherwise bound retry frequency.
        if self.pending is not None and since < RETRY_SECONDS:
            if not (desired == "off" and self.pending[0] == "heat"):
                self.status = "waiting_confirmation"
                return
        if self.pending == key:
            self.attempt_count += 1
        else:
            self.attempt_count = 1
        if desired == "heat" and self.attempt_count > 3:
            # Stop on three unconfirmed attempts. OFF will be retried until matched.
            self.failure_latched = True
            self.error = "heat_not_confirmed"
            self.program.stop()
            await self.save()
            self.request()
            return
        if self.attempt_count > 1 and not self.failure_latched:
            self.error = "not_confirmed"
        # Recheck the absolute deadline immediately before issuing HEAT.
        if desired == "heat" and await self.expire_timer(time.time()):
            await self.reconcile_shutdown()
            return
        self.pending = key
        self.last_attempt = time.monotonic()
        self.status = "waiting_confirmation"
        await self.send_command(service, data)
        # A blocking service may outlast the deadline. Reconcile again
        # immediately instead of waiting for the periodic tick.
        if await self.expire_timer(time.time()):
            await self.reconcile_shutdown()

    async def send_command(self, service, data):
        try:
            async with asyncio.timeout(COMMAND_TIMEOUT):
                await self.hass.services.async_call(
                    "climate", service, {**data, "entity_id": self.source_id}, blocking=True
                )
        except Exception as exc:
            if not self.failure_latched:
                self.error = "command_failed"
            self.status = "command_failed"
            _LOGGER.warning("Heating command failed for %s: %s", self.source_id, type(exc).__name__)
            return False
        return True
