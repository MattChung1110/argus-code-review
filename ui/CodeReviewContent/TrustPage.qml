import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 可信度:這一頁回答「憑什麼相信這份結果」。
// 每個問題有多大把握、工具自己準不準、有沒有先檢查自己、程式碼送去了哪裡、哪些沒有檢查、誰改過什麼。
Flickable {
    id: page

    readonly property int side: Constants.side
    readonly property int full: width - side * 2
    readonly property int half: (full - Constants.gutter) / 2
    readonly property int third: (full - Constants.gutter * 2) / 3
    readonly property var counts: Backend.trustCounts
    readonly property int countTotal: Math.max(1, counts.confirmed + counts.likely + counts.review)
    readonly property var egress: Backend.aiEgress
    readonly property var bench: Backend.benchmark
    // 篩掉的誤報、每種檢測方式、CWE Top 25、不準的規則、稽核紀錄與驗算:大型專案要算 0.3 秒以上,
    // 在背景算(loading 時先顯示上一次的結果,蓋上「正在計算…」)

    readonly property var panels: Backend.trustPanels
    property string pendingRule: ""

    contentWidth: width
    contentHeight: stack.y + stack.height + side
    boundsBehavior: Flickable.StopAtBounds
    clip: true
    ScrollBar.vertical: ScrollBar {}

    component Fact: Item {
        property string label: ""
        property string value: ""
        property bool code: false
        width: parent ? parent.width : 0
        height: Math.max(22, valueText.height + 4)
        Txt {
            width: 132
            text: label
            muted: true
            font.pixelSize: Constants.sizeSmall
        }
        Txt {
            id: valueText
            x: 140
            width: parent.width - 140
            text: value
            wrapMode: Text.Wrap
            lineHeight: 1.35
            font.pixelSize: Constants.sizeSmall
            font.family: code ? Constants.codeFamily : Constants.textFamily
        }
    }

    component Level: Rectangle {
        property string label: ""
        property color tone: Constants.inkMuted
        width: levelText.width + 16
        height: 22
        radius: 11
        color: Constants.tint(tone, 0.16)
        Txt {
            id: levelText
            anchors.centerIn: parent
            text: label
            color: tone
            font.pixelSize: Constants.sizeTiny
            font.weight: Font.Bold
        }
    }

    Column {
        id: stack
        x: page.side
        y: 20
        width: page.full
        spacing: Constants.gutter

        Txt {
            visible: Backend.hasResults && !Backend.trustReady
            width: parent.width
            wrapMode: Text.WordWrap
            color: Constants.high
            lineHeight: 1.45
            text: qsTr("目前顯示的這一次檢測是在加入這些機制之前做的,所以沒有分級、自我檢查與外送紀錄。重新檢測一次就會有。")
        }

        // ---------- 每種檢測方式抓得到什麼;這次跑的是哪一種,抓到了什麼 ----------
        Card {
            id: modeCard
            readonly property var m: page.panels.modeCoverage
            width: parent.width
            height: modeRows.height + 94
            title: qsTr("每種檢測方式抓得到什麼")
            note: m.modeLabel ? qsTr("這次跑的是:%1檢測").arg(m.modeLabel) : ""

            Column {
                id: modeRows
                width: parent.width
                spacing: 0

                Item {
                    width: parent.width
                    height: 34
                    Repeater {
                        model: modeCard.m.modes
                        delegate: Rectangle {
                            required property var modelData
                            required property int index
                            readonly property bool current: index === modeCard.m.level
                            x: 470 + index * 62
                            width: 56
                            height: 24
                            radius: 12
                            color: current ? Constants.primarySoft : "transparent"
                            border.width: current ? 1 : 0
                            border.color: Constants.primary
                            Txt {
                                anchors.centerIn: parent
                                text: modelData.label
                                font.pixelSize: Constants.sizeSmall
                                font.weight: parent.current ? Font.Bold : Font.Normal
                                color: parent.current ? Constants.primaryStrong : Constants.inkMuted
                            }
                        }
                    }
                    Txt {
                        x: 470 + 5 * 62 + 24
                        y: 3
                        text: qsTr("這次的結果")
                        muted: true
                        font.pixelSize: Constants.sizeSmall
                    }
                }
                Repeater {
                    model: modeCard.m.rows
                    delegate: Item {
                        id: modeRow
                        required property var modelData
                        width: modeRows.width
                        // 標題換成兩行(英文常見)時,下面的「抓不到」跟著往下;右邊的結果換行時列也跟著長高
                        height: Math.max(46, missText.y + missText.height + 8, resultText.y + resultText.height + 8)
                        Rectangle { width: parent.width; height: 1; color: Constants.line; opacity: 0.6 }
                        Txt {
                            id: nameText
                            objectName: "modeRowName"
                            y: 9
                            width: 450
                            text: modeRow.modelData.name
                            wrapMode: Text.WordWrap
                            font.pixelSize: Constants.sizeSmall
                            font.weight: Font.Bold
                            color: modeRow.modelData.did ? Constants.ink : Constants.inkMuted
                        }
                        Txt {
                            id: missText
                            objectName: "modeRowMiss"
                            y: Math.max(28, nameText.y + nameText.height + 3)
                            width: 450
                            text: qsTr("抓不到:%1").arg(modeRow.modelData.miss)
                            wrapMode: Text.WordWrap
                            color: Constants.inkFaint
                            font.pixelSize: 11
                            lineHeight: 1.3
                        }
                        Repeater {
                            model: 5
                            delegate: Item {
                                required property int index
                                readonly property bool has: index >= modeRow.modelData.since
                                x: 470 + index * 62
                                y: 8
                                width: 56
                                height: 20
                                Rectangle {
                                    visible: index === modeCard.m.level
                                    anchors.fill: parent
                                    anchors.margins: -4
                                    radius: 6
                                    color: Constants.tint(Constants.primary, 0.07)
                                }
                                Icon {
                                    anchors.centerIn: parent
                                    visible: parent.has
                                    glyph: Constants.icoCheck
                                    size: 13
                                    color: index === modeCard.m.level ? Constants.primary : Constants.inkMuted
                                }
                                Rectangle {
                                    anchors.centerIn: parent
                                    visible: !parent.has
                                    width: 8
                                    height: 1
                                    color: Constants.inkGhost
                                }
                            }
                        }
                        Txt {
                            id: resultText
                            x: 470 + 5 * 62 + 24
                            y: 9
                            width: parent.width - x
                            wrapMode: Text.WordWrap
                            font.pixelSize: Constants.sizeSmall
                            font.weight: modeRow.modelData.did && modeRow.modelData.caught > 0 ? Font.Bold : Font.Normal
                            color: !modeRow.modelData.did ? Constants.inkFaint
                                 : modeRow.modelData.caught > 0 ? Constants.high : Constants.inkMuted
                            text: modeRow.modelData.text
                        }
                    }
                }
            }
        }

        // ---------- 這次的結果 ----------
        Row {
            width: parent.width
            spacing: Constants.gutter

            Card {
                width: page.third
                height: 350
                title: qsTr("每個問題有多大把握")

                Row {
                    id: tierBar
                    width: parent.width
                    height: 8
                    spacing: 2
                    Repeater {
                        model: [
                            { "n": page.counts.confirmed, "a": 1.0 },
                            { "n": page.counts.likely, "a": 0.55 },
                            { "n": page.counts.review, "a": 0.25 }
                        ]
                        delegate: Rectangle {
                            required property var modelData
                            visible: modelData.n > 0
                            width: (tierBar.width - 4) * modelData.n / page.countTotal
                            height: 8
                            radius: 4
                            color: Constants.tint(Constants.primary, modelData.a)
                        }
                    }
                }
                Column {
                    y: 24
                    width: parent.width
                    spacing: 12
                    Repeater {
                        model: [
                            { "label": qsTr("已確認"), "n": page.counts.confirmed, "a": 1.0,
                              "why": qsTr("兩個以上獨立來源指到同一處、結構上的事實,或用模擬資料重現過。") },
                            { "label": qsTr("很可能"), "n": page.counts.likely, "a": 0.55,
                              "why": qsTr("單一來源,但它看的是語法結構或資料流;或 AI 引用的程式碼核對無誤。") },
                            { "label": qsTr("需要人看"), "n": page.counts.review, "a": 0.25,
                              "why": qsTr("逐行比對的寫法規則、AI 信心不高,或被反方審查質疑過。") }
                        ]
                        delegate: Item {
                            required property var modelData
                            width: parent.width
                            height: 50
                            Rectangle {
                                y: 6
                                width: 10
                                height: 10
                                radius: 5
                                color: Constants.tint(Constants.primary, modelData.a)
                            }
                            Txt { x: 20; text: modelData.label; font.weight: Font.Bold }
                            Text {
                                textFormat: Text.PlainText
                                anchors.right: parent.right
                                text: modelData.n
                                font.family: Constants.numberFamily
                                font.pixelSize: Constants.sizeTitle
                                font.weight: Font.DemiBold
                                color: Constants.ink
                            }
                            Txt {
                                x: 20
                                y: 22
                                width: parent.width - 20
                                text: modelData.why
                                wrapMode: Text.WordWrap
                                muted: true
                                font.pixelSize: Constants.sizeTiny
                                lineHeight: 1.3
                            }
                        }
                    }
                }
            }

            Card {
                width: page.third
                height: 350
                title: qsTr("檢測前的自我檢查")
                note: Backend.selfCheck.total > 0 ? Backend.selfCheck.passed + " / " + Backend.selfCheck.total : ""

                Txt {
                    id: selfLead
                    width: parent.width
                    wrapMode: Text.WordWrap
                    lineHeight: 1.4
                    font.pixelSize: Constants.sizeSmall
                    color: Backend.selfCheck.ok ? Constants.inkMuted : Constants.high
                    text: Backend.selfCheck.total === 0 ? qsTr("每次檢測前,會先拿內建的已知問題樣本測一次各個檢查引擎。")
                        : Backend.selfCheck.ok ? qsTr("每個檢查引擎都抓到了內建的已知問題樣本,所以「沒有問題」是可信的。")
                        : qsTr("有檢查引擎沒抓到它應該抓到的樣本。這次的結果可能不完整,品質門檻不會顯示通過。")
                }
                Column {
                    anchors.top: selfLead.bottom
                    anchors.topMargin: 12
                    width: parent.width
                    spacing: 7
                    Repeater {
                        model: Backend.selfCheck.items
                        delegate: Item {
                            required property var modelData
                            width: parent.width
                            height: 20
                            Icon {
                                y: 3
                                glyph: modelData.ok ? Constants.icoCheck : Constants.icoWarning
                                size: 13
                                color: modelData.ok ? Constants.ok : Constants.high
                            }
                            Txt {
                                x: 22
                                width: parent.width - 22
                                text: modelData.name
                                elide: Text.ElideRight
                                font.pixelSize: Constants.sizeSmall
                            }
                        }
                    }
                }
            }

            Card {
                width: page.third
                height: 350
                title: qsTr("程式碼送去了哪裡")

                Txt {
                    id: egressEmpty
                    visible: page.egress.files === 0
                    width: parent.width
                    wrapMode: Text.WordWrap
                    muted: true
                    lineHeight: 1.45
                    text: page.egress.reused > 0
                          ? qsTr("這次沒有送出任何程式碼:檔案都沒有改,AI 的結果沿用上一次的。")
                          : qsTr("這次沒有送出任何程式碼。快速檢測不使用 AI;標準與深度檢測送出的內容會記在這裡。")
                }
                Column {
                    id: egressFacts
                    visible: page.egress.files > 0
                    width: parent.width
                    spacing: 6
                    Txt {
                        width: parent.width
                        wrapMode: Text.WordWrap
                        lineHeight: 1.4
                        font.pixelSize: Constants.sizeSmall
                        color: page.egress.leavesMachine ? Constants.high : Constants.ok
                        text: page.egress.destination
                    }
                    Item { width: 1; height: 4 }
                    Fact { label: qsTr("送出的檔案"); value: qsTr("%1 個,共 %2 KB").arg(page.egress.files).arg(Math.round(page.egress.bytes / 1024)) }
                    Fact { label: qsTr("沿用上次結果"); value: Constants.plural(qsTr("%1 個檔案沒有改,沒有重送").arg(page.egress.reused)) }
                    Fact { label: qsTr("送出前遮掉"); value: page.egress.maskedText || qsTr("沒有發現需要遮的資料") }
                    Fact { label: qsTr("依設定不送"); value: Constants.plural(qsTr("%1 個檔案").arg(page.egress.withheldTotal)) }
                }
                // AI 問答答得準不準:使用者在問答頁的評價(每個問題以最後一次為準)。放在上面內容的下方,不會疊在一起
                Txt {
                    y: (page.egress.files > 0 ? egressFacts.height : egressEmpty.height) + 14
                    width: parent.width
                    wrapMode: Text.WordWrap
                    muted: Backend.answerFeedback.rated === 0
                    font.pixelSize: Constants.sizeTiny
                    text: Backend.answerFeedback.rated === 0
                          ? qsTr("AI 問答還沒有人評過。在問答頁的回答下面按「有用」或「答錯了」,這裡會累計。")
                          : qsTr("AI 問答:你評過 %1 個回答,有用 %2 個、答錯 %3 個(答對 %4%)。")
                                .arg(Backend.answerFeedback.rated).arg(Backend.answerFeedback.useful)
                                .arg(Backend.answerFeedback.wrong)
                                .arg(Math.round(100 * Backend.answerFeedback.useful / Backend.answerFeedback.rated))
                }
            }
        }

        // ---------- 工具自己的準確度 ----------
        // ---------- 這次審查的範圍(第 2 代;Google eng-practices:說明看了哪些、沒看哪些) ----------
        Card {
            id: scopeCard
            objectName: "scopeCard"
            readonly property var scope: Backend.reviewScope
            visible: (scope.total || 0) > 0
            width: parent.width
            height: scopeColumn.implicitHeight + noteBelow + 78
            title: qsTr("這次審查的範圍")
            note: scope.aiUsed ? Constants.plural(qsTr("AI 看過 %1 / %2 個程式檔").arg(scope.aiSeen).arg(scope.total)) : qsTr("這次沒有用 AI")

            Column {
                id: scopeColumn
                width: parent.width
                spacing: 10
                Txt {
                    width: parent.width
                    wrapMode: Text.WordWrap
                    muted: true
                    lineHeight: 1.4
                    font.pixelSize: Constants.sizeSmall
                    text: qsTr("規則、資料流與結構檢查,每一個程式檔都有跑(略過的只有過大或產生出來的檔案:%1 個)。").arg(scopeCard.scope.skippedTotal || 0)
                          + (!scopeCard.scope.aiUsed ? qsTr("這次的檢測方式不用 AI。")
                             : (scopeCard.scope.unseenTotal || 0) === 0 ? Constants.plural(qsTr("AI 每一個程式檔都看過(沒有改的檔案沿用上次的結果:%1 個)。").arg(scopeCard.scope.reused || 0))
                             : qsTr("AI 只看了一部分;沒看過的檔案「沒有問題」不代表看過、沒有問題。"))
                }
                Repeater {
                    model: scopeCard.scope.byReason || []
                    delegate: Row {
                        required property var modelData
                        spacing: 12
                        Text {
                            textFormat: Text.PlainText
                            width: 60
                            horizontalAlignment: Text.AlignRight
                            text: modelData.count
                            font.family: Constants.numberFamily
                            font.pixelSize: Constants.sizeLead
                            font.weight: Font.DemiBold
                            color: Constants.ink
                        }
                        Txt { anchors.verticalCenter: parent.verticalCenter; text: qsTr("個程式檔:%1").arg(modelData.text) }
                    }
                }
                // AI 回報了、但沒有計入的(第 3 代,參考 feiskyer/github-review-pr:每一關篩掉幾個都要說)
                Txt {
                    visible: (scopeCard.scope.gates || []).length > 0
                    width: parent.width
                    wrapMode: Text.WordWrap
                    font.pixelSize: Constants.sizeSmall
                    text: qsTr("AI 回報了、但沒有計入的:%1").arg((scopeCard.scope.gates || []).map(function (g) {
                        return g.text + " " + g.count }).join(";"))
                }
                Txt {
                    visible: (scopeCard.scope.unseenTotal || 0) > 0
                    width: parent.width
                    wrapMode: Text.WordWrap
                    font.family: Constants.codeFamily
                    font.pixelSize: Constants.sizeTiny
                    color: Constants.inkFaint
                    text: (scopeCard.scope.unseen || []).slice(0, 12).map(function (u) { return u.path }).join("   ")
                          + ((scopeCard.scope.unseenTotal || 0) > 12 ? qsTr("  …還有 %1 個").arg(scopeCard.scope.unseenTotal - 12) : "")
                }
            }
        }

        // ---------- 常見誤報類別預篩(第 2 代;採用 Anthropic claude-code-security-review 的排除類別) ----------
        Card {
            id: noiseCard
            objectName: "noiseCard"
            readonly property var noise: page.panels.noiseFilter
            width: parent.width
            height: noiseColumn.implicitHeight + noteBelow + 78
            title: qsTr("篩掉的常見誤報")
            note: !noise.on ? qsTr("這個專案關掉了預篩")
                : noise.measured ? qsTr("這次 %1 個改列為僅供參考").arg(noise.total)
                : noise.preview ? qsTr("這次的檢測在預篩加入之前:如果預篩,會有 %1 個改列為僅供參考(下次檢測生效)").arg(noise.total)
                : qsTr("下次檢測開始預篩")

            Column {
                id: noiseColumn
                width: parent.width
                spacing: 12
                Txt {
                    width: parent.width
                    wrapMode: Text.WordWrap
                    muted: true
                    lineHeight: 1.4
                    font.pixelSize: Constants.sizeSmall
                    text: qsTr("AI 與逐行比對推測出來的問題,落在下面這幾類時常常是誤報:先改列為僅供參考(不計入評級與門檻),每一個都寫了原因。資料流追蹤、實際執行與漏洞資料庫找到的有證據,不篩。做法參考 Anthropic 的 claude-code-security-review(MIT 授權)。")
                }
                SharpCheck {
                    objectName: "noiseSwitch"
                    text: qsTr("預篩常見的誤報類別(這個專案)")
                    checked: noiseCard.noise.on
                    enabled: Backend.hasProject
                    onToggled: Backend.setNoiseFilter(checked)
                }
                // 依類別一列(第 2 代第 10 輪選定:原因與例子不用滑過去就看得到;小卡版本只在提示裡有原因,已移除)
                Repeater {
                    model: noiseCard.noise.rules
                    delegate: Item {
                        id: noiseRow
                        required property var modelData
                        width: noiseColumn.width
                        height: noiseRow.modelData.examples.length > 0 ? 54 : 36
                        SharpCheck {
                            id: ruleSwitch
                            y: 2
                            width: 260
                            text: noiseRow.modelData.label
                            checked: noiseRow.modelData.enabled
                            enabled: noiseCard.noise.on
                            Accessible.name: qsTr("預篩「%1」").arg(noiseRow.modelData.label)
                            onToggled: Backend.setNoiseRule(noiseRow.modelData.key, checked)
                        }
                        Txt {
                            x: 270
                            y: 6
                            width: parent.width - 370
                            elide: Text.ElideRight
                            muted: true
                            font.pixelSize: Constants.sizeSmall
                            text: noiseRow.modelData.why
                        }
                        Txt {
                            x: 270
                            y: 28
                            width: parent.width - 370
                            elide: Text.ElideRight
                            visible: noiseRow.modelData.examples.length > 0
                            font.family: Constants.codeFamily
                            font.pixelSize: Constants.sizeTiny
                            color: Constants.inkFaint
                            text: noiseRow.modelData.examples.map(function (e) { return e.location }).join("   ")
                        }
                        Text {
                            textFormat: Text.PlainText
                            anchors.right: parent.right
                            y: 2
                            text: noiseRow.modelData.count
                            font.family: Constants.numberFamily
                            font.pixelSize: Constants.sizeLead
                            font.weight: Font.DemiBold
                            color: noiseRow.modelData.count > 0 ? Constants.ink : Constants.inkGhost
                        }
                    }
                }
            }
        }

        Card {
            width: parent.width
            height: page.bench.ready ? Math.max(benchLeft.height, familyTable.height) + 94 : 170
            title: qsTr("這套工具自己準不準")
            note: page.bench.ready ? qsTr("上次量測:%1").arg(page.bench.at) : ""

            Column {
                visible: !page.bench.ready
                width: Math.min(parent.width, 720)
                spacing: 14
                Txt {
                    width: parent.width
                    wrapMode: Text.WordWrap
                    muted: true
                    lineHeight: 1.45
                    text: qsTr("內建一份已知答案的題庫:有問題的程式和同一件事的安全寫法。用和平常一樣的流程檢測它,就知道抓到幾題、誤報幾個。還沒有量過。")
                }
                ActionButton {
                    glyph: Constants.icoPlay
                    primary: true
                    enabled: !Backend.benchmarkBusy
                    text: Backend.benchmarkBusy ? qsTr("正在量…") : qsTr("量一次(約半分鐘)")
                    onClicked: Backend.runBenchmark()
                }
            }

            Column {
                id: benchLeft
                visible: page.bench.ready
                width: 400
                spacing: 16

                Row {
                    spacing: 36
                    Repeater {
                        model: page.bench.ready ? [
                            { "big": page.bench.overall.recallText, "label": qsTr("召回率"),
                              "sub": Constants.plural(qsTr("%1 題有問題,抓到 %2 題").arg(page.bench.overall.vulnerable).arg(page.bench.overall.caught)) },
                            { "big": page.bench.overall.precisionText, "label": qsTr("精確率"),
                              "sub": Constants.plural(qsTr("%1 題安全的寫法,誤報 %2 個").arg(page.bench.overall.safe).arg(page.bench.overall.falseAlarms)) }
                        ] : []
                        delegate: Column {
                            required property var modelData
                            spacing: 2
                            Txt { text: modelData.label; muted: true; font.pixelSize: Constants.sizeSmall }
                            Text {
                                textFormat: Text.PlainText
                                text: modelData.big
                                font.family: Constants.numberFamily
                                font.pixelSize: 44
                                font.weight: Font.DemiBold
                                color: Constants.ink
                            }
                            Txt { text: modelData.sub; muted: true; font.pixelSize: Constants.sizeTiny }
                        }
                    }
                }
                Txt {
                    width: parent.width
                    wrapMode: Text.WordWrap
                    muted: true
                    font.pixelSize: Constants.sizeTiny
                    lineHeight: 1.4
                    text: page.bench.note || ""
                }
                Column {
                    width: parent.width
                    spacing: 6
                    visible: page.bench.ready && page.bench.byTier.length > 0
                    Txt { text: qsTr("分級準不準"); font.weight: Font.Bold; font.pixelSize: Constants.sizeSmall }
                    Repeater {
                        model: page.bench.ready ? page.bench.byTier : []
                        delegate: Txt {
                            required property var modelData
                            width: benchLeft.width
                            wrapMode: Text.WordWrap
                            font.pixelSize: Constants.sizeTiny
                            lineHeight: 1.35
                            muted: true
                            text: qsTr("%1:報出 %2 個,其中 %3 個是對的(%4)").arg(modelData.label).arg(modelData.reported)
                                      .arg(modelData.correct).arg(modelData.precisionText)
                        }
                    }
                }
                Column {
                    width: parent.width
                    spacing: 6
                    visible: page.bench.ready && page.bench.missed.length > 0
                    Txt { text: qsTr("題庫裡抓不到的題目"); font.weight: Font.Bold; font.pixelSize: Constants.sizeSmall }
                    Repeater {
                        model: page.bench.ready ? page.bench.missed : []
                        delegate: Txt {
                            required property var modelData
                            width: benchLeft.width
                            wrapMode: Text.WordWrap
                            font.pixelSize: Constants.sizeTiny
                            lineHeight: 1.35
                            color: Constants.high
                            text: modelData.name + (modelData.note ? qsTr("(%1)").arg(modelData.note) : "")
                        }
                    }
                }
                Column {
                    width: parent.width
                    spacing: 6
                    visible: page.bench.ready && page.bench.falseAlarms.length > 0
                    Txt { text: qsTr("誤報的題目"); font.weight: Font.Bold; font.pixelSize: Constants.sizeSmall }
                    Repeater {
                        model: page.bench.ready ? page.bench.falseAlarms : []
                        delegate: Txt {
                            required property var modelData
                            width: benchLeft.width
                            wrapMode: Text.WordWrap
                            font.pixelSize: Constants.sizeTiny
                            lineHeight: 1.35
                            muted: true
                            text: modelData.name + "  " + modelData.rule
                        }
                    }
                }
                ActionButton {
                    glyph: Constants.icoPlay
                    enabled: !Backend.benchmarkBusy
                    text: Backend.benchmarkBusy ? qsTr("正在量…") : qsTr("重新量一次")
                    onClicked: Backend.runBenchmark()
                }
            }

            Column {
                id: familyTable
                visible: page.bench.ready
                anchors.left: benchLeft.right
                anchors.leftMargin: 48
                anchors.right: parent.right
                spacing: 0

                Item {
                    width: parent.width
                    height: 26
                    Repeater {
                        model: [qsTr("題數"), qsTr("召回率"), qsTr("精確率"), qsTr("漏掉"), qsTr("誤報")]
                        delegate: Txt {
                            required property string modelData
                            required property int index
                            x: familyTable.width - (5 - index) * 76
                            width: 70
                            horizontalAlignment: Text.AlignRight
                            text: modelData
                            muted: true
                            font.pixelSize: Constants.sizeTiny
                        }
                    }
                }
                Repeater {
                    model: page.bench.ready ? page.bench.families : []
                    delegate: Item {
                        id: familyRow
                        required property var modelData
                        width: familyTable.width
                        height: 26
                        Txt {
                            width: parent.width - 5 * 76 - 8
                            text: familyRow.modelData.label
                            elide: Text.ElideRight
                            font.pixelSize: Constants.sizeSmall
                        }
                        Repeater {
                            model: [familyRow.modelData.cases, familyRow.modelData.recallText, familyRow.modelData.precisionText,
                                    familyRow.modelData.missed, familyRow.modelData.falseAlarms]
                            delegate: Text {
                                required property var modelData
                                required property int index
                                x: familyRow.width - (5 - index) * 76
                                width: 70
                                horizontalAlignment: Text.AlignRight
                                text: modelData
                                font.family: Constants.numberFamily
                                font.pixelSize: Constants.sizeBody
                                color: index >= 3 && modelData > 0 ? Constants.high : index === 0 ? Constants.inkMuted : Constants.ink
                            }
                        }
                    }
                }
            }
        }

        // ---------- 植入測試:在這個專案上,新寫出來的 bug 抓得到嗎 ----------
        Card {
            id: seededCard
            readonly property var s: Backend.seededTest
            readonly property var p: Backend.seededProgress
            width: parent.width
            height: Math.max(seededLeft.height, s.ready ? seedRows.height : 0) + 94
            title: qsTr("在這個專案上,新寫出來的 bug 抓得到嗎")
            note: p.busy ? qsTr("測試進行中") : s.ready ? qsTr("上次測試:%1").arg(s.at) : ""

            Column {
                id: seededLeft
                width: 500
                spacing: 12
                Txt {
                    width: parent.width
                    wrapMode: Text.WordWrap
                    muted: true
                    lineHeight: 1.45
                    font.pixelSize: Constants.sizeSmall
                    text: qsTr("把專案複製一份,在副本裡隨機挑位置放進已知的 bug(改壞既有的程式,以及新增有資安問題的程式),再檢測一次,看每一個有沒有被當成新問題報出來。原本的專案不會被更動。")
                }

                // 進行中:第幾步、這一步在做什麼、已經跑了多久。每秒更新,所以看得出來還在跑
                Rectangle {
                    visible: seededCard.p.busy
                    width: parent.width
                    height: runColumn.height + 28
                    radius: Constants.radius
                    color: Constants.raised
                    border.width: 1
                    border.color: Constants.tint(Constants.primary, 0.35)
                    Column {
                        id: runColumn
                        x: 14; y: 14
                        width: parent.width - 28
                        spacing: 8
                        Row {
                            spacing: 10
                            Spinner { width: 18; height: 18; anchors.verticalCenter: parent.verticalCenter }
                            Txt {
                                anchors.verticalCenter: parent.verticalCenter
                                text: seededCard.p.withAi ? qsTr("正在跑(含 AI)") : qsTr("正在跑(不含 AI)")
                                font.weight: Font.Bold
                            }
                            Txt {
                                anchors.verticalCenter: parent.verticalCenter
                                muted: true
                                font.family: Constants.numberFamily
                                text: qsTr("已經跑了 %1").arg(seededCard.p.elapsed)
                            }
                        }
                        Rectangle {
                            width: parent.width
                            height: 6
                            radius: 3
                            color: Constants.track
                            Rectangle {
                                width: Math.max(6, parent.width * seededCard.p.fraction)
                                height: parent.height
                                radius: 3
                                color: Constants.primary
                                Behavior on width { NumberAnimation { duration: Backend.reduceMotion ? 0 : 300 } }
                            }
                        }
                        Txt {
                            width: parent.width
                            wrapMode: Text.WordWrap
                            font.pixelSize: Constants.sizeSmall
                            text: seededCard.p.index > 0 ? qsTr("第 %1 步,共 %2 步:%3").arg(seededCard.p.index).arg(seededCard.p.total).arg(seededCard.p.title)
                                                          : seededCard.p.title
                        }
                        Txt {
                            width: parent.width
                            visible: seededCard.p.detail !== ""
                            elide: Text.ElideMiddle
                            muted: true
                            font.pixelSize: Constants.sizeTiny
                            text: seededCard.p.detail
                        }
                        Txt {
                            width: parent.width
                            wrapMode: Text.WordWrap
                            color: Constants.inkFaint
                            font.pixelSize: Constants.sizeTiny
                            text: seededCard.p.withAi ? qsTr("含 AI 時通常要十分鐘以上,大部分時間花在第 2 步和第 4 步的 AI 審查。可以切到別的頁面,不會中斷。")
                                                      : qsTr("通常幾分鐘。可以切到別的頁面,不會中斷。")
                        }
                    }
                }

                Row {
                    visible: seededCard.s.ready
                    spacing: 26
                    Repeater {
                        model: seededCard.s.ready ? [
                            { "big": seededCard.s.total.caught + " / " + seededCard.s.total.planted, "label": qsTr("抓到") },
                            { "big": "" + seededCard.s.total.program, "label": qsTr("程式抓到") },
                            { "big": seededCard.s.withAi ? "" + seededCard.s.total.ai : "—", "label": qsTr("AI 抓到") },
                            { "big": "" + (seededCard.s.total.missed + seededCard.s.total.weak), "label": qsTr("沒抓到") }
                        ] : []
                        delegate: Column {
                            required property var modelData
                            spacing: 2
                            Txt { text: modelData.label; muted: true; font.pixelSize: Constants.sizeSmall }
                            Text {
                                textFormat: Text.PlainText
                                text: modelData.big
                                font.family: Constants.numberFamily
                                font.pixelSize: 28
                                font.weight: Font.DemiBold
                                color: Constants.ink
                            }
                        }
                    }
                }

                // 每一類:植入幾個、程式抓到幾個、AI 抓到幾個、沒抓到幾個
                Column {
                    visible: seededCard.s.ready
                    width: parent.width
                    spacing: 0
                    Item {
                        width: parent.width
                        height: 26
                        Repeater {
                            model: [qsTr("植入"), qsTr("程式"), "AI", qsTr("沒抓到")]
                            delegate: Txt {
                                required property string modelData
                                required property int index
                                x: seededLeft.width - 232 + index * 58
                                width: 58
                                horizontalAlignment: Text.AlignRight
                                muted: true
                                font.pixelSize: Constants.sizeTiny
                                text: modelData
                            }
                        }
                    }
                    Repeater {
                        model: seededCard.s.ready ? seededCard.s.kinds : []
                        delegate: Item {
                            id: kindRow
                            required property var modelData
                            width: seededLeft.width
                            height: 30
                            Rectangle { width: parent.width; height: 1; color: Constants.line }
                            Txt {
                                anchors.verticalCenter: parent.verticalCenter
                                width: seededLeft.width - 240
                                elide: Text.ElideRight
                                font.pixelSize: Constants.sizeSmall
                                text: kindRow.modelData.label
                            }
                            Repeater {
                                model: [kindRow.modelData.planted, kindRow.modelData.program,
                                        seededCard.s.withAi ? kindRow.modelData.ai : "—", kindRow.modelData.missed + kindRow.modelData.weak]
                                delegate: Txt {
                                    required property var modelData
                                    required property int index
                                    x: seededLeft.width - 232 + index * 58
                                    width: 58
                                    anchors.verticalCenter: parent.verticalCenter
                                    horizontalAlignment: Text.AlignRight
                                    font.family: Constants.numberFamily
                                    font.pixelSize: Constants.sizeBody
                                    color: index === 3 && modelData > 0 ? Constants.high : index === 2 ? Constants.primary : Constants.ink
                                    text: "" + modelData
                                }
                            }
                        }
                    }
                }
                Txt {
                    visible: seededCard.s.ready
                    width: parent.width
                    wrapMode: Text.WordWrap
                    muted: true
                    font.pixelSize: Constants.sizeTiny
                    lineHeight: 1.4
                    text: (seededCard.s.withAi ? qsTr("同一個 bug 可能程式和 AI 都抓到(%1 個),所以兩欄相加會超過抓到的總數。只有 AI 抓到的有 %2 個,只有程式抓到的有 %3 個。")
                                                      .arg(seededCard.s.total.both).arg(seededCard.s.total.aiOnly).arg(seededCard.s.total.programOnly)
                                                : qsTr("上次沒有用 AI,所以 AI 那一欄是空的。"))
                          + qsTr("抓到的比例 95% 信賴區間:%1。").arg(seededCard.s.total.interval || "—")
                          + (seededCard.s.total.hintOnly > 0 ? Constants.plural(qsTr("另外有 %1 個沒抓到的,有收到「這一行的邏輯被改了」的提醒,要人確認,不算抓到。").arg(seededCard.s.total.hintOnly)) : "")
                }
                Repeater {
                    model: seededCard.s.ready ? seededCard.s.notes : []
                    delegate: Txt {
                        required property string modelData
                        width: seededLeft.width
                        wrapMode: Text.WordWrap
                        muted: true
                        font.pixelSize: Constants.sizeTiny
                        lineHeight: 1.4
                        text: modelData
                    }
                }
                Row {
                    spacing: 10
                    visible: !seededCard.p.busy
                    ActionButton {
                        glyph: Constants.icoPlay
                        primary: !seededCard.s.ready
                        text: seededCard.s.ready ? qsTr("重新測一次(不含 AI)") : qsTr("植入並檢測(幾分鐘)")
                        onClicked: Backend.runSeededTest(false)
                    }
                    ActionButton {
                        glyph: Constants.icoSetAi
                        text: qsTr("連 AI 一起測")
                        onClicked: aiSeedDialog.open()
                    }
                }
            }

            Column {
                id: seedRows
                visible: seededCard.s.ready
                anchors.left: seededLeft.right
                anchors.leftMargin: 44
                anchors.right: parent.right
                spacing: 2
                Item {
                    width: parent.width
                    height: 24
                    Txt { x: 0; width: 44; horizontalAlignment: Text.AlignHCenter; muted: true; font.pixelSize: Constants.sizeTiny; text: qsTr("程式") }
                    Txt { x: 44; width: 44; horizontalAlignment: Text.AlignHCenter; muted: true; font.pixelSize: Constants.sizeTiny; text: "AI" }
                    Txt { x: 100; muted: true; font.pixelSize: Constants.sizeTiny; text: qsTr("植入的 bug,以及抓到它的檢查") }
                }
                Repeater {
                    model: seededCard.s.ready ? seededCard.s.seeds : []
                    delegate: Item {
                        id: seedRow
                        required property var modelData
                        readonly property bool none: seedRow.modelData.outcome !== "caught"
                        width: seedRows.width
                        height: seedRow.modelData.why ? 42 : 26
                        Txt {
                            y: 21
                            x: 100
                            width: parent.width - 100
                            visible: (seedRow.modelData.why || "") !== ""
                            text: seedRow.modelData.why || ""
                            elide: Text.ElideRight
                            color: Constants.inkFaint
                            font.pixelSize: 11
                        }
                        Txt {
                            x: 0; width: 44
                            horizontalAlignment: Text.AlignHCenter
                            text: seedRow.modelData.program ? "✓" : "—"
                            font.weight: Font.Bold
                            color: seedRow.modelData.program ? Constants.ok : seedRow.none ? Constants.high : Constants.inkGhost
                        }
                        Txt {
                            x: 44; width: 44
                            horizontalAlignment: Text.AlignHCenter
                            text: seedRow.modelData.ai ? "✓" : "—"
                            font.weight: Font.Bold
                            color: seedRow.modelData.ai ? Constants.primary : seedRow.none && seededCard.s.withAi ? Constants.high : Constants.inkGhost
                        }
                        Txt {
                            anchors.left: parent.left
                            anchors.leftMargin: 100
                            anchors.right: seedWhere.left
                            anchors.rightMargin: 12
                            text: seedRow.modelData.label + (seedRow.modelData.by.length > 0 ? "  " + seedRow.modelData.by.join(Constants.listSep) : "")
                            elide: Text.ElideRight
                            font.pixelSize: Constants.sizeSmall
                            color: seedRow.none ? Constants.high : Constants.ink
                        }
                        Txt {
                            id: seedWhere
                            anchors.right: parent.right
                            width: Math.min(implicitWidth, 240)
                            text: seedRow.modelData.path + ":" + seedRow.modelData.line
                            elide: Text.ElideMiddle
                            muted: true
                            font.family: Constants.codeFamily
                            font.pixelSize: Constants.sizeTiny
                        }
                    }
                }
            }
        }

        // ---------- 行為基準與專案的測試 ----------
        Card {
            width: parent.width
            height: dynamicColumn.height + 94
            title: qsTr("實際執行過的檢查")
            note: qsTr("邏輯錯誤靠這兩項;都在專案的副本上執行")

            Column {
                id: dynamicColumn
                width: parent.width
                spacing: 8
                readonly property var b: Backend.behaviourState
                readonly property var t: Backend.projectTests
                Fact {
                    label: qsTr("行為基準")
                    value: !Backend.behaviourOn ? qsTr("已在專案設定關閉。")
                         : !dynamicColumn.b.ready ? qsTr("還沒有建立。下一次檢測會替每個函式記下基準。")
                         : Constants.plural(qsTr("%1 個函式、%2 組模擬資料。這次重新執行 %3 組(%4 秒),%5 組和基準不同%6%7。")
                               .arg(dynamicColumn.b.functions).arg(dynamicColumn.b.cases).arg(dynamicColumn.b.ran)
                               .arg(dynamicColumn.b.seconds).arg(dynamicColumn.b.changed)
                               .arg(dynamicColumn.b.unstable > 0 ? qsTr(";%1 組每次結果都不一樣,不比").arg(dynamicColumn.b.unstable) : "")
                               .arg(dynamicColumn.b.pending > 0 ? qsTr(";%1 組超過時間上限,留到下一次").arg(dynamicColumn.b.pending) : ""))
                }
                Fact {
                    label: qsTr("AI 設計的資料")
                    value: (dynamicColumn.b.aiFunctions || 0) > 0
                           ? Constants.plural(qsTr("%1 個函式另外有 AI 設計的模擬資料,用來走到固定資料走不到的分支。這次新問了 %2 個。")
                                 .arg(dynamicColumn.b.aiFunctions).arg(dynamicColumn.b.aiAsked || 0))
                           : qsTr("還沒有。用深度檢測時,AI 會讀函式、設計能走到更多分支的模擬資料(每次最多 40 個函式,每個函式只問一次)。")
                }
                Fact {
                    label: qsTr("這次改的行")
                    visible: (Backend.changes.linesNote || "") !== ""
                    value: Backend.changes.linesNote || ""
                }
                Fact {
                    label: qsTr("執行到多少")
                    visible: Backend.reach.known
                    value: !Backend.reach.measured ? qsTr("這次沒有實測,所以不知道。")
                         : Backend.reach.functions === 0 ? qsTr("專案裡沒有可以量的 Python 函式。")
                         : Backend.reach.neverTotal === 0 ? Constants.plural(qsTr("%1 個函式全部都被實際執行到。有執行到不代表每個分支都走過;測試檔不計入。").arg(Backend.reach.functions))
                         : Constants.plural(qsTr("%1 個函式裡有 %2 個被實際執行到(%3%)。另外 %4 個從來沒有被執行過:它們的邏輯錯了,行為比對不會發現。有執行到也不代表每個分支都走過;測試檔不計入。")
                               .arg(Backend.reach.functions).arg(Backend.reach.ran).arg(Backend.reach.percent).arg(Backend.reach.neverTotal))
                }
                Fact {
                    label: qsTr("大型專案")
                    visible: Backend.limitsNote !== ""
                    value: Backend.limitsNote
                }
                Fact {
                    label: qsTr("專案的測試")
                    value: dynamicColumn.t.state === "off" ? qsTr("沒有執行(在專案設定打開)。")
                         : dynamicColumn.t.state === "passed" ? qsTr("%1 個全部通過(%2 秒)。").arg(dynamicColumn.t.passed).arg(dynamicColumn.t.seconds)
                         : dynamicColumn.t.state === "failed" ? qsTr("%1 個失敗,%2 個通過。").arg(dynamicColumn.t.failed).arg(dynamicColumn.t.passed)
                         : dynamicColumn.t.state === "broken" ? qsTr("%1 個跑不起來。%2").arg(dynamicColumn.t.errors)
                               .arg((dynamicColumn.t.missing || []).length > 0 ? qsTr("缺少套件:%1").arg(dynamicColumn.t.missing.join(Constants.listSep)) : "")
                         : dynamicColumn.t.state === "timeout" ? qsTr("沒有在時限內跑完。")
                         : dynamicColumn.t.state === "none" ? qsTr("沒有收集到任何測試。") : qsTr("沒有執行:找不到 pytest 或指定的指令。請安裝 pytest,或在「專案設定」填測試指令。")
                }
                Txt {
                    width: parent.width
                    wrapMode: Text.WordWrap
                    muted: true
                    font.pixelSize: Constants.sizeTiny
                    lineHeight: 1.4
                    text: qsTr("行為基準不知道什麼是「對的」,只知道「和以前不一樣」。故意改的行為也會被報出來;把那個問題標記為接受風險,下次檢測就會把現在的行為當成新的基準。")
                }
            }
        }

        // ---------- 檢測最弱的地方 ----------
        Card {
            width: parent.width
            height: weakColumn.height + 94
            visible: Backend.riskMap.length > 0 || (Backend.reach.measured && Backend.reach.neverTotal > 0)
            title: qsTr("最可能還藏著問題的地方")
            note: qsTr("不是已經找到問題,是檢測在這裡最弱;值得由人再看一次")

            Column {
                id: weakColumn
                width: parent.width
                spacing: 6

                Repeater {
                    model: Backend.riskMap
                    delegate: Item {
                        width: weakColumn.width
                        height: Math.max(34, riskText.height + 12)
                        Rectangle {
                            id: riskBar
                            anchors.verticalCenter: parent.verticalCenter
                            width: 46; height: 22; radius: 4
                            color: Constants.alpha(Constants.white, 0.05)
                            border.width: 1
                            border.color: modelData.score >= 60 ? Constants.high : modelData.score >= 40 ? Constants.medium : Constants.line
                            Txt {
                                anchors.centerIn: parent
                                text: modelData.score
                                font.pixelSize: Constants.sizeSmall
                            }
                        }
                        Txt {
                            id: riskPath
                            anchors.left: riskBar.right; anchors.leftMargin: 12
                            anchors.verticalCenter: parent.verticalCenter
                            width: Math.min(implicitWidth, parent.width * 0.36)
                            elide: Text.ElideMiddle
                            text: modelData.path
                            font.family: Constants.codeFamily
                            font.pixelSize: Constants.sizeSmall
                        }
                        Txt {
                            id: riskText
                            anchors.left: riskPath.right; anchors.leftMargin: 14
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            wrapMode: Text.WordWrap
                            muted: true
                            text: modelData.reasonText
                            font.pixelSize: Constants.sizeSmall
                        }
                    }
                }
                Txt {
                    width: parent.width
                    visible: Backend.reach.measured && Backend.reach.neverTotal > 0
                    topPadding: 8
                    text: qsTr("沒有被執行到的函式(最長的在前面,共 %1 個)").arg(Backend.reach.neverTotal)
                    font.pixelSize: Constants.sizeSmall
                }
                Flow {
                    width: parent.width
                    spacing: 6
                    visible: Backend.reach.measured && Backend.reach.neverTotal > 0
                    Repeater {
                        model: Backend.reach.never || []
                        delegate: Rectangle {
                            width: neverText.implicitWidth + 16
                            height: 24
                            radius: 4
                            color: Constants.chipIdle
                            border.width: 1
                            border.color: Constants.line
                            Txt {
                                id: neverText
                                anchors.centerIn: parent
                                muted: true
                                text: modelData.name + "  " + modelData.location
                                font.family: Constants.codeFamily
                                font.pixelSize: Constants.sizeTiny
                            }
                        }
                    }
                }
                Txt {
                    width: parent.width
                    wrapMode: Text.WordWrap
                    muted: true
                    topPadding: 4
                    font.pixelSize: Constants.sizeTiny
                    lineHeight: 1.4
                    text: qsTr("分數是幾個理由相加:分支多、被很多檔案依賴、這次改過、有函式沒被執行到、已經有問題。分數高不代表有錯,代表這裡出錯時最不容易被自動檢查發現。")
                }
            }
        }

        // ---------- 專案的體質與供應鏈 ----------
        Card {
            width: parent.width
            height: bodyColumn.height + 94
            visible: Backend.projectMetrics.known
            title: qsTr("專案的體質")
            note: qsTr("這些不算問題,但看得出這個專案好不好維護")

            Column {
                id: bodyColumn
                width: parent.width
                spacing: 8
                readonly property var m: Backend.projectMetrics
                Fact {
                    label: qsTr("說明文字")
                    value: bodyColumn.m.public === 0 ? qsTr("沒有公開的 Python 函式。")
                         : Constants.plural(qsTr("%1 個公開的函式裡,%2 個有寫說明(%3%)。").arg(bodyColumn.m.public).arg(bodyColumn.m.documented).arg(bodyColumn.m.docPercent))
                }
                Fact {
                    label: qsTr("型別標註")
                    value: bodyColumn.m.functions === 0 ? qsTr("沒有 Python 函式。")
                         : Constants.plural(qsTr("%1 個函式裡,%2 個的參數與回傳值都有標型別(%3%)。沒有標的,型別檢查看不到裡面的錯。")
                               .arg(bodyColumn.m.functions).arg(bodyColumn.m.annotated).arg(bodyColumn.m.typePercent))
                }
                Fact {
                    label: qsTr("測試")
                    value: Constants.plural(qsTr("%1 個測試函式;測試有 %2 行,程式有 %3 行(每 1 行程式有 %4 行測試)。")
                               .arg(bodyColumn.m.tests).arg(bodyColumn.m.testLines).arg(bodyColumn.m.codeLines).arg(bodyColumn.m.testRatio))
                }
                Fact {
                    label: qsTr("對外的路由")
                    visible: bodyColumn.m.routes > 0
                    value: Constants.plural(qsTr("%1 個路由,其中 %2 個找得到身分檢查。找不到的不一定有問題(可能本來就公開,或檢查做在別的地方)。")
                               .arg(bodyColumn.m.routes).arg(bodyColumn.m.routesProtected))
                }
                Fact {
                    label: qsTr("註解略過的")
                    value: Backend.suppressedTotal === 0 ? qsTr("沒有。程式裡可以用 # argus: ignore[規則代號] 理由 略過某一行的問題;略過的都會列在這裡。")
                         : Constants.plural(qsTr("程式裡的註解略過了 %1 個問題:%2").arg(Backend.suppressedTotal)
                               .arg(Backend.suppressedList.slice(0, 6).map(function (r) { return r.rule + " " + r.location + "(" + r.reason + ")" }).join(";")))
                           + (Backend.suppressedTotal > 6 ? qsTr("…") : "")
                }
                Row {
                    spacing: 12
                    topPadding: 4
                    ActionButton {
                        glyph: Constants.icoExport
                        implicitHeight: 34
                        text: qsTr("匯出 SBOM")
                        onClicked: Backend.exportSbom()
                    }
                    Txt {
                        anchors.verticalCenter: parent.verticalCenter
                        muted: true
                        font.pixelSize: Constants.sizeTiny
                        text: qsTr("軟體物料清單(CycloneDX 1.6):專案宣告用了哪些套件。只列專案自己宣告的,不含間接相依的。")
                    }
                }
            }
        }

        // ---------- 涵蓋範圍 ----------
        Card {
            width: parent.width
            height: coverageRows.height + 94
            title: qsTr("哪些有檢查,哪些沒有")
            note: qsTr("對照 OWASP Top 10(2021)")

            Column {
                id: coverageRows
                width: parent.width
                spacing: 14
                Repeater {
                    model: Backend.owaspCoverage
                    delegate: Item {
                        id: coverageRow
                        required property var modelData
                        width: coverageRows.width
                        height: Math.max(24, coverageText.height)
                        Txt {
                            width: 34
                            text: coverageRow.modelData.id
                            muted: true
                            font.family: Constants.numberFamily
                        }
                        Txt {
                            x: 40
                            width: 220
                            text: coverageRow.modelData.name
                            elide: Text.ElideRight
                            font.weight: Font.Bold
                        }
                        Level {
                            x: 270
                            label: Constants.tx(coverageRow.modelData.levelLabel)
                            tone: coverageRow.modelData.level === "covered" ? Constants.ok
                                : coverageRow.modelData.level === "partial" ? Constants.medium : Constants.high
                        }
                        Column {
                            id: coverageText
                            x: 380
                            width: parent.width - 380
                            spacing: 3
                            Txt {
                                width: parent.width
                                wrapMode: Text.WordWrap
                                font.pixelSize: Constants.sizeSmall
                                lineHeight: 1.35
                                text: coverageRow.modelData.how + (coverageRow.modelData.note ? " " + coverageRow.modelData.note : "")
                            }
                            Txt {
                                width: parent.width
                                wrapMode: Text.WordWrap
                                muted: true
                                font.pixelSize: Constants.sizeTiny
                                lineHeight: 1.35
                                text: qsTr("沒有涵蓋:%1").arg(coverageRow.modelData.gap)
                            }
                        }
                    }
                }
            }
        }

        // ---------- CWE Top 25 ----------
        Card {
            id: cweCard
            property bool open: false
            width: parent.width
            height: cweRows.height + 94
            title: qsTr("最危險的 25 種弱點,各檢查到什麼程度")
            note: qsTr("對照 CWE Top 25(2025 年版);依排名")

            Column {
                id: cweRows
                width: parent.width
                spacing: 12
                Repeater {
                    model: cweCard.open ? page.panels.cwe25 : page.panels.cwe25.slice(0, 8)
                    delegate: Item {
                        id: cweRow
                        required property var modelData
                        width: cweRows.width
                        height: Math.max(24, cweText.height)
                        Txt {
                            width: 28
                            text: cweRow.modelData.rank
                            muted: true
                            font.family: Constants.numberFamily
                        }
                        Txt {
                            x: 34
                            width: 236
                            text: cweRow.modelData.name
                            elide: Text.ElideRight
                            font.weight: Font.Bold
                        }
                        Level {
                            x: 280
                            label: Constants.tx(cweRow.modelData.levelLabel)
                            tone: cweRow.modelData.level === "covered" ? Constants.ok
                                : cweRow.modelData.level === "partial" ? Constants.medium : Constants.high
                        }
                        Column {
                            id: cweText
                            x: 390
                            width: parent.width - 390
                            spacing: 3
                            Txt {
                                width: parent.width
                                wrapMode: Text.WordWrap
                                font.pixelSize: Constants.sizeSmall
                                lineHeight: 1.35
                                text: qsTr("%1:%2").arg(cweRow.modelData.id).arg(cweRow.modelData.how
                                      + (cweRow.modelData.note ? " " + cweRow.modelData.note : ""))
                                color: cweRow.modelData.found > 0 ? Constants.high : Constants.ink
                            }
                            Txt {
                                width: parent.width
                                wrapMode: Text.WordWrap
                                muted: true
                                font.pixelSize: Constants.sizeTiny
                                lineHeight: 1.35
                                text: qsTr("做不到:%1").arg(cweRow.modelData.gap)
                            }
                        }
                    }
                }
                ActionButton {
                    glyph: cweCard.open ? Constants.icoChevronUp : Constants.icoChevronDown
                    implicitHeight: 32
                    text: cweCard.open ? qsTr("只看前 8 名") : qsTr("看全部 25 種")
                    onClicked: cweCard.open = !cweCard.open
                }
            }
        }

        // ---------- 規則回饋、檢測環境 ----------
        Row {
            width: parent.width
            spacing: Constants.gutter

            Card {
                id: rulesCard
                width: page.half
                height: 360
                title: qsTr("不準的規則")
                note: qsTr("停用要寫理由,會留下紀錄")

                readonly property var rows: {
                    var out = []
                    var off = Backend.disabledRules
                    for (var i = 0; i < off.length; i++)
                        out.push({ "rule": off[i].rule, "line": qsTr("已停用:%1").arg(off[i].reason),
                                   "count": off[i].applied ? qsTr("這次略過 %1 個").arg(off[i].skipped) : qsTr("下次檢測生效"),
                                   "off": true, "noisy": false })
                    var stats = page.panels.ruleStats
                    for (var j = 0; j < stats.length; j++)
                        if (stats[j].falsePositive > 0 && !stats[j].disabled)
                            out.push({ "rule": stats[j].rule, "line": stats[j].example,
                                       "count": qsTr("%1 個裡有 %2 個被標成誤報").arg(stats[j].total).arg(stats[j].falsePositive),
                                       "off": false, "noisy": stats[j].noisy })
                    return out
                }

                Txt {
                    visible: rulesCard.rows.length === 0
                    width: parent.width
                    wrapMode: Text.WordWrap
                    muted: true
                    lineHeight: 1.45
                    text: qsTr("還沒有規則被標成誤報。在問題頁把不是問題的項目標成誤報,這裡會統計是哪一條規則在這個專案不準。工具不會自己關掉任何規則。")
                }
                ListView {
                    anchors.fill: parent
                    clip: true
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: ScrollBar {}
                    spacing: 4
                    model: rulesCard.rows
                    delegate: Item {
                        id: ruleRow
                        required property var modelData
                        width: ListView.view.width
                        height: 54
                        Txt {
                            id: ruleName
                            text: ruleRow.modelData.rule
                            font.family: Constants.codeFamily
                            font.pixelSize: Constants.sizeSmall
                            color: ruleRow.modelData.off ? Constants.inkMuted : Constants.ink
                        }
                        Level {
                            anchors.left: ruleName.right
                            anchors.leftMargin: 10
                            y: -1
                            visible: ruleRow.modelData.noisy
                            label: qsTr("常誤報")
                            tone: Constants.high
                        }
                        Txt {
                            y: 22
                            width: parent.width - ruleAction.width - 16
                            elide: Text.ElideRight
                            muted: true
                            font.pixelSize: Constants.sizeTiny
                            text: ruleRow.modelData.count + "  " + ruleRow.modelData.line
                        }
                        ActionButton {
                            id: ruleAction
                            glyph: ruleRow.modelData.off ? Constants.icoCheck : Constants.icoStop
                            anchors.right: parent.right
                            anchors.rightMargin: 12
                            y: 6
                            implicitHeight: 30
                            text: ruleRow.modelData.off ? qsTr("重新啟用") : qsTr("停用")
                            onClicked: {
                                if (ruleRow.modelData.off) {
                                    Backend.enableRule(ruleRow.modelData.rule)
                                } else {
                                    page.pendingRule = ruleRow.modelData.rule
                                    reasonField.text = ""
                                    disableDialog.open()
                                }
                            }
                        }
                    }
                }
            }

            Card {
                width: page.half
                height: 360
                title: qsTr("這次檢測的環境")
                note: qsTr("同樣的環境與程式,會得到同樣的結果")

                Flickable {
                    anchors.fill: parent
                    clip: true
                    contentHeight: envColumn.height
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: ScrollBar {}
                    Column {
                        id: envColumn
                        width: parent.width - 12
                        spacing: 4
                        Repeater {
                            model: Backend.provenanceDiff
                            delegate: Txt {
                                required property string modelData
                                width: envColumn.width
                                wrapMode: Text.WordWrap
                                color: Constants.high
                                font.pixelSize: Constants.sizeSmall
                                lineHeight: 1.35
                                text: qsTr("和上次不同:%1").arg(modelData)
                            }
                        }
                        Item { width: 1; height: Backend.provenanceDiff.length > 0 ? 8 : 0 }
                        Fact { label: qsTr("程式版本"); value: Backend.provenance.app || "—" }
                        Fact { label: qsTr("Python"); value: (Backend.provenance.python || "—") + "  " + (Backend.provenance.platform || "") }
                        Fact { label: qsTr("檢查規則"); value: Backend.provenance.catalogSize ? Constants.plural(qsTr("%1 項,識別碼 %2").arg(Backend.provenance.catalogSize).arg(Backend.provenance.catalogHash)) : "—" }
                        Fact { label: qsTr("設定識別碼"); value: Backend.provenance.settingsHash || "—"; code: true }
                        Fact { label: qsTr("AI 模型"); value: Backend.provenance.aiModel || qsTr("這次沒有使用 AI") }
                        Fact { label: qsTr("門檻規則"); value: Backend.gate.policyText || Backend.gatePolicy.text }
                        Item { width: 1; height: 8 }
                        Repeater {
                            model: Backend.provenance.toolList
                            delegate: Fact {
                                required property var modelData
                                label: Constants.tx(modelData.name)
                                value: modelData.version
                            }
                        }
                    }
                }
            }
        }

        // ---------- 分數、架構的範圍 ----------
        Row {
            width: parent.width
            spacing: Constants.gutter

            Card {
                width: page.half
                height: Math.max(scoreColumn.height, unitsColumn.height) + 94
                title: qsTr("健康分數是怎麼算出來的")

                Column {
                    id: scoreColumn
                    width: parent.width
                    spacing: 4
                    readonly property var s: Backend.scoreBreakdown
                    Txt {
                        width: parent.width
                        wrapMode: Text.WordWrap
                        muted: true
                        font.pixelSize: Constants.sizeSmall
                        lineHeight: 1.45
                        text: scoreColumn.s.formula || qsTr("重新檢測後,這裡會列出每一項扣了幾分。")
                    }
                    Item { width: 1; height: 8 }
                    Fact { visible: scoreColumn.s.formula !== undefined; label: qsTr("計入的問題"); value: qsTr("%1 個,加權後 %2").arg(scoreColumn.s.counted).arg(scoreColumn.s.weighted) }
                    Fact { visible: scoreColumn.s.formula !== undefined; label: qsTr("程式規模"); value: qsTr("%1 千行").arg(scoreColumn.s.kloc) }
                    Fact { visible: scoreColumn.s.formula !== undefined; label: qsTr("依問題密度"); value: Constants.plural(qsTr("%1 分(每千行加權 %2)").arg(scoreColumn.s.densityScore).arg(scoreColumn.s.density)) }
                    Fact { visible: scoreColumn.s.formula !== undefined; label: qsTr("循環依賴折扣"); value: scoreColumn.s.cyclePenalty + "%" }
                    Fact { visible: scoreColumn.s.formula !== undefined; label: qsTr("複雜函式折扣"); value: scoreColumn.s.complexityPenalty + "%" }
                    Fact { visible: scoreColumn.s.formula !== undefined; label: qsTr("分數"); value: "" + scoreColumn.s.score }
                    Fact {
                        visible: (scoreColumn.s.excludedReview || 0) > 0
                        label: qsTr("沒有計入")
                        value: qsTr("%1 個「需要人看」的問題(專案設定只算已確認與很可能)").arg(scoreColumn.s.excludedReview || 0)
                    }
                }
            }

            Card {
                width: page.half
                height: Math.max(scoreColumn.height, unitsColumn.height) + 94
                title: qsTr("架構圖看得到的範圍")
                note: Constants.tx(Backend.units.styleLabel)

                Column {
                    id: unitsColumn
                    width: parent.width
                    spacing: 8
                    Repeater {
                        model: Backend.units.signals
                        delegate: Txt {
                            required property string modelData
                            width: unitsColumn.width
                            wrapMode: Text.Wrap
                            font.pixelSize: Constants.sizeSmall
                            lineHeight: 1.4
                            text: modelData
                        }
                    }
                    Repeater {
                        model: Backend.units.limits
                        delegate: Txt {
                            required property string modelData
                            width: unitsColumn.width
                            wrapMode: Text.WordWrap
                            font.pixelSize: Constants.sizeSmall
                            lineHeight: 1.4
                            color: Constants.high
                            text: qsTr("看不到:%1").arg(modelData)
                        }
                    }
                    Txt {
                        visible: Backend.units.signals.length === 0
                        width: parent.width
                        wrapMode: Text.WordWrap
                        muted: true
                        lineHeight: 1.45
                        text: qsTr("重新檢測後,這裡會說明專案有幾個可以獨立部署的單位,以及圖上沒有畫出來的關係。")
                    }
                }
            }
        }

        // ---------- 稽核紀錄 ----------
        Card {
            width: parent.width
            height: 460
            title: qsTr("稽核紀錄")
            note: qsTr("這台電腦上所有專案的紀錄,最新的在上面")

            Icon {
                id: chainIcon
                y: 3
                glyph: page.panels.auditCheck.ok ? Constants.icoCheck : Constants.icoWarning
                size: 14
                color: page.panels.auditCheck.ok ? Constants.ok : Constants.critical
            }
            Txt {
                anchors.left: chainIcon.right
                anchors.leftMargin: 10
                anchors.right: exportButton.left
                anchors.rightMargin: 16
                wrapMode: Text.WordWrap
                lineHeight: 1.4
                font.pixelSize: Constants.sizeSmall
                color: page.panels.auditCheck.ok ? Constants.inkMuted : Constants.critical
                text: page.panels.loading === true && !page.panels.auditCheck.count ? qsTr("正在計算…")
                      : page.panels.auditCheck.ok
                      ? Constants.plural(qsTr("%1 筆紀錄,每一筆都帶著前一筆的雜湊,重新驗算全部相符:沒有被改過或刪過。").arg(page.panels.auditCheck.count))
                      : qsTr("第 %1 筆之後的雜湊對不上:紀錄被改過或刪過。").arg(page.panels.auditCheck.brokenAt)
            }
            ActionButton {
                id: exportButton
                anchors.right: parent.right
                y: -4
                implicitHeight: 32
                glyph: Constants.icoExport
                text: qsTr("匯出")
                onClicked: Backend.exportAudit()
            }
            ListView {
                id: auditList
                anchors.fill: parent
                anchors.topMargin: 48
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar {}
                // 鍵盤:Tab 移到這裡,上下鍵、PageUp/PageDown、Home/End 捲動(唯讀的清單;焦點在時四周有外框)
                objectName: "auditList"
                activeFocusOnTab: true
                Accessible.role: Accessible.List
                Accessible.name: qsTr("稽核紀錄")
                Keys.onPressed: function (event) { event.accepted = Constants.scrollKeys(event, auditList) }
                ScrollFocus { area: auditList }
                model: page.panels.audit
                delegate: Item {
                    id: auditRow
                    required property var modelData
                    width: ListView.view.width
                    height: 46
                    Txt {
                        width: 150
                        text: auditRow.modelData.at
                        muted: true
                        font.family: Constants.numberFamily
                        font.pixelSize: Constants.sizeSmall
                    }
                    Txt {
                        x: 158
                        width: 170
                        text: Constants.tx(auditRow.modelData.actionLabel)
                        font.weight: Font.Bold
                        font.pixelSize: Constants.sizeSmall
                        elide: Text.ElideRight
                    }
                    Txt {
                        x: 336
                        width: parent.width - 336 - 200
                        text: auditRow.modelData.targetName
                        elide: Text.ElideRight
                        font.pixelSize: Constants.sizeSmall
                    }
                    Txt {
                        anchors.right: parent.right
                        anchors.rightMargin: 14
                        width: 180
                        horizontalAlignment: Text.AlignRight
                        text: auditRow.modelData.actor
                        elide: Text.ElideMiddle
                        muted: true
                        font.pixelSize: Constants.sizeTiny
                    }
                    Txt {
                        x: 158
                        y: 21
                        width: parent.width - 172
                        text: auditRow.modelData.detailText
                        elide: Text.ElideRight
                        muted: true
                        font.pixelSize: Constants.sizeTiny
                    }
                }
            }
        }
    }

    Popup {
        id: aiSeedDialog
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: 520
        modal: true
        focus: true
        padding: 28
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
        Overlay.modal: Rectangle { color: Constants.scrim }
        background: Rectangle { radius: Constants.cardRadius + 2; color: Constants.card; border.width: 1; border.color: Constants.line }
        contentItem: Column {
            spacing: 14
            Txt {
                width: parent.width
                text: qsTr("連 AI 一起做植入測試?")
                font.pixelSize: Constants.sizeTitle
                font.weight: Font.Bold
            }
            Txt {
                width: parent.width
                wrapMode: Text.WordWrap
                color: Constants.inkMuted
                lineHeight: 1.45
                text: qsTr("AI 會審查被植入 bug 的那些檔案(通常二十個左右),植入前後各一次,費用大約是對這些檔案做兩次標準檢測。送出的是專案副本裡的內容。%1")
                          .arg(Backend.egressNotice.leavesMachine ? qsTr("目前的設定會送到:%1。").arg(Backend.egressNotice.destination)
                                                                  : qsTr("目前的設定使用這台電腦上的模型,不會送出,也沒有費用,但會比較慢。"))
            }
            Row {
                anchors.right: parent.right
                spacing: 10
                ActionButton { glyph: Constants.icoCancel; text: qsTr("取消"); onClicked: aiSeedDialog.close() }
                ActionButton {
                    glyph: Constants.icoPlay
                    primary: true
                    text: qsTr("開始")
                    onClicked: { aiSeedDialog.close(); Backend.runSeededTest(true) }
                }
            }
        }
    }

    Popup {
        id: disableDialog
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: 480
        modal: true
        focus: true
        padding: 28
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
        Overlay.modal: Rectangle { color: Constants.scrim }
        background: Rectangle { radius: Constants.cardRadius + 2; color: Constants.card; border.width: 1; border.color: Constants.line }
        contentItem: Column {
            spacing: 14
            Txt {
                width: parent.width
                text: qsTr("停用規則 %1?").arg(page.pendingRule)
                wrapMode: Text.WrapAnywhere
                font.pixelSize: Constants.sizeTitle
                font.weight: Font.Bold
            }
            Txt {
                width: parent.width
                wrapMode: Text.WordWrap
                color: Constants.inkMuted
                lineHeight: 1.45
                text: qsTr("只在這個專案停用。之後每次檢測都會顯示它略過了幾個問題,理由會記進稽核紀錄。")
            }
            Field {
                id: reasonField
                width: parent.width
                placeholderText: qsTr("為什麼這條規則在這個專案不適用")
            }
            Row {
                anchors.right: parent.right
                spacing: 10
                ActionButton { glyph: Constants.icoCancel; text: qsTr("取消"); onClicked: disableDialog.close() }
                ActionButton {
                    glyph: Constants.icoStop
                    primary: true
                    enabled: reasonField.text.trim() !== ""
                    text: qsTr("停用這條規則")
                    onClicked: {
                        if (Backend.disableRule(page.pendingRule, reasonField.text))
                            disableDialog.close()
                    }
                }
            }
        }
    }

    LoadingVeil {                       // 蓋住看得到的那一塊(不是整個可捲動的內容)
        anchors.fill: undefined
        x: page.contentX
        y: page.contentY
        width: page.width
        height: page.height
        busy: page.panels.loading === true
        expected: 1
        text: qsTr("正在計算…")
    }
}
