import QtQuick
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
  moduleName: "prasetiady.omarchy-sony-wh-1000xm5"
  // No ipcTarget: the plugin's shared Service serves its IPC target, once for
  // every monitor.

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
  readonly property var features: root.sony.state.features || []
  readonly property var rows: Model.rowsFor(root.sony.state)
  readonly property int battery: Model.battery(root.sony.state)
  readonly property bool lowBattery: Model.isLow(root.sony.state)

  function supports(feature) { return Model.supports(root.features, feature) }
  function hasRow(key) { return Model.hasRow(root.rows, key) }

  // The plugin's one Service, which the shell builds from the manifest's
  // service entry point. Each monitor's bar builds its own copy of this widget,
  // and all of them attach to the same Service, so the helper runs once. The
  // bar hands the widget its `bar` after creating it, so this is null until
  // then. It stays null on a bar that offers no service lookup, and it turns
  // null when a reload or a disable takes the Service away.
  readonly property Service sharedService: root.bar && root.bar.shell
    && typeof root.bar.shell.serviceFor === "function"
    ? root.bar.shell.serviceFor(root.moduleName) : null

  // What the widget reads while it has no shared Service: a Service that
  // nothing attaches to. It runs no helper, ignores every action, and reports
  // the headphones as disconnected.
  Service { id: detachedSony }
  readonly property var sony: root.sharedService || detachedSony

  readonly property var serviceConfig: ({
    helperPath: root.helperPath,
    address: root.pinnedAddress,
    logging: root.loggingSetting,
    sessionPolicy: root.sessionPolicy,
    idleSeconds: root.idleSeconds
  })

  // The shared Service this widget is attached to. Attachment follows
  // `sharedService`: the widget detaches from the old one and attaches to the
  // new one whenever it changes.
  property Service attachedService: null

  function attachService() {
    if (root.attachedService === root.sharedService) return
    if (root.attachedService) root.attachedService.detach(root)
    root.attachedService = root.sharedService
    if (root.attachedService) root.attachedService.attach(root, root.serviceConfig)
  }

  onSharedServiceChanged: root.attachService()
  onServiceConfigChanged: if (root.attachedService) root.attachedService.configure(root.serviceConfig)
  // A change handler does not run for a binding's first value.
  Component.onCompleted: root.attachService()
  Component.onDestruction: if (root.attachedService) root.attachedService.detach(root)

  function activateRow(key) {
    if (key === "focus") root.sony.toggle("focus-on-voice", "focus_on_voice")
    else if (key === "dsee") root.sony.toggle("dsee", "dsee")
    else if (key === "stc") root.sony.toggle("speak-to-chat", "speak_to_chat")
    else if (key === "pause") root.sony.toggle("pause-when-taken-off", "pause_when_taken_off")
    else if (key === "touch") root.sony.toggle("touch-sensor", "touch_sensor")
    else if (key === "voice") root.sony.toggle("voice-notifications", "voice_notifications")
    // Releasing hands the one control session to a phone; reclaiming takes it
    // back. A connecting session is mid-hand-off, so activation is a no-op.
    else if (key === "session") {
      if (root.sony.session === "released") root.sony.reclaim()
      else if (root.sony.session === "held") root.sony.release()
    }
  }

  function modeOptions() {
    return [
      { value: "noise-cancelling", label: "NC" },
      { value: "ambient-sound", label: "Ambient" },
      { value: "off", label: "Off" }
    ]
  }

  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  // The watch subscription carries the current state on subscribe and every
  // change after it, so opening the panel is not a resync point.
  onOpenedChanged: if (opened) {
    flick.contentY = 0
    Qt.callLater(function() { keyCatcher.forceActiveFocus() })
  }

  BarIconButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: Model.ICON_HEADPHONES
    tooltipText: Model.tooltip(root.sony.state)
    active: root.lowBattery
    foreground: root.sony.showing ? root.barForeground : Qt.darker(root.barForeground, 1.6)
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
              opacity: root.sony.showing ? 1 : 0.5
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
                text: Model.deviceLabel(root.sony.state)
                color: root.foreground
                font.family: root.fontFamily
                font.pixelSize: Style.font.title
                font.bold: true
                elide: Text.ElideRight
                width: parent.width
              }

              Text {
                textFormat: Text.PlainText
                text: Model.stateText(root.sony.state, root.sony.starting).toUpperCase()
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
            text: !root.sony.showing
              ? (root.sony.lastError !== "" && !root.sony.starting ? root.sony.lastError : "Connect your Sony headphones over Bluetooth to control them here.")
              : [root.sony.lastError, Model.refusedSummary(root.sony.state)].filter(function(part) { return part !== "" }).join("\n")
            color: root.sony.showing ? Color.urgent : root.foreground
          }

          // ---------- Noise control ----------
          PanelSeparator { foreground: root.foreground; visible: root.sony.showing }

          Column {
            width: parent.width
            spacing: Style.space(8)
            visible: root.sony.showing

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
                text: Model.modeLabel(root.sony.mode)
                color: root.foreground
                font.family: root.fontFamily
                font.pixelSize: Style.font.bodySmall
              }
            }

            ButtonGroup {
              width: parent.width
              options: root.modeOptions()
              value: root.sony.mode
              foreground: root.foreground
              background: root.bar ? root.bar.background : Color.background
              fontFamily: root.fontFamily
              focusable: false
              onChanged: function(value) { root.sony.setMode(value) }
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
                  text: (levelSlider.dragging ? Math.round(levelSlider.liveValue) : root.sony.ambientLevel) + "/" + Model.MAX_AMBIENT_LEVEL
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
                value: root.sony.ambientLevel
                onMoved: function(v) { root.sony.setAmbientLevel(v) }

                WheelGuard { flickable: flick }
              }
            }

            SettingToggle {
              rowKey: "focus"
              label: "Focus on Voice"
              description: "Lets voices through and filters the rest of the ambient sound."
              checked: root.sony.focusOnVoice
            }
          }

          // ---------- Sound ----------
          PanelSeparator { foreground: root.foreground; visible: soundSection.visible }

          Column {
            id: soundSection
            width: parent.width
            spacing: Style.space(8)
            visible: root.sony.showing && (root.hasRow("eq") || root.hasRow("dsee")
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
              options: Model.EQ_PRESETS
              current: String(root.sony.state.eq_preset || "off")
              onPicked: function(v) { root.sony.choose("eq", "eq_preset", v) }
            }

            SettingDropdown {
              rowKey: "connection-quality"
              label: "Bluetooth connection"
              options: Model.CONNECTION_QUALITY
              current: String(root.sony.state.connection_quality || "sound-quality")
              onPicked: function(v) { root.sony.choose("connection-quality", "connection_quality", v) }
            }

            SettingDropdown {
              rowKey: "codec"
              label: "Codec"
              options: Model.codecOptions(root.sony.state.codecs)
              current: String(root.sony.state.a2dp_codec || "")
              onPicked: function(v) { root.sony.choose("codec", "a2dp_codec", v) }
            }

            SettingToggle {
              rowKey: "dsee"
              label: "DSEE Extreme"
              description: "Upscales compressed audio."
              checked: !!root.sony.state.dsee
            }
          }

          // ---------- Speak-to-Chat ----------
          PanelSeparator { foreground: root.foreground; visible: chatSection.visible }

          Column {
            id: chatSection
            width: parent.width
            spacing: Style.space(8)
            visible: root.sony.showing && root.hasRow("stc")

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
              checked: !!root.sony.state.speak_to_chat
            }

            SettingDropdown {
              rowKey: "stc-sensitivity"
              label: "Sensitivity"
              options: Model.STC_SENSITIVITY
              current: String(root.sony.state.stc_sensitivity || "auto")
              onPicked: function(v) { root.sony.choose("stc-sensitivity", "stc_sensitivity", v) }
            }

            SettingDropdown {
              rowKey: "stc-timeout"
              label: "Resume after"
              options: Model.STC_TIMEOUT
              current: String(root.sony.state.stc_timeout || "standard")
              onPicked: function(v) { root.sony.choose("stc-timeout", "stc_timeout", v) }
            }
          }

          // ---------- Headphones ----------
          PanelSeparator { foreground: root.foreground; visible: root.sony.showing }

          Column {
            width: parent.width
            spacing: Style.space(8)
            visible: root.sony.showing

            PanelSectionHeader {
              textFormat: Text.PlainText
              text: "HEADPHONES"
              foreground: root.foreground
              fontFamily: root.fontFamily
            }

            SettingDropdown {
              rowKey: "apo"
              label: "Auto power off"
              options: Model.AUTO_POWER_OFF
              current: String(root.sony.state.auto_power_off || "off")
              onPicked: function(v) { root.sony.choose("auto-power-off", "auto_power_off", v) }
            }

            SettingToggle {
              rowKey: "pause"
              label: "Pause when taken off"
              description: "Stops playback when the headphones leave your head."
              checked: !!root.sony.state.pause_when_taken_off
            }

            SettingToggle {
              rowKey: "touch"
              label: "Touch controls"
              description: "The earcup touch panel for play, volume, and calls."
              checked: !!root.sony.state.touch_sensor
            }

            SettingToggle {
              rowKey: "voice"
              label: "Voice guidance"
              description: "Spoken status announcements from the headphones."
              checked: !!root.sony.state.voice_notifications
            }

            // The one control session a Sony headset allows: held by this
            // widget, or handed to a phone until it is reclaimed.
            SettingToggle {
              rowKey: "session"
              label: Model.sessionLabel(root.sony.state)
              description: root.sony.session === "released"
                ? "Released to a phone. Turn on to take the controls back."
                : "Held by this computer. Turn off to let the Sony app on a phone connect."
              checked: root.sony.session === "held"
            }
          }

          Caption {
            visible: root.sony.showing && !!root.sony.state.firmware
            text: "Firmware " + root.sony.state.firmware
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

  // A toggle card, hidden when its row is not in Model.rowsFor. A write in
  // flight adds " …" to the label, and a refused one turns the card the
  // urgent colour.
  component SettingToggle: Item {
    id: toggleRow
    property string rowKey: ""
    property string label: ""
    property string description: ""
    property bool checked: false

    visible: root.hasRow(rowKey)
    width: column.width
    implicitHeight: toggle.implicitHeight

    Toggle {
      id: toggle
      width: parent.width
      label: toggleRow.label + (Model.isPending(root.sony.state, toggleRow.rowKey) ? " …" : "")
      description: toggleRow.description
      checked: toggleRow.checked
      foreground: Model.refusedReason(root.sony.state, toggleRow.rowKey) !== "" ? Color.urgent : root.foreground
      fontFamily: root.fontFamily
      onClicked: root.activateRow(toggleRow.rowKey)
    }
  }

  // A labelled full-width dropdown, with the same row, pending, and refused
  // handling as SettingToggle.
  component SettingDropdown: Item {
    id: dropdownRow
    property string rowKey: ""
    property string label: ""
    property var options: []
    property string current: ""
    signal picked(string value)

    visible: root.hasRow(rowKey)
    width: column.width
    implicitHeight: dropdown.implicitHeight

    Dropdown {
      id: dropdown
      width: parent.width
      label: dropdownRow.label + (Model.isPending(root.sony.state, dropdownRow.rowKey) ? " …" : "")
      options: dropdownRow.options
      value: dropdownRow.current
      foreground: Model.refusedReason(root.sony.state, dropdownRow.rowKey) !== "" ? Color.urgent : root.foreground
      fontFamily: root.fontFamily
      onChanged: function(v) {
        if (v !== dropdownRow.current) dropdownRow.picked(v)
        // Dropdown assigns `value` on a pick, which drops this binding.
        value = Qt.binding(function() { return dropdownRow.current })
      }
    }
  }
}
