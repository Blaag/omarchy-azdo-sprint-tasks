import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Ui
import "Model.js" as Model

Panel {
  id: root

  moduleName: "azdo.sprint-tasks"
  ipcTarget: "azdo.sprint-tasks"
  manageIpc: false

  property var tasks: []
  property string sprintName: "Current sprint"
  property string lastError: ""
  property bool refreshing: false
  property bool cursorActive: false
  property int taskIndex: 0
  property string processOutput: ""
  property string processError: ""
  property string processContext: ""

  readonly property color foreground: bar ? bar.foreground : Color.foreground
  readonly property color urgent: bar ? bar.urgent : Color.urgent
  readonly property color dim: Qt.darker(foreground, 1.55)
  readonly property string fontFamily: bar ? bar.fontFamily : Style.font.family
  readonly property string organization: String(setting("organization", "")).trim()
  readonly property string project: String(setting("project", "")).trim()
  readonly property string team: String(setting("team", "")).trim()
  readonly property string assignedTo: String(setting("assignedTo", "")).trim()
  readonly property string contextKey: JSON.stringify([organization, project, team, assignedTo])
  readonly property int refreshIntervalSec: Math.min(3600, Math.max(60, parseInt(String(setting("refreshIntervalSec", 300)), 10) || 300))
  readonly property var widgetMetadata: bar && bar.barWidgetRegistry
    ? bar.barWidgetRegistry.metadataFor(moduleName)
    : null
  readonly property string pluginSourceDir: widgetMetadata
    ? String(widgetMetadata.sourceDir || "")
    : ""
  readonly property string helperPath: pluginSourceDir === "" ? "" : pluginSourceDir + "/azdo_tasks.py"

  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  function clampTaskIndex() {
    if (tasks.length === 0) taskIndex = 0
    else taskIndex = Math.max(0, Math.min(tasks.length - 1, taskIndex))
  }

  function selectTask(index) {
    cursorActive = true
    taskIndex = Math.max(0, Math.min(tasks.length - 1, index))
    Qt.callLater(function() { taskList.positionViewAtIndex(taskIndex, ListView.Contain) })
  }

  function moveTask(delta) {
    if (tasks.length === 0 || delta === 0) return
    if (!cursorActive) selectTask(taskIndex)
    else selectTask(taskIndex + delta)
  }

  function openTask(task) {
    if (!task || !task.url) return
    Quickshell.execDetached(["omarchy-launch-browser", String(task.url)])
    root.close()
  }

  function openSelectedTask() {
    clampTaskIndex()
    if (tasks.length > 0) openTask(tasks[taskIndex])
  }

  function applyPayload(raw) {
    var result = Model.parsePayload(raw)
    if (!result.ok) {
      lastError = result.error
      return
    }
    sprintName = result.sprint.name
    tasks = result.tasks
    lastError = ""
    clampTaskIndex()
  }

  function refresh() {
    if (fetchProcess.running) return
    if (organization === "" || project === "" || team === "") {
      lastError = "Configure the Azure DevOps organization, project, and team in widget settings"
      return
    }
    if (helperPath === "") {
      lastError = "Could not locate the Azure DevOps helper"
      return
    }
    processOutput = ""
    processError = ""
    processContext = contextKey
    refreshing = true
    fetchProcess.command = [
      "python3",
      helperPath,
      "fetch",
      "--organization", organization,
      "--project", project,
      "--team", team,
      "--assigned-to", assignedTo
    ]
    fetchProcess.running = true
  }

  function elideError(value) {
    var text = String(value || "").replace(/\s+/g, " ").trim()
    return text.length > 180 ? text.substring(0, 177) + "..." : text
  }

  function stateColor(state) {
    var tone = Model.statusTone(state)
    if (tone === "active") return Color.accent
    if (tone === "hold") return urgent
    if (tone === "done") return foreground
    return dim
  }

  onOpenedChanged: if (opened) {
    cursorActive = false
    taskIndex = 0
    refresh()
    Qt.callLater(function() { keyCatcher.forceActiveFocus() })
  }

  onTasksChanged: clampTaskIndex()
  onContextKeyChanged: {
    tasks = []
    sprintName = "Current sprint"
    lastError = ""
    cursorActive = false
    taskIndex = 0
    if (opened) Qt.callLater(function() { root.refresh() })
  }

  IpcHandler {
    target: root.ipcTarget
    function open(): void { root.open() }
    function close(): void { root.close() }
    function show(): void { root.open() }
    function hide(): void { root.close() }
    function toggle(): void { root.toggle() }
    function refresh(): string { root.refresh(); return "ok" }
    function status(): string {
      return JSON.stringify({
        sprint: root.sprintName,
        taskCount: root.tasks.length,
        refreshing: root.refreshing,
        error: root.lastError
      })
    }
  }

  Process {
    id: fetchProcess
    running: false
    command: []
    stdout: StdioCollector {
      id: fetchStdout
      waitForEnd: true
      onStreamFinished: root.processOutput = text
    }
    stderr: StdioCollector {
      id: fetchStderr
      waitForEnd: true
      onStreamFinished: root.processError = text
    }
    onExited: function(exitCode) {
      root.refreshing = false
      if (root.processContext !== root.contextKey) {
        Qt.callLater(function() { root.refresh() })
        return
      }
      var stdout = String(fetchStdout.text || root.processOutput || "")
      var stderr = String(fetchStderr.text || root.processError || "")
      if (exitCode === 0) root.applyPayload(stdout)
      else root.lastError = root.elideError(stderr || stdout || "Could not refresh Azure DevOps tasks")
    }
  }

  Timer {
    interval: root.refreshIntervalSec * 1000
    repeat: true
    running: true
    onTriggered: root.refresh()
  }

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: Model.countLabel(root.tasks.length, vertical)
    active: root.lastError !== ""
    tooltipText: root.lastError !== ""
      ? root.lastError
      : root.tasks.length + (root.tasks.length === 1 ? " sprint task" : " sprint tasks")

    onPressed: function(buttonCode) {
      if (buttonCode === Qt.MiddleButton) root.refresh()
      else root.toggle()
    }
  }

  KeyboardPanel {
    id: panel
    anchorItem: button
    owner: root
    bar: root.bar
    open: root.opened
    focusTarget: keyCatcher
    contentWidth: panel.fittedContentWidth(Style.space(430))
    contentHeight: panel.fittedContentHeight(panelColumn.implicitHeight, Style.space(560))

    PanelKeyCatcher {
      id: keyCatcher
      anchors.fill: parent
      onMoveRequested: function(dx, dy) { root.moveTask(dy) }
      onActivateRequested: root.openSelectedTask()
      onCloseRequested: root.close()
      onTabRequested: function(direction) { root.switchPanel(direction) }
      onTextKey: function(text) {
        if (text === "r" || text === "R") root.refresh()
      }

      Column {
        id: panelColumn
        width: parent.width
        spacing: Style.space(12)

        PanelHero {
          width: parent.width
          title: Model.plainLabel(root.sprintName)
          meta: root.refreshing ? "Refreshing tasks" : Model.plainLabel(root.team)
          detail: String(root.tasks.length)
          foreground: root.foreground
          fontFamily: root.fontFamily
          iconComponent: Component {
            Text {
              text: "󰄲"
              color: root.foreground
              font.family: root.fontFamily
              font.pixelSize: Style.font.display
            }
          }
        }

        Text {
          visible: root.lastError !== ""
          width: parent.width
          text: root.lastError
          textFormat: Text.PlainText
          color: root.urgent
          font.family: root.fontFamily
          font.pixelSize: Style.font.bodySmall
          wrapMode: Text.WordWrap
        }

        Text {
          visible: !root.refreshing && root.tasks.length === 0 && root.lastError === ""
          width: parent.width
          text: "No tasks found in the current sprint."
          textFormat: Text.PlainText
          color: root.dim
          font.family: root.fontFamily
          font.pixelSize: Style.font.body
          horizontalAlignment: Text.AlignHCenter
        }

        ListView {
          id: taskList
          visible: root.tasks.length > 0
          width: parent.width
          height: Math.min(contentHeight, Style.space(420))
          contentWidth: width
          model: root.tasks
          spacing: Style.space(5)
          clip: true
          boundsBehavior: Flickable.StopAtBounds
          currentIndex: root.taskIndex
          ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

          delegate: TaskRow {
            required property var modelData
            required property int index
            width: taskList.width
            task: modelData
            rowIndex: index
          }
        }
      }
    }
  }

  component TaskRow: CursorSurface {
    id: taskRow
    property var task: null
    property int rowIndex: 0

    hasCursor: root.cursorActive && root.taskIndex === rowIndex
    foreground: root.foreground
    implicitHeight: taskContent.implicitHeight + Style.space(14)

    MouseArea {
      anchors.fill: parent
      hoverEnabled: true
      cursorShape: Qt.PointingHandCursor
      onEntered: root.selectTask(taskRow.rowIndex)
      onClicked: root.openTask(taskRow.task)
    }

    RowLayout {
      id: taskContent
      anchors.left: parent.left
      anchors.right: parent.right
      anchors.verticalCenter: parent.verticalCenter
      anchors.leftMargin: Style.space(10)
      anchors.rightMargin: Style.space(10)
      spacing: Style.space(10)

      Text {
        text: "#" + String(taskRow.task ? taskRow.task.id : "")
        color: root.dim
        font.family: root.fontFamily
        font.pixelSize: Style.font.bodySmall
        font.bold: true
        Layout.alignment: Qt.AlignVCenter
      }

      Text {
        Layout.fillWidth: true
        text: taskRow.task ? taskRow.task.title : ""
        textFormat: Text.PlainText
        color: root.foreground
        font.family: root.fontFamily
        font.pixelSize: Style.font.body
        elide: Text.ElideRight
        Layout.alignment: Qt.AlignVCenter
      }

      Text {
        text: taskRow.task ? taskRow.task.state : ""
        textFormat: Text.PlainText
        color: root.stateColor(text)
        font.family: root.fontFamily
        font.pixelSize: Style.font.caption
        font.bold: true
        Layout.alignment: Qt.AlignVCenter
      }
    }
  }
}
