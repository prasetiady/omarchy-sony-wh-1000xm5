import QtQuick
import Quickshell.Io
import qs.Commons
import qs.Ui
import "Model.js" as Model

// Bar widget for Sony headphones.
//
// The bar shows a headphones glyph, dimmed while nothing is connected, with a
// "name · battery" tooltip. Clicking it opens a panel laid out like the
// Keychron M6 panel: a hero with the battery, then one section per group of
// settings. Every setting goes through the helper in bin/, which holds the
// headset's one control session.
Panel {
  id: root
  moduleName: "gabamnml.sony-headphones"
  ipcTarget: "gabamnml.sony-headphones"
  manageIpc: false

  // Third-party plugins cannot lean on OMARCHY_PATH, which points at the
  // packaged shell; the helper sits next to this file.
  readonly property string helperPath: String(Qt.resolvedUrl("bin/sony-headphones")).replace(/^file:\/\//, "")

  readonly property string pinnedAddress: String(setting("address", ""))
  // The level a fresh daemon starts its log file at.
  readonly property string loggingSetting: {
    var value = String(setting("logging", "errors")).toLowerCase()
    return Model.LOG_LEVELS.indexOf(value) !== -1 ? value : "errors"
  }
  // The daemon's control-session policy and idle delay. A fresh daemon boots
  // from these; Service pushes a runtime change over the socket.
  readonly property string sessionPolicy: {
    var value = String(setting("sessionPolicy", "hold")).toLowerCase()
    return Model.SESSION_POLICIES.indexOf(value) !== -1 ? value : "hold"
  }
  // Clamped to the daemon's bounds so a hand-edited shell.json (0, 200000)
  // cannot forward a value the daemon refuses.
  readonly property int idleSeconds: Model.clampSessionIdle(setting("idleSeconds", Model.SESSION_IDLE_DEFAULT))

  readonly property color foreground: root.bar ? root.bar.foreground : Color.foreground
  readonly property string fontFamily: root.bar ? root.bar.fontFamily : Style.font.family

  // What this model honours, as reported by the helper. Rows for anything else
  // are not drawn: a control that silently does nothing is worse than one that
  // is not offered.
  readonly property var features: sony.state.features || []
  readonly property var rows: Model.rowsFor(sony.state)
  readonly property int battery: Model.battery(sony.state)
  readonly property bool lowBattery: Model.isLow(sony.state)

  function supports(feature) { return Model.supports(root.features, feature) }
  function hasRow(key) { return Model.hasRow(root.rows, key) }

  Service {
    id: sony
    helperPath: root.helperPath
    address: root.pinnedAddress
    logging: root.loggingSetting
    sessionPolicy: root.sessionPolicy
    idleSeconds: root.idleSeconds
  }

  // A greyed row is a no-op: no write leaves for the helper.
  function activateRow(key) {
    if (!Model.availabilityFor(sony.state, key).available) return
    if (key === "focus") sony.toggle("focus-on-voice", "focus_on_voice")
    else if (key === "dsee") sony.toggle("dsee", "dsee")
    else if (key === "stc") sony.toggle("speak-to-chat", "speak_to_chat")
    else if (key === "stc-focus") sony.toggle("stc-focus-on-voice", "stc_focus_on_voice")
    else if (key === "pause") sony.toggle("pause-when-taken-off", "pause_when_taken_off")
    else if (key === "touch") sony.toggle("touch-sensor", "touch_sensor")
    else if (key === "voice") sony.toggle("voice-notifications", "voice_notifications")
    // Releasing hands the one control session to a phone; reclaiming takes it
    // back. A connecting session is mid-hand-off, so activation is a no-op.
    else if (key === "session") {
      if (sony.session === "released") sony.reclaim()
      else if (sony.session === "held") sony.release()
    }
  }

  function modeOptions() {
    var options = [
      { value: "noise-cancelling", label: "NC" },
      { value: "ambient-sound", label: "Ambient" },
      { value: "off", label: "Off" }
    ]
    if (sony.supportsWind) options.splice(1, 0, { value: "wind-noise-reduction", label: "Wind" })
    return options
  }

  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  // The watch subscription carries the current state on subscribe and every
  // change after it, so opening the panel is not a resync point.
  onOpenedChanged: if (opened) {
    flick.contentY = 0
    Qt.callLater(function() { keyCatcher.forceActiveFocus() })
  }

  IpcHandler {
    target: root.ipcTarget
    function open(): void { root.open() }
    function close(): void { root.close() }
    function show(): void { root.open() }
    function hide(): void { root.close() }
    function toggle(): void { root.toggle() }
    function cycle(): string { sony.cycleMode(); return sony.mode }
    function mode(value: string): string { sony.setMode(value); return value }
    function ambient(level: string): string { sony.setAmbientLevel(parseInt(level, 10)); return level }
    function release(): string { sony.release(); return sony.session }
    function reclaim(): string { sony.reclaim(); return sony.session }
    function status(): string { return JSON.stringify(sony.state) }
  }

  BarIconButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: Model.ICON_HEADPHONES
    tooltipText: Model.tooltip(sony.state)
    active: root.lowBattery
    foreground: sony.showing ? root.barForeground : Qt.darker(root.barForeground, 1.6)
    onPressed: function(b) { root.toggle() }
  }

  KeyboardPanel {
    id: panel
    anchorItem: button
    owner: root
    bar: root.bar
    open: root.opened
    focusTarget: keyCatcher
    contentWidth: panel.fittedContentWidth(Style.space(400))
    contentHeight: panel.fittedContentHeight(column.implicitHeight)

    PanelKeyCatcher {
      id: keyCatcher
      anchors.fill: parent
      onCloseRequested: root.close()
      onTabRequested: function(direction) { root.switchPanel(direction) }

      Flickable {
        id: flick
        anchors.fill: parent
        contentHeight: column.implicitHeight
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        interactive: contentHeight > height

        Column {
          id: column
          anchors.left: parent.left
          anchors.right: parent.right
          anchors.top: parent.top
          spacing: Style.space(14)

          // ---------- Hero: icon · name/state · battery ----------
          Item {
            width: parent.width
            implicitHeight: Math.max(heroIcon.implicitHeight, heroLabels.implicitHeight, heroPercent.implicitHeight)

            Text {
              id: heroIcon
              textFormat: Text.PlainText
              text: Model.ICON_HEADPHONES
              color: root.lowBattery ? Color.urgent : root.foreground
              opacity: sony.showing ? 1 : 0.5
              font.family: root.fontFamily
              font.pixelSize: Style.font.display
              anchors.left: parent.left
              anchors.verticalCenter: parent.verticalCenter
              Behavior on color { ColorAnimation { duration: Style.duration(200) } }
            }

            Column {
              id: heroLabels
              anchors.left: heroIcon.right
              anchors.leftMargin: Style.space(14)
              anchors.right: heroPercent.left
              anchors.rightMargin: Style.space(10)
              anchors.verticalCenter: parent.verticalCenter
              spacing: Style.space(2)

              Text {
                textFormat: Text.PlainText
                text: Model.deviceLabel(sony.state)
                color: root.foreground
                font.family: root.fontFamily
                font.pixelSize: Style.font.title
                font.bold: true
                elide: Text.ElideRight
                width: parent.width
              }

              Text {
                textFormat: Text.PlainText
                text: Model.stateText(sony.state, sony.starting).toUpperCase()
                color: Qt.darker(root.foreground, 1.4)
                font.family: root.fontFamily
                font.pixelSize: Style.font.caption
                font.bold: true
                font.letterSpacing: 1.2
                elide: Text.ElideRight
                width: parent.width
              }
            }

            Text {
              id: heroPercent
              textFormat: Text.PlainText
              text: root.battery >= 0 ? root.battery + "%" : "—"
              color: root.lowBattery ? Color.urgent : root.foreground
              font.family: root.fontFamily
              font.pixelSize: Style.font.displayLarge
              font.bold: true
              anchors.right: parent.right
              anchors.verticalCenter: parent.verticalCenter
              Behavior on color { ColorAnimation { duration: Style.duration(200) } }
            }
          }

          // ---------- Battery bar ----------
          Item {
            width: parent.width
            implicitHeight: Style.space(8)

            Rectangle {
              id: barTrack
              anchors.fill: parent
              radius: height / 2
              color: Qt.rgba(root.foreground.r, root.foreground.g, root.foreground.b, 0.12)
            }

            Rectangle {
              anchors.left: barTrack.left
              anchors.verticalCenter: barTrack.verticalCenter
              height: barTrack.height
              radius: barTrack.radius
              color: root.lowBattery ? Color.urgent : root.foreground
              width: root.battery >= 0 ? Math.max(barTrack.height, barTrack.width * root.battery / 100) : 0
              Behavior on width { NumberAnimation { duration: Style.duration(280); easing.type: Easing.OutCubic } }
              Behavior on color { ColorAnimation { duration: Style.duration(200) } }
            }
          }

          // Why nothing is connected, or a write the headphones refused.
          Caption {
            visible: text !== ""
            text: !sony.showing
              ? (sony.lastError !== "" && !sony.starting ? sony.lastError : "Connect your Sony headphones over Bluetooth to control them here.")
              : [sony.lastError, Model.refusedSummary(sony.state)].filter(function(part) { return part !== "" }).join("\n")
            color: sony.showing ? Color.urgent : root.foreground
          }

          // ---------- Noise control ----------
          PanelSeparator { foreground: root.foreground; visible: sony.showing }

          Column {
            width: parent.width
            spacing: Style.space(8)
            visible: sony.showing

            Item {
              width: parent.width
              implicitHeight: noiseHeader.implicitHeight

              PanelSectionHeader {
                id: noiseHeader
                textFormat: Text.PlainText
                text: "NOISE CONTROL"
                foreground: root.foreground
                fontFamily: root.fontFamily
              }

              Text {
                anchors.right: parent.right
                anchors.verticalCenter: noiseHeader.verticalCenter
                textFormat: Text.PlainText
                text: Model.modeLabel(sony.mode)
                color: root.foreground
                font.family: root.fontFamily
                font.pixelSize: Style.font.bodySmall
              }
            }

            ButtonGroup {
              width: parent.width
              options: root.modeOptions()
              value: sony.mode
              foreground: root.foreground
              background: root.bar ? root.bar.background : Color.background
              fontFamily: root.fontFamily
              focusable: false
              onChanged: function(value) { sony.setMode(value) }
            }

            Column {
              width: parent.width
              spacing: Style.space(6)
              topPadding: Style.space(6)
              visible: root.hasRow("level")

              Item {
                width: parent.width
                implicitHeight: levelLabel.implicitHeight

                Text {
                  id: levelLabel
                  textFormat: Text.PlainText
                  text: "Ambient sound level"
                  color: root.foreground
                  font.family: root.fontFamily
                  font.pixelSize: Style.font.bodySmall
                }

                Text {
                  anchors.right: parent.right
                  textFormat: Text.PlainText
                  text: (levelSlider.dragging ? Math.round(levelSlider.liveValue) : sony.ambientLevel) + "/" + Model.MAX_AMBIENT_LEVEL
                  color: root.foreground
                  font.family: root.fontFamily
                  font.pixelSize: Style.font.bodySmall
                }
              }

              PanelSlider {
                id: levelSlider
                width: parent.width
                bar: root.bar
                minimum: 0
                maximum: Model.MAX_AMBIENT_LEVEL
                step: 1
                integer: true
                value: sony.ambientLevel
                onMoved: function(v) { sony.setAmbientLevel(v) }
              }
            }

            SettingToggle {
              rowKey: "focus"
              label: "Focus on Voice"
              description: "Lets voices through and filters the rest of the ambient sound."
              checked: sony.focusOnVoice
            }
          }

          // ---------- Sound ----------
          PanelSeparator { foreground: root.foreground; visible: soundSection.visible }

          Column {
            id: soundSection
            width: parent.width
            spacing: Style.space(8)
            visible: sony.showing && (root.hasRow("eq") || root.hasRow("listening-mode") || root.hasRow("dsee")
              || root.hasRow("connection-quality") || root.hasRow("codec"))

            PanelSectionHeader {
              textFormat: Text.PlainText
              text: "SOUND"
              foreground: root.foreground
              fontFamily: root.fontFamily
            }

            SettingDropdown {
              rowKey: "eq"
              label: "Equalizer"
              options: Model.eqPresets(sony.state.protocol, sony.state.eq_subtype)
              current: String(sony.state.eq_preset || "off")
              onPicked: function(v) { sony.choose("eq", "eq_preset", v) }
            }

            SettingDropdown {
              rowKey: "listening-mode"
              label: "Listening mode"
              options: Model.LISTENING_MODE
              current: String(sony.state.listening_mode || "standard")
              onPicked: function(v) { sony.choose("listening-mode", "listening_mode", v) }
            }

            SettingDropdown {
              rowKey: "bgm-room-size"
              label: "Room"
              options: Model.BGM_ROOM_SIZE
              current: String(sony.state.bgm_room_size || "living-room")
              onPicked: function(v) { sony.choose("bgm-room-size", "bgm_room_size", v) }
            }

            SettingDropdown {
              rowKey: "connection-quality"
              label: "Bluetooth connection"
              options: Model.CONNECTION_QUALITY
              current: String(sony.state.connection_quality || "sound-quality")
              onPicked: function(v) { sony.choose("connection-quality", "connection_quality", v) }
            }

            SettingDropdown {
              rowKey: "codec"
              label: "Codec"
              options: Model.codecOptions(sony.state.codecs)
              current: String(sony.state.a2dp_codec || "")
              onPicked: function(v) { sony.choose("codec", "a2dp_codec", v) }
            }

            SettingToggle {
              rowKey: "dsee"
              label: "DSEE Extreme"
              description: "Upscales compressed audio."
              checked: !!sony.state.dsee
            }
          }

          // ---------- Speak-to-Chat ----------
          PanelSeparator { foreground: root.foreground; visible: chatSection.visible }

          Column {
            id: chatSection
            width: parent.width
            spacing: Style.space(8)
            visible: sony.showing && root.hasRow("stc")

            PanelSectionHeader {
              textFormat: Text.PlainText
              text: "SPEAK-TO-CHAT"
              foreground: root.foreground
              fontFamily: root.fontFamily
            }

            SettingToggle {
              rowKey: "stc"
              label: "Speak-to-Chat"
              description: "Pauses playback when you start to talk."
              checked: !!sony.state.speak_to_chat
            }

            SettingDropdown {
              rowKey: "stc-sensitivity"
              label: "Sensitivity"
              options: Model.STC_SENSITIVITY
              current: String(sony.state.stc_sensitivity || "auto")
              onPicked: function(v) { sony.choose("stc-sensitivity", "stc_sensitivity", v) }
            }

            SettingDropdown {
              rowKey: "stc-timeout"
              label: "Resume after"
              options: Model.STC_TIMEOUT
              current: String(sony.state.stc_timeout || "standard")
              onPicked: function(v) { sony.choose("stc-timeout", "stc_timeout", v) }
            }

            SettingToggle {
              rowKey: "stc-focus"
              label: "Voice focus while chatting"
              description: "Lets voices through while Speak-to-Chat holds playback."
              checked: !!sony.state.stc_focus_on_voice
            }
          }

          // ---------- Headphones ----------
          PanelSeparator { foreground: root.foreground; visible: sony.showing }

          Column {
            width: parent.width
            spacing: Style.space(8)
            visible: sony.showing

            PanelSectionHeader {
              textFormat: Text.PlainText
              text: "HEADPHONES"
              foreground: root.foreground
              fontFamily: root.fontFamily
            }

            SettingDropdown {
              rowKey: "apo"
              label: "Auto power off"
              options: Model.autoPowerOffOptions(root.features)
              current: String(sony.state.auto_power_off || "off")
              onPicked: function(v) { sony.choose("auto-power-off", "auto_power_off", v) }
            }

            SettingToggle {
              rowKey: "pause"
              label: "Pause when taken off"
              description: "Stops playback when the headphones leave your head."
              checked: !!sony.state.pause_when_taken_off
            }

            SettingToggle {
              rowKey: "touch"
              label: "Touch controls"
              description: "The earcup touch panel for play, volume, and calls."
              checked: !!sony.state.touch_sensor
            }

            SettingToggle {
              rowKey: "voice"
              label: "Voice guidance"
              description: "Spoken status announcements from the headphones."
              checked: !!sony.state.voice_notifications
            }

            // The one control session a Sony headset allows: held by this
            // widget, or handed to a phone until it is reclaimed.
            SettingToggle {
              rowKey: "session"
              label: Model.sessionLabel(sony.state)
              description: sony.session === "released"
                ? "Released to a phone. Turn on to take the controls back."
                : "Held by this computer. Turn off to let the Sony app on a phone connect."
              checked: sony.session === "held"
            }
          }

          // ---------- Multipoint ----------
          PanelSeparator { foreground: root.foreground; visible: multipointSection.visible }

          Column {
            id: multipointSection
            width: parent.width
            spacing: Style.space(8)
            visible: sony.showing && root.hasRow("playback-source")

            PanelSectionHeader {
              textFormat: Text.PlainText
              text: "MULTIPOINT"
              foreground: root.foreground
              fontFamily: root.fontFamily
            }

            SettingDropdown {
              rowKey: "playback-source"
              label: "Playback source"
              options: Model.deviceOptions(sony.state)
              current: String(Model.playbackSource(sony.state))
              onPicked: function(v) { sony.choosePlaybackSource(v) }
            }
          }

          Caption {
            visible: sony.showing && !!sony.state.firmware
            text: "Firmware " + sony.state.firmware
          }
        }
      }
    }
  }

  // -- row components ------------------------------------------------------

  // A small dimmed line, like the notes in the Keychron panel.
  component Caption: Text {
    width: column.width
    textFormat: Text.PlainText
    color: root.foreground
    opacity: 0.6
    font.family: root.fontFamily
    font.pixelSize: Style.font.caption
    wrapMode: Text.WordWrap
  }

  // A toggle card. A row the model lacks is hidden; a row that another
  // setting blocks is dimmed, ignores clicks, and names the reason in a
  // tooltip. A write in flight adds " …" to the label, and a refused one
  // turns the card the urgent colour.
  component SettingToggle: Item {
    id: toggleRow
    property string rowKey: ""
    property string label: ""
    property string description: ""
    property bool checked: false
    readonly property var availability: Model.availabilityFor(sony.state, rowKey)
    readonly property bool available: availability.available

    visible: root.hasRow(rowKey)
    width: column.width
    implicitHeight: toggle.implicitHeight

    MouseArea {
      id: toggleMouse
      anchors.fill: parent
      hoverEnabled: true
      acceptedButtons: Qt.NoButton
    }

    PanelToolTip {
      visible: toggleMouse.containsMouse && !toggleRow.available
      text: toggleRow.availability.reason
      fontFamily: root.fontFamily
    }

    Toggle {
      id: toggle
      width: parent.width
      label: toggleRow.label + (Model.isPending(sony.state, toggleRow.rowKey) ? " …" : "")
      description: toggleRow.description
      checked: toggleRow.checked
      foreground: Model.refusedReason(sony.state, toggleRow.rowKey) !== "" ? Color.urgent : root.foreground
      fontFamily: root.fontFamily
      enabled: toggleRow.available
      opacity: toggleRow.available ? 1.0 : 0.5
      onClicked: {
        if (!toggleRow.available) return
        root.activateRow(toggleRow.rowKey)
      }
    }
  }

  // A labelled full-width dropdown, with the same availability, pending, and
  // refused handling as SettingToggle.
  component SettingDropdown: Item {
    id: dropdownRow
    property string rowKey: ""
    property string label: ""
    property var options: []
    property string current: ""
    signal picked(string value)
    readonly property var availability: Model.availabilityFor(sony.state, rowKey)
    readonly property bool available: availability.available

    visible: root.hasRow(rowKey)
    width: column.width
    implicitHeight: dropdown.implicitHeight

    MouseArea {
      id: dropdownMouse
      anchors.fill: parent
      hoverEnabled: true
      acceptedButtons: Qt.NoButton
    }

    PanelToolTip {
      visible: dropdownMouse.containsMouse && !dropdownRow.available
      text: dropdownRow.availability.reason
      fontFamily: root.fontFamily
    }

    Dropdown {
      id: dropdown
      width: parent.width
      label: dropdownRow.label + (Model.isPending(sony.state, dropdownRow.rowKey) ? " …" : "")
      options: dropdownRow.options
      value: dropdownRow.current
      foreground: Model.refusedReason(sony.state, dropdownRow.rowKey) !== "" ? Color.urgent : root.foreground
      fontFamily: root.fontFamily
      enabled: dropdownRow.available
      opacity: dropdownRow.available ? 1.0 : 0.5
      onChanged: function(v) {
        if (!dropdownRow.available) return
        if (v !== dropdownRow.current) dropdownRow.picked(v)
        // Dropdown assigns `value` on a pick, which drops this binding.
        value = Qt.binding(function() { return dropdownRow.current })
      }
    }
  }
}
