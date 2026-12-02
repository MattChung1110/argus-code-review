/*
This is a UI file (.ui.qml) that is intended to be edited in Qt Design Studio only.
It is supposed to be strictly declarative and only uses a subset of QML.

主畫面的骨架:左邊是側欄(專案清單),右邊上方是專案頁首與頁籤,下方依狀態顯示一個頁面。
換頁時側欄與頁首都不動,只有內容淡入並上移 8px。
在 Qt Design Studio 預覽其他頁面時,修改 ui/mock/CodeReviewBackend/Backend.qml 的 state 或 page。
*/

import QtQuick
import CodeReview
import CodeReviewBackend

Rectangle {
    id: screen

    width: Constants.width
    height: Constants.height
    color: Constants.bg

    // 目前該顯示哪一個頁面
    readonly property string view: Backend.page === "settings" ? "settings"
                                 : Backend.page === "control" ? "control"
                                 : Backend.page === "knowledge" ? "knowledge"
                                 : Backend.page === "tutorial" ? "tutorial"
                                 : Backend.page === "projects" || !Backend.hasProject ? "projects"
                                 : Backend.state === "scanning" ? "scanning"
                                 : Backend.state === "error" ? "error"
                                 : Backend.page === "project-settings" ? "project-settings"
                                 : Backend.page === "process" ? "process"
                                 : Backend.page === "launch" ? "launch"
                                 : !Backend.hasResults ? "welcome"
                                 : Backend.page
    readonly property bool inProject: view !== "settings" && view !== "projects" && view !== "control" && view !== "knowledge"
                                      && view !== "tutorial"
    // 第一個畫面出來之後才在背景建好的頁(總覽):開程式不用等它,使用者開專案之前通常已經建好
    property bool idleReady: false
    Timer { interval: 400; running: true; onTriggered: screen.idleReady = true }

    Sidebar {
        id: sidebar
        height: parent.height
    }

    ProjectHeader {
        id: header
        anchors.left: parent.left
        anchors.leftMargin: sidebar.targetWidth
        transform: Translate { x: sidebar.width - sidebar.targetWidth }
        anchors.right: parent.right
        visible: screen.inProject
    }

    Item {
        id: stage
        anchors.left: parent.left
        anchors.leftMargin: sidebar.targetWidth
        transform: Translate { x: sidebar.width - sidebar.targetWidth }
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.topMargin: screen.inProject ? header.height : 0
        anchors.bottom: parent.bottom
        clip: true

        ProjectsPage {
            id: projectsPage
            width: parent.width
            height: parent.height
            y: Constants.rise
            opacity: 0
            visible: opacity > 0
        }
        PageSlot {
            id: controlPage
            release: true
            width: parent.width
            height: parent.height
            y: Constants.rise
            opacity: 0
            page: Component { ControlPage {} }
        }
        PageSlot {
            id: knowledgePage
            release: true
            width: parent.width
            height: parent.height
            y: Constants.rise
            opacity: 0
            page: Component { KnowledgePage {} }
        }
        PageSlot {
            id: tutorialPage
            release: true
            width: parent.width
            height: parent.height
            y: Constants.rise
            opacity: 0
            page: Component { TutorialPage {} }
        }
        PageSlot {
            id: usagePage
            release: true
            width: parent.width
            height: parent.height
            y: Constants.rise
            opacity: 0
            page: Component { UsagePage {} }
        }
        ProjectEmptyPage {
            id: welcomePage
            width: parent.width
            height: parent.height
            y: Constants.rise
            opacity: 0
            visible: opacity > 0
        }
        PageSlot {
            // 總覽要建立的東西最多(約佔開程式時建立介面的三分之一):開程式時先不建,第一個畫面出來之後再分批建好
            id: overviewPage
            width: parent.width
            height: parent.height
            y: Constants.rise
            opacity: 0
            preload: screen.idleReady
            page: Component { OverviewPage {} }
        }
        PageSlot {
            id: findingsPage
            width: parent.width
            height: parent.height
            y: Constants.rise
            opacity: 0
            page: Component { FindingsPage {} }
        }
        PageSlot {
            id: checksPage
            release: true
            width: parent.width
            height: parent.height
            y: Constants.rise
            opacity: 0
            page: Component { ChecksPage {} }
        }
        PageSlot {
            id: architecturePage
            release: true
            width: parent.width
            height: parent.height
            y: Constants.rise
            opacity: 0
            page: Component { ArchitecturePage {} }
        }
        PageSlot {
            id: launchPage
            width: parent.width
            height: parent.height
            y: Constants.rise
            opacity: 0
            preload: Backend.hasProject
            page: Component { LaunchPage {} }
        }
        PageSlot {
            id: featuresPage
            release: true
            width: parent.width
            height: parent.height
            y: Constants.rise
            opacity: 0
            page: Component { FeaturePage {} }
        }
        PageSlot {
            id: dataflowPage
            release: true
            width: parent.width
            height: parent.height
            y: Constants.rise
            opacity: 0
            page: Component { DataflowPage {} }
        }
        PageSlot {
            id: databasePage
            release: true
            width: parent.width
            height: parent.height
            y: Constants.rise
            opacity: 0
            page: Component { DatabasePage {} }
        }
        PageSlot {
            id: trialPage
            release: true
            width: parent.width
            height: parent.height
            y: Constants.rise
            opacity: 0
            page: Component { TrialPage {} }
        }
        PageSlot {
            id: trustPage
            release: true
            width: parent.width
            height: parent.height
            y: Constants.rise
            opacity: 0
            page: Component { TrustPage {} }
        }
        PageSlot {
            id: askPage
            width: parent.width
            height: parent.height
            y: Constants.rise
            opacity: 0
            page: Component { AskPage {} }
        }
        PageSlot {
            id: historyPage
            release: true
            width: parent.width
            height: parent.height
            y: Constants.rise
            opacity: 0
            page: Component { HistoryPage {} }
        }
        PageSlot {
            id: projectSettingsPage
            width: parent.width
            height: parent.height
            y: Constants.rise
            opacity: 0
            page: Component { ProjectSettingsPage {} }
        }
        // 設定頁很大:打開時才建立;換專案時沒在看就拿掉,開大專案時不必跟著重新整理
        PageSlot {
            id: settingsPage
            width: parent.width
            height: parent.height
            y: Constants.rise
            opacity: 0
            page: Component { SettingsPage {} }
        }
        ScanProgress {
            id: scanProgress
            width: parent.width
            height: parent.height
            y: Constants.rise
            opacity: 0
            visible: opacity > 0
        }
        ErrorPage {
            id: errorPage
            width: parent.width
            height: parent.height
            y: Constants.rise
            opacity: 0
            visible: opacity > 0
        }

        Toast {}
        UpdateBanner {}
    }

    // 切換專案時的載入進度:蓋住頁首與內容(側欄不蓋,看得到正在開哪一個)
    OpeningOverlay {
        id: openingOverlay
        anchors.left: parent.left
        anchors.leftMargin: sidebar.targetWidth
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.bottom: parent.bottom
    }

    StartScanDialog {
        id: startDialog
        objectName: "startDialog"
    }

    TrustDialog {
        id: trustDialog
        objectName: "trustDialog"
    }

    Binding {
        target: Constants
        property: "language"
        value: Backend.language
    }

    JobVeil {
        id: jobVeil
        objectName: "jobVeil"
    }

    Shortcuts {
        id: shortcuts
        onHelpRequested: shortcutHelp.open()
        onPaletteRequested: commandPalette.open()
    }

    CommandPalette {
        id: commandPalette
        objectName: "commandPalette"
        onHelpRequested: shortcutHelp.open()
    }

    ShortcutHelp {
        id: shortcutHelp
        objectName: "shortcutHelp"
    }

    TourDialog {
        id: tourDialog
        objectName: "tourDialog"
    }

    VersionDrawer {
        id: versionDrawer
        objectName: "versionDrawer"
    }

    Connections {
        target: header
        function onStartRequested() { Backend.setPage("launch") }       // 開始檢測改在「檢測台」分頁
        function onVersionsRequested() { versionDrawer.open() }
        function onHelpRequested() { shortcutHelp.open() }
    }
    Connections {
        target: welcomePage
        function onStartRequested() { Backend.setPage("launch") }
    }

    states: [
        State {
            name: "projects"
            when: screen.view === "projects"
            PropertyChanges { target: projectsPage; opacity: 1; y: 0 }
        },
        State {
            name: "control"
            when: screen.view === "control"
            PropertyChanges { target: controlPage; opacity: 1; y: 0 }
        },
        State {
            name: "knowledge"
            when: screen.view === "knowledge"
            PropertyChanges { target: knowledgePage; opacity: 1; y: 0 }
        },
        State {
            name: "tutorial"
            when: screen.view === "tutorial"
            PropertyChanges { target: tutorialPage; opacity: 1; y: 0 }
        },
        State {
            name: "usage"
            when: screen.view === "usage"
            PropertyChanges { target: usagePage; opacity: 1; y: 0 }
        },
        State {
            name: "welcome"
            when: screen.view === "welcome"
            PropertyChanges { target: welcomePage; opacity: 1; y: 0 }
        },
        State {
            name: "overview"
            when: screen.view === "overview"
            PropertyChanges { target: overviewPage; opacity: 1; y: 0 }
        },
        State {
            name: "findings"
            when: screen.view === "findings"
            PropertyChanges { target: findingsPage; opacity: 1; y: 0 }
        },
        State {
            name: "checks"
            when: screen.view === "checks"
            PropertyChanges { target: checksPage; opacity: 1; y: 0 }
        },
        State {
            name: "architecture"
            when: screen.view === "architecture"
            PropertyChanges { target: architecturePage; opacity: 1; y: 0 }
        },
        State {
            name: "launch"
            when: screen.view === "launch"
            PropertyChanges { target: launchPage; opacity: 1; y: 0 }
        },
        State {
            name: "features"
            when: screen.view === "features"
            PropertyChanges { target: featuresPage; opacity: 1; y: 0 }
        },
        State {
            name: "dataflow"
            when: screen.view === "dataflow"
            PropertyChanges { target: dataflowPage; opacity: 1; y: 0 }
        },
        State {
            name: "database"
            when: screen.view === "database"
            PropertyChanges { target: databasePage; opacity: 1; y: 0 }
        },
        State {
            name: "trial"
            when: screen.view === "trial"
            PropertyChanges { target: trialPage; opacity: 1; y: 0 }
        },
        State {
            name: "trust"
            when: screen.view === "trust"
            PropertyChanges { target: trustPage; opacity: 1; y: 0 }
        },
        State {
            name: "ask"
            when: screen.view === "ask"
            PropertyChanges { target: askPage; opacity: 1; y: 0 }
        },
        State {
            name: "history"
            when: screen.view === "history"
            PropertyChanges { target: historyPage; opacity: 1; y: 0 }
        },
        State {
            name: "project-settings"
            when: screen.view === "project-settings"
            PropertyChanges { target: projectSettingsPage; opacity: 1; y: 0 }
        },
        State {
            name: "settings"
            when: screen.view === "settings"
            PropertyChanges { target: settingsPage; opacity: 1; y: 0 }
        },
        State {
            name: "process"
            when: screen.view === "process"
            PropertyChanges { target: scanProgress; opacity: 1; y: 0 }
        },
        State {
            name: "scanning"
            when: screen.view === "scanning"
            PropertyChanges { target: scanProgress; opacity: 1; y: 0 }
        },
        State {
            name: "error"
            when: screen.view === "error"
            PropertyChanges { target: errorPage; opacity: 1; y: 0 }
        }
    ]

    // 換頁:外框不動,新內容上移 8px 淡入,舊內容同時淡出;不左右滑動整頁。
    transitions: [
        Transition {
            from: "*"
            to: "*"
            NumberAnimation {
                properties: "opacity,y"
                duration: Backend.reduceMotion ? 0 : Constants.swap
                easing.type: Easing.BezierSpline
                easing.bezierCurve: Constants.arriveCurve
            }
        }
    ]
}
