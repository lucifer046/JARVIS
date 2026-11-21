import QtQuick
import qs.Commons
import qs.Ui

// The bar panel's Character page (Panel.qml): Jarvis, Panda, Owl and Penguin as live previews
// (click = pick; with "voice follows character" it also switches voice and says hello), then the
// [companion] settings and the overlay's place and size.
// Rows for the keyboard (Panel.qml pageRows): 0 characters, 1 bubble, 2 sleep animation, 3 voice follows,
// 4 calm, 5 show in screen shares, 6 fade slider, 7 size slider, 8 Show/Hide · Reset place · Poke.
Column {
  id: page
  property var p                    // the panel (Panel.qml)
  spacing: Style.space(12)

  Text { text: "CHARACTER"; color: p.fg; font.family: p.font; font.pixelSize: Style.font.subtitle; font.bold: true }

  Row {         // the characters, live
    id: cards
    width: parent.width
    spacing: Style.space(8)
    readonly property real cell: (width - spacing * (p.characters.length - 1)) / p.characters.length
    Repeater {
      model: p.characters
      Rectangle {
        id: card
        required property var modelData
        required property int index
        readonly property bool chosen: p.kind === modelData.kind
        readonly property bool hot: cardMouse.containsMouse || p.has(0, index)
        width: cards.cell
        height: preview.height + names.implicitHeight + Style.space(10)
        radius: Style.cornerRadius
        color: chosen ? Qt.rgba(p.fg.r, p.fg.g, p.fg.b, 0.07) : "transparent"
        border.width: chosen ? 2 : 1
        border.color: chosen ? Color.accent : hot ? p.fg : Qt.rgba(p.fg.r, p.fg.g, p.fg.b, 0.18)

        Item {
          id: preview
          width: parent.width
          height: Style.space(84)
          Loader {
            id: previewLoader
            active: p.opened && p.page === 1      // only animates while you look at it
            anchors.centerIn: parent
            source: p.characterFile(card.modelData.kind)
            onLoaded: { item.u = Math.floor(preview.height / 19 * 2) / 2; item.sleepAnimation = false }
          }
          Binding { target: previewLoader.item; property: "hovered"; value: cardMouse.containsMouse; when: previewLoader.status === Loader.Ready }
          Binding { target: previewLoader.item; property: "calm"; value: !!p.prefs.calm; when: previewLoader.status === Loader.Ready }
        }
        Column {
          id: names
          anchors.top: preview.bottom
          anchors.horizontalCenter: parent.horizontalCenter
          Text {
            width: Math.min(implicitWidth, card.width - Style.space(12))
            elide: Text.ElideRight
            anchors.horizontalCenter: parent.horizontalCenter
            text: card.modelData.name
            color: card.chosen ? p.fg : Qt.darker(p.fg, 1.2)
            font.family: p.font
            font.pixelSize: Style.font.bodySmall
            font.bold: card.chosen
          }
          Text {
            // never wider than the card: a long tip ends in "…" instead of spilling over the border
            width: Math.min(implicitWidth, card.width - Style.space(12))
            elide: Text.ElideRight
            anchors.horizontalCenter: parent.horizontalCenter
            text: card.modelData.tip + (card.modelData.voice ? " · " + card.modelData.voice : "")
            color: p.dim
            font.family: p.font
            font.pixelSize: Style.font.caption
          }
        }
        MouseArea {
          id: cardMouse
          anchors.fill: parent
          hoverEnabled: true
          cursorShape: Qt.PointingHandCursor
          onEntered: p.hover(0, card.index)
          onPositionChanged: (mouse) => {
            var it = previewLoader.item
            if (it) { it.pointerX = mouse.x / width; it.pointerY = mouse.y / preview.height }
          }
          onClicked: {
            if (previewLoader.item) previewLoader.item.poke()
            p.pickCharacter(card.modelData.kind)
          }
        }
      }
    }
  }

  Toggle {
    width: parent.width
    label: "Speech bubble"
    description: p.prefs.bubble ? "What you say, what it does, what it answers" : "Off: the character only"
    checked: !!p.prefs.bubble
    foreground: p.fg; fontFamily: p.font
    hasCursor: p.has(1)
    onClicked: p.togglePref("bubble")
    onHovered: function(h) { if (h) p.hover(1) }
  }
  Toggle {
    width: parent.width
    label: "Sleep animation"
    description: p.prefs.sleep_animation ? "Breathes while faded or asleep (~6% CPU)" : "Still while faded or asleep (saves CPU)"
    checked: !!p.prefs.sleep_animation
    foreground: p.fg; fontFamily: p.font
    hasCursor: p.has(2)
    onClicked: p.togglePref("sleep_animation")
    onHovered: function(h) { if (h) p.hover(2) }
  }
  Toggle {
    width: parent.width
    label: "Voice follows character"
    description: p.characters.filter(c => c.voice).map(c => c.name + " speaks with " + c.voice).join(", ")
    checked: !!p.prefs.voice_follows
    foreground: p.fg; fontFamily: p.font
    hasCursor: p.has(3)
    onClicked: p.togglePref("voice_follows")
    onHovered: function(h) { if (h) p.hover(3) }
  }
  Toggle {
    width: parent.width
    label: "Calm animations"
    description: p.prefs.calm ? "Fewer, slower movements; no hops or shakes" : "Full animation"
    checked: !!p.prefs.calm
    foreground: p.fg; fontFamily: p.font
    hasCursor: p.has(4)
    onClicked: p.togglePref("calm")
    onHovered: function(h) { if (h) p.hover(4) }
  }
  Toggle {
    width: parent.width
    label: "Show in screen shares"
    description: p.prefs.show_in_shares ? "People watching your share or recording see the character and its bubble"
                                        : "Hidden from shares and recordings (a black box there); you still see it"
    checked: !!p.prefs.show_in_shares
    foreground: p.fg; fontFamily: p.font
    hasCursor: p.has(5)
    onClicked: p.togglePref("show_in_shares")
    onHovered: function(h) { if (h) p.hover(5) }
  }
  SliderRow {
    id: fadeRow
    width: parent.width
    bar: p.bar
    label: "Faded when idle"
    valueText: Math.round(fadeRow.liveValue * 100) + "%"
    minimum: p.sliders.opacity.min; maximum: p.sliders.opacity.max; step: p.sliders.opacity.step
    value: Number(p.prefs.idle_opacity)
    foreground: p.fg; fontFamily: p.font
    hasCursor: p.has(6)
    onReleased: function(v) { p.set("companion.idle_opacity", Number(p.round(v, 0.05).toFixed(2))) }
    onHovered: p.hover(6)
  }
  SliderRow {
    id: sizeRow
    width: parent.width
    bar: p.bar
    label: "Size"
    valueText: sizeRow.liveValue.toFixed(1) + "×"
    minimum: p.sliders.size.min; maximum: p.sliders.size.max; step: p.sliders.size.step
    value: p.place.size
    foreground: p.fg; fontFamily: p.font
    hasCursor: p.has(7)
    onReleased: function(v) { p.overlay(["size", p.round(v, 0.1).toFixed(2)]) }
    onHovered: p.hover(7)
  }
  Choice {
    width: parent.width
    options: p.asOptions(p.characterActions)
    foreground: p.fg; fontFamily: p.font
    cursorIndex: p.has(8) ? p.cursorCol : -1
    onPicked: function(v, i) { p.runAction(p.characterActions, i) }
    onHoveredIndex: function(i) { p.hover(8, i) }
  }
}
