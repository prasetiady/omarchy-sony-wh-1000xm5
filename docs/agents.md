# Agent reference

Everything an agent needs to change this repository: the rules for working
here, a one-line role for each file, the full helper symbol map, the wire
protocol, the settings the WH-1000XM5 offers, and how to verify a change.

This plugin supports only the Sony WH-1000XM5. It is a fork of
[gabamnml/omarchy-sony-headphones](https://github.com/gabamnml/omarchy-sony-headphones),
which also speaks the older v1 protocol and other v2 models.

This file is the maintainer reference; the reader-facing wiki is
[index.md](wiki/index.md), with [usage.md](wiki/usage.md) for owners and
[architecture.md](wiki/architecture.md) for how the pieces fit.

## Working here

- The helper is one self-contained file, `bin/sony-headphones`, Python standard
  library only. It is launched as `/usr/bin/python3 -I <plugin>/bin/sony-headphones`;
  the script directory is deliberately not on `sys.path`, so it cannot import
  local modules. Read
  [adr/0001-single-self-contained-helper.md](adr/0001-single-self-contained-helper.md)
  before you propose a split.
- Run both suites before and after a change: `python3 tests/run.py` (Python)
  and `node tests/test_model.mjs` (`Model.js`). Validate the plugin with
  `omarchy plugin validate .`. `make check` is the gate: it runs both suites,
  `make lint`, `make qmltest`, and plugin validation. The helper has no file
  extension, so `make lint` names it explicitly; `ruff check .` alone never
  lints it.
- Find anything in the helper by the symbol map below, not by reading the whole
  file. Grep the symbol (`rg -n 'def apply_setting' bin/sony-headphones`) and
  read that region plus maybe one caller. Names are stable; line ranges are
  not.
- Shared test fakes live in `tests/support.py` (`FakeClock`, `FakeStream`, the
  loader that puts the helper on the test path) and reusable mixins live beside
  their module. Reuse them; do not define a helper such as `run_main` again in
  another test class.
- Dev tools: `ruff` (`omarchy pkg add ruff`); `qmllint` and `qmltestrunner`
  ship in `qt6-declarative` at `/usr/lib/qt6/bin/`, and the Makefile runs them
  from there (`QT6_BIN`). Do not rely on the copies on `PATH`: on Arch,
  `/usr/bin/qmllint` and `/usr/bin/qmltestrunner` are the Qt 5 tools, which
  reject Qt 6 QML such as versionless imports and `: void` return types.
- Security invariants (isolated interpreter, minimal environment,
  `O_NOFOLLOW`/0700 private directories, bounded parsing, 0600 logging) are
  recorded in the [ADRs](adr/). Do not weaken them; add an ADR when a change
  touches them.
- Standards: the [ADRs](adr/) are the source for security and wire-format
  rules, and the [architecture page](wiki/architecture.md) records the design
  rules. Read both before you change a seam or a wire format.

### Adding a setting

A setting crosses five places: the `manifest.json` schema, `Panel.qml` (read it,
add it to `serviceConfig`, and draw its row), `Service.qml` (accept it in
`configure`, and forward it as an environment variable or command), `bin/sony-headphones` (accept and apply it), and the
[settings table](#settings) here plus tests. Missing one is the usual bug.

## File roles

| Path | Role |
|---|---|
| `bin/sony-headphones` | The helper: framing, the XM5 command set, SDP, daemon, CLI. Standard library only, one file. |
| `Panel.qml` | The bar widget: draws rows, turns clicks and keys into requests. |
| `WheelGuard.qml` | Sits over a slider so the scroll wheel scrolls the panel instead of moving the slider. |
| `Service.qml` | Owns the helper conversation: spawns `watch`, folds JSON state, forwards widget settings. The plugin's `service` entry point: one instance that every monitor's widget attaches to, and the plugin's IPC target. |
| `Model.js` | Pure panel decisions: `rowsFor`, presets, labels, the battery and tooltip text, and the shared Service's client list (`withClient`, `withoutClient`, `helperWanted`). Testable without QML. |
| `manifest.json` | Plugin metadata and the widget settings schema and defaults. |
| `README.md` | Owner-facing overview, install, gestures, and settings tables. |
| `Makefile` | The gate and dev helpers: `test`, `lint`, `qmltest`, `check`, `demo`, `verify`, `doctor`. |
| `docs/agents.md` | This file. |
| `docs/adr/` | The architecture decisions: security, sessions, framing, logging. |
| `docs/wiki/` | Reader-facing pages: the usage guide and the architecture write-up. |
| `tests/` | The Python suite, the JS harness, and the QML tests. |
| `tools/verify.py` | On-hardware write-then-read-back verifier for what the headphones honour. |
| `hooks/`, `.github/` | The pre-commit hook and CI. |

## Verifying a change

`make check` is the single source of truth for "green": the Python suite, the
JS model harness, lint, `make qmltest`, and plugin validation. The direct
commands work too:

```bash
python3 tests/run.py                             # the whole suite, no headphones required
python3 -m unittest discover -s tests -t tests   # the same through unittest
node tests/test_model.mjs                        # Model.js, or: deno run --allow-read
omarchy plugin validate .
```

Each Python test module also runs on its own (`python3 tests/test_v2.py`); the
JS model tests need `node` or `deno`, and the Python `test_model_js` module
skips itself when neither is installed. `make doctor` reports which tools are
present; a missing optional tool skips its check with a warning rather than
failing. `omarchy plugin validate` refuses any symlink inside the plugin
folder, so validation fails on a checkout that holds symlinked tooling
directories. The code is not at fault, and validating a copy without those
directories passes.

`tests/` covers one seam per module: `test_framing.py` (escape and checksum,
frame shape, bounded read buffer), `test_sdp.py` (L2CAP lookup, record parsing,
channel cache), `test_v2.py` (request, reply, and setting layouts, the XM5
feature set), `test_link.py` (handshake, negotiation, transports, candidate
retry, parser boundary), `test_demo.py` (the stand-in round-tripping every
setting), `test_audio.py` (PipeWire codecs, connection priority, power off),
`test_daemon.py` (runtime files, socket bounds, logging, publish, sessions),
`test_cli.py` (shell launch line, direct path, demo selection, one-spawn
actions, slider wheel guard), `test_model_js.py` (runs the JS harness),
`test_helper_map.py` (this file indexes every top-level helper symbol), and
`test_verify_tool.py` (the verifier's verdicts and restore flow). See
[wiki/architecture.md](wiki/architecture.md#tests) for the table.

### Isolation (hard rule)

Every run of the helper needs `SONY_HEADPHONES_DEMO=1` and a throwaway
`XDG_RUNTIME_DIR=$(mktemp -d)`. The widget may be running against real
headphones; a run without both can change real settings. Do not export
`SONY_HEADPHONES_DEMO` into the test suite: the tests set it themselves, and
an ambient value makes `direct()` take the demo branch.

```bash
XDG_RUNTIME_DIR=$(mktemp -d) SONY_HEADPHONES_DEMO=1 bin/sony-headphones status   # the WH-1000XM5 stand-in
XDG_RUNTIME_DIR=$(mktemp -d) SONY_HEADPHONES_DEMO=1 bin/sony-headphones watch    # a widget can attach
```

Any value other than empty or `0` starts the same WH-1000XM5 stand-in, so
`xm5`, `1`, and an old `v2` all work.

Never touch real hardware from a test: demo mode and a throwaway
`XDG_RUNTIME_DIR` always, and no test may open the machine's real daemon
socket. Never write the real cache or log either. A throwaway
`XDG_RUNTIME_DIR` is not enough, because `main()` opens the log under
`CACHE_DIR` and the daemon writes its channel cache there. Point `CACHE_DIR`
(and any handler built from it) at a temp directory, as `tests/test_daemon.py`
does, or set a throwaway `XDG_CACHE_HOME`.

### Tracing and logging

`SONY_HEADPHONES_TRACE` writes every frame the helper sends and receives, so
the wire protocol can be read directly. Stop the widget's helper before you
trace a one-off command. It owns the Bluetooth link, and two helpers cannot
hold the same control channel:

```bash
SONY_HEADPHONES_TRACE=/tmp/sony.trace bin/sony-headphones probe
SONY_HEADPHONES_TRACE=/tmp/sony.trace bin/sony-headphones set nc ambient-sound
```

A value of `1` writes the trace to stderr instead. That is fine for the CLI,
but not for the daemon the widget runs: the widget parses its helper's stderr
as an error message, so a daemon has to be given a file path. Each line carries
the direction (`tx` or `rx`), the time since the previous frame, the raw frame
in hex, and a decoded `type`, sequence, opcode, and payload.

`SONY_HEADPHONES_LOG` decides how much the helper keeps in its local log at
`$XDG_CACHE_HOME/omarchy-sony-headphones/sony-headphones.log` (mode 0600,
rotated at 256 KiB with two backups). The values are `off`, `errors` (the
default), and `all`. Nothing is ever written to stdout or stderr, and Bluetooth
addresses are redacted. The widget's `logging` setting is the level the helper
boots with; the running daemon's level changes over the socket with
`bin/sony-headphones logging [off|errors|all]`.

### Verifying what the headphones honour

An acknowledgement only means a write arrived; a headset can answer a write and
then discard it. `tools/verify.py` checks what actually landed: for each
control it reads the current value, writes a different legal one, drops the
session with `release`, reclaims it, reads the value back from the fresh
session, compares, and restores the original. It talks to the running daemon
through the CLI's control socket and never opens a second RFCOMM connection, so
the widget must be running (or a demo daemon started by hand):

```bash
make verify MAC=AA:BB:CC:DD:EE:FF
make verify MAC=AA:BB:CC:DD:EE:FF CONTROLS='nc eq dsee'
python3 tools/verify.py AA:BB:CC:DD:EE:FF nc
```

Each control reports one verdict: HONOURED, IGNORED, FAILED, or REFUSED (the
daemon would not attempt the write, with its reason). `eq-bands` is not a
scalar control and is left to a check by hand.

## Settings

The 14 `SETTING_KEYS` (the headphone settings the CLI accepts):

`ambient-level`, `auto-power-off`, `connection-quality`, `dsee`, `eq`,
`eq-bands`, `focus-on-voice`, `nc`, `pause-when-taken-off`, `speak-to-chat`,
`stc-sensitivity`, `stc-timeout`, `touch-sensor`, `voice-notifications`.

`CLI_SETTING_KEYS` adds `codec` (a PipeWire choice, not a headphone command)
and `priority` (the vendor app's name for `connection-quality`).

`setting_requests_v2` gates each key through `SETTING_FEATURES` against the
state's `features` list. A connected device gets `XM5_FEATURES`; the
`touch-sensor` feature joins only after a general-setting slot names itself
`TOUCH_PANEL_SETTING`. `nc`, `ambient-level`, and `focus-on-voice` have no
gate.

| Key | Feature gate | Values |
|---|---|---|
| `nc` | none | `noise-cancelling`, `ambient-sound`, `off`, `cycle` |
| `ambient-level` | none | 0 to 20; ambient sound at 0 is raised to 1 |
| `focus-on-voice` | none | on, off, toggle |
| `eq` | `equalizer` | `off`, `bright`, `excited`, `mellow`, `relaxed`, `vocal`, `treble-boost`, `bass-boost`, `speech`, `manual`, `custom-1`, `custom-2` |
| `eq-bands` | `equalizer` | six values, clear bass plus five bands, each -10 to 10 |
| `dsee` | `dsee` | on, off, toggle |
| `connection-quality` | `connection-quality` | `sound-quality`, `stable` (alias `connection`) |
| `speak-to-chat` | `speak-to-chat` | on, off, toggle |
| `stc-sensitivity` | `speak-to-chat` | `auto`, `high`, `low` |
| `stc-timeout` | `speak-to-chat` | `short`, `standard`, `long`, `off` |
| `pause-when-taken-off` | `pause-when-taken-off` | on, off, toggle |
| `touch-sensor` | `touch-sensor` | on, off, toggle; off asks the headphones to confirm and reconnect |
| `voice-notifications` | `voice-notifications` | on, off, toggle |
| `auto-power-off` | `auto-power-off` | `off`, `when-taken-off` |

Known device-side interactions on the WH-1000XM5:

| Setting | Interaction | Source | Status |
|---|---|---|---|
| `dsee` | LDAC playback: the device mutes the DSEE effect, and both settings stay on | [WH-1000XM5 help guide: DSEE Extreme](https://helpguide.sony.net/mdr/wh1000xm5/v1/en/contents/TP1000539063.html) | confirmed (device-side) |
| `connection-quality` (LDAC) | multipoint: either/or on launch firmware until 2.0.2 | [Notebookcheck report on firmware 2.0.2](https://www.notebookcheck.net/Sony-WH-1000XM5-receives-Multipoint-LDAC-and-head-tracking-support-via-new-update.736850.0.html) | reported, not verified |

## Wire protocol

The reference implementation is in the helper sections "Framing" and "Payload
opcodes (protocol v2, which the WH-1000XM5 speaks)".

### Framing

```
0x3e  ESCAPE(<type> <seq> <len:4 BE> <payload> <checksum>)  0x3c
```

| Byte | Name | Meaning |
|---|---|---|
| `0x3e` | `HEADER` | Start-of-frame marker |
| `0x3c` | `TRAILER` | End-of-frame marker |
| `0x3d` | `ESCAPE` | Byte-stuffing marker |
| `0x01` | `MSG_ACK` | Acknowledgement message table |
| `0x0c` | `MSG_COMMAND_1` | The usual command table (the default for `req`) |
| `0x0e` | `MSG_COMMAND_2` | The second command table (voice guidance, support list 2) |

`checksum` is a plain byte sum from `<type>` through the last payload byte,
mod 256, and is appended before escaping, so a checksum that lands on a marker
byte is escaped too. Escaping replaces a marker byte `b` with `ESCAPE,
b & 0xEF`; unescaping ORs `0x10` back. The maximum accepted frame is
`MAX_MESSAGE_SIZE` = 2048 bytes.

Every message, in both directions, is answered with an ACK carrying the
flipped sequence number (`Link.write`, `Link.wait_for_ack`, `Link._ack`). An
ACK means the bytes arrived, never that a setting changed: only a read-back
that moved proves that.

### Opcode families

| Feature | GET | RET | SET | NOTIFY | Table |
|---|---|---|---|---|---|
| INIT | `0x00` | `0x01` | | | 1 |
| Firmware (subtype `0x02`) | `0x04` | `0x05` | | | 1 |
| Support lists | `0x06` | `0x07` | | | 1 and 2 |
| Audio codec | `0x12` | `0x13` | | `0x15` | 1 |
| Battery | `0x22` | `0x23` | | `0x25` | 1 |
| Power off | | | `0x24` | | 1 |
| Power (auto power off) | `0x26` | `0x27` | `0x28` | `0x29` | 1 |
| Voice guidance | `0x46` | `0x47` | `0x48` | `0x49` | **2** |
| Equalizer | `0x56` | `0x57` | `0x58` | `0x59` | 1 |
| Ambient sound | `0x66` | `0x67` | `0x68` | `0x69` | 1 |
| Alerts (touch-panel confirmation) | | | `0x94`, `0x98` | `0x99` | 1 |
| General-setting capability | `0xD0` | `0xD1` | | | 1 |
| General setting (touch panel) | `0xD6` | `0xD7` | `0xD8` | `0xD9` | 1 |
| Audio family (DSEE, connection quality) | `0xE6` | `0xE7` | `0xE8` | `0xE9` | 1 |
| System (pause, speak-to-chat) | `0xF6` | `0xF7` | `0xF8` | `0xF9` | 1 |
| Speak-to-Chat config | `0xFA` | `0xFB` | `0xFC` | `0xFD` | 1 |

Subtypes (`payload[1]` names the feature inside a reused family):

- **Audio `0xE6` to `0xE9`:** `0x01` DSEE Extreme (not inverted, `0x01` = on);
  `0x02` or `0x00` connection quality (inverted). The handshake asks `0x02`
  first, then `0x00`, and keeps the one the device answers. A WH-1000XM5 on
  firmware 2.5.1 has answered on `0x02`.
- **Ambient sound:** subtype `0x17`, `[opcode, 0x17, 0x01, on/off, ambient,
  voice focus, level]`. The headphones have no wind noise mode.
- **Equalizer:** subtype `0x00`, the classic preset table, and a six-value
  curve (clear bass plus five bands) offset by ten.
- **System `0xF6` to `0xF9`:** `0x01` pause-when-taken-off, `0x0C`
  speak-to-chat.
- **Speak-to-Chat config `0xFA` to `0xFD`:** sub `0x0C`, carrying sensitivity
  and resume timeout.
- **Touch panel:** the slot is found at connect by asking each listed
  general-setting slot (`0xD1` to `0xD4`) for its name. A WH-1000XM5 names
  slot `0xD1` `TOUCH_PANEL_SETTING`. Turning the panel off sends `94 00 00` to
  enable alerts first; the headphones answer the write with an alert that the
  helper confirms, and then drop the link to apply it.

### Values that are inverted on the wire

Read these as "the byte names the compromise or the disabled state, not the
feature", and flip on the way in and out:

| Setting | Wire meaning |
|---|---|
| `connection-quality` | `0x00` = sound quality (LDAC); `0x01` = stable (SBC) |
| `speak-to-chat` | `0x00` = on |
| `pause-when-taken-off` | `0x00` = on |
| `touch-sensor` | `0x00` = on |
| `voice-notifications` | `0x00` = on, value at reply index 2 |

DSEE Extreme is the exception: not inverted, `0x01` = on.

## Helper symbol map: `bin/sony-headphones`

A symbol index of the single stdlib-only helper (~4,000 lines). The file is
deliberately one piece, so no module split tells you where anything lives; this
map does. Grep the symbol and read only that region, plus maybe one caller. The
names are the stable part; line numbers are not. The security rationale lives
in [adr/](adr/) and [wiki/architecture.md](wiki/architecture.md).

Most protocol names keep their `v2` prefix because the WH-1000XM5 speaks
Sony's v2 command set, and the state still reports `"protocol": "v2"`.

### Module constants and limits

| Symbol | Role |
| --- | --- |
| `HEADER` / `TRAILER` / `ESCAPE` / `ESCAPE_MASK` | Frame marker bytes |
| `MSG_ACK` / `MSG_COMMAND_1` / `MSG_COMMAND_2` | Message-table selectors |
| `MAX_MESSAGE_SIZE` | Largest acceptable frame |
| `SERVICE_UUID` | The WH-1000XM5 control service UUID |
| `SDP_PSM` … `SDP_MAX_DEPTH` | SDP constants and parse bounds |
| `CACHE_DIR` | Channel-cache directory under `XDG_CACHE_HOME` |
| `MAC_RE` | Strict Bluetooth address pattern |
| `DISCOVERY_TTL` | How long a device scan is trusted (2 s) |
| `INFO_MAX_LINES` | Cap on `bluetoothctl info` lines scanned by `has_control_service` |
| `LOG_FILE_NAME` / `LOG_MAX_BYTES` / `LOG_BACKUPS` / `LOG_DEFAULT` / `LOG_OFF` / `LOG_LEVELS` | Log-file bounds and level map |
| `SETTLE_TIMEOUT` | Read-back window after a write (2 s) |
| `SOCKET_NAME` / `LOCK_NAME` | Control socket and lock file names |
| `SESSION_POLICIES` / `SESSION_POLICY_DEFAULT` / `SESSION_IDLE_DEFAULT` / `SESSION_IDLE_MIN` / `SESSION_IDLE_MAX` | Control-session policy values and idle-delay bounds |
| `MAX_LINE_BYTES` | Cap on one JSON line over the socket |

### Binary framing

| Symbol | Role |
| --- | --- |
| `ProtocolError` | A malformed frame; recoverable, drop and read on |
| `escape` / `unescape` | Byte-stuff and unstuff marker bytes |
| `checksum` | Plain byte sum from type through the last payload byte |
| `encode_message` | `(type, seq, payload)` to a framed message |
| `decode_message` | A framed message to `(type, seq, payload)` |

### Wire opcodes and option tables

| Symbol | Role |
| --- | --- |
| Opcode block (`INIT_REQUEST` … `V2_POWER_OFF`) | Opcodes and subtype selectors |
| `AUDIO_CODECS` | Codec byte to name |
| `NC_MODES` | Noise-control modes (no wind mode) |
| `EQ_PRESETS` / `EQ_PRESET_FROM_CODE` | The XM5 classic equalizer table |
| `V2_EQ_SUBTYPE` / `V2_ASC_SUBTYPE` | The equalizer (`0x00`) and ambient (`0x17`) subtypes |
| `V2_AUTO_POWER_OFF` / `V2_AUTO_POWER_OFF_FROM_CODE` | The two auto power off values |
| `STC_SENSITIVITY` / `STC_TIMEOUT` (+ `_FROM_CODE`) | Speak-to-chat options |
| `V2_CONNECTION_QUALITY_*` / `CONNECTION_QUALITY_ALIASES` | Connection-quality values and names |
| `MAX_AMBIENT_LEVEL` | Ambient slider ceiling |
| `XM5_FEATURES` | The features a connected device is offered |

### Request builders

| Symbol | Role |
| --- | --- |
| `req` | Wrap a payload as a `(msg_type, payload)` request |
| `finite_int` | Parse a bounded integer setting |
| `v2_audio_codec_get` / `v2_dsee_get` / `v2_dsee_request` / `v2_connection_quality_get` / `v2_connection_quality_request` | Audio-family builders |
| `normalize_connection_quality` | `sound-quality`, `stable`, or `connection` to the two wire values |
| `v2_asc_request` / `v2_asc_get` | Noise control and ambient sound |
| `v2_eq_get` / `v2_eq_preset_request` / `v2_eq_bands_request` | Equalizer |
| `v2_system_get` / `v2_stc_enabled_request` / `v2_bool_request` / `v2_stc_config_request` / `v2_auto_power_off_request` / `v2_stc_get` / `v2_apo_get` | System, speak-to-chat, auto power off |
| `v2_voice_notifications_get` | The captured 3-byte voice-guidance GET |
| `v2_discovery_requests` | Support-function lists, one per message type |
| `v2_capability_requests` | Ask listed general-setting slots what they are |
| `alert_confirmation` | The yes to a touch-panel-off confirmation, and nothing else |
| `v2_refresh_requests` | Full post-connect query list |

### Reply parsers and state

| Symbol | Role |
| --- | --- |
| `initial_state` | The complete empty state dict (the JSON contract), with empty `pending: []` and `refused: {}` |
| `apply_payload_v2` | Fold one reply or notification into state |
| `_apply_firmware` / `_apply_codec` / `_apply_battery` | Small field parsers |

### SDP discovery

| Symbol | Role |
| --- | --- |
| `SdpError` | Malformed, oversized, or unfinished SDP answer |
| `_de_sequence` / `_de_uuid128` / `_de_uint32` | SDP data-element encoders |
| `_parse_element` | Recursive SDP data-element decoder, depth-capped |
| `_find_rfcomm_channel` | First valid RFCOMM channel in a record |
| `sdp_query` | Bounded service-search loop on an SDP socket |
| `parse_sdp_record` | Top-level record decode |
| `sdp_channel` | Address + UUID to RFCOMM channel, or `None` |

### Channel cache (on disk)

| Symbol | Role |
| --- | --- |
| `_channel_cache_path` | Per-MAC cache file path |
| `cached_channel` | Read the remembered channel (`O_NOFOLLOW`) |
| `private_cache_dir` | Create or tighten the 0700 cache directory, or `None` |
| `remember_channel` | Write the last working channel at 0600 |
| `forget_channel` | Drop a stale channel after a failed connect |

### Bluetooth discovery (`bluetoothctl`)

| Symbol | Role |
| --- | --- |
| `_clean_name` | Strip controls, squeeze whitespace, bound length, fall back to address |
| `find_bluetoothctl` / `BLUETOOTHCTL` / `BLUETOOTHCTL_CANDIDATES` / `BLUETOOTHCTL_ENV` | Resolve `bluetoothctl` once, run it in a minimal environment |
| `bluetoothctl` | Run a `bluetoothctl` subcommand, return stdout |
| `has_control_service` | Whether the `info` UUID list names the control service |
| `_normalize_mac` | Case- and separator-insensitive cache key |
| `_DiscoveryCache` / `_DISCOVERY` | In-memory device snapshot and per-MAC service flag |
| `connected_devices` | Connected devices that advertise the service, briefly cached |
| `find_device` | Pick the preferred or first connected device |

### PipeWire codec and connection priority

| Symbol | Role |
| --- | --- |
| `find_executable` | First executable candidate, used for `pactl` |
| `pactl` | Run `pactl` from its absolute path with PATH, LC_ALL, and a verified `XDG_RUNTIME_DIR` |
| `bluez_card` | The PipeWire card for a Bluetooth address |
| `a2dp_profiles` | Codec name to A2DP profile, from the card's descriptions |
| `codec_rank` | Best-first order for the codec list |
| `audio_codecs` | Codecs on offer and the one in use, or empty |
| `switch_codec` | Set the card profile and wait until PipeWire reports it |
| `reconnect_audio` | Bounce the audio sink through `bluetoothctl` so PipeWire relearns codecs |
| `wire_codec` | PipeWire codec name to the byte the headphones report |
| `settle_priority` | Wait for the codec list to change after a priority write, reconnecting audio if it does not |
| `Reconnecting` | The headphones dropped the link on purpose to apply a change |
| `CLI_SETTING_KEYS` | `SETTING_KEYS` plus `codec` and `priority` |
| `DAEMON_REQUEST_TIMEOUT` | How long the CLI waits for the daemon (30 s, long enough for a priority change) |

### Transport classes

| Symbol | Role |
| --- | --- |
| `Transport` | Abstract byte-mover: `open`, `send`, `recv`, `close`, `connected` |
| `RfcommTransport` | Real radio: the SDP channel, then the cached one |
| `RfcommTransport._candidates` | Yield control channels in priority order |
| `RfcommTransport._open_channel` | Build one blocking RFCOMM socket; `EBUSY` becomes `NotConnected` (the control channel is held elsewhere) |
| `DemoTransport` | Loopback transport speaking the real wire format to a stand-in |

### Link (the conversation)

| Symbol | Role |
| --- | --- |
| `NotConnected` | The peer is gone; the failure signal throughout |
| `Link` | One lock-step conversation over a transport |
| `Link.connect` | Open the transport, establish, keep the channel |
| `Link._establish` | Handshake, features, and negotiation for one candidate |
| `Link.negotiate` | Discover the support lists and touch slot, then the connection-quality subtype |
| `Link._handshake` | INIT exchange; any INIT reply sets `protocol` to `v2` |
| `Link.close` | Close the transport and mark disconnected |
| `Link._read_frame` / `Link._trim_buffer` | Framing reads and buffer bounding |
| `Link.write` / `Link.wait_for_ack` / `Link._ack` | Lock-step writes and ACKs |
| `Link.dispatch` / `Link.pump` | Fold frames into state; pump for a window |
| `Link.notify_change` | Fan a state change made outside dispatch out to the owner via `on_change` |
| `Link.request` / `Link.refresh_requests` / `Link.refresh` | Send a request list and settle |
| `Link.select_connection_quality_subtype` | Probe `0x02`, then `0x00` |
| `Link.discover_capabilities` / `read_audio_codecs` / `select_codec` | Support lists and the touch slot; PipeWire codecs; switch one |
| `Link.poll_requests` / `Link.power_off` | Periodic liveness ask; power off |
| `configure_link` | Stamp the device name, then `Link.connect` |

### Settings builders

| Symbol | Role |
| --- | --- |
| `SETTING_KEYS` | The headphone settings the CLI accepts |
| `parse_bool` | Boolean parser incl. `toggle` |
| `next_nc_mode` | NC, ambient, off cycle |
| `SETTING_FEATURES` | Setting key to required feature |
| `setting_requests_v2` | Key + value to requests, with the feature gate |
| `apply_setting` | Mark the key pending (clearing a prior refusal), write, then pump until the read-back moves or `SETTLE_TIMEOUT`, recording a refusal on a no-move settle |
| `_mark_pending` / `_settle_pending` | Publish or clear the `pending` key and record a `refused` entry |

### Demo mode

| Symbol | Role |
| --- | --- |
| `DemoDevice` / `DemoLink` | The WH-1000XM5 stand-in: classic equalizer, ambient subtype 0x17, priority subtype 0x00, touch-panel confirmation |
| `DemoDevice.stubborn` | Opt-in flag (off by default) that acknowledges a write without changing the value |
| `demo_mode` | Read `SONY_HEADPHONES_DEMO`; `xm5` or off |
| `demo_link` | Build the stand-in Link |

### Logging and the trace file

| Symbol | Role |
| --- | --- |
| `_open_trace_file` / `_TRACE_FILE` / `trace` | Hardened frame trace, off unless `SONY_HEADPHONES_TRACE` |
| `LOG` | The one module-level named logger |
| `_LogFormatter` | Log line shape |
| `_PrivateLogFile` | Rotating 0600 handler |
| `_open_log_handler` | Build the handler, or `None` |
| `_log_level_name` / `log_level` | Resolve the level name |
| `configure_logging` | Configure once, then only move the handler's level |

### Runtime directory and socket

| Symbol | Role |
| --- | --- |
| `is_private_dir` | Real 0700 directory owned by this user |
| `runtime_dir` | Validated `XDG_RUNTIME_DIR`, or a private fallback |
| `socket_path` | The control socket path |

### The daemon

| Symbol | Role |
| --- | --- |
| `Daemon` | Holds the link open and lends it over a unix socket |
| `Daemon.POLL_INTERVAL` / `RETRY_MIN` / `RETRY_MAX` / `STABLE_AFTER` / `REQUEST_TIMEOUT` / `MAX_SUBSCRIBERS` / `SUBSCRIBER_TIMEOUT` | Timing, retry hysteresis (`STABLE_AFTER` 10 s), and subscriber bounds |
| `Daemon.connected_since` | When the current link opened, for the `STABLE_AFTER` flapping check |
| `_env_session_policy` / `_env_session_idle` | Read the boot policy from the environment, with safe defaults |
| `Daemon.state` | Link state, or a disconnected state, with the daemon fields stamped |
| `Daemon._stamp` | Overlay logging and the session policy onto a state dict |
| `Daemon.publish` | Fan one state line out to subscribers |
| `Daemon.drop` | Remove and close one subscriber |
| `Daemon.try_connect` | Find a device and open the link, with backoff; stamps `connected_since` |
| `Daemon.lose_link` | Close, clear, and publish a disconnected state; a link that held past `STABLE_AFTER` resets the retry delay to `RETRY_MIN`, a younger one doubles it up to `RETRY_MAX` |
| `Daemon.release` | Hand the control session back deliberately, keeping last values; resets the retry delay to `RETRY_MIN` |
| `Daemon.reclaim` | Take the control session back and refresh it |
| `Daemon.release_if_idle` | Release an on-demand session after its quiet spell |
| `Daemon.poll_link` | Periodic liveness request, kept out of the run loop |
| `Daemon.set_session` | Validate and apply a runtime policy or idle change |
| `Daemon.with_link` | Run an action, reconnecting or reclaiming first if needed |
| `Daemon._known_state` | Best confirmed state with a protocol, without opening a link |
| `Daemon.precheck_setting` | Refuse a set or cycle the known device cannot carry before opening a link |
| `Daemon.handle_command` | Dispatch one request dict to a response dict; prechecks set and cycle |
| `Daemon.accept` | Read one client request, subscribe or answer |
| `Daemon._reply` | Send one JSON response and hang up |
| `Daemon.listen` | Claim the daemon role via lock and socket |
| `Daemon.claim_lock` | Take the exclusive lock, or refuse to start |
| `Daemon.bind_socket` | Bind the 0600 socket through the directory fd |
| `Daemon.remove_stale_socket` | Unlink a dead daemon's socket, and only that |
| `Daemon.run` | The select loop: accepts, pumps, polls, backoff |

### Talking to the daemon

| Symbol | Role |
| --- | --- |
| `daemon_socket` | Connect to the control socket, or `None` |
| `ask_daemon` | Send one request, read one response, or `None` |
| `emit` | Write one JSON line to stdout and return it |
| `_command_summary` | One log-sized description of a request |
| `apply_command` | Run one request directly on a link |
| `direct` | Do it ourselves when no daemon is running |
| `run_request` | Daemon if present, else `direct` |

### CLI subcommands

| Symbol | Role |
| --- | --- |
| `describe` | Human-readable state block |
| `cmd_watch` | Subscribe to a daemon, or become one |
| `cmd_status` | `status` (`--json` or human) |
| `cmd_set` / `cmd_cycle` / `cmd_power_off` | Device-write subcommands |
| `cmd_release` / `cmd_reclaim` / `cmd_session` | Control-session subcommands |
| `_json_state` | Merge a response's refusal reason into emitted state |
| `cmd_logging` | Show or change the daemon's log level |
| `_report` | Shared JSON and stderr reporting for write subcommands |
| `cmd_probe` | Connection diagnostics |
| `build_parser` | argparse wiring; the subcommand list |
| `main` | Entry point |
