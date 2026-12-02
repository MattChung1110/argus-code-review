# Argus 解除安裝:刪除程式資料夾與捷徑。檢測紀錄(%LOCALAPPDATA%\CodeReviewApp)保留,要完全移除請自己刪除那個資料夾。
# -Desktop:桌面捷徑放哪裡(預設是這個使用者的桌面;測試時指定暫存資料夾)
param([string]$Desktop = [Environment]::GetFolderPath("Desktop"))
$ErrorActionPreference = "Stop"
$target = Join-Path $env:LOCALAPPDATA "Programs\Argus"
if (Get-Process -Name "Argus" -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "$target*" }) {
    Write-Host "Argus 正在執行,請先關掉。" -ForegroundColor Yellow
    exit 1
}
foreach ($folder in @((Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs"), $Desktop)) {
    $link = Join-Path $folder "Argus.lnk"
    if (Test-Path $link) { Remove-Item -Force $link }
}
if (Test-Path $target) {
    Set-Location $env:TEMP
    Remove-Item -Recurse -Force $target
}
Write-Host "已解除安裝。檢測紀錄還在 $env:LOCALAPPDATA\CodeReviewApp。" -ForegroundColor Green
