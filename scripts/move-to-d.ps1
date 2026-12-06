# Move folders nobody reads day to day from C: to D: and leave a junction at the old path, so no program changes.
# 2026-12-06 (D-064; the first version moved the old models only). docs/rules/data.md lists what is on D: and what
# stays on C: (D: is a hard disk: 5-15 ms a file, and it stops turning after 20 minutes without a read).
# Per folder: copy (source untouched) -> copy again for anything written meanwhile -> compare count and bytes ->
# rename the source (fails while a file inside is open: then the folder is skipped, run again later) -> junction ->
# compare count, bytes and the SHA-256 of a random sample through the junction -> delete the renamed source.
# A folder already a junction is skipped.
#
#   scripts\move-to-d.ps1 -Folders research\models\gbm-2.7.0,research\models_long       (paths under instance\)
param([Parameter(Mandatory = $true)] [string[]] $Folders, [int] $Sample = 300)
$ErrorActionPreference = "Stop"
$Folders = @($Folders | ForEach-Object { $_ -split "," } | Where-Object { $_.Trim() })      # powershell -File gives a,b as one string
$instance = "C:\Dev\StockResearch\instance"
$target = "D:\StockResearch-data"
$options = "/E", "/COPY:DAT", "/DCOPY:T", "/R:2", "/W:2", "/MT:16", "/NFL", "/NDL", "/NJH", "/NJS", "/NP"

function Measure-Tree([string] $path) {
    $n = 0; $bytes = [int64] 0
    foreach ($f in ([IO.DirectoryInfo] $path).EnumerateFiles("*", "AllDirectories")) { $n++; $bytes += $f.Length }
    [pscustomobject]@{ N = $n; Bytes = $bytes }
}

foreach ($folder in $Folders) {
    $started = Get-Date
    $folder = $folder.Trim("\")
    $src = Join-Path $instance $folder
    $dst = Join-Path $target ($folder -replace "^research\\", "")
    $item = Get-Item -LiteralPath $src -Force -ErrorAction SilentlyContinue
    if (-not $item -or -not $item.PSIsContainer) { "{0}: 不在 C 槽，略過" -f $folder; continue }
    if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { "{0}: 已經是連結，略過" -f $folder; continue }
    if (Test-Path -LiteralPath $dst) { "{0}: D 槽已經有 {1}，先看清楚是什麼，這次不搬" -f $folder, $dst; continue }
    $links = Get-ChildItem -LiteralPath $src -Recurse -Directory -Force -Attributes ReparsePoint | Select-Object -First 1
    if ($links) { "{0}: 裡面還有別的連結（{1}），不搬" -f $folder, $links.FullName; continue }
    New-Item -ItemType Directory -Force -Path $dst | Out-Null
    & robocopy.exe $src $dst @options | Out-Null
    if ($LASTEXITCODE -ge 8) { "{0}: 複製失敗（robocopy {1}），C 槽沒動" -f $folder, $LASTEXITCODE; continue }
    & robocopy.exe $src $dst @options | Out-Null
    if ($LASTEXITCODE -ge 8) { "{0}: 第二次複製失敗（robocopy {1}），C 槽沒動" -f $folder, $LASTEXITCODE; continue }
    $a = Measure-Tree $src; $b = Measure-Tree $dst
    if ($a.N -ne $b.N -or $a.Bytes -ne $b.Bytes) { "{0}: 複製後不一致（C {1}/{2}，D {3}/{4}），C 槽沒動" -f $folder, $a.N, $a.Bytes, $b.N, $b.Bytes; continue }
    $old = "$src.moving-to-d"
    try { Rename-Item -LiteralPath $src -NewName (Split-Path -Leaf $old) -ErrorAction Stop }
    catch { "{0}: 有程式正開著裡面的檔案，這次不換（{1}）" -f $folder, $_.Exception.Message; continue }
    try { New-Item -ItemType Junction -Path $src -Target $dst -ErrorAction Stop | Out-Null }
    catch { Rename-Item -LiteralPath $old -NewName (Split-Path -Leaf $src); "{0}: 建連結失敗，已改回原狀（{1}）" -f $folder, $_.Exception.Message; continue }
    $a = Measure-Tree $old; $c = Measure-Tree $src
    $names = @(([IO.DirectoryInfo] $old).EnumerateFiles("*", "AllDirectories") | ForEach-Object { $_.FullName.Substring($old.Length + 1) })
    $chosen = if ($names.Count -le $Sample) { $names } else { Get-Random -InputObject $names -Count $Sample }
    $different = @($chosen | Where-Object {
        (Get-FileHash -LiteralPath (Join-Path $old $_) -Algorithm SHA256).Hash -ne (Get-FileHash -LiteralPath (Join-Path $src $_) -Algorithm SHA256).Hash })
    if ($c.N -ne $a.N -or $c.Bytes -ne $a.Bytes -or $different.Count) { "{0}: 經連結讀到的不一致（不同的抽樣檔 {1} 個），原本的檔案留在 {2}" -f $folder, $different.Count, $old; continue }
    [IO.Directory]::Delete($old, $true)
    "{0}: 搬好了，{1} 個檔案、{2:N2} GB，抽 {3} 個檔案內容相同（{4:N1} 分鐘）" -f $folder, $a.N, ($a.Bytes / 1GB), @($chosen).Count, ((Get-Date) - $started).TotalMinutes
}