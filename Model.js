// Pure helpers for the Sony headphones widget: no QML objects, no side
// effects, so they can be reasoned about (and read) on their own.
.pragma library

var MAX_AMBIENT_LEVEL = 20

var MODE_LABELS = {
  "noise-cancelling": "Noise cancelling",
  "ambient-sound": "Ambient sound",
  "off": "Off"
}

// Nerd Font glyph (md-headphones) for the bar and the panel hero.
var ICON_HEADPHONES = "󰋋"

// At or below this battery level, while not charging, the bar and the hero
// turn the theme's urgent colour.
var LOW_BATTERY = 20

var EQ_PRESETS = [
  { value: "off", label: "Off" },
  { value: "bright", label: "Bright" },
  { value: "excited", label: "Excited" },
  { value: "mellow", label: "Mellow" },
  { value: "relaxed", label: "Relaxed" },
  { value: "vocal", label: "Vocal" },
  { value: "treble-boost", label: "Treble boost" },
  { value: "bass-boost", label: "Bass boost" },
  { value: "speech", label: "Speech" },
  { value: "manual", label: "Manual" }
]

// The codecs PipeWire can switch to right now, as dropdown options. They come
// from the helper best first; nothing is listed that is not on offer.
function codecOptions(codecs) {
  var options = []
  for (var i = 0; i < (codecs || []).length; i++) options.push({ value: codecs[i], label: codecs[i] })
  return options
}

// The WH-1000XM5 accepts only these two values.
var AUTO_POWER_OFF = [
  { value: "off", label: "Never" },
  { value: "when-taken-off", label: "When taken off" }
]

var STC_SENSITIVITY = [
  { value: "auto", label: "Auto" },
  { value: "high", label: "High" },
  { value: "low", label: "Low" }
]

var STC_TIMEOUT = [
  { value: "short", label: "Short" },
  { value: "standard", label: "Standard" },
  { value: "long", label: "Long" },
  { value: "off", label: "Until I stop" }
]

// Trade bitrate for a stronger link, or the other way around.
var CONNECTION_QUALITY = [
  { value: "sound-quality", label: "Sound quality (LDAC)" },
  { value: "stable", label: "Stable connection" }
]

function supports(features, feature) {
  return !!features && features.indexOf(feature) !== -1
}

// The Bluetooth names that count as the headset when no address is pinned.
// BlueZ reports names lower case, but the rule lowercases anyway so it does not
// depend on that.
function looksLikeSony(name) {
  var text = String(name || "").toLowerCase()
  return text.indexOf("sony") !== -1 || text.indexOf("wh-1000xm5") !== -1
}

// The presence rule behind the widget's `present`: is the headset on the link
// right now? `devices` is a plain list of { address, name, connected }, already
// flattened from Quickshell's Bluetooth service by Service.qml. With a pinned
// `pinnedAddress` the name is ignored and only that exact MAC counts, compared
// case-insensitively (BlueZ reports lower case). With no address pinned the name
// is the only signal, so a connected device named like a WH-1000XM5, or any name
// mentioning "Sony", counts. A missed match only means the helper's own
// reconnect and poll decide instead.
function present(devices, pinnedAddress) {
  var pinned = String(pinnedAddress || "").toLowerCase()
  var list = devices || []
  for (var i = 0; i < list.length; i++) {
    var device = list[i]
    if (!device || !device.connected) continue
    if (pinned !== "") {
      if (String(device.address || "").toLowerCase() === pinned) return true
    } else if (looksLikeSony(device.name)) {
      return true
    }
  }
  return false
}

// The daemon keeps the last reported values in state while it deliberately
// releases the control session, so a released device is still worth drawing;
// a hard disconnect (session "connecting", nothing retained) is not.
function hasState(state) {
  return !!state && (!!state.connected || state.session === "released")
}

// The rows the panel draws, in order. A row exists only while the model
// honours it and the current state makes it meaningful, so the panel binds
// visibility to this list instead of repeating the conditions row by row.
function rowsFor(state) {
  if (!hasState(state)) return []
  var features = state.features || []
  var mode = state.nc_mode || "off"
  var rows = ["mode"]
  // The XM5 ignores the ambient level and Focus on Voice unless ambient sound
  // is on (checked on firmware 2.5.1), so the rows show only in that mode.
  if (mode === "ambient-sound") rows.push("level", "focus")
  if (supports(features, "equalizer")) rows.push("eq")
  if (supports(features, "dsee")) rows.push("dsee")
  if (supports(features, "connection-quality")) rows.push("connection-quality")
  // The codec is PipeWire's, not a headphone feature, so it follows the card
  // rather than the model table. No card, no row.
  if ((state.codecs || []).length > 0) rows.push("codec")
  if (supports(features, "speak-to-chat")) {
    rows.push("stc")
    if (state.speak_to_chat) rows.push("stc-sensitivity", "stc-timeout")
  }
  if (supports(features, "pause-when-taken-off")) rows.push("pause")
  if (supports(features, "touch-sensor")) rows.push("touch")
  if (supports(features, "voice-notifications")) rows.push("voice")
  if (supports(features, "auto-power-off")) rows.push("apo")
  // The control session belongs to the daemon, not the headphones, so its row
  // is offered for every connected device whatever features it reports.
  rows.push("session")
  return rows
}

function hasRow(rows, key) {
  return !!rows && rows.indexOf(key) !== -1
}

function modeLabel(mode) {
  return MODE_LABELS[mode] || "Unknown"
}

// The cycle the earcup button walks, so clicking the widget and tapping the
// headphones land in the same place.
function nextMode(mode) {
  var order = ["noise-cancelling", "ambient-sound", "off"]
  var index = order.indexOf(mode)
  return index === -1 ? order[0] : order[(index + 1) % order.length]
}

function clampLevel(level) {
  return Math.max(0, Math.min(MAX_AMBIENT_LEVEL, Math.round(level)))
}

// The helper's log file: nothing, only rejected commands, or everything it
// does. The `logging` setting picks the level a fresh daemon starts with.
var LOG_LEVELS = ["off", "errors", "all"]

// Whether the daemon currently holds the headset's one control session. The
// daemon stamps the live value on every state line; a missing key falls back to
// the neutral "held" a bare link reports (see initial_state in the helper).
var SESSION_LABELS = {
  "held": "Session: held",
  "released": "Session: released",
  "connecting": "Session: connecting"
}

// The policies the daemon accepts, mirrored from the helper so a hand-edited
// shell.json cannot hand it anything else.
var SESSION_POLICIES = ["hold", "on-demand"]

// The idle-delay bounds the daemon accepts, mirrored from the helper
// (SESSION_IDLE_MIN/MAX/DEFAULT): a hand-edited 0 or 200000 would otherwise
// reach the daemon and be refused as an illegal runtime command.
var SESSION_IDLE_MIN = 1
var SESSION_IDLE_MAX = 24 * 60 * 60
var SESSION_IDLE_DEFAULT = 30

function clampSessionIdle(value) {
  var seconds = parseInt(value, 10)
  if (isNaN(seconds)) return SESSION_IDLE_DEFAULT
  return Math.max(SESSION_IDLE_MIN, Math.min(SESSION_IDLE_MAX, seconds))
}

function sessionLabel(state) {
  var session = state && state.session
  return SESSION_LABELS[session] || SESSION_LABELS.held
}

// The battery level as an integer, or -1 while it is unknown.
function battery(state) {
  if (!hasState(state)) return -1
  var level = Number(state.battery)
  return state.battery === null || state.battery === undefined || !isFinite(level) ? -1 : Math.round(level)
}

function isLow(state) {
  var level = battery(state)
  return level >= 0 && level <= LOW_BATTERY && !state.charging
}

function deviceLabel(state) {
  if (!state) return "Sony headphones"
  return state.name || state.address || "Sony headphones"
}

// The caption under the device name in the panel hero.
function stateText(state, starting) {
  if (!hasState(state)) return starting ? "Looking for headphones" : "Not connected"
  if (state.session === "released") return "Released to phone"
  var parts = ["Connected"]
  if (state.codec) parts.push(String(state.codec))
  if (state.charging) parts.push("Charging")
  return parts.join(" · ")
}

// "WH-1000XM5 · 60%", the same shape as the other device tooltips in the bar.
function tooltip(state) {
  if (!hasState(state)) return state && state.error ? state.error : "Sony headphones not connected"
  var level = battery(state)
  return deviceLabel(state) + (level >= 0 ? " · " + level + "%" : "")
}

function optionLabel(options, value) {
  for (var i = 0; i < options.length; i++) {
    if (options[i].value === value) return options[i].label
  }
  return value || ""
}

// -- availability -----------------------------------------------------------

// One rule per blocked-by-another-setting row: which row it gates, the reason
// the tooltip shows, and the predicate on the state, for example
// { row: "eq", reason: "...", blocked: function(state) { ... } }. No WH-1000XM5
// row is blocked by another setting today, so the list is empty. More rules
// are data, not code: add a line here, not a branch in availabilityFor.
var AVAILABILITY_RULES = []

// Whether the row is usable right now. A missing capability stays hidden via
// rowsFor; this is only for a row that exists but is blocked by another
// setting: shown, its control greyed, the reason in a tooltip. Anything with
// no rule is available.
function availabilityFor(state, rowKey) {
  for (var i = 0; i < AVAILABILITY_RULES.length; i++) {
    var rule = AVAILABILITY_RULES[i]
    if (rule.row === rowKey && rule.blocked(state))
      return { available: false, reason: rule.reason }
  }
  return { available: true, reason: "" }
}

// -- write-then-verify ------------------------------------------------------

// A row is a UI name ("focus", "stc") while the helper keys pending/refused by
// the setting it was asked to change ("focus-on-voice", "speak-to-chat"), so a
// row translates before it reads either map. A few names match already.
var ROW_SETTING_KEYS = {
  "mode": "nc",
  "level": "ambient-level",
  "focus": "focus-on-voice",
  "eq": "eq",
  "dsee": "dsee",
  "connection-quality": "connection-quality",
  "codec": "codec",
  "stc": "speak-to-chat",
  "stc-sensitivity": "stc-sensitivity",
  "stc-timeout": "stc-timeout",
  "pause": "pause-when-taken-off",
  "touch": "touch-sensor",
  "voice": "voice-notifications",
  "apo": "auto-power-off"
}

function settingKeyForRow(rowKey) {
  return ROW_SETTING_KEYS[rowKey] || rowKey
}

// True while the helper has written the setting behind `rowKey` but the
// device's own read-back has not moved yet. A missing pending list reads as
// empty, so older helpers stay drawable.
function isPending(state, rowKey) {
  var pending = state && state.pending
  return !!pending && pending.indexOf(settingKeyForRow(rowKey)) !== -1
}

// The reason the headphones refused the setting behind `rowKey`, or "" when it
// was accepted. A missing refused map reads as empty.
function refusedReason(state, rowKey) {
  var refused = state && state.refused
  var reason = refused ? refused[settingKeyForRow(rowKey)] : ""
  return reason ? String(reason) : ""
}

// Every refusal on the current state, one reason per sentence, for the panel's
// quiet refusal line. Empty when nothing has been refused.
function refusedSummary(state) {
  var refused = (state && state.refused) || {}
  var parts = []
  for (var name in refused) {
    if (refused[name]) parts.push(String(refused[name]))
  }
  return parts.join("; ")
}
