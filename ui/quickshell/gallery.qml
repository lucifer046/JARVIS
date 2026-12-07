// A gallery of every character in every Jarvis pose, fed fake states (no daemon needed): for drawing
// and checking characters (companion.md §7). Opened by usertests/companion.py --gallery.
//
//   qs -p ui/quickshell/gallery.qml                         # on screen (right-click a character to poke it)
//   GALLERY_OUT=/tmp/g.png qs -p ui/quickshell/gallery.qml  # save a PNG and quit
//   GALLERY_BG=#f4f1ea …                                    # try a light background
//   GALLERY_U=8 GALLERY_ONLY=idle,speaking GALLERY_KINDS=jarvis …   # bigger, only some poses or characters
//
// Adapted from Auren's mascot/gallery.qml (MIT, see LICENSE-AUREN).
import QtQuick
import Quickshell
import Quickshell.Wayland
// Quickshell only serves QML files its scanner found through imports: import every character folder
import "mascots/jarvis"
import "mascots/panda"
import "mascots/owl"
import "mascots/penguin"

ShellRoot {
  id: root

  readonly property string out: Quickshell.env("GALLERY_OUT") || ""
  readonly property real u: Number(Quickshell.env("GALLERY_U") || 5)
  readonly property var kinds: (Quickshell.env("GALLERY_KINDS") || "jarvis,panda,owl,penguin").split(",")
  readonly property var only: (Quickshell.env("GALLERY_ONLY") || "").split(",").filter(function(x) { return x })
  readonly property var moods: allMoods.filter(function(m) { return only.length === 0 || only.indexOf(m.label) >= 0 })
  // every pose in companion.md §3.2; the flags are the MascotBase inputs the overlay sets
  readonly property var allMoods: [
    { label: "starting", mood: "starting" },
    { label: "idle", mood: "idle" },
    { label: "listening", mood: "listening", level: 0.7 },
    { label: "thinking", mood: "thinking" },
    { label: "deep", mood: "thinking", deep: true },
    { label: "working", mood: "working" },
    { label: "mouse", mood: "working", mouse: true },
    { label: "dictating", mood: "idle", dictating: true },
    { label: "speaking", mood: "speaking", level: 0.8 },
    { label: "text only", mood: "speaking", textOnly: true },
    { label: "yes / no?", mood: "idle", awaiting: true },
    { label: "stranger", mood: "idle", stranger: true },
    { label: "follow-up", mood: "idle", follow: 0.6, handsFree: true },
    { label: "hands-free", mood: "idle", handsFree: true },
    { label: "error", mood: "error" },
    { label: "determined", mood: "working", face: "determined", effort: true },
    { label: "hmm", mood: "working", face: "hmm" },
    { label: "aha", mood: "working", face: "aha" },
    { label: "crash", mood: "idle", crash: "unheard" },
    { label: "crash: refused", mood: "idle", crash: "refused" },
    { label: "crash: stuck", mood: "working", crash: "stuck" },
    { label: "happy", mood: "idle", cheer: true },
    { label: "angry", mood: "idle", angry: "blocked" },   // D269: a dangerous command blocked, a security alert
    { label: "standby", mood: "idle", standby: true },
    { label: "drowsy", mood: "idle", drowsy: true },
    { label: "asleep", mood: "idle", asleep: true },
    { label: "off", mood: "idle", off: true }
  ]
  function file(kind) { return "mascots/" + kind + "/" + kind.charAt(0).toUpperCase() + kind.slice(1) + ".qml" }

  PanelWindow {
    color: "transparent"
    WlrLayershell.namespace: "jarvis-gallery"
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
    exclusionMode: ExclusionMode.Ignore
    anchors { left: true; top: true }
    margins { left: 10; top: 40 }
    implicitWidth: sheet.width
    implicitHeight: sheet.height

    Rectangle {
      id: sheet
      width: grid.width + 20
      height: grid.height + 20
      color: Quickshell.env("GALLERY_BG") || "#1b1d23"

      Grid {
        id: grid
        x: 10
        y: 10
        columns: root.moods.length + 1
        spacing: 2

        Repeater {
          model: (root.kinds.length + 1) * (root.moods.length + 1)
          Item {
            id: cell
            required property int index
            readonly property int row: Math.floor(index / (root.moods.length + 1))
            readonly property int col: index % (root.moods.length + 1)
            readonly property var spec: col > 0 ? root.moods[col - 1] : null
            readonly property string kind: row > 0 ? root.kinds[row - 1] : ""
            width: col === 0 ? 60 : 24 * root.u + 4
            height: row === 0 ? 20 : 20 * root.u

            Text {
              visible: cell.row === 0 || cell.col === 0
              anchors.centerIn: parent
              text: cell.row === 0 ? (cell.spec ? cell.spec.label : "") : cell.kind
              color: "#9aa0aa"
              font.family: "monospace"
              font.pixelSize: 12
            }

            Loader {
              id: loader
              active: cell.row > 0 && cell.col > 0
              anchors.centerIn: parent
              source: active ? root.file(cell.kind) : ""
              onLoaded: {
                var s = cell.spec
                item.u = root.u
                item.mood = s.mood
                item.level = s.level || 0
                item.mouse = !!s.mouse
                item.awaiting = !!s.awaiting
                item.drowsy = !!s.drowsy || !!s.asleep
                item.asleep = !!s.asleep
                item.off = !!s.off
                item.deep = !!s.deep
                item.dictating = !!s.dictating
                item.stranger = !!s.stranger
                item.follow = s.follow || 0
                item.handsFree = !!s.handsFree
                item.standby = !!s.standby
                item.textOnly = !!s.textOnly
                item.opacity = s.off ? 0.4 : s.drowsy ? 0.45 : 1
                item.layer.enabled = item.opacity < 1     // faded as one picture, not part by part
                if (s.cheer) cheerTimer.start()
                if (s.crash) crashTimer.start()
                if (s.angry) angryTimer.start()
                if (s.face) item.workFace = s.face          // the acting face (MascotBase.workFace)
                if (s.effort) item.workStart = -20            // as if it had worked a while: sweating
              }
              Timer { id: crashTimer; interval: 300; onTriggered: loader.item.crash(cell.spec.crash) }   // the head-crash
              Timer { id: cheerTimer; interval: 400; onTriggered: loader.item.cheer() }
              Timer { id: angryTimer; interval: 300; onTriggered: loader.item.anger(cell.spec.angry) }   // D269
              Timer {     // keep the voice level up so the pose shows it
                running: loader.status === Loader.Ready && (cell.spec.level || 0) > 0
                interval: 50
                repeat: true
                onTriggered: loader.item.level = cell.spec.level * (0.75 + 0.25 * Math.random())
              }
            }
            MouseArea {
              anchors.fill: parent
              acceptedButtons: Qt.RightButton
              onClicked: if (loader.item) loader.item.poke()
            }
          }
        }
      }
    }
  }

  Timer {
    running: root.out !== ""
    interval: 1100
    onTriggered: sheet.grabToImage(function(result) {
      result.saveToFile(root.out)
      Qt.quit()
    })
  }
}
