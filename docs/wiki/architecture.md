# Architecture

The plugin is one self-contained helper and a thin QML front end. The helper
owns the headphones; the widget owns the display; a unix socket joins them.
The plugin supports one model, the Sony WH-1000XM5, which speaks Sony's "v2"
command set. The bytes move behind one seam, `Transport`, so the real radio
and the demo stand-in share every line of framing and parsing.

```
Panel.qml ── clicks ──> Service.qml <── IPC
                                   │  spawns once, keeps alive
                                   ▼
                         sony-headphones watch  (Daemon)
                                   │  state JSON line per change
                                   │  unix socket: set / cycle / refresh / logging /
                                   │               power-off / release / reclaim / session
                                   ▼
                                  Link ── builders and parser (v2_*, apply_payload_v2)
                                   │
                                   └── transport ──> RfcommTransport (radio)
                                                     DemoTransport  (stand-in)
```

This page is for a contributor who is about to change the code. The owner
guide is [usage.md](usage.md); the agent reference (symbol map, wire bytes,
settings) is [../agents.md](../agents.md).

## The widget and the helper

`bin/sony-headphones` is the only file that talks to the headphones. `watch`
never sees the GUI, and the GUI never sees a byte of Bluetooth: `Service.qml`
reads JSON lines, and short-lived helper calls ask the daemon over the same
socket instead of dialling the headphones again. Each action costs one spawn:
the `--json` reply carries the authoritative state, so the widget parses it
rather than running a second `status` for it; only a failed action spawns a
`status` refresh to resynchronise.

The front end is four files:

- **`Panel.qml`** draws the rows and turns clicks and keys into requests. It renders; it does not decide what a device can do.
- **`WheelGuard.qml`** sits over each slider so the scroll wheel scrolls the
  panel instead of changing the value, which would write to the headphones.
- **`Service.qml`** owns the conversation with the helper: it spawns `watch`,
  folds its JSON lines into `state`, and drives short-lived
  `set`, `logging`, and `status` calls. It forwards the widget's settings as
  the helper's environment variables. The manifest declares it as the plugin's
  `service` entry point, so the shell builds one instance and the widget on
  every monitor's bar attaches to it. It runs `watch` only while a widget is
  attached. It also serves the plugin's IPC target, once for every monitor,
  and sends `open`, `close`, and `toggle` through the shell to the widget on
  the focused monitor. The widget needs the shell's service lookup: on a bar that does
  not offer one, it shows the headphones as disconnected.
- **`Model.js`** holds the panel's decisions as pure functions, so they can be
  tested without a QML engine. `Model.rowsFor(state)` returns the rows to draw
  in order, and `hasRow(rows, key)` answers whether a row exists; the panel
  binds to those lists instead of repeating per-row conditions. The same file
  holds the option tables (`EQ_PRESETS`, `AUTO_POWER_OFF`, and the rest) and
  the logging levels (`LOG_LEVELS`).

## Vocabulary

The terms the rest of this page leans on, tied to where each lives in the
code.

**Helper**: the single self-contained Python program at `bin/sony-headphones`
that speaks Sony's RFCOMM protocol directly. It is the only thing that touches
the headphones; the shell starts it either as a short-lived CLI command or as
the long-lived daemon.

**Daemon**: the helper running under `watch`, which holds the Bluetooth link
open and lends it out over a unix socket (`Daemon`). Opening RFCOMM costs the
better part of a second and the headphones push state on their own, so the
connection is worth keeping.

**Control socket**: the unix socket at
`$XDG_RUNTIME_DIR/omarchy-sony-headphones.sock` that short-lived
`sony-headphones` calls and the widget's `watch` process talk to. One JSON line
is one request; subscribers receive one JSON line per state change
(`Daemon.handle_command`, `Daemon.accept`).

**State**: the single dictionary describing everything known about the
headphones, created by `initial_state()` and filled in by `apply_payload_v2`.
It is what the daemon serialises to JSON and the panel receives;
`"connected"`, `"protocol"`, and `"features"` say what the link is and what it
can do. `"protocol"` reads `"v2"` once the init handshake has answered.

**Protocol v2**: the Sony command set the WH-1000XM5 speaks. It reuses opcodes
across unrelated features and tells them apart by a subtype byte; it lives in
the `v2_*` builders and `apply_payload_v2`.

**Init handshake**: the INIT request sent on a fresh link and the reply that
opens the conversation (`Link._handshake`).

**Frame**: one message on the wire: `0x3e <type> <seq> <length:4> <payload>
<checksum> 0x3c`, escaped so marker bytes never appear inside, and answered
with an ACK carrying the flipped sequence number (`encode_message`,
`decode_message`, `Link._ack`).

**Feature**: a string naming one thing the headphones can do, such as
`"equalizer"` or `"connection-quality"`. A connected device is offered
`XM5_FEATURES`; `"touch-sensor"` joins once the device names its touch-panel
slot. The panel and the settings builder use the list to decide what to offer
(`SETTING_FEATURES`).

**Setting**: one addressable change the CLI and the panel can ask for, such as
`"nc"` or `"eq"` (`SETTING_KEYS`). `setting_requests_v2` turns a setting into
the requests that carry it, each followed by a read-back.

**Mode**: the noise-cancelling mode the headphones are in:
`"noise-cancelling"`, `"ambient-sound"`, or `"off"` (`NC_MODES`). The panel and
the earcup button walk the same cycle through `next_nc_mode` and
`Model.nextMode`. The WH-1000XM5 has no wind noise mode.

**Ambient-sound subtype**: the WH-1000XM5 reads and writes ambient sound under
subtype `0x17` (`V2_ASC_SUBTYPE`): on/off, ambient, voice focus, and level.

**Equalizer**: the classic preset table (`EQ_PRESETS`) on subtype `0x00`
(`V2_EQ_SUBTYPE`), and a custom curve of clear bass plus five bands, each in
the range -10 to 10 (`v2_eq_bands_request`).

**DSEE Extreme**: Sony's upscaling of compressed audio. It shares the audio
family with connection quality and, unlike connection quality, is not
inverted: `0x01` means on.

**Connection quality**: the trade between sound quality (LDAC) and a stable
connection (SBC) (`v2_connection_quality_request`). The wire value names the
compromise, not the feature, so the helper flips the sense on the way in and
out. The headphones answer it on audio subtype `0x02` or `0x00`; the handshake
asks both and keeps the one that answers (`Link.select_connection_quality_subtype`).

**Speak-to-Chat**: the feature that pauses playback when you start talking,
with sensitivity and resume timeout. It is inverted on the wire.

**Voice guidance**: the headphones' spoken notifications
(`voice-notifications`, `state["voice_notifications"]`): GET `46 01 01`, SET
`48 01 VV` inverted (`0x00` = on), 4-byte RET `0x47` or NOTIFY `0x49` with the
value at index 2 and an unknown trailing byte at index 3. It rides message
table 2.

**Touch panel**: a general-setting slot the headphones name
`TOUCH_PANEL_SETTING` when asked (`v2_capability_requests`). Turning it off
asks the headphones to confirm (`alert_confirmation`), after which they drop
the link to apply it (`Reconnecting`).

**Transport**: the bytes-moving seam behind a `Link` (`Transport`).
`RfcommTransport` is the real radio; `DemoTransport` is a stand-in whose other
end is a demo device. A `Link` never looks past its transport.

**RFCOMM**: the serial-over-Bluetooth channel Sony's control service runs on.
The helper dials it directly, with no PyBluez and no D-Bus bindings.

**SDP**: the Service Discovery Protocol lookup that asks the device which
RFCOMM channel carries its control service (`sdp_query`, `sdp_channel`). BlueZ
exposes no API for a remote service record, so the helper reads it over L2CAP
itself and bounds everything the device can make it hold or wait for.

**Channel cache**: the remembered RFCOMM channel under
`$XDG_CACHE_HOME/omarchy-sony-headphones/<MAC>.channel` (`remember_channel`,
`cached_channel`). It is an optimisation only: a cache that cannot be made
private is declined and discovery runs again.

**Demo mode**: `SONY_HEADPHONES_DEMO` selecting the WH-1000XM5 stand-in instead
of a radio (`demo_mode`, `demo_link`). Any value other than empty or `0` turns
it on. The stand-in answers through the real framing, so the whole stack is
exercised without hardware.

**Trace**: the opt-in, byte-level frame log (`SONY_HEADPHONES_TRACE`). A value
of `1` writes to stderr for the CLI; any other value is a file path, which is
what the daemon needs because the widget reads its stderr as an error message.

**Logging level**: how much the helper keeps in its local, rotating log:
`off`, `errors` (the default), or `all` (`LOG_LEVELS`, `configure_logging`).
The level belongs to the daemon, can be changed at runtime over the socket, and
rides in the state so the panel can read and cycle it.

## Opening a link

`Link.connect` asks the transport for candidate channels and settles each one
through `Link._establish`: the init handshake, the feature list, and then
`Link.negotiate`, which reads the support lists, finds the touch-panel slot,
and probes the connection-quality subtype. The negotiation is part of opening
the link, not an optional extra: a device that drops during it has not given
us a usable connection, and the transport closes that candidate and tries the
next one.

## RFCOMM framing and ACK discipline

Sony's app protocol runs over an RFCOMM serial channel. A message is framed as
`0x3e <type> <seq> <length:4 big-endian> <payload> <checksum> 0x3c`, escaped so
the marker bytes never appear inside a message, and every message, in both
directions, is answered with an acknowledgement carrying the flipped sequence
number. The checksum is a plain byte sum from `<type>` through the last payload
byte; escaping happens after the checksum is appended, so a checksum that lands
on a marker byte is escaped too. The full byte reference (marker values,
message-table selectors, opcode families, and subtypes) is in
[../agents.md](../agents.md#wire-protocol).

`bin/sony-headphones watch` keeps that link open and serves the unix socket, so
the widget gets push updates when you press the button on the earcup, and short
CLI calls apply instantly instead of paying for a fresh connection each time.

## SDP discovery and the channel cache

The RFCOMM channel comes from the device's own SDP record, read over L2CAP by a
small SDP client in the helper. BlueZ exposes no API for a remote service
record and bluez-utils no longer ships `sdptool`, and guessing is not an
option: every other channel refuses the connection, and a blocking connect to a
closed one takes seconds. A connected device is a candidate only when
`bluetoothctl info` lists the control service UUID (`has_control_service`). The
answer is cached under `~/.cache/omarchy-sony-headphones/`, in a directory kept
at mode 0700 and written without following symlinks; a cache that cannot be
made private is declined and discovery runs again.

## Features gate rows and settings

A device is never offered a control the headphones ignore. `XM5_FEATURES` is
the list a connected device gets, and the touch panel joins it only when a slot
names itself. The list travels in the state, and both the panel
(`Model.rowsFor`) and the settings builder (`SETTING_FEATURES`) use it. The
daemon runs the builder as a pre-check (`Daemon.precheck_setting`) so a key the
device cannot carry never costs a connect. The settings table is in
[../agents.md](../agents.md#settings).

## The Transport seam

`Transport` moves bytes and says when the peer is gone; `Link` owns framing,
sequence numbers, the handshake, dispatch, and the parser boundary.
`RfcommTransport` is the real radio: it asks the device's SDP record for the
channel, falls back to the cached channel, and offers each candidate to
`Link._establish` before accepting it. `DemoTransport` is the stand-in: it
wraps a `DemoDevice` and answers in the real frame format, so the demo
exercises the same encoders and parser as hardware.

`Link.sock` is still reachable under its old name (the daemon selects on it
and the tests stand streams in for it), but it lives on the transport.
Swapping transports therefore changes where the bytes come from without
touching a line of framing or parsing.

## The demo stand-in

`DemoDevice` answers requests the way a WH-1000XM5 on firmware 2.5.1 does: the
support lists it reported, the classic equalizer, ambient subtype `0x17`,
connection priority on audio subtype `0x00`, and a touch panel on slot `0xD1`
that asks for confirmation before it turns off. `DemoLink` is an ordinary
`Link` with a `DemoTransport` and its identity already settled, so nothing in
the framing path has a demo-shaped branch.

## The row model and logging

The daemon's log level boots from the widget's `logging` setting
(`SONY_HEADPHONES_LOG`). `bin/sony-headphones logging <level>` changes the level
of the running daemon, and the daemon stamps the new level into the state it
publishes.

The panel's rows also carry the write-then-verify contract. A setting the
widget writes joins the helper's `pending` list for roughly two seconds until
the device's own read-back moves, and a write the read-back never confirms
lands in `refused` with its reason; both ride in the state. `Model.isPending`
appends an ellipsis to the row label while a write is in flight,
`Model.refusedReason` paints the refused row in the urgent colour, and
`Model.refusedSummary` collects every reason into one quiet line. The widget
paints the change optimistically first (`Service.pendingPatch`, mirroring the
helper's `_mark_pending`) and lets the daemon's next state line be
authoritative.

## The session lifecycle and the presence signal

A Sony headset allows exactly one control session at a time, so the daemon's
link is a shared resource with a policy. The policy is `hold` (keep the
session) or `on-demand` (release it after `idleSeconds` quiet seconds so a
phone paired over multipoint can take it). A fresh daemon boots from
`SONY_HEADPHONES_SESSION` and `SONY_HEADPHONES_SESSION_IDLE`, forwarded from
the widget's `sessionPolicy` and `idleSeconds` settings the same way
`SONY_HEADPHONES_LOG` is; a running one is read and changed through the
`session` socket command, and the live policy, delay, and session stamp every
state line (`Daemon.state`, `Daemon._stamp`).

The daemon's session is one of `held`, `connecting`, or `released`. A release
(`Daemon.release`, via the `release` command, the panel's session row, the idle
timer, or a presence loss) closes the transport, keeps the last known values so
the panel still draws the device (`Model.hasState` counts a released session as
drawable), sets no error, and keeps the cached channel. A reclaim
(`Daemon.reclaim`, or any device command through `Daemon.with_link`, which
reconnects once on a stale or released link) returns through the normal connect
path and refreshes. The idle timer (`Daemon.release_if_idle`, checked on the
run loop's one-second tick) measures only client commands that touched the
device: the periodic poll (`Daemon.poll_link`) and a subscriber reading the
state never feed `last_activity`.

Presence is a second, event-driven signal. `Service.present` reads
Quickshell's Bluetooth service and folds it through the pure `Model.present`
rule (a pinned address counts only its exact MAC, case-insensitively;
otherwise a connected device named like a WH-1000XM5, or any name mentioning
Sony, counts), so connect and disconnect arrive as property changes rather
than through the helper's poll. Under `on-demand`, losing presence releases the
session and regaining it reclaims, but only a release presence itself caused
(`Service.presenceReleased`): a release made by hand is never undone by a
connect event, and `hold` does nothing automatically. The helper's own
reconnect, backoff, and poll stay the fallback when the Bluetooth service is
unavailable. The session row (`Model.sessionLabel`, `Model.rowsFor` offering
`"session"` for every connected device) reads `held` and flips either way, and
a write attempted while released is allowed: the daemon reclaims first, which
is the "any command reclaims" promise made visible.

The daemon backs off instead of fighting the phone for that one session:
`Daemon.retry_delay` climbs from `RETRY_MIN` (2 s) to `RETRY_MAX` (30 s); a
link that held past `STABLE_AFTER` (10 s) resets the delay, one that died young
doubles it, and a deliberate `release` always resets to the minimum. A busy
RFCOMM open (`EBUSY`, the phone holding the session over multipoint) reports
`another device may be using the control channel` without burning the remaining
candidates.

## The daemon and the control socket

`Daemon` owns the one Bluetooth link. It listens on
`$XDG_RUNTIME_DIR/omarchy-sony-headphones.sock`, which it may only create
inside a directory confirmed to be a private, user-owned 0700 directory (or one
it makes and verifies itself). Election runs through an exclusive `flock` on a
lock file, opened relative to a descriptor for that directory and never through
a symlink; a stale socket is replaced only after confirming it is a socket the
user owns.

Requests are one JSON line, with a whole-request deadline and a line-size
limit: a client that trickles bytes is dropped instead of holding the
daemon's only thread. A subscriber (`cmd: "subscribe"`) gets a line
immediately and a line per state change; everything else gets one response
line. `run()` selects over the listener, the subscribers, the link socket, and
a one-second tick, reconnecting with capped backoff and treating silence in
answer to the periodic poll as a dead link. `publish()` serialises once and
fans the same bytes out to every subscriber (at most 16, one second each; a
subscriber that stops reading is dropped rather than blocking the rest), and
skips a state identical to the last emitted one. Every command the socket
accepts (`set`, `cycle`, `refresh`, `power-off`, `logging`, `release`,
`reclaim`, `session`) reaches the link through `with_link`, except `logging`,
`release`, and the `session` read, which belong to the daemon and need no
link. The connected-device list behind `find_device` is cached in memory for
two seconds, collapsing one operation's several lookups into a single scan.

## Security posture

The ADRs under [../adr/](../adr/) are the source of truth; this is the
one-paragraph summary of each, with the reason it exists. Do not weaken one
without a new ADR.

- **[0001: One self-contained helper, launched with the system
  interpreter](../adr/0001-single-self-contained-helper.md).** All the
  protocol lives in one stdlib-only file, run as `/usr/bin/python3 -I`. There
  is no install step and no dependency that can drift; the script directory is
  deliberately not on `sys.path`.
- **[0002: A minimal environment for the helper and for
  `bluetoothctl`](../adr/0002-minimal-helper-environment.md).** The widget
  passes only a named set of variables and a fixed `PATH`; `bluetoothctl` is
  resolved from an absolute candidate list and run with `LC_ALL=C`. Locale and
  binary resolution cannot be hijacked by the inherited shell environment.
- **[0003: Private runtime and cache directories, opened without following
  symlinks](../adr/0003-private-runtime-and-cache-directories.md).** The
  socket is bound through a descriptor for a verified, user-owned 0700
  directory; the lock, socket, and cache file are opened `O_NOFOLLOW`; the log
  is `fchmod`ed 0600. A hostile local user cannot create the path first or
  redirect a write through a symlink.
- **[0004: Find the RFCOMM channel over SDP, and cache
  it](../adr/0004-rfcomm-channel-discovery-over-sdp.md).** The helper speaks
  SDP itself over L2CAP, following continuation states, with every lookup
  bounded (8 KiB, 8 rounds, 8 seconds, 16-byte continuation, depth-capped
  parser). A hostile device can slow one lookup and nothing more.
- **[0005: A feature list gates the panel rows and the
  settings](../adr/0005-feature-list-gates-rows-and-settings.md).** Features
  are data, so the panel never draws a row the headphones ignore and the CLI
  refuses a setting with a message.
- **[0007: Local-only rotating logging with runtime
  levels](../adr/0007-local-only-rotating-logging.md).** One named logger and
  one `RotatingFileHandler` in the private cache directory: 0600, 256 KiB,
  two backups, Bluetooth addresses redacted. A logging failure cannot corrupt
  the conversation, and nothing is written to stdout or stderr.
- **[0008: One control session with a hold/on-demand policy and a manual
  toggle](../adr/0008-session-policy-and-manual-release.md).** The daemon can
  hand the one session to a phone deliberately and take it back, backs off
  rather than fighting, and keeps a released session visible rather than blank.
- **[0009: Bluetooth threat model](../adr/0009-bluetooth-threat-model.md).**
  The link layer, firmware, and stack are untrusted; the plugin bounds only the
  parser, the socket, and the strings. Remote names are sanitised once at
  ingest (controls stripped, whitespace squeezed, 64-character cap, address
  fallback) and only tab-indented `UUID:` lines steer discovery. Link-layer
  eavesdropping, impersonation, and firmware flaws are out of scope and said
  so plainly.

ADR 0006 (one adapter per protocol generation) was removed with the v1
protocol.

## Tests

`tests/` mirrors the seams:

| Module | What it covers |
|---|---|
| `test_framing.py` | escape and checksum, frame shape, the bounded read buffer |
| `test_sdp.py` | the L2CAP lookup, record parsing, the channel cache |
| `test_v2.py` | request, reply, and setting layouts, subtypes, the XM5 feature set |
| `test_link.py` | the handshake, negotiation, transports, candidate retry, the parser boundary |
| `test_demo.py` | the stand-in round-tripping every setting, write-then-verify |
| `test_audio.py` | PipeWire codecs, connection priority, power off |
| `test_daemon.py` | runtime files, socket bounds, logging, publish, sessions |
| `test_cli.py` | the shell launch line, the direct path, demo selection, one-spawn actions, the slider wheel guard |
| `test_model_js.py` | runs `tests/test_model.mjs` under node or deno |
| `test_helper_map.py` | every top-level helper symbol is indexed in `docs/agents.md` |
| `test_verify_tool.py` | the `tools/verify.py` verdicts and restore flow |

`tests/support.py` loads the helper once by path and holds the fixtures shared
across modules. Every module runs standalone, and `tests/run.py` runs the whole
suite by discovery.

## The gate

`make check` is the single source of truth for "green": it runs the Python
suite, the JS model harness, lint, `make qmltest`, and plugin validation. The
direct commands are listed in [Verifying a
change](../agents.md#verifying-a-change).

Each Python test module also runs on its own (`python3 tests/test_v2.py`); the
JS model tests need `node` or `deno`, and the Python `test_model_js` module
skips itself when neither is installed. `make doctor` reports which of these
tools are present; a missing optional tool skips its check with a warning
rather than failing. `omarchy plugin validate` refuses any symlink inside the
plugin folder, so validation fails on a checkout that holds symlinked tooling
directories. The code is not at fault, and validating a copy without those
directories passes. The exact verification workflow for a change, including
the demo-mode isolation rule, is in
[../agents.md](../agents.md#verifying-a-change).
