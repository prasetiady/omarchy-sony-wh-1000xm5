"""Protocol v2 as the WH-1000XM5 speaks it: requests, replies, settings, short frames.

The command set reuses opcodes across features and tells them apart by
subtype, so the layout of each builder, the parser's subtype dispatch and the
XM5 feature set are all pinned here.
"""

import unittest

import support

sonyhp = support.sonyhp


class TestV2Requests(unittest.TestCase):
    def test_noise_cancelling_uses_the_xm5_ambient_shape(self):
        _, payload = sonyhp.v2_asc_request("noise-cancelling", 0, False)
        self.assertEqual(list(payload), [0x68, 0x17, 0x01, 0x01, 0x00, 0x00, 0x00])

    def test_ambient_carries_level_and_voice_focus(self):
        _, payload = sonyhp.v2_asc_request("ambient-sound", 10, True)
        self.assertEqual(list(payload), [0x68, 0x17, 0x01, 0x01, 0x01, 0x01, 0x0A])

    def test_off(self):
        _, payload = sonyhp.v2_asc_request("off", 5, False)
        self.assertEqual(list(payload), [0x68, 0x17, 0x01, 0x00, 0x00, 0x00, 0x05])

    def test_wind_noise_reduction_is_not_a_mode(self):
        with self.assertRaises(ValueError):
            sonyhp.v2_asc_request("wind-noise-reduction", 0, False)

    def test_level_is_clamped(self):
        _, payload = sonyhp.v2_asc_request("ambient-sound", 99, False)
        self.assertEqual(payload[6], sonyhp.MAX_AMBIENT_LEVEL)

    def test_ambient_at_zero_is_raised_to_one(self):
        _, payload = sonyhp.v2_asc_request("ambient-sound", 0, False)
        self.assertEqual(payload[6], 1)

    def test_equalizer_preset_uses_the_classic_table(self):
        _, payload = sonyhp.v2_eq_preset_request("vocal")
        self.assertEqual(list(payload), [0x58, 0x00, 0x14, 0x00])

    def test_an_unknown_preset_is_refused(self):
        with self.assertRaises(ValueError):
            sonyhp.v2_eq_preset_request("heavy")

    def test_equalizer_bands_are_clear_bass_and_five_offset_by_ten(self):
        _, payload = sonyhp.v2_eq_bands_request([1, -2, 3, 0, 0, 10])
        self.assertEqual(list(payload), [0x58, 0x00, 0xA0, 0x06, 11, 8, 13, 10, 10, 20])

    def test_equalizer_needs_six_values(self):
        with self.assertRaises(ValueError):
            sonyhp.v2_eq_bands_request([0, 1, 2])

    def test_equalizer_rejects_out_of_range_values(self):
        with self.assertRaises(ValueError):
            sonyhp.v2_eq_bands_request([0, 0, 0, 0, 0, 11])

    def test_speak_to_chat_is_inverted(self):
        _, on = sonyhp.v2_stc_enabled_request(True)
        _, off = sonyhp.v2_stc_enabled_request(False)
        self.assertEqual(list(on), [0xF8, 0x0C, 0x00, 0x01])
        self.assertEqual(list(off), [0xF8, 0x0C, 0x01, 0x01])

    def test_pause_when_taken_off_is_inverted(self):
        _, on = sonyhp.v2_bool_request(sonyhp.V2_SYSTEM_SET, sonyhp.V2_SYSTEM_SUB_PAUSE_WHEN_TAKEN_OFF, True)
        self.assertEqual(list(on), [0xF8, 0x01, 0x00])

    def test_auto_power_off(self):
        _, payload = sonyhp.v2_auto_power_off_request("off")
        self.assertEqual(list(payload), [0x28, 0x05, 0x11, 0x00])

    def test_auto_power_off_rejects_a_timer(self):
        with self.assertRaises(ValueError):
            sonyhp.v2_auto_power_off_request("3-hour")

    def test_speak_to_chat_config(self):
        _, payload = sonyhp.v2_stc_config_request("low", "off")
        self.assertEqual(list(payload), [0xFC, 0x0C, 0x02, 0x03])

    def test_refresh_asks_every_xm5_value(self):
        requests = sonyhp.v2_refresh_requests()
        payloads = [payload for _, payload in requests]
        self.assertIn(bytes([sonyhp.V2_BATTERY_GET, 0x00]), payloads)
        self.assertIn(bytes([sonyhp.V2_ASC_GET, 0x17]), payloads)
        self.assertIn(bytes([sonyhp.V2_EQ_GET, 0x00]), payloads)
        self.assertIn(bytes([sonyhp.V2_AUDIO_GET, 0x02]), payloads)

    def test_refresh_asks_connection_quality_and_touch_under_their_subtypes(self):
        requests = sonyhp.v2_refresh_requests(connection_subtype=0x00, touch_slot=0xD1)
        payloads = [payload for _, payload in requests]
        self.assertIn(bytes([sonyhp.V2_AUDIO_GET, 0x00]), payloads)
        self.assertNotIn(bytes([sonyhp.V2_AUDIO_GET, 0x02]), payloads)
        self.assertEqual(payloads[-1], bytes([sonyhp.TOUCH_GET, 0xD1]))

    def test_codec_get(self):
        _, payload = sonyhp.v2_audio_codec_get()
        self.assertEqual(list(payload), [0x12, 0x02])

    def test_dsee_request_is_not_inverted(self):
        _, on = sonyhp.v2_dsee_request(True)
        _, off = sonyhp.v2_dsee_request(False)
        self.assertEqual(list(on), [0xE8, 0x01, 0x01])
        self.assertEqual(list(off), [0xE8, 0x01, 0x00])

    def test_connection_quality_request_is_inverted_on_the_wire(self):
        _, sound = sonyhp.v2_connection_quality_request("sound-quality")
        _, stable = sonyhp.v2_connection_quality_request("stable")
        self.assertEqual(list(sound), [0xE8, 0x02, 0x00])
        self.assertEqual(list(stable), [0xE8, 0x02, 0x01])

    def test_voice_guidance_get_uses_the_captured_three_byte_shape(self):
        # The Gadgetbridge GET is the 2-byte `46 01`, but the headphones were
        # captured answering `46 01 01`, so the refresh sends that shape.
        self.assertIn(
            (sonyhp.MSG_COMMAND_2, bytes([sonyhp.VOICE_NOTIFICATIONS_GET, 0x01, 0x01])),
            sonyhp.v2_refresh_requests(),
        )


class TestV2Replies(unittest.TestCase):
    def setUp(self):
        self.state = sonyhp.initial_state()

    def apply(self, payload, msg_type=None):
        return sonyhp.apply_payload_v2(self.state, msg_type or sonyhp.MSG_COMMAND_1, bytes(payload))

    def test_battery(self):
        self.assertTrue(self.apply([0x23, 0x00, 0x52, 0x01]))
        self.assertEqual(self.state["battery"], 82)
        self.assertIs(self.state["charging"], True)

    def test_an_out_of_range_battery_is_ignored(self):
        self.assertFalse(self.apply([0x23, 0x00, 0xC8, 0x00]))
        self.assertIsNone(self.state["battery"])

    def test_a_non_single_battery_subtype_is_ignored(self):
        self.assertFalse(self.apply([0x23, 0x02, 0x40, 0x00]))
        self.assertIsNone(self.state["battery"])

    def test_firmware(self):
        self.apply([0x05, 0x02, 0x05] + list(b"2.5.1"))
        self.assertEqual(self.state["firmware"], "2.5.1")

    def test_codec_reply_and_notification(self):
        self.apply([0x13, 0x02, 0x10])
        self.assertEqual(self.state["codec"], "LDAC")
        self.apply([0x15, 0x02, 0x02])
        self.assertEqual(self.state["codec"], "AAC")

    def test_dsee(self):
        self.apply([0xE7, 0x01, 0x01])
        self.assertIs(self.state["dsee"], True)
        self.apply([0xE7, 0x01, 0x00])
        self.assertIs(self.state["dsee"], False)

    def test_connection_quality_on_either_subtype(self):
        for subtype in (0x02, 0x00):
            with self.subTest(subtype=subtype):
                self.apply([0xE7, subtype, 0x00])
                self.assertEqual(self.state["connection_quality"], "sound-quality")
                self.apply([0xE7, subtype, 0x01])
                self.assertEqual(self.state["connection_quality"], "stable")
                self.assertEqual(self.state["connection_quality_subtype"], subtype)

    def test_a_wrong_subtype_or_short_payload_is_ignored(self):
        self.assertFalse(self.apply([0xE7, 0x01]))
        self.assertFalse(self.apply([0xE7, 0x09, 0x00, 0x02]))
        self.assertFalse(self.apply([0x13, 0x01, 0x10]))
        self.assertIsNone(self.state["codec"])

    def test_ambient_sound_control_noise_cancelling(self):
        self.assertTrue(self.apply([0x67, 0x17, 0x01, 0x01, 0x00, 0x00, 0x00]))
        self.assertEqual(self.state["nc_mode"], "noise-cancelling")
        self.assertEqual(self.state["ambient_level"], 0)

    def test_ambient_sound_control_ambient(self):
        self.apply([0x67, 0x17, 0x01, 0x01, 0x01, 0x01, 0x0A])
        self.assertEqual(self.state["nc_mode"], "ambient-sound")
        self.assertEqual(self.state["ambient_level"], 10)
        self.assertIs(self.state["focus_on_voice"], True)

    def test_ambient_sound_control_off_keeps_the_level(self):
        self.apply([0x69, 0x17, 0x01, 0x00, 0x00, 0x00, 0x07])
        self.assertEqual(self.state["nc_mode"], "off")
        self.assertEqual(self.state["ambient_level"], 7)

    def test_another_ambient_subtype_is_ignored(self):
        for subtype in (0x15, 0x19, 0x22):
            with self.subTest(subtype=hex(subtype)):
                self.assertFalse(self.apply([0x67, subtype, 0x01, 0x01, 0x01, 0x00, 0x05, 0x00, 0x00]))
                self.assertIsNone(self.state["nc_mode"])

    def test_out_of_range_ambient_level_is_rejected(self):
        self.assertFalse(self.apply([0x67, 0x17, 0x01, 0x01, 0x01, 0x00, 0x30]))
        self.assertIsNone(self.state["ambient_level"])

    def test_equalizer_classic_six_values(self):
        self.assertTrue(self.apply([0x57, 0x00, 0x14, 0x06, 12, 8, 10, 10, 10, 20]))
        self.assertEqual(self.state["eq_preset"], "vocal")
        self.assertEqual(self.state["eq_bass"], 2)
        self.assertEqual(self.state["eq_bands"], [-2, 0, 0, 0, 10])

    def test_a_ten_band_equalizer_reply_is_ignored(self):
        self.assertFalse(self.apply([0x57, 0x04, 0x30, 0x0A] + [6] * 10))
        self.assertIsNone(self.state["eq_preset"])

    def test_speak_to_chat_enabled_is_inverted(self):
        self.apply([0xF7, 0x0C, 0x00, 0x01])
        self.assertIs(self.state["speak_to_chat"], True)
        self.apply([0xF7, 0x0C, 0x01, 0x01])
        self.assertIs(self.state["speak_to_chat"], False)

    def test_pause_when_taken_off(self):
        self.apply([0xF7, 0x01, 0x00])
        self.assertIs(self.state["pause_when_taken_off"], True)

    def test_auto_power_off(self):
        self.apply([0x27, 0x05, 0x11, 0x00])
        self.assertEqual(self.state["auto_power_off"], "off")

    def test_speak_to_chat_config(self):
        self.apply([0xFB, 0x0C, 0x02, 0x03])
        self.assertEqual(self.state["stc_sensitivity"], "low")
        self.assertEqual(self.state["stc_timeout"], "off")

    def test_voice_guidance_reply_is_inverted_with_the_value_at_index_two(self):
        # `47 01 00 03` answers the GET with guidance on. The trailing byte's
        # meaning is unknown.
        self.assertTrue(self.apply([0x47, 0x01, 0x00, 0x03], sonyhp.MSG_COMMAND_2))
        self.assertIs(self.state["voice_notifications"], True)
        self.apply([0x47, 0x01, 0x01, 0x07], sonyhp.MSG_COMMAND_2)
        self.assertIs(self.state["voice_notifications"], False)

    def test_voice_guidance_notification_is_read_the_same_way(self):
        self.assertTrue(self.apply([0x49, 0x01, 0x00, 0x01], sonyhp.MSG_COMMAND_2))
        self.assertIs(self.state["voice_notifications"], True)
        self.apply([0x49, 0x01, 0x01, 0x01], sonyhp.MSG_COMMAND_2)
        self.assertIs(self.state["voice_notifications"], False)

    def test_a_short_voice_guidance_reply_is_ignored(self):
        self.assertFalse(self.apply([0x47, 0x01, 0x00], sonyhp.MSG_COMMAND_2))
        self.assertIsNone(self.state["voice_notifications"])

    def test_garbage_is_ignored(self):
        self.assertFalse(self.apply([0x99, 0x01, 0x02]))
        self.assertFalse(self.apply([]))


class TestV2Settings(unittest.TestCase):
    def state(self):
        state = sonyhp.initial_state()
        state.update(
            name="WH-1000XM5",
            features=sorted(sonyhp.XM5_FEATURES),
            nc_mode="noise-cancelling",
            ambient_level=5,
        )
        return state

    def test_cycle_asks_then_reads_back(self):
        requests = sonyhp.setting_requests_v2(self.state(), "nc", "cycle")
        self.assertEqual([payload[0] for _, payload in requests], [sonyhp.V2_ASC_SET, sonyhp.V2_ASC_GET])

    def test_ambient_level_switches_mode_and_reads_back(self):
        requests = sonyhp.setting_requests_v2(self.state(), "ambient-level", 8)
        self.assertEqual(requests[0][1][0], sonyhp.V2_ASC_SET)
        self.assertEqual(requests[0][1][4], 0x01)  # ambient flag
        self.assertEqual(requests[0][1][6], 8)
        self.assertEqual(requests[1][1], bytes([sonyhp.V2_ASC_GET, 0x17]))

    def test_eq_and_eq_bands_use_subtype_zero(self):
        for key, value in (("eq", "vocal"), ("eq-bands", "0,0,0,0,0,0")):
            with self.subTest(key=key):
                requests = sonyhp.setting_requests_v2(self.state(), key, value)
                self.assertEqual(requests[0][1][1], 0x00)
                self.assertEqual(requests[1][1], bytes([sonyhp.V2_EQ_GET, 0x00]))

    def test_eq_bands_needs_six_values(self):
        with self.assertRaises(ValueError):
            sonyhp.setting_requests_v2(self.state(), "eq-bands", "0,1,2,3,4,5,6,-1,-2,-3")

    def test_removed_settings_are_unknown(self):
        for key in ("stc-focus-on-voice", "listening-mode", "bgm-room-size", "playback-source"):
            with self.subTest(key=key):
                with self.assertRaisesRegex(ValueError, "unknown setting"):
                    sonyhp.setting_requests_v2(self.state(), key, "on")

    def test_features_the_device_lacks_are_refused(self):
        state = self.state()
        state["features"] = sorted(sonyhp.XM5_FEATURES - {"dsee"})
        with self.assertRaisesRegex(ValueError, "does not support"):
            sonyhp.setting_requests_v2(state, "dsee", "on")

    def test_touch_is_refused_until_a_slot_names_itself(self):
        with self.assertRaisesRegex(ValueError, "does not support"):
            sonyhp.setting_requests_v2(self.state(), "touch-sensor", "off")

    def test_a_timer_auto_power_off_is_refused(self):
        with self.assertRaises(ValueError):
            sonyhp.setting_requests_v2(self.state(), "auto-power-off", "3-hour")

    def test_speak_to_chat_toggle(self):
        requests = sonyhp.setting_requests_v2(self.state(), "speak-to-chat", "on")
        self.assertEqual(list(requests[0][1]), [0xF8, 0x0C, 0x00, 0x01])

    def test_dsee_writes_then_reads_back(self):
        requests = sonyhp.setting_requests_v2(self.state(), "dsee", "on")
        self.assertEqual(list(requests[0][1]), [0xE8, 0x01, 0x01])
        self.assertEqual(list(requests[1][1]), [0xE6, 0x01])

    def test_connection_quality_writes_then_reads_back(self):
        requests = sonyhp.setting_requests_v2(self.state(), "connection-quality", "stable")
        self.assertEqual(list(requests[0][1]), [0xE8, 0x02, 0x01])
        self.assertEqual(list(requests[1][1]), [0xE6, 0x02])

    def test_voice_guidance_write_is_three_bytes_and_inverted(self):
        # SET is `48 01 VV` with 0x00 = on; the captured 3-byte GET follows so
        # write-then-verify confirms against the device's own answer.
        voice_get = (sonyhp.MSG_COMMAND_2,
                     bytes([sonyhp.VOICE_NOTIFICATIONS_GET, 0x01, 0x01]))
        on = sonyhp.setting_requests_v2(self.state(), "voice-notifications", "on")
        self.assertEqual(on, [(sonyhp.MSG_COMMAND_2, bytes([0x48, 0x01, 0x00])),
                              voice_get])
        off = sonyhp.setting_requests_v2(self.state(), "voice-notifications", "off")
        self.assertEqual(off, [(sonyhp.MSG_COMMAND_2, bytes([0x48, 0x01, 0x01])),
                               voice_get])

    def test_voice_guidance_toggle_reads_the_current_value(self):
        state = self.state()
        state["voice_notifications"] = True
        requests = sonyhp.setting_requests_v2(state, "voice-notifications", "toggle")
        self.assertEqual(list(requests[0][1]), [0x48, 0x01, 0x01])


class TestXm5Features(unittest.TestCase):
    def test_the_xm5_set(self):
        self.assertEqual(sonyhp.XM5_FEATURES, {
            "battery", "equalizer", "dsee", "connection-quality", "speak-to-chat",
            "pause-when-taken-off", "voice-notifications", "auto-power-off",
        })

    def test_every_feature_gate_names_an_xm5_feature_or_the_touch_panel(self):
        self.assertLessEqual(set(sonyhp.SETTING_FEATURES.values()),
                             sonyhp.XM5_FEATURES | {"touch-sensor"})


class TestV2ShortFrames(unittest.TestCase):
    """A one-byte family frame must not walk off the end of its payload.

    The daemon's read loop only catches NotConnected and OSError, so an
    IndexError raised from here would take the whole daemon down with it.
    """

    def ignored(self, payload):
        state = sonyhp.initial_state()
        before = dict(state)
        self.assertFalse(sonyhp.apply_payload_v2(state, sonyhp.MSG_COMMAND_1, payload))
        self.assertEqual(state, before, payload.hex())

    def test_one_byte_family_frames_are_ignored(self):
        for code in (0xF7, 0xF9, 0x27, 0x29, 0x67, 0x57):
            with self.subTest(code=hex(code)):
                self.ignored(bytes([code]))

    def test_truncated_family_frames_are_ignored(self):
        for payload in (
            bytes([0xF7, 0x0C]),
            bytes([0xF7, 0x0C, 0x00]),
            bytes([0xF9, 0x0C]),
            bytes([0xF9, 0x01]),
            bytes([0x27, 0x05]),
            bytes([0x27, 0x05, 0x11]),
            bytes([0x29, 0x05]),
            bytes([0x29, 0x01]),
            bytes([0x57, 0x00, 0x14, 0x06, 10]),
        ):
            with self.subTest(payload=payload.hex()):
                self.ignored(payload)


class TestUntrustedNameCleaning(unittest.TestCase):
    """The headset picks its name, so ingest makes it inert and bounded.

    The cleaning is about control/format neutrality and length, not ASCII:
    ordinary Unicode letters pass through untouched.
    """

    def has_controls(self, text):
        return any(ord(char) < 0x20 or 0x7F <= ord(char) <= 0x9F for char in text)

    def test_osc_and_ansi_escapes_do_not_survive(self):
        name = sonyhp._clean_name("\x1b]52;c;SGk=\x07\x1b[31mRed\x1b[0m", "AA:BB:CC:DD:EE:FF")
        self.assertFalse(self.has_controls(name), repr(name))

    def test_newlines_tabs_and_runs_of_space_collapse_to_one_space(self):
        self.assertEqual(
            sonyhp._clean_name("  Acme\n\tCorp\r\n   Ltd ", "AA:BB:CC:DD:EE:FF"),
            "Acme Corp Ltd",
        )

    def test_rich_text_markup_stays_literal_single_line_text(self):
        # PlainText in the panel is what makes this inert; ingest must not
        # mangle the characters or leave a way to break the line.
        self.assertEqual(
            sonyhp._clean_name("<b>Acme</b> & <img src=x>", "AA:BB:CC:DD:EE:FF"),
            "<b>Acme</b> & <img src=x>",
        )

    def test_a_control_only_name_falls_back_to_the_address(self):
        self.assertEqual(
            sonyhp._clean_name("\x00\x1b\x07\n\t", "AA:BB:CC:DD:EE:FF"),
            "AA:BB:CC:DD:EE:FF",
        )

    def test_an_overlong_name_is_truncated_without_a_trailing_space(self):
        name = sonyhp._clean_name("A" * 63 + " tail", "AA:BB:CC:DD:EE:FF")
        self.assertEqual(name, "A" * 63)
        self.assertLessEqual(len(name), 64)

    def test_unicode_letters_are_not_stripped(self):
        self.assertEqual(
            sonyhp._clean_name("Café 東京 Δ", "AA:BB:CC:DD:EE:FF"),
            "Café 東京 Δ",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
