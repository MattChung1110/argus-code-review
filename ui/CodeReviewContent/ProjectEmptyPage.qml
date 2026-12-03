import QtQuick
import CodeReview
import CodeReviewBackend

// 專案還沒檢測過:說明專案的規模,並請使用者開始第一次檢測。
Item {
    id: page

    signal startRequested()

    Column {
        x: Constants.side
        y: 56
        width: Math.min(680, parent.width - Constants.side * 2)
        spacing: 16

        Txt {
            width: parent.width
            text: qsTr("這個專案還沒檢測過。")
            font.pixelSize: 30
            font.weight: Font.Bold
        }
        Txt {
            width: parent.width
            wrapMode: Text.WordWrap
            color: Constants.inkMuted
            font.pixelSize: Constants.sizeLead
            lineHeight: 1.5
            text: Backend.previewBusy ? qsTr("正在計算專案大小…")
                : Backend.previewFiles > 0
                  ? Constants.plural(qsTr("資料夾裡有 %1 個程式檔,共 %2 行。按「開始檢測」選擇檢測方式;第一次建議先跑快速,一分鐘內就能看到結果。")
                        .arg(Backend.previewFiles)
                        .arg(Number(Backend.previewLines).toLocaleString(Qt.locale("zh_TW"), "f", 0)))
                  : qsTr("這個資料夾裡找不到支援的程式檔(Python、JavaScript、TypeScript、Java、C#、Go)。請確認路徑,或到「專案設定」檢查排除的資料夾。")
        }
        ActionButton {
            primary: true
            implicitHeight: 42
            glyph: Constants.icoPlay
            enabled: Backend.previewFiles > 0 && !Backend.previewBusy
            text: qsTr("開始檢測")
            onClicked: page.startRequested()
        }
        Item { width: 1; height: 12 }
        Txt {
            width: parent.width
            wrapMode: Text.WordWrap
            color: Constants.inkFaint
            font.pixelSize: Constants.sizeSmall
            lineHeight: 1.5
            text: qsTr("檢測只讀取檔案,不會修改你的程式;結束後會用雜湊值證明每個檔案都和檢測前一樣。檢測紀錄存在這台電腦,不會寫進專案資料夾。")
        }
    }
}
