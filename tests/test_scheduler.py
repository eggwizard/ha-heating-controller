"""Pure-policy tests; no device, API token, or HA installation needed."""
import importlib.util
import sys
import unittest
from pathlib import Path

path = Path(__file__).resolve().parents[1] / "custom_components/heating_controller/scheduler.py"
spec = importlib.util.spec_from_file_location("heating_policy", path)
mod = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = mod
spec.loader.exec_module(mod)
Program, next_command = mod.Program, mod.next_command
pic_spec = importlib.util.spec_from_file_location("heating_presentation", path.parent / "presentation.py")
pic = importlib.util.module_from_spec(pic_spec)
pic_spec.loader.exec_module(pic)
state_picture = pic.state_picture


class SchedulerTests(unittest.TestCase):
    def test_picture_selected_but_not_running_cycle_is_not_active(self):
        p = Program(21, preset="cyclic")
        self.assertTrue(state_picture(p, "off", 100).endswith("/off.png"))
        self.assertTrue(state_picture(p, "heat", 100).endswith("/heat.png"))

    def test_picture_at_timer_expiry_and_unavailable(self):
        p = Program(21, preset="cyclic", timer_minutes=30)
        p.start_timer(100)
        self.assertTrue(state_picture(p, "heat", 100).endswith("/cycle_heat.png"))
        self.assertTrue(state_picture(p, "off", 700).endswith("/cycle_rest.png"))
        # At expiry there is no continuing cycle; observed HEAT remains visible
        # until the source reports OFF, independently of requested shutdown.
        self.assertTrue(state_picture(p, "heat", 1900).endswith("/heat.png"))
        self.assertTrue(state_picture(p, "off", 1900).endswith("/off.png"))
        self.assertIsNone(state_picture(p, None, 100))
        self.assertIsNone(state_picture(p, "unavailable", 100))

    def test_picture_normal_timer_does_not_show_repeat_arrow(self):
        p = Program(21)
        p.start_timer(100)
        self.assertTrue(state_picture(p, "heat", 100).endswith("/heat.png"))

    def test_default_settings(self):
        p = Program(21)
        p.validate()
        self.assertEqual((p.period, p.on_minutes, p.timer_minutes), (60, 10, 120))

    def test_timer_grid(self):
        p = Program(21)
        for invalid in (0, 1, 15, 31, 45, 1441, 1470, float("nan")):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    p.set_minutes("timer_minutes", invalid)
                self.assertEqual(p.timer_minutes, 120)
        for valid in (30, 60, 90, 480, 1440):
            p.set_minutes("timer_minutes", valid)
            p.start_timer(100)
            self.assertEqual(p.deadline, 100 + valid * 60)

    def test_legacy_timer_migration_preserves_deadline_and_cycle(self):
        for old, expected in ((5, 30), (43, 30), (119, 90), (120, 120), (1440, 1440)):
            with self.subTest(old=old):
                data = Program(21, preset="cyclic", period=50, on_minutes=15).snapshot()
                data.update(timer_minutes=old, mode="heat", anchor=100, deadline=100 + old * 60)
                q = Program.from_snapshot(data)
                self.assertEqual(q.timer_minutes, expected)
                self.assertEqual(q.deadline, data["deadline"])
                self.assertEqual((q.period, q.on_minutes), (50, 15))
                self.assertEqual(q.anchor, 100)
                self.assertFalse(q.expire(q.deadline - 1))
                self.assertTrue(q.expire(data["deadline"]))

    def test_passive_no_commands(self):
        p = Program(21)
        self.assertIsNone(p.desired(100))
        self.assertEqual(p.phase(100), "manual")

    def test_cyclic_boundaries_and_wrap(self):
        p = Program(21, preset="cyclic")
        p.heat(100)
        self.assertEqual(p.desired(100), "heat")
        self.assertEqual(p.desired(699), "heat")
        self.assertEqual(p.desired(700), "off")
        self.assertEqual(p.desired(3699), "off")
        self.assertEqual(p.desired(3700), "heat")

    def test_restart(self):
        p = Program(21, preset="cyclic")
        p.heat(100)
        p.start_timer(100)
        q = Program(**p.snapshot())
        q.validate()
        self.assertEqual(q.desired(1000), "off")
        self.assertEqual(q.desired(3700), "heat")
        self.assertEqual(q.deadline, 7300)

    def test_expired_timer_preempts_new_window(self):
        p = Program(21, preset="cyclic", timer_minutes=60)
        p.start_timer(100)
        self.assertEqual(p.desired(3700), "off")
        self.assertTrue(p.expire(3700))
        self.assertEqual(p.mode, "off")
        self.assertIsNone(p.deadline)
        self.assertEqual(p.desired(7400), "off")

    def test_timer_starts_normal(self):
        p = Program(21)
        p.start_timer(100)
        self.assertEqual(p.desired(100), "heat")
        self.assertEqual(p.desired(7299), "heat")
        self.assertTrue(p.expire(7300))
        self.assertEqual(p.desired(7300), "off")

    def test_cancel_timer_leaves_cycle(self):
        p = Program(21, preset="cyclic")
        p.start_timer(100)
        p.cancel_timer(7299)
        self.assertEqual(p.anchor, 100)
        self.assertIsNone(p.deadline)
        self.assertEqual(p.desired(7300), "heat")

    def test_cancel_timer_at_or_after_expiry_stops_program(self):
        for preset in ("normal", "cyclic"):
            for offset in (0, 1):
                with self.subTest(preset=preset, offset=offset):
                    p = Program(21, preset=preset, timer_minutes=60)
                    p.start_timer(100)
                    p.cancel_timer(3700 + offset)
                    self.assertEqual(p.mode, "off")
                    self.assertIsNone(p.anchor)
                    self.assertIsNone(p.deadline)
                    self.assertEqual(p.desired(7300), "off")

    def test_change_timer_duration_does_not_restart(self):
        p = Program(21)
        p.start_timer(100)
        p.set_minutes("timer_minutes", 30)
        self.assertEqual(p.deadline, 7300)

    def test_set_preset_reanchors_active(self):
        p = Program(21)
        p.heat(100)
        p.set_preset("cyclic", 600)
        self.assertEqual(p.anchor, 600)

    def test_invalid_period_rolls_back(self):
        p = Program(21)
        with self.assertRaises(ValueError):
            p.set_minutes("period", 9)
        self.assertEqual(p.period, 60)
        with self.assertRaises(ValueError):
            p.set_minutes("on_minutes", 61)
        self.assertEqual(p.on_minutes, 10)

    def test_remaining_counts(self):
        p = Program(21, preset="cyclic", on_minutes=40, timer_minutes=30)
        p.start_timer(100)
        self.assertEqual(p.phase_remaining(100), 1800)
        self.assertEqual(p.timer_remaining(101), 1799)
        self.assertEqual(p.timer_remaining(1901), 0)

    def test_full_duty_cycle(self):
        p = Program(21, preset="cyclic", on_minutes=60)
        p.heat(100)
        self.assertEqual(p.desired(3699), "heat")
        self.assertIsNone(p.phase_remaining(3699))

    def test_backward_clock(self):
        p = Program(21, preset="cyclic")
        p.heat(100)
        self.assertEqual(p.desired(50), "off")
        self.assertEqual(p.phase_remaining(50), 50)

    def test_stop_clears_timer(self):
        p = Program(21)
        p.start_timer(100)
        p.stop()
        self.assertIsNone(p.deadline)
        self.assertEqual(p.desired(0), "off")

    def test_release_external_control(self):
        p = Program(21, preset="cyclic")
        p.start_timer(100)
        p.release()
        self.assertIsNone(p.desired(100))
        self.assertIsNone(p.deadline)

    def test_unavailable_no_command(self):
        self.assertIsNone(next_command("heat", 21, None, None))
        self.assertIsNone(next_command("off", 21, "unavailable", None))

    def test_on_from_off_ignores_source_five(self):
        self.assertEqual(next_command("heat", 21, "off", 5),
                         ("set_temperature", {"temperature": 21, "hvac_mode": "heat"}))

    def test_rest_never_sets_temperature(self):
        self.assertIsNone(next_command("off", 21, "off", 5))
        self.assertEqual(next_command("off", 21, "heat", 30),
                         ("set_hvac_mode", {"hvac_mode": "off"}))

    def test_heat_change_target_only(self):
        self.assertEqual(next_command("heat", 21, "heat", 23),
                         ("set_temperature", {"temperature": 21}))
        self.assertIsNone(next_command("heat", 21, "heat", 21))

    def test_invalid_saved_state(self):
        with self.assertRaises(ValueError):
            Program(21, mode="heat", preset="cyclic").validate()
        with self.assertRaises(ValueError):
            Program(float("nan")).validate()


if __name__ == "__main__":
    unittest.main()
