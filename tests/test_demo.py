"""The WH-1000XM5 stand-in: every setting round-tripped without a radio.

The stand-in answers through the real framing, so these fail if an encoder
and its parser ever stop agreeing.
"""

import contextlib
import io
import json
import unittest
from unittest import mock

import support

sonyhp = support.sonyhp


class TestDemoDevice(unittest.TestCase):
    """Round trips through the stand-in device.

    Every request goes out through the real framing and comes back as a real
    reply payload, so these tests fail if an encoder and its parser ever stop
    agreeing — the failure mode that would otherwise only show up with
    headphones on your head.
    """

    def setUp(self):
        self.link = sonyhp.DemoLink()
        self.link.refresh()

    def test_refresh_fills_in_the_whole_state(self):
        state = self.link.state
        self.assertEqual(state["protocol"], "v2")
        self.assertEqual(state["name"], "WH-1000XM5 (demo)")
        for key in ("firmware", "codec", "battery", "nc_mode", "ambient_level", "eq_preset",
                    "eq_bass", "eq_bands", "dsee", "connection_quality", "speak_to_chat",
                    "stc_sensitivity", "stc_timeout", "pause_when_taken_off",
                    "auto_power_off", "touch_sensor", "voice_notifications"):
            self.assertIsNotNone(state[key], key)
        self.assertEqual(state["firmware"], "2.5.1")
        self.assertEqual(state["touch_slot"], 0xD1)
        self.assertIn("touch-sensor", state["features"])

    def test_mode_changes_come_back_from_the_device(self):
        for mode in ("ambient-sound", "off", "noise-cancelling"):
            sonyhp.apply_setting(self.link, "nc", mode)
            self.assertEqual(self.link.state["nc_mode"], mode)

    def test_cycle_walks_the_modes(self):
        sonyhp.apply_setting(self.link, "nc", "noise-cancelling")
        seen = []
        for _ in range(3):
            sonyhp.apply_setting(self.link, "nc", "cycle")
            seen.append(self.link.state["nc_mode"])
        self.assertEqual(seen, ["ambient-sound", "off", "noise-cancelling"])

    def test_ambient_level_survives_the_round_trip(self):
        sonyhp.apply_setting(self.link, "ambient-level", 17)
        self.assertEqual(self.link.state["ambient_level"], 17)
        self.assertEqual(self.link.state["nc_mode"], "ambient-sound")

    def test_focus_on_voice_does_not_disturb_the_level(self):
        sonyhp.apply_setting(self.link, "ambient-level", 6)
        sonyhp.apply_setting(self.link, "focus-on-voice", "on")
        self.assertIs(self.link.state["focus_on_voice"], True)
        self.assertEqual(self.link.state["ambient_level"], 6)

    def test_equalizer_preset(self):
        sonyhp.apply_setting(self.link, "eq", "speech")
        self.assertEqual(self.link.state["eq_preset"], "speech")

    def test_equalizer_custom_bands(self):
        sonyhp.apply_setting(self.link, "eq-bands", "3,-2,0,1,4,-1")
        self.assertEqual(self.link.state["eq_bass"], 3)
        self.assertEqual(self.link.state["eq_bands"], [-2, 0, 1, 4, -1])
        self.assertEqual(self.link.state["eq_preset"], "manual")

    def test_speak_to_chat_config(self):
        sonyhp.apply_setting(self.link, "stc-sensitivity", "low")
        sonyhp.apply_setting(self.link, "stc-timeout", "off")
        self.assertEqual(self.link.state["stc_sensitivity"], "low")
        self.assertEqual(self.link.state["stc_timeout"], "off")

    def test_auto_power_off(self):
        sonyhp.apply_setting(self.link, "auto-power-off", "off")
        self.assertEqual(self.link.state["auto_power_off"], "off")
        sonyhp.apply_setting(self.link, "auto-power-off", "when-taken-off")
        self.assertEqual(self.link.state["auto_power_off"], "when-taken-off")

    def test_every_toggle_flips_both_ways(self):
        for key, state_key in (("dsee", "dsee"), ("speak-to-chat", "speak_to_chat"),
                               ("pause-when-taken-off", "pause_when_taken_off"),
                               ("voice-notifications", "voice_notifications")):
            for value in (True, False):
                sonyhp.apply_setting(self.link, key, "on" if value else "off")
                self.assertIs(self.link.state[state_key], value, key)

    def test_connection_quality_round_trip(self):
        for value in ("stable", "sound-quality"):
            sonyhp.apply_setting(self.link, "connection-quality", value)
            self.assertEqual(self.link.state["connection_quality"], value)

    def test_a_timer_auto_power_off_is_refused(self):
        with self.assertRaises(ValueError):
            sonyhp.apply_setting(self.link, "auto-power-off", "3-hour")


class TestDemoMalformed(unittest.TestCase):
    """A malformed write is shrugged off, not a crash in the round trip."""

    def setUp(self):
        self.link = sonyhp.DemoLink()
        self.link.refresh()

    def write_and_settle(self, msg_type, payload):
        self.link.write(msg_type, bytes(payload))
        self.link.pump(0.05)

    def test_a_truncated_dsee_write_is_ignored(self):
        self.write_and_settle(sonyhp.MSG_COMMAND_1, [0xE8, 0x01])
        self.assertIs(self.link.state["dsee"], False)

    def test_an_out_of_range_connection_quality_is_ignored(self):
        self.write_and_settle(sonyhp.MSG_COMMAND_1, [0xE8, 0x00, 0x07])
        self.assertEqual(self.link.state["connection_quality"], "sound-quality")

    def test_a_truncated_ambient_write_is_ignored(self):
        self.write_and_settle(sonyhp.MSG_COMMAND_1, [0x68, 0x17, 0x01])
        self.assertEqual(self.link.state["nc_mode"], "noise-cancelling")


class TestWriteThenVerify(unittest.TestCase):
    """A write is pending until the device's own read-back moves.

    The stand-in link has no daemon above it, so its `on_change` records every
    state the helper would publish; that is how the intermediate pending state
    is observed without a second process. A device in stubborn mode ACKs a
    write without changing the value, which is the refusal path.
    """

    def setUp(self):
        self.link = sonyhp.DemoLink()
        self.link.refresh()
        self.seen = []
        self.link.on_change = lambda state: self.seen.append(
            (list(state.get("pending") or []), dict(state.get("refused") or {})))

    def test_a_confirmed_write_is_pending_until_the_read_back_moves(self):
        sonyhp.apply_setting(self.link, "nc", "off")
        self.assertIn((["nc"], {}), self.seen,
                      "the write must be published as pending")
        self.assertEqual(self.link.state["pending"], [])
        self.assertEqual(self.link.state["refused"], {})
        self.assertEqual(self.link.state["nc_mode"], "off")

    def test_a_stubborn_write_ends_up_refused_with_a_reason(self):
        self.link.device.stubborn = True
        sonyhp.apply_setting(self.link, "nc", "off")
        self.assertEqual(self.link.state["pending"], [])
        reason = self.link.state["refused"]["nc"]
        self.assertIn("the headphones did not change nc", reason)
        self.assertTrue(any("nc" in refused for _, refused in self.seen),
                        "the refusal must be published")
        # The value the device never accepted is not the one reported.
        self.assertEqual(self.link.state["nc_mode"], "noise-cancelling")

    def test_a_refusal_clears_when_the_same_setting_later_succeeds(self):
        self.link.device.stubborn = True
        sonyhp.apply_setting(self.link, "nc", "off")
        self.assertIn("nc", self.link.state["refused"])
        self.link.device.stubborn = False
        sonyhp.apply_setting(self.link, "nc", "off")
        self.assertEqual(self.link.state["refused"], {})
        self.assertEqual(self.link.state["pending"], [])
        self.assertEqual(self.link.state["nc_mode"], "off")

    def test_stubborn_is_off_by_default(self):
        self.assertFalse(self.link.device.stubborn)
        # With it off, the ordinary round trip still moves the value.
        sonyhp.apply_setting(self.link, "dsee", "on")
        self.assertEqual(self.link.state["refused"], {})
        self.assertIs(self.link.state["dsee"], True)

    def test_a_write_that_raises_leaves_no_pending_behind(self):
        # A transport failure after the mark must clear the pending entry
        # (publishing the transition) rather than leave the row showing "…"
        # forever, and the failure itself must still reach the caller. No
        # refusal is recorded: refused is only for an acknowledged write the
        # device answered without moving.
        with mock.patch.object(self.link, "write",
                               side_effect=sonyhp.NotConnected("not connected")):
            with self.assertRaises(sonyhp.NotConnected):
                sonyhp.apply_setting(self.link, "nc", "off")
        self.assertEqual(self.link.state["pending"], [])
        self.assertNotIn("nc", self.link.state.get("refused") or {})
        self.assertEqual(self.link.state["nc_mode"], "noise-cancelling")
        # --json status carries the cleared pending, not a stuck entry.
        args = sonyhp.build_parser().parse_args(["--json", "status"])
        response = {"ok": True, "state": self.link.state}
        with mock.patch.object(sonyhp, "run_request", return_value=response):
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(sonyhp.cmd_status(args), 0)
        self.assertEqual(json.loads(output.getvalue())["pending"], [])


class TestStubbornCoversEverySetting(unittest.TestCase):
    """Stubborn mode must hold every setting the demo supports.

    The `and not self.stubborn` guard is threaded through one branch per
    control, so a new SET branch that forgets it would silently break stubborn
    fidelity. The key list comes from the helper's own SETTING_KEYS, so a newly
    added setting either arrives with a probe below or fails loudly on the
    set-equality check. Every probe is a value that moves the device when
    stubborn is off, so a forgotten guard fails the no-move/refused assertions
    rather than passing vacuously.
    """

    # The refreshed demo reports noise-cancelling, level 15, no focus, eq off,
    # flat bands, dsee off, speak-to-chat off with auto/standard, pause on,
    # when-taken-off, sound quality, touch panel on and voice guidance on.
    PROBES = {
        "nc": "off",
        "ambient-level": 17,
        "focus-on-voice": "on",
        "eq": "speech",
        "eq-bands": "3,-2,0,1,4,-1",
        "auto-power-off": "off",
        "stc-sensitivity": "low",
        "stc-timeout": "long",
        "dsee": "on",
        "speak-to-chat": "on",
        "pause-when-taken-off": "off",
        "voice-notifications": "off",
        "connection-quality": "stable",
        "touch-sensor": "off",
    }

    def test_stubborn_holds_every_supported_setting(self):
        link = sonyhp.DemoLink()
        link.refresh()
        features = link.state.get("features") or []
        supported = set()
        for key in sonyhp.SETTING_KEYS:
            needed = sonyhp.SETTING_FEATURES.get(key)
            if needed is not None and needed not in features:
                continue
            supported.add(key)
        self.assertEqual(set(self.PROBES), supported,
                         "a new setting needs a stubborn probe, a removed one drops its probe")
        for key in sorted(supported):
            with self.subTest(key=key):
                target = sonyhp.DemoLink()
                target.refresh()
                target.device.stubborn = True
                before = {name: value for name, value in target.state.items()
                          if name not in ("pending", "refused")}
                sonyhp.apply_setting(target, key, self.PROBES[key])
                self.assertEqual(target.state.get("pending"), [])
                self.assertIn(key, target.state.get("refused") or {},
                              "an acknowledged write that did not move is refused")
                after = {name: value for name, value in target.state.items()
                         if name not in ("pending", "refused")}
                self.assertEqual(after, before,
                                 "stubborn must not move any reported value")


if __name__ == "__main__":
    unittest.main(verbosity=2)
