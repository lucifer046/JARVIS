import QtQuick
import qs.Commons
import qs.Ui

// The bar panel's Home page (Panel.qml; D202's design): the live character (click it to talk, again to send, while
// busy to stop; while Jarvis is off, to start it) with a live line (your words as you speak, what Jarvis is doing)
// and the follow-up countdown, Yes/No while a question waits, the Today block (TodayCard.qml), the quick switches
// and the last exchange. The status itself is in the panel's header only.
// Rows for the keyboard (Panel.qml pageRows): 0 the character, [1 Yes/No while asking], focus, [held], switches.
Column {
  id: page
  property var p                    // the panel (Panel.qml): state, actions, cursor
  readonly property int focusRow: p.awaiting ? 2 : 1
  readonly property int heldRow: focusRow + 1
  readonly property int quickRow: focusRow + (p.heldCount > 0 ? 2 : 1)
  spacing: Style.space(14)

  Rectangle {     // the live character · name · status
    id: heroCard
    readonly property bool hot: heroMouse.containsMouse || p.has(0)
    width: parent.width
    implicitHeight: Math.max(heroBox.height, heroText.implicitHeight) + Style.space(20)
    radius: Style.cornerRadius
    color: hot ? Style.hoverFillFor(p.fg, Color.accent) : "transparent"
    border.width: 1
    border.color: hot ? p.fg : Qt.rgba(p.fg.r, p.fg.g, p.fg.b, 0.25)

    Item {
      id: heroBox
      width: Style.space(84)
      height: Style.space(66)
      anchors.left: parent.left
      anchors.leftMargin: Style.space(10)
      anchors.verticalCenter: parent.verticalCenter
      Loader {
        id: hero
        active: p.opened && p.page === 0       // nothing animates while the panel is closed
        anchors.centerIn: parent
        source: p.characterFile(p.kind)
        onLoaded: { item.u = Math.floor(heroBox.width / 24 * 2) / 2; item.sleepAnimation = false }
      }
      Binding { target: hero.item; property: "mood"; value: p.mood === "off" ? "idle" : p.mood; when: hero.status === Loader.Ready }
      Binding { target: hero.item; property: "off"; value: p.mood === "off"; when: hero.status === Loader.Ready }
      Binding { target: hero.item; property: "awaiting"; value: p.awaiting; when: hero.status === Loader.Ready }
      Binding { target: hero.item; property: "mouse"; value: p.jarvis.mouse; when: hero.status === Loader.Ready }
      Binding { target: hero.item; property: "handsFree"; value: p.jarvis.handsFree; when: hero.status === Loader.Ready }
      Binding { target: hero.item; property: "dictating"; value: p.jarvis.dictating; when: hero.status === Loader.Ready }
      Binding { target: hero.item; property: "standby"; value: p.jarvis.standby; when: hero.status === Loader.Ready }
      Binding { target: hero.item; property: "deep"; value: p.jarvis.answering === "sonnet"; when: hero.status === Loader.Ready }
      Binding { target: hero.item; property: "calm"; value: !!p.prefs.calm; when: hero.status === Loader.Ready }
      Binding { target: hero.item; property: "level"; value: p.jarvis.level; when: hero.status === Loader.Ready }
      Binding { target: hero.item; property: "hovered"; value: heroMouse.containsMouse; when: hero.status === Loader.Ready }
    }

    Column {
      id: heroText
      anchors.left: heroBox.right
      anchors.leftMargin: Style.space(14)
      anchors.right: parent.right
      anchors.rightMargin: Style.space(12)
      anchors.verticalCenter: parent.verticalCenter
      spacing: Style.space(3)
      Text { text: p.character.name; color: p.fg; font.family: p.font; font.pixelSize: Style.font.subtitle; font.bold: true }
      Text {   // the live line: what you are saying, what Jarvis is doing or saying, else how to talk
        width: parent.width
        text: p.mood === "listening" && p.jarvis.partial ? "“" + p.jarvis.partial + "”"
              : p.mood === "working" && p.jarvis.doing ? p.jarvis.doing
              : p.mood === "speaking" && p.jarvis.caption ? p.jarvis.caption
              : p.hintText
        textFormat: Text.PlainText        // speech: never markup
        color: p.mood === "listening" || p.busy ? p.fg : p.dim
        font.family: p.font
        font.pixelSize: Style.font.caption
        font.italic: p.mood === "listening" && p.jarvis.partial !== ""
        wrapMode: Text.Wrap
        maximumLineCount: 2
        elide: Text.ElideRight
      }
      Rectangle {   // the follow-up window: Jarvis still listens without "Jarvis" until it runs out
        id: follow
        visible: p.followLeft > 0
        width: parent.width * Math.min(1, p.followLeft / Math.max(1, p.jarvis.followSeconds))
        height: Style.space(2)
        radius: 1
        color: Color.accent
      }
    }

    MouseArea {      // click: talk / send / stop, or start Jarvis when it is off
      id: heroMouse
      anchors.fill: parent
      hoverEnabled: true
      cursorShape: Qt.PointingHandCursor
      onEntered: p.hover(0)
      onPositionChanged: (mouse) => {
        var q = mapToItem(heroBox, mouse.x, mouse.y)
        if (hero.item) { hero.item.pointerX = q.x / heroBox.width; hero.item.pointerY = q.y / heroBox.height }
      }
      onClicked: p.talk()
    }
  }

  Column {      // a question is waiting
    width: parent.width
    spacing: Style.space(6)
    visible: p.awaiting
    Choice {
      width: parent.width
      title: "WAITING FOR YOUR ANSWER"
      options: [{ value: "yes", label: "Yes", icon: "󰄬", tip: "y" }, { value: "no", label: "No", icon: "󰅖", tip: "n" }]
      foreground: p.fg; fontFamily: p.font
      cursorIndex: p.has(1) ? p.cursorCol : -1
      onPicked: function(v) { p.answer(v === "yes") }
      onHoveredIndex: function(i) { p.hover(1, i) }
    }
    Text {
      width: parent.width
      text: p.jarvis.question ? p.jarvis.question.question : ""
      textFormat: Text.PlainText
      color: p.fg
      font.family: p.font
      font.pixelSize: Style.font.bodySmall
      wrapMode: Text.Wrap
      maximumLineCount: 8
      elide: Text.ElideRight
    }
  }

  TodayCard { p: page.p; width: parent.width; focusRow: page.focusRow; heldRow: page.heldRow; visible: page.p.alive }

  Choice {
    width: parent.width
    title: "SWITCHES"
    options: p.asOptions(p.quickActions)
    foreground: p.fg; fontFamily: p.font
    cursorIndex: p.has(page.quickRow) ? p.cursorCol : -1
    onPicked: function(v, i) { p.runAction(p.quickActions, i) }
    onHoveredIndex: function(i) { p.hover(page.quickRow, i) }
  }

  Column {      // the last exchange (since Jarvis started)
    width: parent.width
    spacing: Style.space(6)
    visible: p.jarvis.heard !== ""
    PanelSectionHeader { text: "LAST EXCHANGE"; foreground: p.fg; fontFamily: p.font }
    Text {
      width: parent.width
      text: p.jarvis.heard
      textFormat: Text.PlainText
      color: p.dim
      font.family: p.font
      font.pixelSize: Style.font.bodySmall
      font.italic: true
      elide: Text.ElideRight
    }
    Text {
      width: parent.width
      text: p.jarvis.caption
      textFormat: Text.PlainText
      color: p.fg
      font.family: p.font
      font.pixelSize: Style.font.bodySmall
      wrapMode: Text.Wrap
      maximumLineCount: 3
      elide: Text.ElideRight
    }
  }
}
