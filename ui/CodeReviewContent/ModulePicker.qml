import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 按模組檢測:挑這次要檢測的模組。
// 清單照「最需要檢測」排:改過的檔案、還沒處理的嚴重問題、被多少模組依賴。每一列說明它為什麼排在這裡。
// 可以請 AI 建議(只送統計數字,不送程式碼),也可以勾選「連同相關的模組一起檢測」。
Popup {
    id: picker

    readonly property var scope: Backend.scanScope
    // 只有打開時才讀:大型專案算一次模組統計要一點時間,不能在每次畫面更新時算
    readonly property var rows: picker.visible ? Backend.moduleOverview : []

    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(1080, parent ? parent.width - 80 : 1080)
    height: Math.min(720, parent ? parent.height - 60 : 720)

    property string view: "list"           // list、2d、3d:清單或結構圖
    modal: true
    focus: true
    padding: 0
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside

    Overlay.modal: Rectangle { color: Constants.scrim }

    background: Rectangle {
        radius: Constants.cardRadius + 2
        color: Constants.card
        border.width: 1
        border.color: Constants.line
    }

    enter: Transition {
        NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Backend.reduceMotion ? 0 : Constants.quick }
    }

    contentItem: Item {
        Txt {
            id: heading
            x: 28
            y: 24
            text: qsTr("選擇要檢測的模組")
            font.pixelSize: Constants.sizeTitle + 1
            font.weight: Font.Bold
        }
        // 清單,或用結構圖(2D、3D)看這次的範圍
        Segmented {
            anchors.right: parent.right
            anchors.rightMargin: 28
            anchors.verticalCenter: heading.verticalCenter
            segmentWidth: 96
            options: [{ "key": "list", "label": qsTr("清單") }, { "key": "2d", "label": qsTr("2D 結構圖") },
                      { "key": "3d", "label": qsTr("3D 結構圖") }]
            value: picker.view
            onChosen: function (key) { picker.view = key }
        }
        Txt {
            id: hint
            x: 28
            anchors.top: heading.bottom
            anchors.topMargin: 6
            width: parent.width - 56
            wrapMode: Text.WordWrap
            color: Constants.inkMuted
            font.pixelSize: Constants.sizeSmall
            lineHeight: 1.4
            text: qsTr("模組就是資料夾。排在前面的最需要檢測:看改過的檔案、還沒處理的嚴重問題,以及有多少模組依賴它。"
                       + "沒有選到的模組沿用上一次的結果,不會被當成已修好。")
        }

        Row {
            id: tools
            x: 28
            anchors.top: hint.bottom
            anchors.topMargin: 14
            spacing: 10
            ActionButton {
                text: qsTr("選最需要的 3 個")
                glyph: Constants.icoUp
                onClicked: Backend.selectTopModules(3)
            }
            ActionButton {
                glyph: Constants.icoSetAi
                enabled: !picker.scope.aiBusy && picker.rows.length > 0 && picker.scope.aiReady
                ToolTip.visible: hovered && !picker.scope.aiReady
                ToolTip.text: qsTr("還沒有設定 AI。請到設定頁選擇 AI 服務,或直接用算出來的優先順序。")
                text: picker.scope.aiBusy ? qsTr("AI 正在判斷…") : picker.scope.aiDone ? qsTr("重新請 AI 建議") : qsTr("請 AI 建議")
                onClicked: Backend.suggestModulesWithAi()
            }
            ActionButton {
                glyph: Constants.icoClearSelection
                text: qsTr("全部不選")
                enabled: picker.scope.modules.length > 0
                onClicked: Backend.setScanModules([])
            }
            SharpCheck {
                anchors.verticalCenter: parent.verticalCenter
                height: 34
                checked: picker.scope.related
                palette.windowText: Constants.ink
                font.family: Constants.textFamily
                font.pixelSize: Constants.sizeSmall
                text: qsTr("連同相關的模組一起檢測(它匯入的,以及匯入它的)")
                onToggled: Backend.setScanRelated(checked)
            }
        }
        Txt {
            id: aiNote
            x: 28
            anchors.top: tools.bottom
            anchors.topMargin: 8
            width: parent.width - 56
            visible: text !== ""
            wrapMode: Text.WordWrap
            font.pixelSize: Constants.sizeTiny
            color: picker.scope.aiError !== "" ? Constants.high : Constants.inkMuted
            text: picker.scope.aiError !== "" ? picker.scope.aiError
                : picker.scope.aiDone ? qsTr("已照 AI 的建議勾選前三個;AI 只看到每個模組的統計數字與名稱,沒有看到程式碼。")
                : picker.scope.aiReady ? qsTr("請 AI 建議時,只會送出每個模組的統計數字與名稱,不送程式碼;會用到少量 AI 費用。")
                : ""
        }

        Rectangle {
            id: listFrame
            x: 28
            anchors.top: aiNote.visible ? aiNote.bottom : tools.bottom
            anchors.topMargin: 12
            anchors.bottom: footer.top
            anchors.bottomMargin: 14
            width: parent.width - 56
            radius: Constants.radius
            color: Constants.raised
            clip: true

            ModuleMap {
                anchors.fill: parent
                visible: picker.view !== "list" && picker.visible
                mode: picker.view === "3d" ? "3d" : "2d"
            }

            ListView {
                id: list
                visible: picker.view === "list"
                anchors.fill: parent
                anchors.margins: 4
                model: picker.rows
                spacing: 2
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

                delegate: AbstractButton {
                    id: row
                    required property var modelData
                    width: list.width - 10
                    height: 58
                    hoverEnabled: true
                    Accessible.name: modelData.name
                    onClicked: Backend.toggleScanModule(modelData.key)

                    background: Rectangle {
                        radius: Constants.radius - 2
                        color: row.modelData.selected ? Constants.primarySoft
                             : row.modelData.viaRelated ? Constants.tint(Constants.primary, 0.06)
                             : row.hovered ? Constants.hover : "transparent"
                    }
                    contentItem: Item {
                        Rectangle {
                            id: box
                            x: 12
                            anchors.verticalCenter: parent.verticalCenter
                            width: 18; height: 18; radius: 4
                            color: row.modelData.selected ? Constants.primary : "transparent"
                            border.width: row.modelData.selected ? 0 : 1.5
                            border.color: row.modelData.viaRelated ? Constants.primary : Constants.inkGhost
                            Icon {
                                anchors.centerIn: parent
                                visible: row.modelData.selected || row.modelData.viaRelated
                                glyph: Constants.icoCheck
                                size: 11
                                color: row.modelData.selected ? Constants.primaryText : Constants.primary
                            }
                        }
                        Txt {
                            id: rank
                            anchors.left: box.right
                            anchors.leftMargin: 12
                            y: 9
                            width: 26
                            text: row.modelData.rank
                            color: Constants.inkFaint
                            font.pixelSize: Constants.sizeSmall
                        }
                        Txt {
                            id: name
                            anchors.left: rank.right
                            y: 8
                            width: Math.min(implicitWidth, parent.width * 0.42)
                            elide: Text.ElideMiddle
                            text: row.modelData.name
                            font.weight: Font.Bold
                        }
                        Txt {
                            anchors.left: name.right
                            anchors.leftMargin: 10
                            anchors.baseline: name.baseline
                            text: row.modelData.viaRelated ? qsTr("相關,會一起檢測")
                                : row.modelData.aiRank > 0 ? qsTr("AI 建議第 %1").arg(row.modelData.aiRank) : ""
                            color: Constants.primary
                            font.pixelSize: Constants.sizeTiny
                        }
                        Txt {
                            anchors.right: parent.right
                            anchors.rightMargin: 14
                            anchors.baseline: name.baseline
                            color: Constants.inkMuted
                            font.pixelSize: Constants.sizeTiny
                            text: Constants.plural(qsTr("%1 個檔案").arg(row.modelData.files))
                                  + (row.modelData.changed + row.modelData.added > 0
                                     ? qsTr(",%1 個改過或新加").arg(row.modelData.changed + row.modelData.added) : "")
                                  + (row.modelData.open > 0 ? Constants.plural(qsTr(",%1 個問題").arg(row.modelData.open)) : "")
                        }
                        Txt {
                            anchors.left: rank.right
                            y: 32
                            width: parent.width - x - 14
                            elide: Text.ElideRight
                            color: row.modelData.severe > 0 ? Constants.high : Constants.inkMuted
                            font.pixelSize: Constants.sizeTiny
                            text: (row.modelData.aiReason !== "" ? qsTr("AI:") + row.modelData.aiReason + qsTr("。") : "")
                                  + row.modelData.why
                                  + (row.modelData.usedByText !== "" ? qsTr(";被 %1 使用").arg(row.modelData.usedByText) : "")
                        }
                    }
                }

                Txt {
                    anchors.centerIn: parent
                    visible: list.count === 0
                    width: parent.width - 60
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.WordWrap
                    color: Constants.inkMuted
                    text: picker.scope.reason !== "" ? picker.scope.reason : qsTr("這個專案沒有模組。")
                }
            }
        }

        Item {
            id: footer
            x: 28
            anchors.bottom: parent.bottom
            anchors.bottomMargin: 22
            width: parent.width - 56
            height: 40
            Txt {
                anchors.verticalCenter: parent.verticalCenter
                width: parent.width - done.width - 20
                elide: Text.ElideRight
                color: picker.scope.ready ? Constants.ink : Constants.high
                font.pixelSize: Constants.sizeSmall
                text: picker.scope.summary
            }
            ActionButton {
                id: done
                glyph: Constants.icoCheck
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                primary: true
                text: qsTr("完成")
                onClicked: picker.close()
            }
        }
    }
}
