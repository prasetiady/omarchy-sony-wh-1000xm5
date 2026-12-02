# Sony WH-1000XM5 for Omarchy

A bar widget for the [Omarchy](https://omarchy.org) shell that controls the Sony
WH-1000XM5 from your computer: noise cancelling, ambient sound, the equalizer,
DSEE Extreme, Speak-to-Chat, the codec, and the battery. You do not need a phone
or the Sony app.

The widget talks to the headphones over Sony's own Bluetooth protocol. The
helper is one Python file that uses only the standard library, `bluetoothctl`,
and `pactl`.

This repository is a fork of
[gabamnml/omarchy-sony-headphones](https://github.com/gabamnml/omarchy-sony-headphones),
cut down to the WH-1000XM5 only. If you have other Sony headphones, use the
original plugin.

<p align="center">
  <img src="preview.png" alt="The panel open for a WH-1000XM5 at 52% battery, connected over AAC, with the noise control, sound, Speak-to-Chat, and headphones sections" width="420">
</p>

[Usage](docs/wiki/usage.md) · [Architecture](docs/wiki/architecture.md) · [Agent docs](docs/agents.md)

## The bar and the panel

The bar shows a headphones icon. The icon is dimmed while the headphones are
not connected, and it turns the urgent colour when the battery is at 20% or
below. Hover over it to see the name and battery level, for example
`WH-1000XM5 · 52%`. Click it to open the panel.

The panel shows the battery level and the connection state at the top, then
these sections:

| Section | Settings |
|---|---|
| Noise control | Noise cancelling, ambient sound, or off. In ambient sound mode, also the ambient sound level (0 to 20) and Focus on Voice |
| Sound | Equalizer preset, Bluetooth connection priority (sound quality or stable connection), codec, and DSEE Extreme |
| Speak-to-Chat | On or off, sensitivity, and how long to wait before playback resumes |
| Headphones | Auto power off, pause when taken off, touch controls, voice guidance, and the control session |

The scroll wheel scrolls the panel. It does not change the ambient sound
slider, so you cannot change a setting by accident. To close the panel, press
`Esc`.

The codec list shows only the codecs that PipeWire offers for the headphones
(for example LDAC, AAC, SBC-XQ, and SBC). A stable Bluetooth connection turns
LDAC off until the audio link reconnects.

## Requirements

- Omarchy 4.0 or later
- `python3` and `bluez-utils` (a standard Omarchy install has both)
- A WH-1000XM5, paired and connected. The helper was checked on firmware 2.5.1

## Install

To install the widget, run:

```bash
omarchy plugin add https://github.com/prasetiady/omarchy-sony-wh-1000xm5 --enable
```

To move the widget in the bar, run:

```bash
omarchy bar move gabamnml.sony-headphones --section right --index 0
```

The plugin ID is still `gabamnml.sony-headphones`, the same as the original
plugin. Do not install both.

## Uninstall

1. To remove the widget and the plugin folder, run:

   ```bash
   omarchy plugin remove gabamnml.sony-headphones
   ```

2. Optional: to delete the saved RFCOMM channel and the log, run:

   ```bash
   rm -rf ~/.cache/omarchy-sony-headphones
   ```

Removing the plugin does not change any setting on the headphones.

## Settings

You can change these settings in the shell's widget settings, or on the widget
entry in `~/.config/omarchy/shell.json`:

| Key | Default | What it does |
|---|---|---|
| `address` | Empty | The Bluetooth address of the headphones to use, when more than one Sony device is connected |
| `logging` | `errors` | The starting log level: `errors`, `all`, or `off` |
| `sessionPolicy` | `hold` | `hold` keeps the control session. `on-demand` releases it after `idleSeconds`, so the Sony app on a phone can connect |
| `idleSeconds` | `30` | How many idle seconds before an `on-demand` session is released |

The headphones accept one control connection at a time. While the widget holds
it, the Sony app on your phone cannot change settings. To let the phone connect,
turn off the control session in the panel, or run `bin/sony-headphones release`.
To take it back, turn the control session on again, or run
`bin/sony-headphones reclaim`.

## A keybinding

To cycle noise cancelling, ambient sound, and off with a key, add this to
`~/.config/hypr/bindings.lua`:

```lua
o.bind("SUPER", "N", "Cycle noise cancelling",
  "omarchy-shell gabamnml.sony-headphones cycle")
```

The widget also accepts `open`, `close`, `toggle`, `mode <name>`,
`ambient <0-20>`, `release`, `reclaim`, and `status`.

## The command line

The helper works without the widget. Add `--json` to get JSON output, and
`--address` to choose a device:

```bash
bin/sony-headphones status                       # everything the headphones report
bin/sony-headphones --json status                # the same state as JSON
bin/sony-headphones probe                        # check the connection
bin/sony-headphones cycle                        # noise cancelling → ambient sound → off
bin/sony-headphones set nc ambient-sound         # or: noise-cancelling, off
bin/sony-headphones set ambient-level 12         # 0 to 20
bin/sony-headphones set focus-on-voice on
bin/sony-headphones set eq bass-boost            # see the preset list below
bin/sony-headphones set eq-bands "0,2,1,0,-1,3"  # clear bass and 5 bands, -10 to 10
bin/sony-headphones set dsee toggle
bin/sony-headphones set priority sound-quality   # or: connection
bin/sony-headphones set codec LDAC               # a codec that PipeWire offers
bin/sony-headphones set speak-to-chat on
bin/sony-headphones set stc-sensitivity auto     # or: high, low
bin/sony-headphones set stc-timeout standard     # or: short, long, off
bin/sony-headphones set auto-power-off when-taken-off   # or: off
bin/sony-headphones set pause-when-taken-off on
bin/sony-headphones set touch-sensor on
bin/sony-headphones set voice-notifications off
bin/sony-headphones power-off                    # turn the headphones off
bin/sony-headphones release                      # let a phone take the control session
bin/sony-headphones reclaim                      # take the session back
bin/sony-headphones logging all                  # or: errors, off
bin/sony-headphones watch                        # stream state changes as JSON lines
```

The equalizer presets are `off`, `bright`, `excited`, `mellow`, `relaxed`,
`vocal`, `treble-boost`, `bass-boost`, `speech`, `manual`, `custom-1`, and
`custom-2`.

The helper believes a setting only after the headphones read it back. In the
state, `pending` lists the settings that are written but not yet confirmed, and
`refused` gives the reason for a write that did not change anything. In the
panel, a pending setting shows `…` after its label, and a refused one shows in
the urgent colour.

The [usage wiki](docs/wiki/usage.md) has the full command and JSON reference.

## How it works

Sony's control protocol runs over an RFCOMM serial channel. The helper reads the
channel number from the headphones' SDP record, so it does not have to try
every channel.

`bin/sony-headphones watch` keeps the connection open and serves a Unix socket.
The widget gets an update when you press a button on the earcup, and CLI
commands apply at once without a new connection.

The helper treats everything the headphones send as untrusted input, with fixed
size limits. It does not use the network. It talks only to the headphones,
`bluetoothctl`, and `pactl` (for codec changes), and it runs both tools from
their absolute paths with a minimal environment.

The [architecture wiki](docs/wiki/architecture.md) describes the wire format,
the daemon, and the threat model.

## Development

To run the checks, run:

```bash
make test     # the Python and Model.js tests; no headphones needed
make lint     # ruff, a byte-compile of the helper, and qmllint
make check    # test, lint, and plugin validation
make doctor   # list the optional tools that are installed
```

`make lint` needs `ruff`. A missing optional tool skips its check with a
warning.

To work without headphones, use the demo device. It answers like a
WH-1000XM5 through the real framing code:

```bash
SONY_HEADPHONES_DEMO=1 bin/sony-headphones status
SONY_HEADPHONES_DEMO=1 bin/sony-headphones watch    # the widget can attach to this
```

To see every frame on the wire, set `SONY_HEADPHONES_TRACE` to a file path.
Stop the widget first, because only one helper can hold the control channel:

```bash
SONY_HEADPHONES_TRACE=/tmp/sony.trace bin/sony-headphones probe
```

To check that the headphones keep each setting, run `make verify` with the
widget running. For each control, it writes a new value, reconnects, reads the
value back, and then restores the original:

```bash
make verify MAC=AA:BB:CC:DD:EE:FF
make verify MAC=AA:BB:CC:DD:EE:FF CONTROLS='nc eq dsee'
```

When you save a QML file, the shell reloads the widget. After you change
`Model.js`, run `omarchy restart shell`, because the shell caches it.

## Credits

The original plugin is
[gabamnml/omarchy-sony-headphones](https://github.com/gabamnml/omarchy-sony-headphones)
by Gabriel Aramburu. This fork removes the support for other models and
changes the bar widget and the panel layout.

The protocol knowledge comes from
[Gadgetbridge](https://codeberg.org/Freeyourgadget/Gadgetbridge) (its
`SonyProtocolImplV2`). The message framing was checked against
[SonyHeadphonesClient](https://github.com/Plutoberth/SonyHeadphonesClient) and
[SonyBridge](https://github.com/AmitRajput-Dev/SonyBridge). The RFCOMM layer
was checked against
[ohm-app's protocol notes](https://github.com/ohm-app/sony-headphones-bluetooth-documentation).

In the original plugin, [Vitor Pacheco](https://github.com/vitorpacheco)
contributed the WH-1000XM5 support, PipeWire codec selection, and the
connection priority handling. [Felix Blume](https://github.com/feelxbloom)
contributed the session-aware daemon and the verified writes. The WH-1000XM5
message layouts follow
[mos9527's SonyHeadphonesClient](https://github.com/mos9527/SonyHeadphonesClient).

Sony is not involved with this project.

## License

AGPL-3.0-or-later, the same as the original plugin and Gadgetbridge. See
[LICENSE](LICENSE).
