import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 開始檢測前:三種檢測方式並排比較(做什麼、不做什麼、要多久、要多少錢、適合什麼時候),
// 並說明這個專案會執行幾項檢查、哪些因為工具沒安裝而不會執行。
Popup {
    id: dialog

    property string mode: "standard"
    readonly property var plan: Backend.modePlans[mode] || ({ "total": 0, "ran": 0, "na": 0, "notrun": 0, "missing": [] })
    readonly property bool needsKey: mode !== "quick" && mode !== "dynamic" && Backend.provider === "claude" && Backend.aiPolicy !== "local" && !Backend.claudeReady

    readonly property var modes: [
        {
            "key": "quick", "name": qsTr("快速"),
            "lead": qsTr("只讀檔案:規則與結構分析。不執行程式,不用 AI。"),
            "time": qsTr("通常一分鐘內"),
            "use": qsTr("每次改完程式、接到 CI"),
            "has": [true, false, false, false, false]
        },
        {
            "key": "dynamic", "name": qsTr("實測"),
            "lead": qsTr("快速的全部,加上在副本上實際執行函式,和上次的結果比。不用 AI。"),
            "time": qsTr("第一次多幾分鐘,之後只跑改過的"),
            "use": qsTr("想抓邏輯改壞、又不想花 AI 費用"),
            "has": [true, true, false, false, false]
        },
        {
            "key": "standard", "name": qsTr("標準"),
            "lead": qsTr("實測的全部,加上 AI 逐檔審查,改過的行逐行看。"),
            "time": qsTr("每個檔案約 10 到 30 秒"),
            "use": qsTr("定期檢查、合併前"),
            "has": [true, true, true, false, false]
        },
        {
            "key": "deep", "name": qsTr("深度"),
            "lead": qsTr("標準的全部,加上跨檔案分析與反方審查。"),
            "time": qsTr("約標準的兩倍"),
            "use": qsTr("重要模組、覺得誤報太多時"),
            "has": [true, true, true, true, false]
        },
        {
            "key": "full", "name": qsTr("完整"),
            "lead": qsTr("深度的全部,AI 再替函式設計模擬資料、檢查身分與權限。"),
            "time": qsTr("最久;AI 費用最高"),
            "use": qsTr("上線前、要盡量補上規則測不到的部分"),
            "has": [true, true, true, true, true]
        }
    ]
    readonly property var features: [
        { "name": qsTr("規則、資料流、資料庫、架構"), "note": "" },
        { "name": qsTr("實際執行:行為基準與測試"), "note": "" },
        { "name": qsTr("AI 逐檔審查與摘要"), "note": "" },
        { "name": qsTr("跨檔案分析與反方審查"), "note": "" },
        { "name": qsTr("AI 設計模擬資料、檢查權限"), "note": "" }
    ]

    function cost(key) {
        if (key === "quick" || key === "dynamic")
            return qsTr("不用 AI,沒有費用")
        if (Backend.provider !== "claude")
            return qsTr("使用本機 Ollama,沒有費用")
        if (Backend.previewCost <= 0)
            return qsTr("依檔案數量而定")
        return qsTr("最多約 US$%1").arg((Backend.previewCost * (key === "full" ? 2.8 : key === "deep" ? 2.2 : 1)).toFixed(2))
    }

    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(1380, parent ? parent.width - 60 : 1380)
    height: Math.min(790, parent ? parent.height - 40 : 790)
    modal: true
    focus: true
    padding: 0
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside

    onAboutToShow: {
        mode = Backend.launchMode || Backend.projectDefaultMode       // AI 不能用時先選快速
        Backend.refreshTools()
    }

    Overlay.modal: Rectangle {
        color: Constants.scrim
        Behavior on opacity { NumberAnimation { duration: Backend.reduceMotion ? 0 : Constants.swap } }
    }

    background: Rectangle {
        radius: Constants.cardRadius + 2
        color: Constants.card
        border.width: 1
        border.color: Constants.line
    }

    // 對話框整個從上方一點點落下來,出現前大小就已經排好
    enter: Transition {
        ParallelAnimation {
            NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Backend.reduceMotion ? 0 : Constants.quick }
            NumberAnimation {
                property: "scale"; from: 0.985; to: 1; duration: Backend.reduceMotion ? 0 : Constants.travel
                easing.type: Easing.BezierSpline; easing.bezierCurve: Constants.arriveCurve
            }
        }
    }
    exit: Transition {
        NumberAnimation { property: "opacity"; from: 1; to: 0; duration: Backend.reduceMotion ? 0 : 110 }
    }

    contentItem: Item {
        Txt {
            id: title
            x: 32
            y: 28
            text: qsTr("要怎麼檢測 %1?").arg(Backend.projectName)
            font.pixelSize: Constants.sizeTitle + 2
            font.weight: Font.Bold
        }
        Txt {
            id: scope
            anchors.left: title.left
            anchors.top: title.bottom
            anchors.topMargin: 6
            color: Constants.inkMuted
            font.pixelSize: Constants.sizeSmall
            lineHeight: 1.4
            text: Backend.previewBusy ? qsTr("正在計算專案大小…")
                : Backend.previewFiles > 0
                  ? Constants.plural(qsTr("%1 個程式檔,%2 行。五種方式都不會修改你的程式;實測以上會在副本上執行。").arg(Backend.previewFiles)
                        .arg(Number(Backend.previewLines).toLocaleString(Qt.locale("zh_TW"), "f", 0)))
                  : qsTr("這個資料夾裡找不到支援的程式檔。請確認選的是程式碼的資料夾,或到「專案設定」檢查排除的資料夾。")
        }

        // ---- 三種方式並排 ----
        Row {
            id: columns
            x: 32
            anchors.top: scope.bottom
            anchors.topMargin: 20
            width: parent.width - 64
            spacing: 14

            Repeater {
                model: dialog.modes

                delegate: AbstractButton {
                    id: option

                    required property var modelData
                    readonly property bool chosen: dialog.mode === modelData.key

                    width: (columns.width - columns.spacing * 4) / 5
                    height: 420
                    hoverEnabled: true
                    Accessible.name: modelData.name

                    background: Rectangle {
                        radius: Constants.cardRadius
                        color: option.chosen ? Constants.primarySoft : option.hovered ? Constants.hover : Constants.raised
                        border.width: option.visualFocus ? 2 : 0
                        border.color: Constants.focus
                        Behavior on color { ColorAnimation { duration: Backend.reduceMotion ? 0 : Constants.quick } }
                    }

                    contentItem: Item {
                        // 選取圓點
                        Rectangle {
                            id: radio
                            x: 20
                            y: 22
                            width: 18; height: 18; radius: 9
                            color: Constants.card
                            border.width: option.chosen ? 6 : 1.5
                            border.color: option.chosen ? Constants.primary : Constants.inkGhost
                            Behavior on border.width { NumberAnimation { duration: Backend.reduceMotion ? 0 : Constants.quick } }
                        }
                        Txt {
                            anchors.left: radio.right
                            anchors.leftMargin: 10
                            anchors.verticalCenter: radio.verticalCenter
                            text: option.modelData.name
                            font.pixelSize: Constants.sizeTitle
                            font.weight: Font.Bold
                        }
                        Txt {
                            id: lead
                            x: 20
                            y: 56
                            width: parent.width - 40
                            height: 58
                            wrapMode: Text.WordWrap
                            text: option.modelData.lead
                            color: Constants.inkMuted
                            font.pixelSize: Constants.sizeSmall
                            lineHeight: 1.35
                        }

                        Column {
                            id: featureList
                            x: 20
                            y: 104
                            width: parent.width - 40
                            spacing: 8
                            Repeater {
                                model: dialog.features
                                delegate: Row {
                                    required property var modelData
                                    required property int index
                                    readonly property bool included: option.modelData.has[index]
                                    spacing: 8
                                    Icon {
                                        width: 16
                                        y: 2
                                        glyph: included ? Constants.icoCheck : Constants.icoCancel
                                        size: 12
                                        color: included ? Constants.ok : Constants.inkGhost
                                    }
                                    Txt {
                                        width: featureList.width - 24
                                        text: modelData.name
                                        wrapMode: Text.WordWrap
                                        font.pixelSize: Constants.sizeSmall
                                        color: included ? Constants.ink : Constants.inkFaint
                                    }
                                }
                            }
                        }

                        Rectangle {
                            x: 20
                            y: 224
                            width: parent.width - 40
                            height: 1
                            color: option.chosen ? Constants.tint(Constants.primary, 0.25) : Constants.line
                        }

                        Column {
                            x: 20
                            y: 238
                            width: parent.width - 40
                            spacing: 8
                            Repeater {
                                model: [
                                    { "label": qsTr("會執行"), "value": Constants.plural(qsTr("%1 項檢查").arg((Backend.modePlans[option.modelData.key] || { "ran": 0 }).ran)) },
                                    { "label": qsTr("時間"), "value": option.modelData.time },
                                    { "label": qsTr("費用"), "value": dialog.cost(option.modelData.key) },
                                    { "label": qsTr("適合"), "value": option.modelData.use }
                                ]
                                delegate: Item {
                                    required property var modelData
                                    width: parent.width
                                    height: Math.max(18, valueText.implicitHeight)
                                    Txt {
                                        width: 52
                                        text: modelData.label
                                        color: Constants.inkFaint
                                        font.pixelSize: Constants.sizeTiny
                                    }
                                    Txt {
                                        id: valueText
                                        x: 56
                                        width: parent.width - 56
                                        text: modelData.value
                                        wrapMode: Text.WordWrap
                                        font.pixelSize: Constants.sizeSmall
                                    }
                                }
                            }
                        }
                    }
                    onClicked: { dialog.mode = modelData.key; Backend.setScanMode(modelData.key) }
                }
            }
        }

        // ---- 這個專案在選到的方式下,有哪些不會執行 ----
        Column {
            id: notes
            x: 32
            anchors.top: columns.bottom
            anchors.topMargin: 16
            width: parent.width - 64
            spacing: 6

            Txt {
                width: parent.width
                wrapMode: Text.WordWrap
                font.pixelSize: Constants.sizeSmall
                text: Constants.plural(qsTr("全部 %1 項檢查裡,這個專案會執行 %2 項;%3 項不適用(專案裡沒有對應的檔案);%4 項不會執行。")
                          .arg(dialog.plan.total).arg(dialog.plan.ran).arg(dialog.plan.na).arg(dialog.plan.notrun))
            }
            Txt {
                width: parent.width
                visible: dialog.plan.missing.length > 0
                wrapMode: Text.WordWrap
                color: Constants.inkMuted
                font.pixelSize: Constants.sizeTiny
                lineHeight: 1.4
                text: qsTr("因為工具沒有安裝而不會執行:") + dialog.plan.missing.map(function (m) { return m.name }).join(Constants.listSep)
                      + qsTr("。檢測後到「檢查項目」頁可以看到每一項的原因和安裝方式。")
            }
            Txt {
                width: parent.width
                wrapMode: Text.WordWrap
                font.pixelSize: Constants.sizeTiny
                lineHeight: 1.4
                color: dialog.mode !== "quick" && dialog.mode !== "dynamic" && Backend.egressNotice.leavesMachine ? Constants.high : Constants.inkMuted
                text: dialog.mode === "quick" || dialog.mode === "dynamic" ? Backend.egressNotice.quick
                    : qsTr("程式碼會送到:%1。%2").arg(Backend.egressNotice.destination).arg(Backend.egressNotice.masking)
                      + (Backend.egressNotice.excludes.length > 0
                         ? qsTr("依專案設定,這些路徑不會送出:%1。").arg(Backend.egressNotice.excludes.join(Constants.listSep)) : "")
            }
            Txt {
                width: parent.width
                visible: dialog.needsKey
                wrapMode: Text.WordWrap
                color: Constants.critical
                font.pixelSize: Constants.sizeSmall
                text: qsTr("還沒有設定 Claude 金鑰,AI 審查會失敗。請先到左下角的「設定」貼上金鑰,或改選快速。")
            }
        }

        // ---- 範圍:全專案或按模組;略過已經沒問題的檔案 ----
        Rectangle {
            id: scopeBox
            x: 32
            anchors.bottom: buttons.top
            anchors.bottomMargin: 16
            width: parent.width - 64
            height: 92
            radius: Constants.cardRadius
            color: Constants.raised

            readonly property var scope: Backend.scanScope

            Row {
                id: scopeRow
                x: 18
                y: 12
                spacing: 14
                Txt {
                    anchors.verticalCenter: parent.verticalCenter
                    text: qsTr("範圍")
                    font.weight: Font.Bold
                }
                Segmented {
                    anchors.verticalCenter: parent.verticalCenter
                    segmentWidth: 96
                    options: [{ "key": "full", "label": qsTr("全專案") }, { "key": "modules", "label": qsTr("按模組") }]
                    value: scopeBox.scope.kind
                    enabled: scopeBox.scope.available
                    opacity: enabled ? 1 : 0.5
                    onChosen: function (key) {
                        Backend.setScanScopeKind(key)
                        if (key === "modules" && scopeBox.scope.modules.length === 0)
                            picker.open()
                    }
                }
                ActionButton {
                    anchors.verticalCenter: parent.verticalCenter
                    visible: scopeBox.scope.kind === "modules"
                    glyph: Constants.icoTabArchitecture
                    text: scopeBox.scope.modules.length > 0 ? qsTr("選擇模組(已選 %1 個)").arg(scopeBox.scope.modules.length)
                                                            : qsTr("選擇模組")
                    onClicked: picker.open()
                }
                SharpCheck {
                    anchors.verticalCenter: parent.verticalCenter
                    height: 34
                    checked: scopeBox.scope.skipClean
                    palette.windowText: Constants.ink
                    font.family: Constants.textFamily
                    font.pixelSize: Constants.sizeSmall
                    text: qsTr("略過已經沒問題、也沒有改過的檔案")
                    onToggled: Backend.setSkipClean(checked)
                }
                SharpCheck {
                    anchors.verticalCenter: parent.verticalCenter
                    height: 34
                    visible: scopeBox.scope.skipClean
                    checked: scopeBox.scope.keepRelated
                    palette.windowText: Constants.ink
                    font.family: Constants.textFamily
                    font.pixelSize: Constants.sizeSmall
                    text: qsTr("但有改過的模組的相關模組不略過")
                    onToggled: Backend.setKeepRelated(checked)
                }
            }
            Txt {
                x: 18
                anchors.top: scopeRow.bottom
                anchors.topMargin: 8
                width: parent.width - 36
                elide: Text.ElideRight
                maximumLineCount: 2
                wrapMode: Text.WordWrap
                color: scopeBox.scope.kind === "modules" && !scopeBox.scope.ready ? Constants.high : Constants.inkMuted
                font.pixelSize: Constants.sizeTiny
                lineHeight: 1.35
                text: !scopeBox.scope.available ? scopeBox.scope.reason
                    : scopeBox.scope.summary + (scopeBox.scope.skipClean
                        ? qsTr("略過的條件:檔案沒改過、上一次沒有待處理的問題、它匯入的檔案也沒改、檢查規則和上一次相同;不符合就照常檢測。")
                          + (scopeBox.scope.keepRelated ? qsTr("有改過的模組,以及匯入它或被它匯入的模組,裡面的檔案全部照常檢測。") : "")
                        : "")
            }
        }

        ModulePicker {
            id: picker
            objectName: "modulePicker"
        }

        Row {
            id: buttons
            anchors.right: parent.right
            anchors.rightMargin: 32
            anchors.bottom: parent.bottom
            anchors.bottomMargin: 26
            spacing: 10
            ActionButton {
                glyph: Constants.icoCancel
                text: qsTr("取消")
                onClicked: dialog.close()
            }
            // 不能按的時候,按鈕上直接寫原因(正在算專案大小、還沒選模組、資料夾裡沒有程式檔),並轉圈
            Spinner {
                visible: Backend.previewBusy
                anchors.verticalCenter: parent.verticalCenter
                width: 20; height: 20
            }
            ActionButton {
                primary: true
                glyph: Backend.previewBusy ? "" : Constants.icoPlay
                enabled: Backend.previewFiles > 0 && !Backend.previewBusy && Backend.scanScope.ready
                text: Backend.previewBusy ? qsTr("正在計算專案大小,完成後就可以開始…")
                    : Backend.previewFiles <= 0 ? qsTr("這個資料夾沒有可以檢測的程式檔")
                    : !Backend.scanScope.ready ? qsTr("請先選擇要檢測的模組")
                    : qsTr("開始%1檢測").arg(dialog.modes.filter(function (m) { return m.key === dialog.mode })[0].name)
                      + (Backend.scanScope.kind === "modules" ? Constants.plural(qsTr("(%1 個檔案)").arg(Backend.scanScope.files)) : "")
                onClicked: {
                    dialog.close()
                    Backend.startScan(dialog.mode)
                }
            }
        }
    }
}
