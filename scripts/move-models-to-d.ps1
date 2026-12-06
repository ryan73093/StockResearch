# Move old model versions to D: and leave a junction at the old path (same as instance\research\scans).
# 2026-12-06 (owner: the models are too big, move the old versions to D:). The rules still read them, so the path
# stays; docs/rules/data.md lists which versions are on D:.
# Per version: copy (source untouched) -> copy again for anything written meanwhile -> compare count and bytes ->
# rename the source (fails while a file inside is open: then the version is skipped, run again later) -> junction ->
# compare through the junction -> delete the renamed source. A version already a junction is skipped.
#
#   scripts\move-models-to-d.ps1 -Versions gbm-2.7.0,gbm-2.8.0
param([Parameter(Mandatory = $true)] [string[]] $Versions)
$ErrorActionPreference = "Stop"
$models = "C:\Dev\StockResearch\instance\research\models"
$target = "D:\StockResearch-data\models"
New-Item -ItemType Directory -Force -Path $target | Out-Null

function Measure-Tree([string] $path) {
    $f = Get-ChildItem -LiteralPath $path -Recurse -File -Force -ErrorAction Stop
    [pscustomobject]@{ N = @($f).Count; Bytes = [int64](($f | Measure-Object Length -Sum).Sum) }
}

foreach ($v in $Versions) {
    $src = Join-Path $models $v
    $dst = Join-Path $target $v
    $item = Get-Item -LiteralPath $src -Force -ErrorAction SilentlyContinue
    if (-not $item) { "{0}: 不在 C 槽，略過" -f $v; continue }
    if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { "{0}: 已經是連結，略過" -f $v; continue }
    & robocopy.exe $src $dst /E /COPY:DAT /DCOPY:T /R:2 /W:2 /NFL /NDL /NJH /NJS /NP | Out-Null
    if ($LASTEXITCODE -ge 8) { "{0}: 複製失敗（robocopy {1}），C 槽沒動" -f $v, $LASTEXITCODE; continue }
    & robocopy.exe $src $dst /E /COPY:DAT /DCOPY:T /R:2 /W:2 /NFL /NDL /NJH /NJS /NP | Out-Null
    $a = Measure-Tree $src; $b = Measure-Tree $dst
    if ($a.N -ne $b.N -or $a.Bytes -ne $b.Bytes) { "{0}: 複製後不一致（C {1}/{2}，D {3}/{4}），C 槽沒動" -f $v, $a.N, $a.Bytes, $b.N, $b.Bytes; continue }
    $old = "$src.moving-to-d"
    try { Rename-Item -LiteralPath $src -NewName (Split-Path -Leaf $old) -ErrorAction Stop }
    catch { "{0}: 有程式正開著裡面的檔案，這次不換（{1}）" -f $v, $_.Exception.Message; continue }
    try { New-Item -ItemType Junction -Path $src -Target $dst -ErrorAction Stop | Out-Null }
    catch { Rename-Item -LiteralPath $old -NewName $v; "{0}: 建連結失敗，已改回原狀（{1}）" -f $v, $_.Exception.Message; continue }
    $c = Measure-Tree $src
    if ($c.N -ne $a.N -or $c.Bytes -ne $a.Bytes) { "{0}: 經連結讀到的不一致，原本的檔案留在 {1}" -f $v, $old; continue }
    Remove-Item -LiteralPath $old -Recurse -Force
    "{0}: 搬好了，{1} 個檔案、{2:N2} GB" -f $v, $a.N, ($a.Bytes / 1GB)
}
