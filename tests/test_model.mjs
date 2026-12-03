// Tests for Model.js, the panel's decisions with no QML engine around them.
//
// Model.js is written for the QML engine, whose only intrusion is the
// `.pragma library` line: stripped, the rest is plain ECMAScript, so it can
// be wrapped in a function and asked for the handful of names under test.
//
// Run with: node tests/test_model.mjs   (or: deno run --allow-read tests/test_model.mjs)

import { readFileSync } from "node:fs"
import { fileURLToPath } from "node:url"
import { dirname, join } from "node:path"
import assert from "node:assert/strict"

const here = dirname(fileURLToPath(import.meta.url))
const source = readFileSync(join(here, "..", "Model.js"), "utf8")
  .replace(/^\.pragma library\s*$/m, "")

const names = [
  "MAX_AMBIENT_LEVEL", "LOG_LEVELS", "rowsFor", "hasRow", "supports",
  "EQ_PRESETS", "AUTO_POWER_OFF", "MODE_LABELS", "codecOptions", "battery", "isLow",
  "stateText", "tooltip", "nextMode", "clampLevel", "sessionLabel",
  "present", "hasState", "SESSION_IDLE_MIN", "SESSION_IDLE_MAX",
  "SESSION_IDLE_DEFAULT", "clampSessionIdle", "settingKeyForRow", "isPending",
  "refusedReason", "refusedSummary", "withClient", "withoutClient", "helperWanted"
]
const Model = new Function(source + `\nreturn { ${names.join(", ")} }`)()

let failures = 0

function test(name, body) {
  try {
    body()
    console.log("ok - " + name)
  } catch (error) {
    failures += 1
    console.error("not ok - " + name)
    console.error(String((error && error.stack) || error).split("\n").map(function(line) {
      return "    " + line
    }).join("\n"))
  }
}

// The WH-1000XM5 set the helper reports (XM5_FEATURES). The touch panel joins
// it once the headphones name their touch-panel slot.
const XM5_FEATURES = [
  "battery", "equalizer", "dsee", "connection-quality", "speak-to-chat",
  "pause-when-taken-off", "voice-notifications", "auto-power-off"
]

// Rows that belonged to other models and must never come back.
const REMOVED_ROWS = ["listening-mode", "bgm-room-size", "playback-source", "stc-focus"]

function xm5(overrides) {
  return Object.assign({
    connected: true,
    protocol: "v2",
    nc_mode: "ambient-sound",
    features: XM5_FEATURES,
    speak_to_chat: true
  }, overrides)
}

test("rowsFor is empty until a device is connected", function() {
  assert.deepEqual(Model.rowsFor(null), [])
  assert.deepEqual(Model.rowsFor(undefined), [])
  assert.deepEqual(Model.rowsFor(xm5({ connected: false })), [])
})

test("rowsFor on a WH-1000XM5", function() {
  assert.deepEqual(Model.rowsFor(xm5()), [
    "mode", "level", "focus", "eq", "dsee", "connection-quality",
    "stc", "stc-sensitivity", "stc-timeout", "pause", "voice", "apo", "session"
  ])
})

test("rowsFor adds the touch row once the panel names its slot", function() {
  const state = xm5({ nc_mode: "noise-cancelling", speak_to_chat: false,
                      features: XM5_FEATURES.concat(["touch-sensor"]) })
  assert.deepEqual(Model.rowsFor(state), [
    "mode", "eq", "dsee", "connection-quality", "stc", "pause", "touch",
    "voice", "apo", "session"
  ])
})

test("rowsFor never offers a removed row", function() {
  const states = [
    xm5(),
    xm5({ nc_mode: "noise-cancelling", speak_to_chat: false }),
    xm5({ features: XM5_FEATURES.concat(["listening-mode", "multipoint", "speak-to-chat-focus"]),
          listening_mode: "background-music",
          devices: [{ address: "AA:BB:CC:DD:EE:01", connected: true, playback: true }] })
  ]
  for (const state of states) {
    const rows = Model.rowsFor(state)
    for (const key of REMOVED_ROWS) assert.ok(!Model.hasRow(rows, key), key + " in " + rows)
  }
})

test("the session row is offered for any connected device", function() {
  // It is a daemon control, not a headphone feature, so it survives an empty
  // feature list; the disconnected list stays empty.
  assert.ok(Model.hasRow(Model.rowsFor(xm5()), "session"))
  assert.ok(Model.hasRow(Model.rowsFor(xm5({ features: [] })), "session"))
  assert.deepEqual(Model.rowsFor(xm5({ connected: false })), [])
})

test("a released session keeps the last state drawable", function() {
  // Release closes the link but the daemon keeps the last reported values, so
  // the panel can still show the device and offer the reclaim flip. A hard
  // disconnect (session "connecting", nothing retained) stays empty.
  const released = xm5({ connected: false, session: "released" })
  assert.ok(Model.hasRow(Model.rowsFor(released), "session"))
  assert.ok(Model.hasState(released))
  assert.deepEqual(Model.rowsFor(xm5({ connected: false, session: "connecting" })), [])
  assert.equal(Model.hasState(xm5({ connected: false, session: "connecting" })), false)
  assert.equal(Model.hasState(null), false)
})

test("present matches a pinned address, case-insensitively, and ignores other connected devices", function() {
  const devices = [
    { address: "AA:BB:CC:DD:EE:01", name: "WH-1000XM5", connected: true },
    { address: "11:22:33:44:55:66", name: "WH-1000XM5", connected: true }
  ]
  assert.equal(Model.present(devices, "aa:bb:cc:dd:ee:01"), true)
  // Both sides fold case: an upper-case pin still matches a lower-case address.
  assert.equal(Model.present([
    { address: "aa:bb:cc:dd:ee:01", name: "WH-1000XM5", connected: true }
  ], "AA:BB:CC:DD:EE:01"), true)
  // Another connected device — even a Sony one — cannot satisfy the pin: with
  // an address pinned the name is ignored.
  assert.equal(Model.present(devices, "99:88:77:66:55:44"), false)
})

test("present matches a connected WH-1000XM5 or Sony name when no address is pinned", function() {
  const name = function(text) {
    return Model.present([{ address: "AA:BB:CC:DD:EE:01", name: text, connected: true }], "")
  }
  assert.equal(name("WH-1000XM5"), true)
  assert.equal(name("wh-1000xm5"), true)
  assert.equal(name("Sony headphones"), true)
  assert.equal(name("WF-1000XM5"), false)
  assert.equal(name("LinkBuds S"), false)
  assert.equal(name("WH-1000XM6"), false)
})

test("present ignores disconnected and non-Sony devices", function() {
  assert.equal(Model.present([{ address: "AA:BB:CC:DD:EE:01", name: "WH-1000XM5", connected: false }], ""), false)
  assert.equal(Model.present([{ address: "AA:BB:CC:DD:EE:01", name: "WH-1000XM5", connected: false }], "aa:bb:cc:dd:ee:01"), false)
  assert.equal(Model.present([{ address: "AA:BB:CC:DD:EE:01", name: "Keyboard", connected: true }], ""), false)
  assert.equal(Model.present([{ address: "AA:BB:CC:DD:EE:01", name: "Sony speaker", connected: false }], ""), false)
})

test("present is false with no devices, and an empty pin falls through to the name rule", function() {
  assert.equal(Model.present([], ""), false)
  assert.equal(Model.present([], "AA:BB:CC:DD:EE:FF"), false)
  assert.equal(Model.present(null, ""), false)
  assert.equal(Model.present(undefined, undefined), false)
  const devices = [{ address: "AA:BB:CC:DD:EE:01", name: "WH-1000XM5", connected: true }]
  assert.equal(Model.present(devices, ""), true)
  assert.equal(Model.present(devices, null), true)
})

test("the rows that depend on state follow it", function() {
  assert.ok(!Model.hasRow(Model.rowsFor(xm5({ speak_to_chat: false })), "stc-sensitivity"))
  assert.ok(!Model.hasRow(Model.rowsFor(xm5({ nc_mode: "noise-cancelling" })), "level"))
  assert.ok(!Model.hasRow(Model.rowsFor(xm5({ nc_mode: "off" })), "level"))
  assert.ok(!Model.hasRow(Model.rowsFor(xm5({ nc_mode: "off" })), "focus"))
  assert.ok(Model.hasRow(Model.rowsFor(xm5({ nc_mode: "ambient-sound" })), "level"))
  assert.ok(Model.hasRow(Model.rowsFor(xm5({ nc_mode: "ambient-sound" })), "focus"))
})

test("hasRow reads a row list", function() {
  assert.equal(Model.hasRow(["mode", "eq"], "mode"), true)
  assert.equal(Model.hasRow(["mode", "eq"], "apo"), false)
  assert.equal(Model.hasRow([], "mode"), false)
  assert.equal(Model.hasRow(null, "mode"), false)
})

test("the mode labels carry no wind mode", function() {
  assert.deepEqual(Object.keys(Model.MODE_LABELS).sort(),
                   ["ambient-sound", "noise-cancelling", "off"])
})

test("a codec row appears only while PipeWire is offering codecs", function() {
  assert.ok(!Model.hasRow(Model.rowsFor(xm5()), "codec"))
  assert.ok(Model.hasRow(Model.rowsFor(xm5({ codecs: ["LDAC", "SBC"] })), "codec"))
  assert.deepEqual(Model.codecOptions(["LDAC", "SBC"]), [
    { value: "LDAC", label: "LDAC" },
    { value: "SBC", label: "SBC" }
  ])
})

test("the equalizer offers the XM5 classic presets", function() {
  const values = function(presets) { return presets.map(function(preset) { return preset.value }) }
  assert.deepEqual(values(Model.EQ_PRESETS), [
    "off", "bright", "excited", "mellow", "relaxed", "vocal", "treble-boost",
    "bass-boost", "speech", "manual"
  ])
})

test("auto power off offers the two values the XM5 accepts", function() {
  const values = function(options) { return options.map(function(option) { return option.value }) }
  assert.deepEqual(values(Model.AUTO_POWER_OFF), ["off", "when-taken-off"])
})

test("supports reads the feature list", function() {
  assert.equal(Model.supports(["dsee", "equalizer"], "equalizer"), true)
  assert.equal(Model.supports(["dsee"], "equalizer"), false)
  assert.equal(Model.supports(null, "dsee"), false)
  assert.equal(Model.supports(undefined, "dsee"), false)
})

test("battery reads the level, or -1 while it is unknown", function() {
  assert.equal(Model.battery(xm5({ battery: 60 })), 60)
  assert.equal(Model.battery(xm5({ battery: null })), -1)
  assert.equal(Model.battery(xm5({ connected: false, battery: 60 })), -1)
  assert.equal(Model.battery(null), -1)
})

test("isLow is at or below the threshold and not charging", function() {
  assert.ok(Model.isLow(xm5({ battery: 20 })))
  assert.ok(!Model.isLow(xm5({ battery: 21 })))
  assert.ok(!Model.isLow(xm5({ battery: 10, charging: true })))
  assert.ok(!Model.isLow(xm5({ battery: null })))
})

test("stateText names the link, the codec and charging", function() {
  assert.equal(Model.stateText(xm5({ codec: "LDAC" }), false), "Connected · LDAC")
  assert.equal(Model.stateText(xm5({ codec: null, charging: true }), false), "Connected · Charging")
  assert.equal(Model.stateText(xm5({ session: "released" }), false), "Released to phone")
  assert.equal(Model.stateText({ connected: false }, true), "Looking for headphones")
  assert.equal(Model.stateText({ connected: false }, false), "Not connected")
})

test("tooltip is the name and the battery", function() {
  assert.equal(Model.tooltip(xm5({ name: "WH-1000XM5", battery: 60 })), "WH-1000XM5 · 60%")
  assert.equal(Model.tooltip(xm5({ name: "WH-1000XM5", battery: null })), "WH-1000XM5")
  assert.equal(Model.tooltip({ connected: false }), "Sony headphones not connected")
})

test("sessionLabel names the control-session state", function() {
  assert.equal(Model.sessionLabel({ session: "held" }), "Session: held")
  assert.equal(Model.sessionLabel({ session: "released" }), "Session: released")
  assert.equal(Model.sessionLabel({ session: "connecting" }), "Session: connecting")
  // A state with no session key falls back to the neutral default the daemon
  // reports for a bare link, matching initial_state().
  assert.equal(Model.sessionLabel({}), "Session: held")
  assert.equal(Model.sessionLabel(null), "Session: held")
  assert.equal(Model.sessionLabel({ session: "nonsense" }), "Session: held")
})

test("nextMode walks the earcup cycle", function() {
  assert.equal(Model.nextMode("noise-cancelling"), "ambient-sound")
  assert.equal(Model.nextMode("ambient-sound"), "off")
  assert.equal(Model.nextMode("off"), "noise-cancelling")
  assert.equal(Model.nextMode("wind-noise-reduction"), "noise-cancelling")
  assert.equal(Model.nextMode(null), "noise-cancelling")
})

test("clampLevel keeps the slider inside its range", function() {
  assert.equal(Model.clampLevel(25), Model.MAX_AMBIENT_LEVEL)
  assert.equal(Model.clampLevel(-1), 0)
  assert.equal(Model.clampLevel(4.6), 5)
  assert.equal(Model.clampLevel(0), 0)
  assert.equal(Model.clampLevel(20), 20)
})

test("clampSessionIdle mirrors the daemon's idle bounds", function() {
  assert.equal(Model.SESSION_IDLE_MIN, 1)
  assert.equal(Model.SESSION_IDLE_MAX, 86400)
  assert.equal(Model.SESSION_IDLE_DEFAULT, 30)
  assert.equal(Model.clampSessionIdle(0), 1)
  assert.equal(Model.clampSessionIdle(200000), 86400)
  assert.equal(Model.clampSessionIdle(45), 45)
  assert.equal(Model.clampSessionIdle(NaN), 30)
  assert.equal(Model.clampSessionIdle("nonsense"), 30)
  assert.equal(Model.clampSessionIdle(1), 1)
  assert.equal(Model.clampSessionIdle(86400), 86400)
})

test("settingKeyForRow translates a UI row to the helper's setting key", function() {
  assert.equal(Model.settingKeyForRow("mode"), "nc")
  assert.equal(Model.settingKeyForRow("level"), "ambient-level")
  assert.equal(Model.settingKeyForRow("focus"), "focus-on-voice")
  assert.equal(Model.settingKeyForRow("stc"), "speak-to-chat")
  assert.equal(Model.settingKeyForRow("pause"), "pause-when-taken-off")
  assert.equal(Model.settingKeyForRow("voice"), "voice-notifications")
  assert.equal(Model.settingKeyForRow("apo"), "auto-power-off")
  // A row whose names already agree, and an unknown row, pass through.
  assert.equal(Model.settingKeyForRow("dsee"), "dsee")
  assert.equal(Model.settingKeyForRow("mystery"), "mystery")
})

test("isPending reads the helper's pending list through the row key", function() {
  assert.equal(Model.isPending({ pending: ["nc"] }, "mode"), true)
  assert.equal(Model.isPending({ pending: ["focus-on-voice"] }, "focus"), true)
  assert.equal(Model.isPending({ pending: ["speak-to-chat"] }, "stc"), true)
  assert.equal(Model.isPending({ pending: ["ambient-level"] }, "level"), true)
  // A different setting's pending does not leak onto this row.
  assert.equal(Model.isPending({ pending: ["nc"] }, "level"), false)
  assert.equal(Model.isPending({ pending: [] }, "mode"), false)
  // A missing pending list from an older helper reads as not pending.
  assert.equal(Model.isPending({}, "mode"), false)
  assert.equal(Model.isPending(null, "mode"), false)
})

test("refusedReason names the reason through the row key", function() {
  const state = { refused: { "nc": "the headphones did not change nc" } }
  assert.equal(Model.refusedReason(state, "mode"), "the headphones did not change nc")
  assert.equal(Model.refusedReason({ refused: { "eq": "no" } }, "eq"), "no")
  // A refusal on another setting does not leak onto this row.
  assert.equal(Model.refusedReason(state, "level"), "")
  assert.equal(Model.refusedReason({ refused: {} }, "mode"), "")
  assert.equal(Model.refusedReason({}, "mode"), "")
  assert.equal(Model.refusedReason(null, "mode"), "")
})

test("refusedSummary joins every refusal into one line", function() {
  assert.equal(Model.refusedSummary({ refused: {} }), "")
  assert.equal(Model.refusedSummary({ refused: { "nc": "no nc" } }), "no nc")
  const summary = Model.refusedSummary({ refused: { "nc": "no nc", "eq": "no eq" } })
  assert.ok(summary.indexOf("no nc") !== -1, summary)
  assert.ok(summary.indexOf("no eq") !== -1, summary)
  assert.equal(Model.refusedSummary({}), "")
  assert.equal(Model.refusedSummary(null), "")
})

// Widgets stand in as plain objects: the list compares them by identity, as
// it compares the QML widget objects.
test("withClient adds a widget once, as a new list", function() {
  const left = { name: "left" }
  const right = { name: "right" }
  const empty = []
  const one = Model.withClient(empty, left)
  assert.deepEqual(one, [left])
  assert.notEqual(one, empty)
  assert.deepEqual(empty, [], "the old list is left alone")
  assert.deepEqual(Model.withClient(one, right), [left, right])
  assert.equal(Model.withClient(one, left), one, "an attached widget keeps the same list")
})

test("withoutClient removes only that widget, as a new list", function() {
  const left = { name: "left" }
  const right = { name: "right" }
  const both = [left, right]
  const rest = Model.withoutClient(both, left)
  assert.deepEqual(rest, [right])
  assert.deepEqual(both, [left, right], "the old list is left alone")
  assert.equal(Model.withoutClient(both, { name: "other" }), both, "an unknown widget keeps the same list")
})

test("a missing client list reads as empty", function() {
  const widget = { name: "only" }
  assert.deepEqual(Model.withClient(null, widget), [widget])
  assert.deepEqual(Model.withClient(undefined, widget), [widget])
  assert.deepEqual(Model.withoutClient(null, widget), [])
  assert.equal(Model.helperWanted(null, "/plugin/bin/sony-headphones"), false)
})

test("helperWanted needs an attached widget and a helper path", function() {
  const widget = { name: "only" }
  assert.equal(Model.helperWanted([widget], "/plugin/bin/sony-headphones"), true)
  assert.equal(Model.helperWanted([], "/plugin/bin/sony-headphones"), false)
  assert.equal(Model.helperWanted([widget], ""), false)
  assert.equal(Model.helperWanted([widget], undefined), false)
})

test("the helper runs while any monitor's widget is attached", function() {
  const path = "/plugin/bin/sony-headphones"
  const left = { name: "left" }
  const right = { name: "right" }
  let clients = []
  clients = Model.withClient(clients, left)
  clients = Model.withClient(clients, right)
  assert.equal(Model.helperWanted(clients, path), true, "both monitors")
  clients = Model.withoutClient(clients, left)
  assert.equal(Model.helperWanted(clients, path), true, "one monitor left")
  clients = Model.withoutClient(clients, right)
  assert.equal(Model.helperWanted(clients, path), false, "no widget left")
})

if (failures > 0) {
  console.error(failures + " test(s) failed")
  process.exit(1)
}
console.log("all model tests passed")
