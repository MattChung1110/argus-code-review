# Argus 安裝:把這個資料夾複製到 %LOCALAPPDATA%\Programs\Argus,建立開始功能表與桌面捷徑。
# 不需要系統管理員權限。用法:在解開的 Argus 資料夾按右鍵「用 PowerShell 執行」install.ps1,
# 或在 PowerShell 執行:powershell -ExecutionPolicy Bypass -File .\install.ps1
# -Desktop:桌面捷徑放哪裡(預設是這個使用者的桌面;測試時指定暫存資料夾)
param([string]$Desktop = [Environment]::GetFolderPath("Desktop"))
$ErrorActionPreference = "Stop"
$source = $PSScriptRoot
$target = Join-Path $env:LOCALAPPDATA "Programs\Argus"

$running = Get-Process -Name "Argus" -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "$target*" }
if ($running) {
    Write-Host "Argus 正在執行,請先關掉再安裝。" -ForegroundColor Yellow
    exit 1
}
if ((Resolve-Path $source).Path -ne $target) {
    if (Test-Path $target) { Remove-Item -Recurse -Force $target }
    New-Item -ItemType Directory -Force -Path $target | Out-Null
    Copy-Item -Recurse -Force (Join-Path $source "*") $target
}

$shell = New-Object -ComObject WScript.Shell
$startMenu = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs"
foreach ($folder in @($startMenu, $Desktop)) {
    New-Item -ItemType Directory -Force -Path $folder | Out-Null      # folder may not exist yet (new profile)
    $link = $shell.CreateShortcut((Join-Path $folder "Argus.lnk"))
    $link.TargetPath = Join-Path $target "Argus.exe"
    $link.WorkingDirectory = $target
    $link.IconLocation = (Join-Path $target "Argus.exe") + ",0"
    $link.Description = "Argus 程式碼檢測"
    $link.Save()
}
Write-Host "已安裝到 $target,開始功能表與桌面都有 Argus 捷徑。" -ForegroundColor Green
Write-Host "檢測紀錄存在 $env:LOCALAPPDATA\CodeReviewApp,解除安裝不會刪除它。"
