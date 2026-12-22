"""Clock-based policy, independent of Home Assistant and I/O."""
from dataclasses import asdict, dataclass
import math

MODES = ("normal", "cyclic")
MIN_PERIOD, MAX_PERIOD = 10, 1440
MIN_ON, MAX_ON = 1, 1440
MIN_TIMER, MAX_TIMER = 30, 1440
TIMER_STEP = 30


@dataclass
class Program:
    target: float
    preset: str = "normal"
    period: int = 60
    on_minutes: int = 10
    timer_minutes: int = 120
    # None: follow the original thermostat, don't send commands.
    mode: str | None = None
    anchor: float | None = None
    deadline: float | None = None

    def validate(self):
        if self.preset not in MODES or self.mode not in (None, "off", "heat"):
            raise ValueError("Invalid mode")
        if not (MIN_PERIOD <= self.period <= MAX_PERIOD and
                MIN_ON <= self.on_minutes <= self.period and
                MIN_TIMER <= self.timer_minutes <= MAX_TIMER and
                self.timer_minutes % TIMER_STEP == 0):
            raise ValueError("Invalid cycle, heating time or timer duration")
        if not math.isfinite(self.target):
            raise ValueError("Invalid target")
        if any(v is not None and not math.isfinite(v) for v in (self.anchor, self.deadline)):
            raise ValueError("Invalid time")
        if self.mode != "heat" and self.deadline is not None:
            raise ValueError("Timer requires heating")
        if self.mode == "heat" and self.preset == "cyclic" and self.anchor is None:
            raise ValueError("Cyclic mode requires start time")

    @classmethod
    def from_snapshot(cls, data):
        # v0.1.0 allowed any whole minute. Normalize only the next timer
        # setting to the new 30-minute grid; preserve the active deadline.
        p = cls(**data)
        minutes = p.timer_minutes
        if type(minutes) is int and 1 <= minutes <= MAX_TIMER:
            p.timer_minutes = max(MIN_TIMER, minutes // TIMER_STEP * TIMER_STEP)
        p.validate()
        return p

    def snapshot(self):
        return asdict(self)

    def heat(self, now):
        if self.mode != "heat":
            self.anchor = now
        self.mode = "heat"

    def stop(self):
        self.mode = "off"
        self.anchor = self.deadline = None

    def release(self):
        self.mode = self.anchor = self.deadline = None

    def set_preset(self, preset, now):
        if preset not in MODES:
            raise ValueError("Invalid preset")
        if preset != self.preset and self.mode == "heat":
            self.anchor = now
        self.preset = preset

    def set_minutes(self, key, value):
        if key not in ("period", "on_minutes", "timer_minutes"):
            raise ValueError("Invalid setting")
        if not math.isfinite(float(value)) or int(value) != value:
            raise ValueError("Use whole minutes")
        old = getattr(self, key)
        setattr(self, key, int(value))
        try:
            self.validate()
        except ValueError:
            setattr(self, key, old)
            raise

    def start_timer(self, now):
        self.heat(now)
        self.deadline = now + self.timer_minutes * 60

    def cancel_timer(self, now):
        # Once the deadline has passed, cancellation must not erase the
        # shutdown intent before reconciliation has had a chance to run.
        if not self.expire(now):
            self.deadline = None

    def expire(self, now):
        if self.deadline is not None and now >= self.deadline:
            self.stop()
            return True
        return False

    def desired(self, now):
        if self.deadline is not None and now >= self.deadline:
            return "off"
        if self.mode != "heat" or self.preset == "normal":
            return self.mode
        if self.anchor is None or now < self.anchor:
            # Wall clock moved backward. Do not heat before the anchor.
            return "off"
        return "heat" if (now - self.anchor) % (self.period * 60) < self.on_minutes * 60 else "off"

    def phase(self, now):
        desired = self.desired(now)
        if self.mode != "heat":
            return "stopping" if self.mode == "off" else "manual"
        if self.deadline is not None and now >= self.deadline:
            return "stopping"
        if self.preset == "normal":
            return "normal"
        return "heating_window" if desired == "heat" else "resting"

    def timer_remaining(self, now):
        return max(0, math.ceil(self.deadline - now)) if self.deadline is not None else 0

    def phase_remaining(self, now):
        if self.phase(now) not in ("heating_window", "resting"):
            return None
        if now < self.anchor:
            seconds = self.anchor - now
        elif self.on_minutes == self.period:
            return self.timer_remaining(now) if self.deadline is not None else None
        else:
            position = (now - self.anchor) % (self.period * 60)
            end = self.on_minutes * 60 if position < self.on_minutes * 60 else self.period * 60
            seconds = end - position
        if self.deadline is not None:
            seconds = min(seconds, self.deadline - now)
        return max(0, math.ceil(seconds))


def next_command(desired, target, actual, actual_target, tolerance=0.01):
    """Return one standard HA climate service call or None.

    SET_TEMPERATURE + heat is a standard HA climate action; source may process
    both, or may require mode first. A subsequent reconcile corrects either.
    Never send a temperature change in an off window.
    """
    if desired is None or actual not in ("off", "heat"):
        return None
    if desired == "off":
        return ("set_hvac_mode", {"hvac_mode": "off"}) if actual != "off" else None
    if actual == "off":
        return ("set_temperature", {"temperature": target, "hvac_mode": "heat"})
    if actual_target is None or abs(actual_target - target) > tolerance:
        return ("set_temperature", {"temperature": target})
    return None
