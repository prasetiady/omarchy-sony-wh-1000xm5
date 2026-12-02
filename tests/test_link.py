"""The Link, its Transport, and the connect path built on them.

The handshake opens the link, Link negotiates the dialects the headphones
answer, and the transport owns the bytes — including candidate retry on
connect. Negotiation failures and the parser boundary hang off the same path.
"""

import contextlib
import socket
import unittest
from unittest import mock

import support
from support import FakeStream, de_seq, de_uint8, de_uint16, de_uuid16

sonyhp = support.sonyhp

INIT_REPLY = bytes([sonyhp.INIT_REPLY, 0x00, 0x03, 0x00, 0x30, 0x32, 0x00, 0x00])
BATTERY_REPLY = bytes([sonyhp.V2_BATTERY_RET, sonyhp.V2_BATTERY_SINGLE, 0x5A, 0x01])


class TestHandshake(unittest.TestCase):
    def test_an_init_reply_opens_the_link(self):
        link = sonyhp.Link("AA:BB:CC:DD:EE:FF")
        link.sock = FakeStream(sonyhp.encode_message(sonyhp.MSG_COMMAND_1, 1, INIT_REPLY))
        self.assertTrue(link._handshake())
        self.assertEqual(link.state["protocol"], "v2")


class TestControlService(unittest.TestCase):
    def test_the_service_uuid_identifies_the_headphones(self):
        self.assertTrue(sonyhp.has_control_service("UUID: Vendor specific (%s)" % sonyhp.SERVICE_UUID))

    def test_an_unrelated_record_is_not_a_service(self):
        self.assertFalse(sonyhp.has_control_service("UUID: Audio Sink (0000110b-0000-1000-8000-00805f9b34fb)"))

    def test_the_older_generation_uuid_is_not_a_service(self):
        info = "\tUUID: Vendor specific (96cc203e-5068-46ad-b32d-e316f5e069ba)"
        self.assertFalse(sonyhp.has_control_service(info))

    def test_a_uuid_in_the_name_is_not_a_service(self):
        info = "\n".join([
            "Device AA:BB:CC:DD:EE:FF (public)",
            "\tName: %s" % sonyhp.SERVICE_UUID,
            "\tAlias: %s" % sonyhp.SERVICE_UUID,
        ])
        self.assertFalse(sonyhp.has_control_service(info))

    def test_a_uuid_line_is_matched_case_insensitively(self):
        info = "\n".join([
            "Device AA:BB:CC:DD:EE:FF (public)",
            "\tName: WH-1000XM5",
            "\tUUID: Vendor specific (%s)" % sonyhp.SERVICE_UUID.upper(),
        ])
        self.assertTrue(sonyhp.has_control_service(info))

    def test_a_newline_in_the_name_does_not_forge_a_service(self):
        # `bluetoothctl info` prints the Name/Alias value verbatim, so a
        # hostile friendly name spills its `UUID:` line onto a fresh
        # unindented line. Only tab-indented property lines count.
        for key in ("Name", "Alias"):
            with self.subTest(key=key):
                info = "\n".join([
                    "Device AA:BB:CC:DD:EE:FF (public)",
                    "\t%s: x" % key,
                    "UUID: Vendor specific (%s)" % sonyhp.SERVICE_UUID,
                ])
                self.assertFalse(sonyhp.has_control_service(info))

    def test_a_forged_line_beside_a_real_one_still_counts_the_real_one(self):
        info = "\n".join([
            "Device AA:BB:CC:DD:EE:FF (public)",
            "\tName: x",
            "UUID: Vendor specific (00000000-0000-0000-0000-000000000000)",
            "\tUUID: Vendor specific (%s)" % sonyhp.SERVICE_UUID,
        ])
        self.assertTrue(sonyhp.has_control_service(info))

    def test_an_unindented_uuid_after_the_header_is_ignored(self):
        info = "\n".join([
            "Device AA:BB:CC:DD:EE:FF (public)",
            "UUID: Vendor specific (%s)" % sonyhp.SERVICE_UUID,
        ])
        self.assertFalse(sonyhp.has_control_service(info))


class TestFeaturesAfterHandshake(unittest.TestCase):
    def establish(self, name):
        link = sonyhp.Link("AA:BB:CC:DD:EE:FF")
        link.state["name"] = name
        with mock.patch.object(link, "_handshake", return_value=True), \
                mock.patch.object(link, "negotiate"), \
                mock.patch.object(sonyhp, "remember_channel"):
            link._establish(9)
        return link

    def test_a_connected_device_is_offered_the_xm5_set(self):
        for name in ("WH-1000XM5", "Some other Sony headset"):
            with self.subTest(name=name):
                link = self.establish(name)
                self.assertEqual(link.state["features"], sorted(sonyhp.XM5_FEATURES))
                self.assertTrue(link.state["connected"])

    def test_initial_state_advertises_nothing_before_a_connect(self):
        self.assertEqual(sonyhp.initial_state()["features"], [])


class TestConfigureLink(unittest.TestCase):
    def test_the_name_lands_before_the_connect(self):
        link = sonyhp.Link("AA:BB:CC:DD:EE:FF")
        seen = []
        with mock.patch.object(link, "connect", side_effect=lambda: seen.append(link.state["name"]) or 9):
            channel = sonyhp.configure_link(link, {"address": "AA:BB:CC:DD:EE:FF", "name": "WH-1000XM5"})
        self.assertEqual(channel, 9)
        self.assertEqual(seen, ["WH-1000XM5"])


class TestNegotiation(unittest.TestCase):
    def test_negotiation_discovers_then_probes_connection_quality(self):
        link = sonyhp.Link("AA:BB:CC:DD:EE:FF")
        called = []
        with mock.patch.object(link, "discover_capabilities",
                               side_effect=lambda: called.append("discover")), \
                mock.patch.object(link, "select_connection_quality_subtype",
                                  side_effect=lambda: called.append("connection")):
            link.negotiate()
        self.assertEqual(called, ["discover", "connection"])

    def test_establish_negotiates(self):
        link = sonyhp.Link("AA:BB:CC:DD:EE:FF")
        with mock.patch.object(link, "_handshake", return_value=True), \
                mock.patch.object(link, "negotiate") as negotiate, \
                mock.patch.object(sonyhp, "remember_channel") as remember:
            link._establish(9)
        negotiate.assert_called_once_with()
        remember.assert_called_once_with(link.address, 9)

    def test_connection_quality_asks_subtype_two_first_and_falls_back_to_it(self):
        link = sonyhp.Link("AA:BB:CC:DD:EE:FF")
        sent = []
        with mock.patch.object(link, "write",
                               side_effect=lambda msg_type, payload: sent.append(payload)), \
                mock.patch.object(link, "pump"):
            result = link.select_connection_quality_subtype()
        self.assertEqual(sent, [bytes([sonyhp.V2_AUDIO_GET, subtype]) for subtype in (0x02, 0x00)])
        self.assertEqual(result, 0x02)

    def test_the_demo_settles_on_subtype_zero(self):
        link = sonyhp.DemoLink()
        link.state["connection_quality_subtype"] = None
        self.assertEqual(link.select_connection_quality_subtype(), 0x00)
        self.assertEqual(link.state["connection_quality_subtype"], 0x00)


class RecordingTransport(sonyhp.Transport):
    """A transport that keeps what Link sends and replays what is queued."""

    def __init__(self):
        self.sock = object()
        self.sent = []
        self.pending = []
        self.closed = False

    def open(self, timeout):
        return 5

    def send(self, frame):
        self.sent.append(frame)

    def recv(self, timeout):
        if not self.pending:
            raise socket.timeout("nothing queued")
        return self.pending.pop(0)

    def close(self):
        self.closed = True
        self.sock = None


class TestTransportSeam(unittest.TestCase):
    """The bytes come from a transport; Link never looks past it."""

    def test_the_demo_link_inherits_the_one_framing(self):
        link = sonyhp.DemoLink()
        self.assertIsInstance(link.transport, sonyhp.DemoTransport)
        self.assertIs(type(link).write, sonyhp.Link.write)
        self.assertIs(type(link).pump, sonyhp.Link.pump)
        self.assertIs(type(link)._read_frame, sonyhp.Link._read_frame)

    def test_a_real_link_gets_the_rfcomm_transport(self):
        link = sonyhp.Link("AA:BB:CC:DD:EE:FF")
        self.assertIsInstance(link.transport, sonyhp.RfcommTransport)
        self.assertIs(link.transport.link, link)

    def test_link_sends_through_its_transport(self):
        link = sonyhp.Link("AA:BB:CC:DD:EE:FF")
        transport = RecordingTransport()
        link.transport = transport
        link.write(sonyhp.MSG_COMMAND_1, bytes([0x22, 0x00]), wait_ack=False)
        self.assertEqual(sonyhp.decode_message(transport.sent[0]),
                         (sonyhp.MSG_COMMAND_1, 0, bytes([0x22, 0x00])))

    def test_link_reads_through_its_transport(self):
        link = sonyhp.Link("AA:BB:CC:DD:EE:FF")
        link.transport = RecordingTransport()
        link.transport.pending.append(sonyhp.encode_message(sonyhp.MSG_COMMAND_1, 1, BATTERY_REPLY))
        link.pump(0.05)
        self.assertEqual(link.state["battery"], 90)
        self.assertGreater(link.last_rx, 0.0)

    def test_close_reaches_the_transport(self):
        link = sonyhp.Link("AA:BB:CC:DD:EE:FF")
        transport = RecordingTransport()
        link.transport = transport
        link.state["connected"] = True
        link.close()
        self.assertTrue(transport.closed)
        self.assertIsNone(link.sock)
        self.assertFalse(link.state["connected"])

    def test_assigning_sock_moves_the_transports_stream(self):
        stream = FakeStream(b"")
        link = sonyhp.Link("AA:BB:CC:DD:EE:FF")
        link.sock = stream
        self.assertIs(link.transport.sock, stream)
        self.assertIs(link.sock, stream)

    def test_the_rfcomm_transport_tries_candidates_in_order(self):
        link = sonyhp.Link("AA:BB:CC:DD:EE:FF")
        streams = {7: FakeStream(b"")}
        opened = []

        def open_channel(channel, timeout):
            opened.append(channel)
            if channel not in streams:
                raise OSError("connection refused")
            return streams[channel]

        with mock.patch.object(sonyhp, "sdp_channel", return_value=9), \
                mock.patch.object(sonyhp, "cached_channel", return_value=7), \
                mock.patch.object(sonyhp.Link, "_open", side_effect=open_channel):
            channel = link.transport.open(1.0)
        self.assertEqual(channel, 7)
        self.assertEqual(opened, [9, 7])
        self.assertIs(link.sock, streams[7])

    def test_a_total_failure_forgets_the_cached_channel(self):
        link = sonyhp.Link("AA:BB:CC:DD:EE:FF")
        with mock.patch.object(sonyhp, "sdp_channel", return_value=9), \
                mock.patch.object(sonyhp, "cached_channel", return_value=None), \
                mock.patch.object(sonyhp.Link, "_open", side_effect=OSError("refused")), \
                mock.patch.object(sonyhp, "forget_channel") as forget:
            with self.assertRaises(sonyhp.NotConnected):
                link.transport.open(1.0)
        forget.assert_called_once_with(link.address)

    def test_the_demo_transport_acks_then_answers(self):
        transport = sonyhp.DemoLink().transport
        transport.send(sonyhp.encode_message(
            sonyhp.MSG_COMMAND_1, 0, bytes([sonyhp.V2_BATTERY_GET, sonyhp.V2_BATTERY_SINGLE])))
        self.assertEqual(sonyhp.decode_message(transport.recv(0.0)), (sonyhp.MSG_ACK, 1, b""))
        reply_type, _, reply = sonyhp.decode_message(transport.recv(0.0))
        self.assertEqual((reply_type, reply[0]), (sonyhp.MSG_COMMAND_1, sonyhp.V2_BATTERY_RET))

    def test_the_demo_transport_does_not_answer_an_ack(self):
        transport = sonyhp.DemoLink().transport
        transport.send(sonyhp.encode_message(sonyhp.MSG_ACK, 1, b""))
        self.assertEqual(transport.pending, [])


class TestLinkNegotiationFailure(unittest.TestCase):
    """A failed negotiation is a connect failure, not a leak.

    The discovery and dialect queries are part of opening the link, so any of
    them failing has to close the socket and surface as NotConnected rather
    than escaping as a raw error the daemon does not catch.
    """

    NEGOTIATIONS = ("discover_capabilities", "select_connection_quality_subtype")

    def patches(self, stream, negotiate=True, **selects):
        patched = [
            mock.patch.object(sonyhp, "sdp_channel", return_value=9),
            mock.patch.object(sonyhp, "cached_channel", return_value=None),
            mock.patch.object(sonyhp, "remember_channel"),
            mock.patch.object(sonyhp.Link, "_open", return_value=stream),
        ]
        if negotiate:
            for name in self.NEGOTIATIONS:
                patched.append(mock.patch.object(
                    sonyhp.Link, name, selects.get(name, mock.Mock(return_value=None))))
        return patched

    def test_a_device_that_drops_during_negotiation_closes_and_raises(self):
        link = sonyhp.Link("AA:BB:CC:DD:EE:FF")
        link.state["name"] = "WH-1000XM5"
        reply = sonyhp.encode_message(sonyhp.MSG_COMMAND_1, 1, INIT_REPLY)
        stream = FakeStream(lambda n: reply if n == 1 else b"")
        with self.assertRaises(sonyhp.NotConnected):
            with contextlib.ExitStack() as stack:
                for patch in self.patches(stream, negotiate=False):
                    stack.enter_context(patch)
                link.connect()
        self.assertTrue(stream.closed)
        self.assertIsNone(link.sock)
        self.assertFalse(link.state["connected"])

    def test_every_negotiation_step_fails_the_connect_the_same_way(self):
        reply = sonyhp.encode_message(sonyhp.MSG_COMMAND_1, 1, INIT_REPLY)
        for failing in self.NEGOTIATIONS:
            with self.subTest(failing=failing):
                stream = FakeStream(reply)
                link = sonyhp.Link("AA:BB:CC:DD:EE:FF")
                link.state["name"] = "WH-1000XM5"
                broken = mock.Mock(side_effect=sonyhp.ProtocolError("boom"))
                with self.assertRaises(sonyhp.NotConnected):
                    with contextlib.ExitStack() as stack:
                        for patch in self.patches(stream, **{failing: broken}):
                            stack.enter_context(patch)
                        link.connect()
                self.assertTrue(stream.closed, failing)
                self.assertIsNone(link.sock, failing)


class TestConnectCandidateRetry(unittest.TestCase):
    """A candidate that connects but will not settle falls through to the next.

    The transport opens candidates in order; the init handshake and the
    negotiation queries are what decide whether a socket really is the
    control channel. A candidate that refuses the handshake has to be closed
    and the next one tried before the connect is declared a failure.
    """

    @staticmethod
    def silent(size):
        raise socket.timeout("the candidate never answers")

    @staticmethod
    def open_streams(streams):
        def open_channel(channel, timeout):
            return streams[channel]
        return open_channel

    def test_a_silent_candidate_falls_through_to_the_cached_one(self):
        first = FakeStream(self.silent)
        second = FakeStream(sonyhp.encode_message(sonyhp.MSG_COMMAND_1, 1, INIT_REPLY))
        link = sonyhp.Link("AA:BB:CC:DD:EE:FF")
        link.state["name"] = "WH-1000XM5"
        with mock.patch.object(sonyhp, "sdp_channel", return_value=9), \
                mock.patch.object(sonyhp, "cached_channel", return_value=7), \
                mock.patch.object(sonyhp.Link, "_open",
                                  side_effect=self.open_streams({9: first, 7: second})), \
                mock.patch.object(sonyhp.Link, "negotiate"), \
                mock.patch.object(sonyhp, "remember_channel") as remember, \
                mock.patch.object(sonyhp, "forget_channel") as forget, \
                mock.patch.object(sonyhp.Link, "ACK_TIMEOUT", 0.01):
            channel = link.connect()
        self.assertEqual(channel, 7)
        self.assertEqual(link.state["protocol"], "v2")
        self.assertTrue(link.state["connected"])
        self.assertTrue(first.closed, "the silent candidate has to be closed")
        remember.assert_called_once_with(link.address, 7)
        forget.assert_not_called()

    def test_an_sdp_hit_never_reads_the_cache(self):
        stream = FakeStream(sonyhp.encode_message(sonyhp.MSG_COMMAND_1, 1, INIT_REPLY))
        link = sonyhp.Link("AA:BB:CC:DD:EE:FF")
        link.state["name"] = "WH-1000XM5"
        with mock.patch.object(sonyhp, "sdp_channel", return_value=9) as sdp, \
                mock.patch.object(sonyhp, "cached_channel", return_value=None) as cached, \
                mock.patch.object(sonyhp.Link, "_open", return_value=stream), \
                mock.patch.object(sonyhp.Link, "negotiate"), \
                mock.patch.object(sonyhp, "remember_channel"), \
                mock.patch.object(sonyhp, "forget_channel"):
            channel = link.connect()
        self.assertEqual(channel, 9)
        self.assertEqual(sdp.call_count, 1)
        cached.assert_not_called()

    def test_no_sdp_answer_still_tries_the_cache(self):
        opened = []

        def open_channel(channel, timeout):
            opened.append(channel)
            return FakeStream(b"")

        link = sonyhp.Link("AA:BB:CC:DD:EE:FF")
        with mock.patch.object(sonyhp, "sdp_channel", return_value=None), \
                mock.patch.object(sonyhp, "cached_channel", return_value=5), \
                mock.patch.object(sonyhp.Link, "_open", side_effect=open_channel), \
                mock.patch.object(sonyhp, "forget_channel") as forget:
            channel = link.transport.open(1.0, attempt=lambda channel: None)
        self.assertEqual(channel, 5)
        self.assertEqual(opened, [5])
        forget.assert_not_called()

    def test_a_total_handshake_failure_forgets_the_cached_channel(self):
        streams = {}

        def open_channel(channel, timeout):
            streams[channel] = FakeStream(self.silent)
            return streams[channel]

        link = sonyhp.Link("AA:BB:CC:DD:EE:FF")
        with mock.patch.object(sonyhp, "sdp_channel", return_value=9), \
                mock.patch.object(sonyhp, "cached_channel", return_value=5), \
                mock.patch.object(sonyhp.Link, "_open", side_effect=open_channel), \
                mock.patch.object(sonyhp, "remember_channel"), \
                mock.patch.object(sonyhp, "forget_channel") as forget, \
                mock.patch.object(sonyhp.Link, "ACK_TIMEOUT", 0.01):
            with self.assertRaises(sonyhp.NotConnected):
                link.connect()
        forget.assert_called_with(link.address)
        self.assertFalse(link.state["connected"])
        self.assertEqual(sorted(streams), [5, 9])
        self.assertTrue(all(stream.closed for stream in streams.values()))


class TestSdpChannelBounds(unittest.TestCase):
    """A peer-named RFCOMM channel is only dialled when it is in range."""

    @staticmethod
    def record_with(element):
        return de_seq(de_seq(
            de_uint16(0x0004),
            de_seq(de_seq(de_uuid16(0x0100)), de_seq(de_uuid16(0x0003), element)),
        ))

    def channel_in(self, element):
        tree = sonyhp.parse_sdp_record(self.record_with(element))
        return sonyhp._find_rfcomm_channel(tree)

    def test_the_edges_of_the_range_are_accepted(self):
        self.assertEqual(self.channel_in(de_uint8(1)), 1)
        self.assertEqual(self.channel_in(de_uint8(30)), 30)

    def test_out_of_range_channels_are_ignored(self):
        huge = bytes([0x0B]) + (1 << 40).to_bytes(8, "big")
        for channel, element in ((0, de_uint8(0)), (31, de_uint8(31)), (1 << 40, huge)):
            with self.subTest(channel=channel):
                self.assertIsNone(self.channel_in(element))

    def test_an_ignored_channel_never_reaches_a_connect_call(self):
        link = sonyhp.Link("AA:BB:CC:DD:EE:FF")
        with mock.patch.object(sonyhp, "sdp_channel", return_value=None), \
                mock.patch.object(sonyhp, "cached_channel", return_value=None), \
                mock.patch.object(sonyhp.Link, "_open") as opened:
            with self.assertRaises(sonyhp.NotConnected):
                link.transport.open(1.0)
        opened.assert_not_called()


class TestParserBoundary(unittest.TestCase):
    """One unparseable frame must not take the daemon down with it.

    Daemon.run catches only NotConnected and OSError, so a parser exception
    that escaped dispatch would end the process rather than the frame.
    """

    def test_dispatch_ignores_an_unexpected_parser_error(self):
        link = sonyhp.DemoLink()
        before = dict(link.state)
        with mock.patch.object(sonyhp, "apply_payload_v2", side_effect=IndexError("boom")) as parse, \
                mock.patch.object(sonyhp, "trace") as traced:
            link.dispatch(sonyhp.MSG_COMMAND_1, BATTERY_REPLY)
        self.assertEqual(link.state, before)
        self.assertTrue(parse.called)
        traced.assert_called_once()
        self.assertEqual(traced.call_args[0][0], "rx")

    def test_the_daemons_pump_survives_a_raising_parser(self):
        frame = sonyhp.encode_message(sonyhp.MSG_COMMAND_1, 1, BATTERY_REPLY)
        link = sonyhp.Link("AA:BB:CC:DD:EE:FF")
        link.sock = FakeStream(frame)
        with mock.patch.object(sonyhp, "apply_payload_v2", side_effect=IndexError("boom")) as parse:
            link.pump(0.05)  # returns instead of propagating up into Daemon.run
        self.assertTrue(parse.called)


if __name__ == "__main__":
    unittest.main(verbosity=2)
