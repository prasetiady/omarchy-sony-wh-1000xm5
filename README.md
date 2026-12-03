# Sony WH-1000XM5 for Omarchy

An [Omarchy](https://omarchy.org) bar widget that controls the Sony WH-1000XM5 without a phone or the Sony app. It talks Sony's Bluetooth protocol through one Python file that needs only the standard library, `bluetoothctl`, and `pactl`.

This is a fork of [gabamnml/omarchy-sony-headphones](https://github.com/gabamnml/omarchy-sony-headphones) that supports the WH-1000XM5 only. For other Sony headphones, use the original.

<p align="center">
  <img src="preview.png" alt="The panel for a WH-1000XM5 at 52% battery over AAC in ambient sound mode, with the ambient sound level, Focus on Voice, and the sound, Speak-to-Chat, and headphones sections" width="420">
</p>

## Bar and panel

The bar icon dims while the headphones are disconnected and turns the urgent colour at 20% battery or below. Its tooltip shows the name and battery, such as `WH-1000XM5 · 52%`. Click the icon to open the panel.

| Section | Settings |
|---|---|
| Noise control | Noise cancelling, ambient sound, or off. Ambient sound mode adds the level (0 to 20) and Focus on Voice |
| Sound | Equalizer preset, Bluetooth connection priority, codec, and DSEE Extreme |
| Speak-to-Chat | On or off, sensitivity, and the delay before playback resumes |
| Headphones | Auto power off, pause when taken off, touch controls, voice guidance, and the control session |

The codec list shows only what PipeWire offers, such as LDAC, AAC, SBC-XQ, and SBC. A stable connection priority turns LDAC off. The scroll wheel scrolls the panel and never moves the slider. `Esc` closes the panel.

## Install

You need Omarchy 4.0 or later, `python3`, and `bluez-utils`. A standard Omarchy install has both packages. Pair and connect the headphones first. The helper was checked on firmware 2.5.1.

```bash
omarchy plugin add https://github.com/prasetiady/omarchy-sony-wh-1000xm5 --enable
omarchy bar move omarchy-sony-wh-1000xm5 --section right --index 0   # optional
```

The plugin ID is `omarchy-sony-wh-1000xm5`. Do not install it together with the original plugin (`gabamnml.sony-headphones`), because both control the same headphones.

Earlier versions used other IDs: `gabamnml.sony-headphones` before 0.4.0, and `prasetiady.omarchy-sony-wh-1000xm5` in 0.4.0. To move to the current ID, remove the old one (for example, `omarchy plugin remove gabamnml.sony-headphones`), and then run the install command above. If you bound a key to the widget, change the ID in that binding too.

To uninstall, run `omarchy plugin remove omarchy-sony-wh-1000xm5`. To also delete the saved RFCOMM channel and the log, run `rm -rf ~/.cache/omarchy-sony-headphones`. Removing the plugin does not change any setting on the headphones.

## Settings

Set these in the shell's widget settings or on the widget entry in `~/.config/omarchy/shell.json`.

| Key | Default | Meaning |
|---|---|---|
| `address` | Empty | The headphones' Bluetooth address, for when more than one Sony device is connected |
| `logging` | `errors` | The starting log level: `errors`, `all`, or `off` |
| `sessionPolicy` | `hold` | `hold` keeps the control session. `on-demand` releases it after `idleSeconds` |
| `idleSeconds` | `30` | Idle seconds before an `on-demand` session is released |

The headphones accept one control connection at a time. While the widget holds it, the Sony app on your phone cannot change settings. To hand it to the phone, turn off the control session in the panel or run `bin/sony-headphones release`. To take it back, turn the control session on or run `bin/sony-headphones reclaim`.

## Keybinding

To cycle noise cancelling, ambient sound, and off with a key, add this line to `~/.config/hypr/bindings.lua`:

```lua
o.bind("SUPER", "N", "Cycle noise cancelling", "omarchy-shell omarchy-sony-wh-1000xm5 cycle")
```

The widget also takes `open`, `close`, `toggle`, `mode <name>`, `ambient <0-20>`, `release`, `reclaim`, and `status`.

## Command line

The helper works without the widget. `--json` prints JSON, and `--address` picks a device.

```bash
bin/sony-headphones status                       # everything the headphones report
bin/sony-headphones probe                        # check the connection
bin/sony-headphones cycle                        # noise cancelling, then ambient sound, then off
bin/sony-headphones set nc ambient-sound         # or noise-cancelling, off
bin/sony-headphones set ambient-level 12         # 0 to 20
bin/sony-headphones set focus-on-voice on
bin/sony-headphones set eq bass-boost
bin/sony-headphones set eq-bands "0,2,1,0,-1,3"  # clear bass and 5 bands, -10 to 10
bin/sony-headphones set dsee toggle
bin/sony-headphones set priority sound-quality   # or connection
bin/sony-headphones set codec LDAC               # a codec that PipeWire offers
bin/sony-headphones set speak-to-chat on
bin/sony-headphones set stc-sensitivity auto     # or high, low
bin/sony-headphones set stc-timeout standard     # or short, long, off
bin/sony-headphones set auto-power-off off       # or when-taken-off
bin/sony-headphones set pause-when-taken-off on
bin/sony-headphones set touch-sensor on
bin/sony-headphones set voice-notifications off
bin/sony-headphones power-off
bin/sony-headphones release                      # let a phone take the control session
bin/sony-headphones reclaim                      # take the control session back
bin/sony-headphones logging all                  # or errors, off
bin/sony-headphones watch                        # stream state changes as JSON lines
```

The equalizer presets are `off`, `bright`, `excited`, `mellow`, `relaxed`, `vocal`, `treble-boost`, `bass-boost`, `speech`, `manual`, `custom-1`, and `custom-2`.

The helper accepts a setting only after the headphones read it back. In the state, `pending` lists unconfirmed writes and `refused` gives the reason a write changed nothing. The panel adds `…` to a pending setting and draws a refused one in the urgent colour. The [usage wiki](docs/wiki/usage.md) has the full command and JSON reference.

## How it works

Sony's control protocol runs over an RFCOMM serial channel. The helper reads the channel number from the headphones' SDP record. `bin/sony-headphones watch` holds the connection open and serves a Unix socket, so the widget sees earcup button presses and CLI commands apply without a new connection.

The helper bounds everything the headphones send, never uses the network, and runs `bluetoothctl` and `pactl` from absolute paths with a minimal environment. The [architecture wiki](docs/wiki/architecture.md) covers the wire format, the daemon, and the threat model.

## Development

```bash
make check                                       # tests, lint, and plugin validation
make test                                        # tests only, no headphones needed
SONY_HEADPHONES_DEMO=1 bin/sony-headphones watch # a demo WH-1000XM5 for the widget
SONY_HEADPHONES_TRACE=/tmp/sony.trace bin/sony-headphones probe   # log every frame
make verify MAC=AA:BB:CC:DD:EE:FF                # check the headphones keep each setting
```

`make lint` needs `ruff`, and `make doctor` lists the optional tools you have. Stop the widget before you trace, because only one helper can hold the control channel. `make verify` needs the widget running. For each control, it writes a new value, reconnects, reads the value back, and restores the original. The shell reloads QML on save. After you change `Model.js`, run `omarchy restart shell`. The [agent docs](docs/agents.md) describe the repository layout.

## Credits

Gabriel Aramburu wrote the [original plugin](https://github.com/gabamnml/omarchy-sony-headphones). In it, [Vitor Pacheco](https://github.com/vitorpacheco) added the WH-1000XM5 support, PipeWire codec selection, and connection priority, and [Felix Blume](https://github.com/feelxbloom) added the session-aware daemon and verified writes. This fork removes the other models and changes the widget and panel.

The protocol comes from [Gadgetbridge](https://codeberg.org/Freeyourgadget/Gadgetbridge) (`SonyProtocolImplV2`). The WH-1000XM5 layouts follow [mos9527's SonyHeadphonesClient](https://github.com/mos9527/SonyHeadphonesClient). The framing was checked against [SonyHeadphonesClient](https://github.com/Plutoberth/SonyHeadphonesClient) and [SonyBridge](https://github.com/AmitRajput-Dev/SonyBridge), and the RFCOMM layer against [ohm-app's protocol notes](https://github.com/ohm-app/sony-headphones-bluetooth-documentation). Sony is not involved with this project.

## License

AGPL-3.0-or-later, like the original plugin and Gadgetbridge. See [LICENSE](LICENSE).
