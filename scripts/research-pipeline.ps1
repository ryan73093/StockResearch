param([ValidateSet("data-a", "board", "modelp", "daily", "model", "statements", "statements-refresh", "rl", "turnover", "exits", "execution", "blends", "rl-sleeves", "model-60", "t0hunt", "ai-researcher", "news-events", "lowdd", "largecap", "largecap2", "evidence", "scan", "scan4", "robots", "resume4", "robot2", "wide4", "consensus", "trials", "leakcheck", "devconsensus", "modelf", "costswitch", "rawv2", "techmodel", "hypotheses", "minhold", "engine13", "engine131", "dividends", "engine140", "t0scan5", "timefactors", "factormom", "audit", "robot20", "shortdata", "shortfactors", "alerts", "robot21", "rebuild141", "lendingdata", "lendingfactors", "rebuild142", "corporate", "issuance", "dealermodel", "robot30", "robot40", "rebuild143", "dealer2", "deep1", "robot41", "reductions", "robot31", "rebuild150", "worst", "dlrisk", "riskrules", "dealer3", "scan4gpu", "timing", "rolling", "rolling-holdout", "forward-rolling", "deep2a", "deep2b", "deep2cost", "deep2leak", "deep2risk", "deep2cluster", "deep2r3", "deep2scan", "deep2large", "exit2", "coresat", "deep3", "deep2wide", "robustness", "rolling-regrade", "rolling-blends", "spread", "deep2timing", "trim", "blendscan", "insiderdata", "buybackdata", "disclosurestudy", "factorcorr", "modelh", "deep2neutral", "deep24", "deep2top10", "costall", "pledgestudy", "threefam", "industry", "techdeep", "robot32", "robot33", "meta1", "winner", "deep26", "model-month", "retry-check", "modelgm", "rolesplit", "robot34", "holding", "holding2_a", "holding2_b", "holding3", "holding4_a", "holding4_b", "top10blend", "bigscan", "bigscan2", "listupdate", "robustfront", "exec_a", "exec_b", "llmreplay", "monthmodels", "next10blend", "llmtrader", "scancalm", "factors-recent", "archive", "seed", "factors", "finmind", "finmind-paid", "finmind-paid-b", "finmind-paid-c", "paid-factors", "newdata", "intraday", "limitscheck", "finmind-paid-c2", "newdata-now", "finmind-paid-rest", "holders2", "holders3", "liveflow", "modeli", "monthfill", "deep27", "modelj", "jdeep", "split", "split_a", "split_b", "splitblend", "splitblends", "splitblends_a", "splitblends_b", "bigscan3", "fmdaily_a", "fmdaily_b", "openfeas", "opentight", "govbank", "engine160", "veto2", "knowledge", "veto3_a", "veto3_b", "vetoblends_a", "vetoblends_b", "veto4", "veto5", "forwardrepair", "veto6", "blendroll", "bigscanroll", "govbank2", "branches", "robot35", "paidveto", "robot35s", "deephalf", "blendsteady", "stress", "protect", "bearguard_a", "bearguard_b", "bearguardpost", "bearguard", "bearguard3", "bearguard4", "bearguard5", "blendguard", "forwardfix", "forwardaudit", "forwardwhy", "entryonly", "leakfix", "fullscan", "modelk", "leakfixend", "spreadwatch", "halftwins_a", "halftwins_b", "halftwinsend", "gate2020", "band", "issues", "bandsells", "reproduce", "reproducecheck", "bear6", "modell", "stalefix", "rl4", "bear7", "modelm", "bear8", "blendrecent", "fwdminutes", "rebuild160_a", "rebuild160_b", "rebuild160end", "forwardaudit2", "techdeep4", "deepregate", "t2half_a", "t2half_b", "t2halfend", "blendfrontier", "bear9", "earnings", "surpriseswap", "blendfour", "bear10", "modelo", "deepdirect", "regate221", "blendsize", "techsecond", "bear11", "techveto", "techresid", "bear12", "bear13", "blendreach", "blendreach14", "branchrefit", "paiddaily", "paidrestart", "rebuild161_a", "rebuild161_b", "rebuild161end", "regate221b", "refitfix", "refitfix2", "sizefix", "modelq", "deepnet", "modelqfix", "deepnetz", "deeplarge", "deeppre", "deepfine", "deepcross", "deepresid", "deepseeds", "rlselect", "rlselect2", "rlholdings", "rlspread", "rollvote", "rollvote2", "bear15", "guardh1", "swapq", "modelq2", "modelr", "modelqparts", "modelqparts2", "branchfix", "lowbeta", "bigscan5", "lowbeta2", "betascan", "bigscan6", "lowbeta3", "betablend", "llmagent", "llmagent-replay", "agentlab-replay", "stage2again", "betaguard", "bigscan7", "volumebias", "bigscan8", "volumebias2", "poolrefresh1", "poolrefresh2", "volumebias3", "noisecheck", "behavior", "volumebias4", "bigscan9", "models", "shortcover", "balance", "rankweight", "focus", "cashflow", "financing", "fscore", "cashveto", "inventory", "bigscan10", "speculative", "modelt", "speculative2", "bigscan11", "cashveto2", "modelu", "ussignals", "usmacro", "bigscan12", "bear14", "usdaily", "modelv", "modelx", "smc", "smc2", "smcveto2", "smcexit", "smctiming", "smcmarket", "cashveto3", "poolsweep", "guardorigins")][string]$Name = "daily")
# Long research runs, detached from any terminal or assistant session (使用者 2026-10-04):
# start with scripts\start-research.ps1 -Name <name> (outside the assistant's process tree, 2026-10-06).
# Progress shows on the website (研究 › 執行中的程式); each step's output goes to instance\research\logs.
$ErrorActionPreference = "Continue"
$RealTimeFlows = @("liveflow")      # 2026-10-29: captured as the market trades; they keep the normal priority
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$env:PYTHONPATH = "src"
$env:PYTHONIOENCODING = "utf-8"
$python = Join-Path $root ".venv\Scripts\python.exe"
$logs = Join-Path $root "instance\research\logs"
New-Item -ItemType Directory -Force $logs | Out-Null
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
# 2026-10-20 (使用者：沒講 cmd 在幹嘛、也沒有 log): what this run is, in its title should a window ever show, and every
# step with its time in <name>-<stamp>-pipeline.log
$pipelineLog = Join-Path $logs "$Name-$stamp-pipeline.log"
try { $Host.UI.RawUI.WindowTitle = "StockResearch 研究流程：$Name（進度：網站 研究 › 執行中的程式；紀錄：$pipelineLog）" } catch { }
function Write-Note([string]$Text) {
    $line = "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') $Text"
    Write-Host $line
    Add-Content -Path $pipelineLog -Value $line -Encoding UTF8
}
Write-Note "開始研究流程 $Name（PID $PID）"
# 2026-10-29 (使用者：你他媽當我電腦資源很多是不是 — 研究程式佔滿 CPU，另一個專案的 UE 編譯 8 小時只跑 9%): the run and
# every step it starts (a child inherits the idle class) at the idle priority, so any other work on the machine goes first.
# Not the market-hours capture (liveflow): late, it would record the wrong moment (使用者：不要為了省效能最後又給我錯的資料)
if ($Name -notin $RealTimeFlows) { try { (Get-Process -Id $PID).PriorityClass = 'Idle' } catch { } }
# 2026-10-21 (使用者 2026-10-16：隨時看得到研究有沒有在跑；稽核：排隊中的流程網頁上看不到): a wait shows on
# 研究 › 執行中的程式 as 等待中 with its reason, and in the step log
function Wait-While([string]$Reason, [scriptblock]$Condition, [int]$Seconds = 120) {
    if (-not (& $Condition)) { return }
    $waitId = (& $python -m quant_platform.research pipeline-wait --pipeline $Name --wait-reason $Reason --pid $PID | Select-Object -Last 1)
    Write-Note "等待：$Reason"
    while (& $Condition) { Start-Sleep -Seconds $Seconds }
    if ($waitId) { & $python -m quant_platform.research pipeline-wait --finish $waitId | Out-Null }
    Write-Note "等待結束：$Reason"
}
# 2026-10-14: a record of this run (running, then done) so a reboot's casualty is started again when the services
# start (scripts/resume-research.ps1)
$records = Join-Path $root "instance\research\pipelines"
New-Item -ItemType Directory -Force $records | Out-Null
$recordPath = Join-Path $records "$Name.json"
$pipelineStarted = (Get-Date).ToString("s")
function Write-PipelineRecord([string]$Status) {
    $record = [ordered]@{ name = $Name; pid = $PID; started_at = $pipelineStarted; status = $Status }
    # 2026-11-12: the steps that ended on a code other than 0 and did not stop the flow
    if ($script:UnfinishedSteps) { $record.unfinished = @($script:UnfinishedSteps) }
    if ($script:NotedSteps) { $record.noted = @($script:NotedSteps) }
    if ($Status -ne "running") { $record.finished_at = (Get-Date).ToString("s") }
    [System.IO.File]::WriteAllText($recordPath, ($record | ConvertTo-Json -Compress), (New-Object System.Text.UTF8Encoding($false)))
}
Write-PipelineRecord "running"

# 2026-10-29: on 10-28 the machine (31 GB of memory, 86 GB with the page file) ran out of memory seven times — a deep
# model's training (18-39 GB) and the replays of the 3,391 forward accounts (35-40 GB, a leak fixed the same day) beside
# the engine's processes (8-12 GB each); a forward, two boards, a training and the full search died, and other programs
# on the machine with them. A research step starts only with enough memory free to commit: a deep model's training
# DeepTrainingGB and no other training running; any other step StepGB and no deep training running (it grows for minutes).
# 2026-10-29 05:5x: by what each training was measured to take — the listed-stock ones 18-22 GB (dl-4.0.0 21.7 GB),
# the ones that also learn from TPEx (dl-2.2.x, the "all" panel) 39 GB — instead of 40 GB for every one: with the other
# projects' builds on the machine the commit free stayed at 9-20 GB and every training waited.
$DeepTrainingGB = 24
$WideTrainingGB = 40
$StepGB = 16
$DiskGB = 30                         # 2026-10-30: free space on C: a step needs before it starts
function Get-CommitFreeGB { [math]::Round((Get-CimInstance Win32_OperatingSystem).FreeVirtualMemory / 1MB, 1) }
function Test-DeepTraining {
    [bool](Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" | Where-Object {
        $_.CommandLine -like "*quant_platform.research model --model-version dl-*" })
}
# 2026-11-27 (handoff: 96 GB 到貨後量尖峰、重設門檻; 94.9 GB installed 11-18): dl-5.0.0's training (4.9 million
# weights) committed 19.5 GB from its first quarter hour and stayed there (peak 19.6 GB an hour and a half in), and its
# flow runs a day; every other research step waited for all of it ("no deep training running", the 31 GB rule) with
# 43.6 GB free to commit — the knowledge flow from 23:45 on. A training's memory grows only at its start, and since
# 11-12 a step takes its memory by Request-Memory: a step that is not a training waits only while a training is in
# its first DeepGrowthMinutes, then starts beside it when its own StepGB is free. Two trainings still never run together.
$DeepGrowthMinutes = 15
function Test-DeepTrainingStarting {
    $since = (Get-Date).AddMinutes(-$DeepGrowthMinutes)
    [bool](Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" | Where-Object {
        $_.CommandLine -like "*quant_platform.research model --model-version dl-*" -and $_.CreationDate -gt $since })
}
# 2026-10-30: the GPU's other users — the full search's stage one (its --part processes) and the blend searches' stage
# one. dl-2.2.1's flow looked at the GPU once, at its start, in the minutes between the full search's phases a and b,
# then waited a day for memory and trained beside phase b: CUDA out of memory at 04:13
function Test-GpuSearch {
    [bool](Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" | Where-Object {
        $_.CommandLine -like "*scan-full*--part*" -or $_.CommandLine -match "quant_platform\.research daily --name blend" })
}
# 2026-11-04: what the GPU has free, by the driver (nvidia-smi) - dl-2.2.1 died of CUDA out of memory on 11-03 01:54
# while the month's list and the worker held 13 GB of the 16, though no search was running
function Get-GpuFreeGB {
    try {
        $line = & nvidia-smi --query-gpu=memory.total,memory.used --format=csv,noheader,nounits | Select-Object -First 1
        $parts = $line -split ','
        return [math]::Round(([double]$parts[0] - [double]$parts[1]) / 1024, 1)
    } catch { return 0 }
}
$script:ReservationFolder = Join-Path $root "instance\research\memory"
function Wait-ForMemory([string[]]$Arguments) {
    if ($Arguments.Count -lt 2 -or $Arguments[1] -ne "quant_platform.research") { return }
    $deep = ($Arguments -join " ") -like "*--model-version dl-*"
    $wide = ($Arguments -join " ") -like "*--model-version dl-2.2.*"
    $need = if ($wide) { $WideTrainingGB } elseif ($deep) { $DeepTrainingGB } else { $StepGB }
    $other = if ($deep) { "另一個深度學習訓練" } else { "剛開始 $DeepGrowthMinutes 分鐘內的深度學習訓練" }
    # 2026-11-12: the memory is taken, not only looked at (Request-Memory): the last of the conditions, so nothing is
    # reserved while the step still waits for something else
    # (the blocks below run inside Wait-While and read $need and $label from here, as the old ones read $need)
    $label = ($Arguments | Select-Object -Skip 2) -join " "
    if ($deep) {          # 2026-10-30: the GPU looked at together with the memory, just before the step starts
        Wait-While "等記憶體與顯示卡：這一步要約 $need GB 可用（扣掉別的流程剛預留的）、沒有$($other)在跑、顯示卡沒有被大搜尋或組合搜尋佔用" {
            (Test-DeepTraining) -or (Test-GpuSearch) -or
                -not (Request-Memory $script:ReservationFolder $PID $label $need (Get-CommitFreeGB)) } 60
        return
    }
    Wait-While "等記憶體：這一步要約 $need GB 可用（扣掉別的流程剛預留的），而且沒有$($other)（它的記憶體還在長）" {
        (Test-DeepTrainingStarting) -or -not (Request-Memory $script:ReservationFolder $PID $label $need (Get-CommitFreeGB)) } 60
}

# 2026-10-29 (AGENTS.md 研究規範：逐筆模擬的批次同時最多兩個程序): a batch of rules (daily --name) waits while two
# others run — counted by their .venv launcher (each step is the launcher and the interpreter it starts)
function Wait-ForSimulationSlot([string[]]$Arguments) {
    if (($Arguments -join " ") -notlike "*quant_platform.research daily --name*") { return }
    $launcher = Join-Path $root ".venv\Scripts\python.exe"
    Wait-While "等逐筆模擬的空位（同時最多兩個批次）" {
        @(Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" | Where-Object {
            $_.ExecutablePath -eq $launcher -and $_.CommandLine -like "*quant_platform.research daily --name*" }).Count -ge 2 } 60
}

#region step-helpers
# 2026-11-12 (system review of 11-10, root cause 5): kept apart so the tests can run them (tests/test_research_pipeline_script.py)
# Start-Process joins -ArgumentList with spaces: an argument with a space became two (refitfix's --reason, 11-08).
# Quoted as Windows reads a command line: in quotes when empty or with a space or a quote; a quote as \", the
# backslashes before a quote and at the end doubled
function Join-Arguments([string[]]$Arguments) {
    ($Arguments | ForEach-Object {
        if ($_ -ne '' -and $_ -notmatch '[\s"]') { $_ }
        else { '"' + (($_ -replace '(\\*)"', '$1$1\"') -replace '(\\+)$', '$1$1') + '"' }
    }) -join ' '
}
# What a step's exit code does to the flow. "stop": the step never ran (the command line refused: 2 with argparse's
# usage in the error log) or ended on Python's traceback — the flow stops as failed. "unfinished": it ran and could not
# do its work (2, 3: a source refused, no token, no data; or a crash without a traceback) — the flow goes on as before
# and ends as failed, not done. "noted": 1 without a traceback (an audit that found differences, a batch with a rule
# that failed) — written in the flow's record, the flow can end done
function Get-StepVerdict([int]$ExitCode, [string]$ErrorLog) {
    if ($ExitCode -eq 0) { return "ok" }
    $has = { param($pattern) (Test-Path -LiteralPath $ErrorLog) -and (Select-String -LiteralPath $ErrorLog -Pattern $pattern -Quiet) }
    if (& $has "Traceback \(most recent call last\)") { return "stop" }
    if ($ExitCode -eq 2 -and (& $has "^usage: ")) { return "stop" }
    if ($ExitCode -eq 1) { return "noted" }
    return "unfinished"
}
# 2026-11-12 (the memory answer of 11-11, hole 1: no reservation): two flows that looked at the free memory in the same
# minute both saw it and both started (10-28: a training and the replays, 48-57 GB). A step that is let in writes down
# what it needs for its first minutes — until its own memory shows in the system's numbers — and the next one counts
# it. One reservation a flow (its steps run one at a time); gone when its time is up or its flow is.
function Get-ReservedGB([string]$Folder, [int]$Except = 0) {
    $total = 0.0
    if (-not (Test-Path -LiteralPath $Folder)) { return $total }
    foreach ($file in Get-ChildItem -LiteralPath $Folder -Filter *.json) {
        try { $record = Get-Content -LiteralPath $file.FullName -Raw -Encoding UTF8 | ConvertFrom-Json } catch { continue }
        $alive = [bool](Get-Process -Id ([int]$record.pid) -ErrorAction SilentlyContinue)
        if (-not $alive -or ([datetime]$record.until) -lt (Get-Date)) {
            Remove-Item -LiteralPath $file.FullName -ErrorAction SilentlyContinue
            continue
        }
        if ([int]$record.pid -ne $Except) { $total += [double]$record.gb }
    }
    return $total
}
# True and the reservation written when the free memory, less what the other flows reserved, covers the need; one
# flow at a time looks and writes (a mutex), so two cannot both take the same room
function Request-Memory([string]$Folder, [int]$Owner, [string]$Label, [double]$NeedGB, [double]$FreeGB, [int]$Minutes = 10) {
    $mutex = New-Object System.Threading.Mutex($false, "Global\StockResearchMemoryReservation")
    $held = $false
    try {
        try { $held = $mutex.WaitOne(30000) } catch [System.Threading.AbandonedMutexException] { $held = $true }
        if (($FreeGB - (Get-ReservedGB $Folder $Owner)) -lt $NeedGB) { return $false }
        New-Item -ItemType Directory -Force -Path $Folder | Out-Null
        $record = [ordered]@{ pid = $Owner; label = $Label; gb = $NeedGB; until = (Get-Date).AddMinutes($Minutes).ToString("s") }
        [System.IO.File]::WriteAllText((Join-Path $Folder "$Owner.json"), ($record | ConvertTo-Json -Compress),
                                       (New-Object System.Text.UTF8Encoding($false)))
        return $true
    } finally {
        if ($held) { $mutex.ReleaseMutex() }
        $mutex.Dispose()
    }
}
#endregion step-helpers
$script:NotedSteps = @()
$script:UnfinishedSteps = @()
function Invoke-Step([string]$Label, [string[]]$Arguments) {
    # 2026-10-29 (使用者：是你的程式太肥、架構太肥；不要為了省效能最後又給我錯的資料): when the step is asked for — every
    # earlier step of the flow has ended — handed to it (research/shared_steps.py): a run of the same step that started
    # after this moment and finished read all of it, and the step is skipped; the next whole second, never earlier
    $env:RESEARCH_STEP_ASKED = "$([DateTimeOffset]::UtcNow.ToUnixTimeSeconds() + 1)"
    # 2026-10-20: three pipelines ended with the board at once (3-4 GB and a CPU each) and a deploy timed out; the
    # board and the month's list are rebuilt by one run at a time — wait while another research process runs the same.
    # 2026-10-29: before the memory wait, so the memory is looked at just before the step starts
    foreach ($exclusive in @("forward-board", "--step select", "--step holdout")) {
        if (($Arguments -join " ") -like "*$exclusive*") {
            Wait-While "等另一個研究流程的 $exclusive 步驟跑完（同時只跑一個）" {
                Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" | Where-Object {
                    $_.CommandLine -like "*quant_platform.research*$exclusive*" } } 60
        }
    }
    # 2026-10-29 (AGENTS.md 研究規範：避開 13:30–14:40): every step, not only a flow's first — a flow that began in the
    # morning started its board at 13:54. Not the market-hours capture (liveflow)
    if ($Name -notin $RealTimeFlows) {
        Wait-While "盤後單時段（13:30～14:40），這一步 14:40 再開始" {
            (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 120
    }
    # 2026-10-30: at 05:41 the disk was full for a while (the full search's phase b stopped on "No space left on
    # device"; 256 GB free again by 09:00, the writer unknown) — a step waits for room instead of failing half written
    Wait-While "等磁碟空間：C 槽可用少於 $DiskGB GB" {
        ((Get-PSDrive -Name C).Free / 1GB) -lt $DiskGB } 300
    Wait-ForSimulationSlot $Arguments
    Wait-ForMemory $Arguments
    $out = Join-Path $logs "$Name-$stamp-$Label.log"
    $err = Join-Path $logs "$Name-$stamp-$Label.err.log"
    Write-Note "步驟 $Label 開始：python $($Arguments -join ' ')（輸出：$out）"
    $process = Start-Process -FilePath $python -ArgumentList (Join-Arguments $Arguments) -WorkingDirectory $root -NoNewWindow -Wait -PassThru `
        -RedirectStandardOutput $out -RedirectStandardError $err
    Remove-Item Env:RESEARCH_STEP_ASKED -ErrorAction SilentlyContinue     # not for a command the flow runs on its own
    Write-Note "步驟 $Label 結束（結束碼 $($process.ExitCode)）"
    $script:StepExit = $process.ExitCode
    # 2026-10-24: the restart from the Start menu on 10-23 03:27 killed fmdaily_a's download step; the pipeline logged
    # the code, ran to its end and wrote "done", so it was never resumed (fmdaily_b, killed whole, was). A step ended by
    # the system (0x40010004 terminated, 0xC000013A console closed, 0xC0000142 / 0xC000026B shutdown) stops the
    # pipeline as "interrupted": resume-research.ps1 starts it again (each pipeline resumes where it can).
    if ($process.ExitCode -in @(1073807364, -1073741510, -1073741502, -1073741205)) {
        Write-Note "步驟 $Label 被系統結束（關機、重開機或主控台關閉）：流程標成中斷，服務下次啟動時自動重開"
        Write-PipelineRecord "interrupted"
        exit 1
    }
    # 2026-11-04: regate221's training died on 11-03 01:54 (CUDA out of memory) and its refit at 19:43 (MemoryError);
    # the flow went on with its rules, statistics and lists on a model never made. A step that ended on an error stops
    # the flow as "failed": the 16:00 check shows it, nothing restarts it by itself.
    # 2026-11-12: also a step that never ran (argparse refused its command line — refitfix, 11-08, went on and was
    # marked done); a step that ran and could not do its work is remembered and the flow ends as failed (Get-StepVerdict)
    $verdict = Get-StepVerdict $process.ExitCode $err
    if ($verdict -eq "stop") {
        Write-Note "步驟 $Label 出錯（結束碼 $($process.ExitCode)，錯誤在 $err）：流程停在這裡、標成失敗，後面的步驟不跑"
        Write-PipelineRecord "failed"
        exit 1
    }
    if ($verdict -eq "unfinished") {
        Write-Note "步驟 $Label 沒有做完它的工作（結束碼 $($process.ExitCode)，說明在 $err）：後面的步驟照跑，流程結束時標成失敗"
        $script:UnfinishedSteps += "$Label（結束碼 $($process.ExitCode)）"
    }
    if ($verdict -eq "noted") { $script:NotedSteps += "$Label（結束碼 1）" }
}

# 2026-11-12: the flow's end — "done" only when every step did its work
function Complete-Pipeline {
    if ($script:UnfinishedSteps.Count -gt 0) {
        Write-Note "流程結束，但有步驟沒有做完：$($script:UnfinishedSteps -join '、')；標成失敗"
        Write-PipelineRecord "failed"
        exit 1
    }
    Write-PipelineRecord "done"
}

switch ($Name) {
    "data-a" {
        # R15 stage A (2026-10-05): lists, TPEx prices, quarterly statements (listed and TPEx), TPEx chips.
        Invoke-Step "1-lists" @("-m", "quant_platform.research.history", "finmind", "--codes", "lists")
        Invoke-Step "2-tpex-prices" @("-m", "quant_platform.research.history", "finmind", "--codes", "tpex", "--datasets", "TaiwanStockPrice")
        Invoke-Step "3-statements" @("-m", "quant_platform.research.history", "finmind", "--codes", "all", "--datasets", "statements")
        Invoke-Step "4-tpex-chips" @("-m", "quant_platform.research.history", "finmind", "--codes", "tpex")
    }
    "daily" {
        # The new design (S9-W02): 2015-06 onward, decisions every trading day, the owner's account.
        # Every batch (a rule already run on this data version is not run again), then the statistics
        # for the listed and the listed-plus-TPEx data versions (2026-10-05: R6 tpex, R7 overlays).
        foreach ($batch in @("factors", "risk", "chips", "combos", "tpex", "overlays")) {
            Invoke-Step "daily-$batch" @("-m", "quant_platform.research", "daily", "--name", $batch, "--broker", "cathay")
        }
        Invoke-Step "stats-twse" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "stats-all" @("-m", "quant_platform.research", "stats", "--family", "daily", "--universe", "all")
    }
    "model" {
        # R15 stage B (2026-10-06): train the walk-forward models, run the model rules, the statistics.
        # gbm-1.1.0 (excess-return label); gbm-1.0.0 ran on 2026-10-06 00:29 with --model-version gbm-1.0.0
        Invoke-Step "1-train" @("-m", "quant_platform.research", "model", "--model-version", "gbm-1.1.0")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "model-excess", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "statements" {
        # 2026-10-06: the statement table, factor strength with the statement factors, the statement-aware
        # model (gbm-1.2.0), the statement rules, the statistics.
        Invoke-Step "1-table" @("-m", "quant_platform.research.history", "fundamentals")
        Invoke-Step "2-strength" @("-m", "quant_platform.research", "factors", "--recent")
        Invoke-Step "3-train" @("-m", "quant_platform.research", "model", "--model-version", "gbm-1.2.0")
        Invoke-Step "4-rules" @("-m", "quant_platform.research", "daily", "--name", "statements", "--broker", "cathay")
        Invoke-Step "5-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "statements-refresh" {
        # The quarterly statements refresh (2026-10-07; the worker starts it the night after a filing
        # deadline): companies still trading without the due quarter, then the statement table again.
        Invoke-Step "1-statements" @("-m", "quant_platform.research.history", "finmind", "--codes", "all", "--datasets", "statements", "--refresh-quarter", "due")
        Invoke-Step "2-table" @("-m", "quant_platform.research.history", "fundamentals")
    }
    "rl" {
        # R15 stage C1 (2026-10-06): the RL exposure overlay on the best trend rule, walk-forward 2017 on.
        Invoke-Step "rl" @("-m", "quant_platform.research", "rl", "--broker", "cathay", "--rl-version", "rl-overlay-1.1.0")
    }
    "lowdd" {
        # 2026-10-09: 100% stocks aiming at a drawdown within 5 points of 0050's (calm stocks; volatility
        # scaling into cash), then the statistics.
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "lowdd", "--broker", "cathay")
        Invoke-Step "2-volscale" @("-m", "quant_platform.research", "daily", "--name", "volscale", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "largecap" {
        # 2026-10-09: 100% stocks picked among the 100 largest only, equal amounts; then the statistics.
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "largecap", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "largecap2" {
        # 2026-10-09: three more large-cap rules (calm weighting, revenue confirmation, trend and model in one
        # score); then the statistics.
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "largecap2", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "evidence" {
        # 2026-10-10: the six ideas from the Taiwan-quant review (revenue calendar, trend quality, a lottery
        # gate, a four-factor score), registered before the new factors' strength; then the statistics and
        # the factor strength including the three new trend-quality factors.
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "evidence", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-factors" @("-m", "quant_platform.research", "factors", "--recent")
    }
    "scan" {
        # 2026-10-10: the broad two-stage search (research/scan.py): about 40,000 candidates screened on
        # 2015-06..2020-09 in 6 processes, the best 80 distinct ones through the full engine; then the statistics.
        Invoke-Step "1-scan" @("-m", "quant_platform.research", "scan", "--broker", "cathay", "--workers", "6", "--finalists", "80")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "scan4" {
        # 2026-10-10: the same search with four signals a set (about 330,000 candidates); finalists must differ
        # from every earlier scan finalist too. Then the statistics.
        Invoke-Step "1-scan" @("-m", "quant_platform.research", "scan", "--broker", "cathay", "--workers", "6", "--finalists", "80", "--signals-min", "4", "--signals-max", "4")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "robots" {
        # 2026-10-10 (使用者：兩個都做＋純技術分析的 RL 機器人): the new model without monthly revenue and its
        # scan, the technical RL robot and its rules, RL 3.0 across the T0 candidates, then the statistics.
        Invoke-Step "1-model" @("-m", "quant_platform.research", "model", "--model-version", "gbm-1.4.0")
        Invoke-Step "2-scan-model" @("-m", "quant_platform.research", "scan", "--broker", "cathay", "--workers", "6", "--finalists", "20", "--require", "ml_gbm_quality")
        Invoke-Step "3-tech-rl" @("-m", "quant_platform.research", "tech-rl")
        Invoke-Step "4-tech-rules" @("-m", "quant_platform.research", "daily", "--name", "techbot", "--broker", "cathay")
        Invoke-Step "5-rl3" @("-m", "quant_platform.research", "rl-strategies", "--broker", "cathay")
        Invoke-Step "6-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "resume4" {
        # 2026-10-10: the four-signal scan's second stage (its first stage finished; it stopped on a newer
        # model's seed), then every T0 candidate in equal shares as one account, then the statistics.
        Invoke-Step "1-scan4-stage2" @("-m", "quant_platform.research", "scan", "--broker", "cathay", "--finalists", "80", "--resume", "instance/research/scans/scan-1.0.0-20261010-021730")
        Invoke-Step "2-t0equal" @("-m", "quant_platform.research", "daily", "--name", "t0equal", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "robot2" {
        # 2026-10-10: the technical robot's second version (weekly decisions), its two rules, the statistics.
        Invoke-Step "1-tech-rl" @("-m", "quant_platform.research", "tech-rl", "--tech-version", "tech-rl-1.1.0")
        Invoke-Step "2-tech-rules" @("-m", "quant_platform.research", "daily", "--name", "techbot2", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "wide4" {
        # 2026-10-10: the four-signal scan's second stage again, choosing distinct finalists from its best
        # 5,000 (not 600: the top 600 were near-copies of each other), then the statistics.
        Invoke-Step "1-scan4-wide" @("-m", "quant_platform.research", "scan", "--broker", "cathay", "--finalists", "80", "--pool", "5000", "--resume", "instance/research/scans/scan-1.0.0-20261010-021730")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "consensus" {
        # 2026-10-11: the T0 consensus list (top 20 and top 40), the crowding / size / overlap diagnostics of the
        # T0 candidates and the list (not trials), then the statistics.
        Invoke-Step "1-consensus" @("-m", "quant_platform.research", "daily", "--name", "consensus", "--broker", "cathay")
        Invoke-Step "2-diagnose" @("-m", "quant_platform.research", "diagnose", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "trials" {
        # 2026-10-11: effective trials of the earlier scans (sampled replays), then the statistics with them.
        Invoke-Step "1-scan-trials" @("-m", "quant_platform.research", "scan-trials", "--broker", "cathay", "--workers", "6")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "leakcheck" {
        # 2026-10-11: the truncation check — every factor recomputed from data cut at 5 random sessions.
        Invoke-Step "1-leakcheck" @("-m", "quant_platform.research", "leakcheck")
    }
    "devconsensus" {
        # 2026-10-11: the clean test of the consensus method (180 development-period finalists), then statistics.
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "devconsensus", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "modelf" {
        # 2026-10-12: gbm-2.0.0 (the ensemble), then — only if it passes its registered gate — its rule, the scan
        # of sets containing it (scan 1.1.0: stability-chosen finalists), and the statistics.
        Invoke-Step "1-model" @("-m", "quant_platform.research", "model", "--model-version", "gbm-2.0.0")
        Invoke-Step "2-rule" @("-m", "quant_platform.research", "daily", "--name", "modelf", "--broker", "cathay")
        Invoke-Step "3-scan" @("-m", "quant_platform.research", "scan", "--broker", "cathay", "--workers", "6", "--finalists", "20", "--require", "ml_gbm_ens")
        Invoke-Step "4-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "costswitch" {
        # 2026-10-12: cost-aware switching on the two consensus frames, then the statistics.
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "costswitch", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "rawv2" {
        # 2026-10-13: five new price-and-volume factors — their strength (description), then the scan of every
        # 1-4 signal set holding at least one of those that pass the novelty gate (scan 1.1.0), the statistics.
        Invoke-Step "1-factors" @("-m", "quant_platform.research", "factors", "--recent")
        Invoke-Step "2-scan" @("-m", "quant_platform.research", "scan", "--broker", "cathay", "--workers", "6", "--finalists", "80", "--signals-min", "1", "--signals-max", "4", "--require-new")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "techmodel" {
        # 2026-10-13: the technical robot's second version, step 1 — the ensemble on the 20 technical factors
        # (gbm-2.1.0) and its weekly top-20 rule (judged against #2090), then the statistics.
        Invoke-Step "1-model" @("-m", "quant_platform.research", "model", "--model-version", "gbm-2.1.0")
        Invoke-Step "2-rule" @("-m", "quant_platform.research", "daily", "--name", "techmodel", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "hypotheses" {
        # 2026-10-13: the owner's waiting hypothesis checks (started by the worker when one is waiting).
        Invoke-Step "1-check" @("-m", "quant_platform.research", "hypotheses", "--broker", "cathay")
    }
    "minhold" {
        # 2026-10-13: the four best rules without the 20-session minimum holding, then the statistics.
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "minhold", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "engine13" {
        # 2026-10-13 (使用者：請符合市場交易規則；被擋下隔天重新評估): engine 1.3.0 — the new-factor scan's second
        # stage again, every T0 candidate and T1 run again, the statistics, then the common-start board and the
        # three-month replays.
        Invoke-Step "1-rawv2-stage2" @("-m", "quant_platform.research", "scan", "--broker", "cathay", "--finalists", "80", "--pool", "5000", "--resume", "instance/research/scans/scan-1.1.0-20261013-092329")
        Invoke-Step "2-rerun" @("-m", "quant_platform.research", "daily", "--name", "rerun13", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "4-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "dividends" {
        # 2026-10-13 (使用者：所有交易都要照台股的規則和機制): each stock's dividend policy — cash per share and
        # its payment date, stock dividends, cash capital increases — so the engine pays cash dividends as
        # cash on the payment date and stock dividends as whole shares (FinMind TaiwanStockDividend).
        Invoke-Step "1-dividends" @("-m", "quant_platform.research.history", "finmind", "--codes", "all", "--datasets", "TaiwanStockDividend")
    }
    "engine140" {
        # 2026-10-13 (使用者：確實檢查所有交易都照台股的交易規則和機制): the dividend policies (resumes where the
        # download stopped), then the same 211 rules on engine 1.4.0 — whole shares, cash dividends paid as cash,
        # ex-dates moved off typhoon closures, the exchange's limits on ex-rights days, fees per order part with
        # the period's minimum, at most 1% of a stock's turnover per order — the statistics, the board, and the
        # trade audit of every tracked rule.
        # a dividends download already running (pipeline "dividends") is waited for, not started twice
        while (Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" | Where-Object { $_.CommandLine -like "*finmind*TaiwanStockDividend*" }) {
            Start-Sleep -Seconds 300
        }
        Invoke-Step "1-dividends" @("-m", "quant_platform.research.history", "finmind", "--codes", "all", "--datasets", "TaiwanStockDividend")
        Invoke-Step "2-rerun" @("-m", "quant_platform.research", "daily", "--name", "rerun140", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "4-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
        Invoke-Step "5-audit" @("-m", "quant_platform.research", "trade-audit", "--broker", "cathay")
    }
    "t0scan5" {
        # 2026-10-14 (使用者：繼續尋找 T0；制度要修正到所有策略，包含機器學習與 RL): scan 1.2.0 — every set of 1–3 of
        # the 47 signals, both universes and weightings, holding by the trend (69,372 candidates) — screened on
        # 2015-06..2020-09 now (the screen needs no dividends); the full-engine stage, the model, robot and blend
        # rules on engine 1.4.0, the statistics and the board wait for engine140 (dividends, the 211 rules).
        $screened = Get-ChildItem (Join-Path $root "instance\research\scans") -Directory -Filter "scan-1.2.0-*" |
            Where-Object { Test-Path (Join-Path $_.FullName "summary.json") }
        if (-not $screened) {                     # a restart after a reboot does not screen again
            Invoke-Step "1-screen" @("-m", "quant_platform.research", "scan", "--broker", "cathay", "--workers", "6", "--finalists", "0")
        }
        while (Get-CimInstance Win32_Process -Filter "Name = 'powershell.exe'" | Where-Object { $_.CommandLine -like "*research-pipeline.ps1*-Name engine140*" }) {
            Start-Sleep -Seconds 300
        }
        $scanFolder = (Get-ChildItem (Join-Path $root "instance\research\scans") -Directory -Filter "scan-1.2.0-*" | Sort-Object Name | Select-Object -Last 1).FullName
        Invoke-Step "2-finalists" @("-m", "quant_platform.research", "scan", "--broker", "cathay", "--finalists", "80", "--pool", "5000", "--resume", $scanFolder)
        Invoke-Step "3-models" @("-m", "quant_platform.research", "daily", "--name", "rerun_models", "--broker", "cathay")
        Invoke-Step "4-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "5-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "timefactors" {
        # 2026-10-14 (使用者：因子裡面有考慮到時間的部分嗎？): the calendar and event-time family — its strength
        # first, then every 1-4 signal set with at least one time factor that passes the novelty gate (scan 1.2.0,
        # holding by the trend), the statistics and the board. Waits for t0scan5 (and so for engine140).
        while (Get-CimInstance Win32_Process -Filter "Name = 'powershell.exe'" | Where-Object { $_.CommandLine -like "*research-pipeline.ps1*-Name t0scan5*" -or $_.CommandLine -like "*research-pipeline.ps1*-Name engine140*" }) {
            Start-Sleep -Seconds 300
        }
        # the big screen keeps out of 12:00–14:45: the 13:50 after-close orders need the machine
        while ((Get-Date).TimeOfDay -ge [TimeSpan]"12:00" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:45") {
            Start-Sleep -Seconds 300
        }
        Invoke-Step "1-factors" @("-m", "quant_platform.research", "factors", "--recent")
        Invoke-Step "2-scan" @("-m", "quant_platform.research", "scan", "--broker", "cathay", "--workers", "6", "--finalists", "80", "--pool", "5000", "--signals-min", "1", "--signals-max", "4", "--require-time")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "4-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
        Invoke-Step "5-leakcheck" @("-m", "quant_platform.research", "leakcheck")
    }
    "factormom" {
        # 2026-10-14: factor momentum (research/factor_timing.py) — one untuned rule, then the statistics and the
        # board. Waits for the time-factor search and keeps out of 12:00–14:45.
        while (Get-CimInstance Win32_Process -Filter "Name = 'powershell.exe'" | Where-Object { $_.CommandLine -like "*research-pipeline.ps1*-Name timefactors*" -or $_.CommandLine -like "*research-pipeline.ps1*-Name t0scan5*" }) {
            Start-Sleep -Seconds 300
        }
        while ((Get-Date).TimeOfDay -ge [TimeSpan]"12:00" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:45") {
            Start-Sleep -Seconds 300
        }
        Invoke-Step "1-rule" @("-m", "quant_platform.research", "daily", "--name", "factormom", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "robot20" {
        # (named robot20: "robot2" is the 2026-10-10 weekly robot 1.1.0, and a switch runs every case that matches)
        # 2026-10-14 (使用者：RL 為什麼學到不交易？目標設計有問題？): the technical robot 2.0 — always invested, it
        # chooses the 20 technical factors' weights every 20 sessions, rewarded by the account against 0050 over those
        # sessions (research/rl_timing.py); trained walk-forward, then its rule against "every factor alike" and
        # technical factor momentum, the statistics and the board. Waits for factormom; keeps out of 12:00–14:45.
        while (Get-CimInstance Win32_Process -Filter "Name = 'powershell.exe'" | Where-Object { $_.CommandLine -like "*research-pipeline.ps1*-Name factormom*" -or $_.CommandLine -like "*research-pipeline.ps1*-Name timefactors*" }) {
            Start-Sleep -Seconds 300
        }
        while ((Get-Date).TimeOfDay -ge [TimeSpan]"12:00" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:45") {
            Start-Sleep -Seconds 300
        }
        Invoke-Step "1-train" @("-m", "quant_platform.research", "tech-rl2")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "robot2", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "4-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "shortdata" {
        # 2026-10-14 (資料缺口：借券賣出餘額、當沖比例): FinMind's daily short-sale balances (margin and securities
        # lending) and day trading, every listed and TPEx code; the download pauses 13:30–15:30 by itself.
        Invoke-Step "1-short" @("-m", "quant_platform.research.history", "finmind", "--codes", "all", "--datasets", "TaiwanDailyShortSaleBalances")
        Invoke-Step "2-daytrade" @("-m", "quant_platform.research.history", "finmind", "--codes", "all", "--datasets", "TaiwanStockDayTrading")
    }
    "shortfactors" {
        # 2026-10-14: once shortdata is in — the chip tables rebuilt with the lending and day-trading data, the
        # factors' strength, every 1-4 signal set with a short factor that passes the novelty gate (holding by the
        # trend), the statistics, the board and the leak check. Keeps out of 12:00–14:45.
        while (Get-CimInstance Win32_Process -Filter "Name = 'powershell.exe'" | Where-Object { $_.CommandLine -like "*research-pipeline.ps1*-Name shortdata*" -or $_.CommandLine -like "*research-pipeline.ps1*-Name robot2*" -or $_.CommandLine -like "*research-pipeline.ps1*-Name factormom*" }) {
            Start-Sleep -Seconds 300
        }
        while ((Get-Date).TimeOfDay -ge [TimeSpan]"12:00" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:45") {
            Start-Sleep -Seconds 300
        }
        Invoke-Step "1-chips" @("-m", "quant_platform.research.history", "chips")
        Invoke-Step "2-factors" @("-m", "quant_platform.research", "factors", "--recent")
        Invoke-Step "3-scan" @("-m", "quant_platform.research", "scan", "--broker", "cathay", "--workers", "6", "--finalists", "80", "--pool", "5000", "--signals-min", "1", "--signals-max", "4", "--require-short")
        Invoke-Step "4-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "5-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
        Invoke-Step "6-leakcheck" @("-m", "quant_platform.research", "leakcheck")
    }
    "engine131" {
        # 2026-10-13 evening: engine 1.3.1 (an unsold delisted holding is worthless) — the same 64 rules
        # again, each with the fixed 20-session minimum, with none, and with hold "trend" (使用者：還在漲就留著),
        # and the new-factor scan's 19 finalists as chosen and with hold "trend"; then the statistics, the
        # common-start board and the three-month replays.
        Invoke-Step "1-rerun" @("-m", "quant_platform.research", "daily", "--name", "rerun131", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "news-events" {
        # R15 D (2026-10-09): score the collected headlines not scored yet (also every trading day 21:45).
        Invoke-Step "1-score" @("-m", "quant_platform.research", "news-events")
    }
    "ai-researcher" {
        # S9-W07 (2026-10-09): one weekly round of the new-design AI researcher, then the statistics.
        Invoke-Step "1-round" @("-m", "quant_platform.research", "researcher")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "t0hunt" {
        # 2026-10-09: factor strength (with the revenue event factor), five fixed rules, the statistics.
        Invoke-Step "1-factors" @("-m", "quant_platform.research", "factors", "--recent")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "t0hunt", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "model-60" {
        # 2026-10-09: the model that learns the next 60 sessions (gbm-1.3.0), its two rules, the statistics.
        Invoke-Step "1-train" @("-m", "quant_platform.research", "model", "--model-version", "gbm-1.3.0")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "model-60", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "blends" {
        # 2026-10-09: accounts split across strategy families (research/blend.py), then the statistics.
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "blends", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "rl-sleeves" {
        # R15 stage C3 (2026-10-09): the RL allocator across the model rule, the trend rule and 0050.
        Invoke-Step "rl" @("-m", "quant_platform.research", "rl-sleeves", "--broker", "cathay", "--sleeves-version", "rl-sleeves-2.0.0")
    }
    "execution" {
        # R4 (2026-10-07): the tracked rules' stock orders against the cached odd-lot auctions.
        Invoke-Step "1-check" @("-m", "quant_platform.research", "execution", "--broker", "cathay")
    }
    "exits" {
        # R15 C1b (2026-10-07): train the learned exit, run the trend rule with it, the statistics.
        Invoke-Step "1-train" @("-m", "quant_platform.research", "exits")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "exits", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "turnover" {
        # 2026-10-07: the T0 candidate with less trading (5-session score average, weekly decisions), then the statistics.
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "turnover", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "audit" {
        Invoke-Step "audit" @("-m", "quant_platform.research", "trade-audit", "--broker", "cathay")
        # 2026-10-25 (使用者：所有策略確定都合理嗎): every forward account's decisions ranked again the way a backtest does
        Invoke-Step "forward-audit" @("-m", "quant_platform.research", "forward-audit")
        # 2026-10-28 (research_method §7「選股條件的緩衝」): the forward forced sales against the holdings kept
        Invoke-Step "forward-forced" @("-m", "quant_platform.research", "forward-forced")
        # 2026-10-28 (research_method §7「重現性」): a sample of the pool's latest results run again by the engine
        Invoke-Step "reproduce-check" @("-m", "quant_platform.research", "reproduce-check", "--sample", "30", "--broker", "cathay")
        # 2026-10-26 (使用者：你現在全部都是正確的嗎): the factor truncation check (new factors too) and the search's
        # screen against the engine, weekly; the research overview shows every check's latest result
        Invoke-Step "leakcheck" @("-m", "quant_platform.research", "leakcheck")
        Invoke-Step "screen-check" @("-m", "quant_platform.research", "screen-check")
    }
    "forwardaudit" { Invoke-Step "forward-audit" @("-m", "quant_platform.research", "forward-audit") }
    # 2026-10-29 (使用者：我拿到的才叫賺): the board rebuilt on its own (ranked by the result counted)
    "board" { Invoke-Step "1-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay") }
    "halftwins_a" {
        # 2026-10-27 (research_method §7「全部過門檻規則補減碼一半版本」): every passing rule's half-guard twin that was
        # never graded (1,119), half here and half in halftwins_b side by side; halftwinsend grades the list after both.
        # Which rules pass reads the 2020-10 windows, so both wait for the gate's backfill (gate2020) to finish.
        Wait-While "等分級門檻補算跑完（gate2020）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name gate2020" }) } 300
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "halftwins_a", "--broker", "cathay")
    }
    "halftwins_b" {
        Wait-While "等分級門檻補算跑完（gate2020）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name gate2020" }) } 300
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "halftwins_b", "--broker", "cathay")
    }
    "halftwinsend" {
        Wait-While "等補評的兩個程序跑完（halftwins_a、halftwins_b）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and ($_.CommandLine -match "-Name halftwins_a" -or $_.CommandLine -match "-Name halftwins_b") }) } 120
        Wait-While "等模型 K 的流程寫完名單（modelk）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name modelk" }) } 120
        Invoke-Step "1-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "2-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "3-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "4-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "5-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "gate2020" {
        # 2026-10-27 (使用者 10/26：2015 到 2020 和 2020 到現在交易的風氣差很多，不要再用 2015～2020 作為篩選；短歷史賽道
        # 加重; 10/27：問我幹嘛): the gate on the 2020-10 track. The month's list first — every row's windows from 2020-11
        # run by the engine and checked against its grade, graded again — its holdout, the forward accounts (a rule now
        # passing starts from the day after the cutoff), the board; then the registry's latest results (the windows kept
        # beside it), the rules the engine no longer reproduces run again, the stats, the forward audit.
        $avoid = { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" }
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" $avoid 300
        Invoke-Step "1-list" @("-m", "quant_platform.research", "windows2020", "--target", "list", "--workers", "2", "--broker", "cathay")
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" $avoid 300
        Invoke-Step "2-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "3-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "4-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" $avoid 300
        Invoke-Step "5-registry" @("-m", "quant_platform.research", "windows2020", "--target", "registry", "--workers", "2", "--broker", "cathay")
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" $avoid 300
        Invoke-Step "6-stale" @("-m", "quant_platform.research", "daily", "--name", "windows_stale", "--broker", "cathay")
        Invoke-Step "7-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "8-audit" @("-m", "quant_platform.research", "forward-audit")
    }
    "spreadwatch" {
        # 2026-10-27 (使用者：你跑過所有策略的數量他的分佈): while the full-period search runs, every 15 minutes the end
        # money of its newly sampled settings (scan-full-spread), so the dashboard's spread follows it; once more after
        do {
            Invoke-Step "spread" @("-m", "quant_platform.research", "scan-full-spread")
            Start-Sleep -Seconds 900
        } while ([bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name fullscan" }))
        Invoke-Step "spread-final" @("-m", "quant_platform.research", "scan-full-spread")
    }
    "leakfixend" {
        # 2026-10-27: leakfix's last steps again — the list's holdout and the board failed on a shadowed import
        # (broker_costs, fixed), the restart on a reason with a space (Windows PowerShell split it); no spaces now
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "2-forward" @("-m", "quant_platform.research", "forward", "--restart-uses", "block_volume_20,ml_gbm_j,rl_rolling35,rolling35_equal", "--reason", "2026-10-26防偷看檢查：鉅額交易量補0修正、模型J與RL3.5重訓後從起算日重新記錄")
        Invoke-Step "3-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
        Invoke-Step "4-audit" @("-m", "quant_platform.research", "forward-audit")
    }
    "modelk" {
        # 2026-10-26 (使用者：付費的資料你練了沒; research_method §7「模型 K」, written before the run): every paid table in
        # one model (gbm-2.7.0), after the leak fix has retrained model J (its yardstick) and freed the CPU
        Wait-While "等防偷看修正流程 leakfix 跑完（模型 J 是模型 K 的比較基準）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name leakfix" }) } 120
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-model" @("-m", "quant_platform.research", "model", "--model-version", "gbm-2.7.0")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "modelk", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "4-refit" @("-m", "quant_platform.research", "rolling", "--step", "models", "--missing-only")
        Invoke-Step "5-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "6-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "7-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "8-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "fullscan" {
        # 2026-10-26 (使用者：不要再用 2015～2020 篩、全部都測過一遍、要真的上億個、付費資料要進去、最嚴格最完整; research_method
        # §7「全段大搜尋」, written before the run): research/scan_full.py — phase a (1-4 signals), phase b (5 of phase a's 50
        # most passing), each a stage 1 on the GPU in two processes over 2015-06..cutoff and up to 1,500 finalists in the
        # engine; then the month's list grades them, their forward accounts, the board, the leak check, the audits.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        # 2026-10-27: phase a stopped on an error at 02:50 and the pipeline went on to phase b (signals from 9% of phase
        # a) — a phase that fails stops the pipeline as "failed" (the daily check shows it) instead
        foreach ($phase in @("a", "b")) {
            Invoke-Step "$(if ($phase -eq 'a') { 1 } else { 2 })-phase-$phase" @("-m", "quant_platform.research", "scan-full", "--phase", $phase, "--broker", "cathay")
            if ($script:StepExit -ne 0) {
                Write-Note "全段大搜尋 $phase 段沒有正常結束：流程停在這裡（標成失敗），修好後重開會從進度檔接著跑"
                Write-PipelineRecord "failed"
                exit 1
            }
        }
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "4-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "5-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "6-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "7-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
        Invoke-Step "8-leakcheck" @("-m", "quant_platform.research", "leakcheck")
        Invoke-Step "9-audit" @("-m", "quant_platform.research", "forward-audit")
        Invoke-Step "10-screen-check" @("-m", "quant_platform.research", "screen-check")
    }
    "leakfix" {
        # 2026-10-26 (the leak check, 106 factors): block_volume_20 counted a missing row as 0 only for the codes the
        # block-trade table holds somewhere — whether a stock would ever have a block trade leaked; model J learned
        # from it and the robot 3.5 reads model J. The factor is fixed (chips._paid); the old model J and robot 3.5 are
        # copied aside (models' "*.leaky-20261026"), retrained, their rules run again, the October list regrades them,
        # their forward accounts are recorded again from 9/1, then the board, the leak check and the forward audit.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        # (not $name: PowerShell names are case-blind, and $Name is this script's validated parameter — the first run
        # at 22:08 failed to copy anything that way; the yearly model J was retrained over its old files)
        $models = Join-Path $root "instance\research\models"
        $robotKept = Join-Path $models "block-rl-3.5.0.leaky-20261026"
        if (-not (Test-Path -LiteralPath $robotKept)) { Copy-Item -LiteralPath (Join-Path $models "block-rl-3.5.0") -Destination $robotKept -Recurse }
        $refit = Join-Path $models "gbm-2.6.0\monthly\2026-08-31.pkl"
        if (Test-Path -LiteralPath $refit) {
            $aside = Join-Path $models "gbm-2.6.0.superseded-20261026\monthly"
            New-Item -ItemType Directory -Force -Path $aside | Out-Null
            Move-Item -LiteralPath $refit -Destination (Join-Path $aside "2026-08-31.pkl") -Force
        }
        Invoke-Step "1-model-j" @("-m", "quant_platform.research", "model", "--model-version", "gbm-2.6.0")
        Invoke-Step "2-robot35" @("-m", "quant_platform.research", "block-rl35")
        Invoke-Step "3-rules" @("-m", "quant_platform.research", "daily", "--name", "leakfix", "--no-half", "--broker", "cathay")
        Invoke-Step "4-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "5-refit" @("-m", "quant_platform.research", "rolling", "--step", "models", "--missing-only")
        Invoke-Step "6-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--regrade-uses", "block_volume_20,ml_gbm_j,rl_rolling35,rolling35_equal", "--workers", "2", "--broker", "cathay")
        Invoke-Step "7-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "8-forward" @("-m", "quant_platform.research", "forward", "--restart-uses", "block_volume_20,ml_gbm_j,rl_rolling35,rolling35_equal", "--reason", "2026-10-26防偷看檢查：鉅額交易量補0修正、模型J與RL3.5重訓後從起算日重新記錄")
        Invoke-Step "9-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
        Invoke-Step "10-leakcheck" @("-m", "quant_platform.research", "leakcheck")
        Invoke-Step "11-audit" @("-m", "quant_platform.research", "forward-audit")
    }
    "forwardwhy" {
        # 2026-10-26: the engine now writes the reason on every order (a partial sale's was guessed from the rule);
        # every live account recorded again from its start so the orders since 9/1 carry it, then the board and the check
        Invoke-Step "1-restart" @("-m", "quant_platform.research", "forward", "--restart-live", "--reason", "2026-10-26：引擎在每筆委託寫下實際原因（部分賣出原本是依規則設定猜的），重新記錄讓9/1以來的委託都帶原因；決定與結果不變")
        Invoke-Step "2-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
        Invoke-Step "3-audit" @("-m", "quant_platform.research", "forward-audit")
    }
    "lendingdata" {
        # 2026-10-15 (借券賣出餘額低是強因子，沿著借券這條線): FinMind's securities-lending deals (lots and fee rate of
        # each deal) for every listed and TPEx code; the download pauses 13:30–15:30 by itself.
        Invoke-Step "1-lending" @("-m", "quant_platform.research.history", "finmind", "--codes", "all", "--datasets", "TaiwanStockSecuritiesLending")
    }
    "lendingfactors" {
        # 2026-10-15: once lendingdata is in — the chip tables rebuilt with the lending deals, the factors' strength,
        # every 1-4 signal set with a lending factor that passes the novelty gate (holding by the trend), the
        # statistics, the board and the leak check. Keeps out of 12:00–14:45 and of 19:30–22:15 (the 21:30 chip
        # update rewrites the same files while a scan would read them).
        while (Get-CimInstance Win32_Process -Filter "Name = 'powershell.exe'" | Where-Object { $_.CommandLine -like "*research-pipeline.ps1*-Name lendingdata*" }) {
            Start-Sleep -Seconds 300
        }
        while (((Get-Date).TimeOfDay -ge [TimeSpan]"12:00" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:45") -or
               ((Get-Date).TimeOfDay -ge [TimeSpan]"19:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"22:15")) {
            Start-Sleep -Seconds 300
        }
        Invoke-Step "1-chips" @("-m", "quant_platform.research.history", "chips")
        Invoke-Step "2-factors" @("-m", "quant_platform.research", "factors", "--recent")
        Invoke-Step "3-scan" @("-m", "quant_platform.research", "scan", "--broker", "cathay", "--workers", "6", "--finalists", "80", "--pool", "5000", "--signals-min", "1", "--signals-max", "4", "--require-lending")
        Invoke-Step "4-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "5-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
        Invoke-Step "6-leakcheck" @("-m", "quant_platform.research", "leakcheck")
    }
    "rebuild142" {
        # 2026-10-15: engine 1.4.2 (equal factor values share their percentile, an equal score goes to the more liquid
        # stock — both had gone by stock code). After lendingfactors (it runs on 1.4.2 already): every rule in the
        # registry not yet on 1.4.2 again, the statistics, the board, the trade audit and the leak check.
        while (Get-CimInstance Win32_Process -Filter "Name = 'powershell.exe'" | Where-Object { $_.CommandLine -like "*research-pipeline.ps1*-Name lendingdata*" -or $_.CommandLine -like "*research-pipeline.ps1*-Name lendingfactors*" }) {
            Start-Sleep -Seconds 300
        }
        while ((Get-Date).TimeOfDay -ge [TimeSpan]"12:00" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:45") {
            Start-Sleep -Seconds 300
        }
        Invoke-Step "1-rerun-all" @("-m", "quant_platform.research", "daily", "--name", "rerun_all", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
        Invoke-Step "4-audit" @("-m", "quant_platform.research", "trade-audit", "--broker", "cathay")
        Invoke-Step "5-leakcheck" @("-m", "quant_platform.research", "leakcheck")
    }
    "corporate" {
        # 2026-10-15 (公司財務政策): after rebuild142 — the chip tables rebuilt with the dividend changes and cash
        # capital increases, the factors' strength, every 1-4 signal set with one of them that passes the novelty gate
        # (holding by the trend), the statistics, the board and the leak check. Keeps out of 12:00–14:45 and of
        # 19:30–22:15 (the 21:30 chip update rewrites the same files).
        while (Get-CimInstance Win32_Process -Filter "Name = 'powershell.exe'" | Where-Object { $_.CommandLine -like "*research-pipeline.ps1*-Name lending*" -or $_.CommandLine -like "*research-pipeline.ps1*-Name rebuild142*" }) {
            Start-Sleep -Seconds 300
        }
        while (((Get-Date).TimeOfDay -ge [TimeSpan]"12:00" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:45") -or
               ((Get-Date).TimeOfDay -ge [TimeSpan]"19:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"22:15")) {
            Start-Sleep -Seconds 300
        }
        Invoke-Step "1-chips" @("-m", "quant_platform.research.history", "chips")
        Invoke-Step "2-factors" @("-m", "quant_platform.research", "factors", "--recent")
        Invoke-Step "3-scan" @("-m", "quant_platform.research", "scan", "--broker", "cathay", "--workers", "6", "--finalists", "80", "--pool", "5000", "--signals-min", "1", "--signals-max", "4", "--require-corporate")
        Invoke-Step "4-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "5-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
        Invoke-Step "6-leakcheck" @("-m", "quant_platform.research", "leakcheck")
    }
    "issuance" {
        # 2026-10-16 (股本膨脹): the chip tables rebuilt with the stock dividends, the factors' strength, every 1-4
        # signal set with low_issuance_250 that passes the novelty gate (holding by the trend), the statistics, the
        # board and the leak check. Keeps out of 12:00–14:45 and 19:30–22:15 (the 21:30 chip update).
        while (Get-CimInstance Win32_Process -Filter "Name = 'powershell.exe'" | Where-Object { $_.CommandLine -like "*research-pipeline.ps1*-Name corporate*" -or $_.CommandLine -like "*research-pipeline.ps1*-Name rebuild142*" }) {
            Start-Sleep -Seconds 300
        }
        while (((Get-Date).TimeOfDay -ge [TimeSpan]"12:00" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:45") -or
               ((Get-Date).TimeOfDay -ge [TimeSpan]"19:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"22:15")) {
            Start-Sleep -Seconds 300
        }
        Invoke-Step "1-chips" @("-m", "quant_platform.research.history", "chips")
        Invoke-Step "2-factors" @("-m", "quant_platform.research", "factors", "--recent")
        Invoke-Step "3-scan" @("-m", "quant_platform.research", "scan", "--broker", "cathay", "--workers", "6", "--finalists", "80", "--pool", "5000", "--signals-min", "1", "--signals-max", "4", "--require-issuance")
        Invoke-Step "4-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "5-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
        Invoke-Step "6-leakcheck" @("-m", "quant_platform.research", "leakcheck")
    }
    "dealermodel" {
        # 2026-10-16: the chip tables rebuilt with the dealers' own trading and hedging, the factors' strength, model G
        # (gbm-2.2.0: the ensemble on every factor family but monthly revenue), every 1-4 signal set with a dealer
        # factor that passes the novelty gate; then — only if model G passes its registered gate against gbm-2.0.0 —
        # its rule and every set with it; the statistics, the board and the leak check. Keeps out of 12:00–14:45 and
        # 19:30–22:15 (the 21:30 chip update rewrites the same files).
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-chips" @("-m", "quant_platform.research.history", "chips")
        Invoke-Step "2-factors" @("-m", "quant_platform.research", "factors", "--recent")
        Invoke-Step "3-model-g" @("-m", "quant_platform.research", "model", "--model-version", "gbm-2.2.0")
        Invoke-Step "4-scan-dealer" @("-m", "quant_platform.research", "scan", "--broker", "cathay", "--workers", "6", "--finalists", "80", "--pool", "5000", "--signals-min", "1", "--signals-max", "4", "--require-dealer")
        Invoke-Step "5-rule-g" @("-m", "quant_platform.research", "daily", "--name", "modelg", "--broker", "cathay")
        Invoke-Step "6-scan-g" @("-m", "quant_platform.research", "scan", "--broker", "cathay", "--workers", "6", "--finalists", "80", "--pool", "5000", "--signals-min", "1", "--signals-max", "4", "--require", "ml_gbm_ext")
        Invoke-Step "7-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "8-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
        Invoke-Step "9-leakcheck" @("-m", "quant_platform.research", "leakcheck")
    }
    "dealer2" {
        # 2026-10-16: dealermodel started at once (the waiting one could not be stopped); the same steps
        # 2026-10-16: the chip tables rebuilt with the dealers' own trading and hedging, the factors' strength, model G
        # (gbm-2.2.0: the ensemble on every factor family but monthly revenue), every 1-4 signal set with a dealer
        # factor that passes the novelty gate; then — only if model G passes its registered gate against gbm-2.0.0 —
        # its rule and every set with it; the statistics, the board and the leak check. Keeps out of 12:00–14:45 and
        # 19:30–22:15 (the 21:30 chip update rewrites the same files).
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-chips" @("-m", "quant_platform.research.history", "chips")
        Invoke-Step "2-factors" @("-m", "quant_platform.research", "factors", "--recent")
        Invoke-Step "3-model-g" @("-m", "quant_platform.research", "model", "--model-version", "gbm-2.2.0")
        Invoke-Step "4-scan-dealer" @("-m", "quant_platform.research", "scan", "--broker", "cathay", "--workers", "6", "--finalists", "80", "--pool", "5000", "--signals-min", "1", "--signals-max", "4", "--require-dealer")
        Invoke-Step "5-rule-g" @("-m", "quant_platform.research", "daily", "--name", "modelg", "--broker", "cathay")
        Invoke-Step "6-scan-g" @("-m", "quant_platform.research", "scan", "--broker", "cathay", "--workers", "6", "--finalists", "80", "--pool", "5000", "--signals-min", "1", "--signals-max", "4", "--require", "ml_gbm_ext")
        Invoke-Step "7-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "8-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
        Invoke-Step "9-leakcheck" @("-m", "quant_platform.research", "leakcheck")
    }
    "robot30" {
        # 2026-10-16 (使用者：RL 找不到 T0？學習策略有問題還是因子不夠？): the robot 3.0 — eight blocks, four offsets, a
        # held-out fifth, abstaining when it does not beat the blocks alike — then its rule and its yardstick, and the
        # statistics. The rules wait out 21:15–21:50 (the chip update rewrites the files they read).
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-train" @("-m", "quant_platform.research", "block-rl3")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "robot30", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "robot40" {
        # 2026-10-16 (使用者：不要給 RL 加一堆限制，只受交易所規則；RL 沒打贏 0050 之前不要停): the robot 4.0 — every session
        # its own weights for every stock and for cash, learned from every session (research/rl_free.py) — then its
        # rule (free: executed under the exchange's rules) and the statistics. The rule waits out 21:15–21:50.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-train" @("-m", "quant_platform.research", "free-rl4", "--broker", "cathay")
        Invoke-Step "2-rule" @("-m", "quant_platform.research", "daily", "--name", "robot40", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "dlrisk" {
        # 2026-10-16 (使用者：深度學習能不能用到交易裡輔助這些策略？GPU 先用起來): the drop-risk model on the GPU.
        Invoke-Step "1-train" @("-m", "quant_platform.research", "model", "--model-version", "dl-risk-1.0.0")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "risk", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "rolling" {
        # 2026-10-16 (使用者：訓練到兩個月前，後面兩個月做前向測試；模型也要每月更新): the monthly rolling forward test
        # (research/rolling.py). 1: every rule graded on data up to the cutoff (the end of the month two months back).
        # 2: the models retrained to the cutoff — after any full rerun on the same models has finished, so one batch
        # does not mix model sets. 3: the passing rules' fresh accounts from the cutoff to the latest session.
        Invoke-Step "1-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--workers", "2", "--broker", "cathay")
        while (Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match "quant_platform\.research daily --name rerun_all" }) {
            Start-Sleep -Seconds 120
        }
        # 2026-11-08: accounts the month's list opened before this refit (it waits for a rerun) are recorded again
        Invoke-Step "2-models" @("-m", "quant_platform.research", "rolling", "--step", "models", "--refit-accounts")
        Invoke-Step "3-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
    }
    "deep2a" {
        # 2026-10-17 (使用者：深度學習繼續優化; docs/research_dl_exits_review.md D1): the second deep version, Huber +
        # top-weighted ListNet (dl-2.0.0) — the development years first, the other years only past its registered gate
        # (research/model_deep2.py); then its rule (deep2_batch: only past the gate) and the statistics.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-train" @("-m", "quant_platform.research", "model", "--model-version", "dl-2.0.0")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "deep2", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "deep2b" {
        # 2026-10-17: the same second version learning the day's top tenth (dl-2.1.0), its own registered gate.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-train" @("-m", "quant_platform.research", "model", "--model-version", "dl-2.1.0")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "deep2", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "deep2cost" {
        # 2026-10-17 (使用者：你覺得要分析什麼就分析): stage 0 of the review (free), then the three registered rules with
        # cost-aware switching (deep2_cost_batch: dl-2.1.0, model G, the half-and-half blend), then the statistics.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-diagnose" @("-m", "quant_platform.research", "deep2-diagnose")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "deep2cost", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "deep2leak" {
        # 2026-10-17: the cost-aware dl-2.1.0 rule (#4913) ended at 3,659 萬 against 0050's 982 萬 — before believing
        # it, its scores are rebuilt from data cut at six sampled sessions and compared with the kept ones.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-leakcheck" @("-m", "quant_platform.research", "deep2-leakcheck")
    }
    "deep2risk" {
        # 2026-10-17 (R1): the three cost-aware rules with each pick's money set by its predicted drop probability.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "deep2risk", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "deep2cluster" {
        # 2026-10-17 (R2): the three cost-aware rules, at most 3 in 10 picks from one group of stocks that moved together.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "deep2cluster", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "deep2r3" {
        # 2026-10-17 (R3): the vol-neutral drop-risk model (its gate in meta.json), then — only past it — the three
        # cost-aware rules without the riskiest tenth of each volatility-and-momentum group, then the statistics.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-train" @("-m", "quant_platform.research", "model", "--model-version", "dl-risk-2.0.0")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "deep2r3", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "deep2scan" {
        # 2026-10-17 (使用者：繼續): the two-stage search with the second deep model's score in every set — each signal
        # alone first over the development period (only those beating 0050 alone), sets of up to four with it, the
        # finalists through the engine; then the statistics.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-scan" @("-m", "quant_platform.research", "scan", "--broker", "cathay", "--workers", "2", "--finalists", "80", "--pool", "5000", "--signals-min", "1", "--signals-max", "4", "--require", "ml_deep2_top", "--prefilter")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "deep2large" {
        # 2026-10-17: the three cost-aware rules ranking only the 100 largest listed stocks, then the statistics.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "deep2large", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "exit2" {
        # 2026-10-17 (E2): the weekly optimal-stopping exit on dl-2.1.0's ranking — the models and the model gate first.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-train" @("-m", "quant_platform.research", "exit2")
    }
    "coresat" {
        # 2026-10-17: the T0 consensus (cost-aware) 63% + the deep rule 37% in one account, then the statistics.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "coresat", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "deep3" {
        # 2026-10-17 (D3): dl-3.0.0 — the development years first, the rest only past its gate against dl-2.1.0;
        # then its rules (deep3_batch: only past the gate) and the statistics.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-train" @("-m", "quant_platform.research", "model", "--model-version", "dl-3.0.0")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "deep3", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "deep2wide" {
        # 2026-10-18 (S9-W15): dl-2.2.0 learning from the TPEx and small stocks too — the development years first, the
        # rest only past its gate against dl-2.1.0; then its rules (only past the gate) and the statistics.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-train" @("-m", "quant_platform.research", "model", "--model-version", "dl-2.2.0")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "deep2wide", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "robustness" {
        # 2026-10-18: the ten best T0 candidates with every cost doubled and filled a session late (a diagnostic).
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-check" @("-m", "quant_platform.research", "robustness", "--broker", "cathay", "--top", "60")
    }
    "rolling-regrade" {
        # 2026-10-18 (使用者：回撤上限放寬並標註高風險): the month's rolling selection graded again on the new tiers — every
        # registered rule (the ones made since the first grading too) on data up to the cutoff — then its forward test,
        # the forward accounts (high-risk passers from the day after the cutoff) and the common-start board.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--workers", "2", "--broker", "cathay")
        Invoke-Step "2-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "3-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "4-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "spread" {
        # 2026-10-18 (使用者：錢賺得多就可以；繼續再研究): accounts whose sleeves fall at different times (the deep rule
        # with the calm scan rule; the consensus, the deep rule and the calm rule); then the statistics, and the month's
        # rolling selection adds them and the other blends (only the rules not yet graded this month), their forward
        # test, the forward accounts and the common-start board.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "spread", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "deep2timing" {
        # 2026-10-18 (使用者：繼續研究有什麼更好的策略): the deep rule #4916 filled at the next session's close and open;
        # then the statistics; once the spread pipeline is done (one writer of the month's selection at a time), the
        # month's rolling selection adds the new rules, their forward test, the forward accounts and the board.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "deep2timing", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        $spreadRecord = Join-Path $records "spread.json"
        while ($true) {
            $state = if (Test-Path $spreadRecord) { Get-Content $spreadRecord -Raw -Encoding UTF8 | ConvertFrom-Json } else { $null }
            $alive = $state -and $state.status -eq "running" -and (Get-Process -Id $state.pid -ErrorAction SilentlyContinue)
            if (-not $alive) { break }
            Start-Sleep -Seconds 60
        }
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "trim" {
        # 2026-10-18 (使用者：繼續研究有什麼更好的策略): the deep rules and the T0 consensus, a holding grown past twice its
        # target sold back to it; the statistics; once spread and deep2timing are done (one writer of the month's
        # selection at a time), the month adds the new rules, their forward test, the forward accounts and the board.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "trim", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        foreach ($other in @("spread", "deep2timing")) {
            $otherRecord = Join-Path $records "$other.json"
            while ($true) {
                $state = if (Test-Path $otherRecord) { Get-Content $otherRecord -Raw -Encoding UTF8 | ConvertFrom-Json } else { $null }
                $alive = $state -and $state.status -eq "running" -and (Get-Process -Id $state.pid -ErrorAction SilentlyContinue)
                if (-not $alive) { break }
                Start-Sleep -Seconds 60
            }
        }
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "robot35" {
        # 2026-10-23 (research_method §7「RL 機器人 3.5」, written before the run): the robot with FinMind's paid data
        # (the holders and margin-and-loans slots, models I and J) and its yardstick
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-train" @("-m", "quant_platform.research", "block-rl35")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "robot35", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "4-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "5-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "6-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "7-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "stress" {
        # 2026-10-24 (使用者：2008 年的金融海嘯你撐得過嗎; research_method §7「大空頭壓力測試」, written before the run):
        # the strategies' models retrained from 2004 into models_long (the graphics card), then every strategy from 2007
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-train" @("-m", "quant_platform.research", "stress-train")
        Invoke-Step "2-run" @("-m", "quant_platform.research", "stress")
    }
    "protect" {
        # 2026-10-24 research_method §7「空頭減碼檢驗」: the stress test's models are already in models_long
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-run" @("-m", "quant_platform.research", "stress-protect")
    }
    "bearguard_a" {
        # 2026-10-24 research_method §7「空頭減碼第二版」: the stress strategies with each way, graded the usual way
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", $Name, "--broker", "cathay")
        # the statistics, the monthly lists and the forward accounts follow in bearguardpost, once both halves are graded
    }
    "bearguard_b" {
        # 2026-10-24 research_method §7「空頭減碼第二版」: the stress strategies with each way, graded the usual way
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", $Name, "--broker", "cathay")
        # the statistics, the monthly lists and the forward accounts follow in bearguardpost, once both halves are graded
    }
    "bearguard" {
        # 2026-10-24: the guarded rules the split run missed (BEAR_GUARD_ORIGINS fixed), then the steps every batch takes
        Wait-While "等 bearguardpost 做完名單與前向" { @(Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match "research-pipeline\.ps1.*-Name bearguardpost" }).Count -gt 0 } 60
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "bearguard", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "bearguard5" {
        # 2026-10-25 research_method §7「空頭防護第五版」: the half guard timed by the deep risk model
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", $Name, "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
        Invoke-Step "7-guards" @("-m", "quant_platform.research", "stress-guards")
    }
    "entryonly" {
        # 2026-10-26 research_method §7「選股條件只管買進」: the 55 fixed rules with eligibility "entry", graded the usual way
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "entryonly", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
        Invoke-Step "7-guards" @("-m", "quant_platform.research", "stress-guards")
    }
    "issues" {
        # 2026-10-27 (使用者：再加一個議題追蹤 — AI 科技巨頭支出的風險、台灣房市跟股市): the first full download of the
        # real-price registrations from 2023 (about 15 seasons, 16 MB each) and the lights; the worker refreshes daily at 18:20
        Invoke-Step "1-issues" @("-m", "quant_platform.research", "issues", "--full")
    }
    "band" {
        # 2026-10-27 research_method §7「選股條件的緩衝」: the 55 fixed rules with eligibility "band" (a holding is forced out
        # only under 70% of the price and turnover lines). Two simulation processes at most: after the gate's backfill
        # and the half twins (they also write the month's list).
        Wait-While "等分級門檻補算與減碼一半補評跑完（gate2020、halftwins）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name (gate2020|halftwins_a|halftwins_b|halftwinsend)" }) } 300
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "band", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
        Invoke-Step "7-guards" @("-m", "quant_platform.research", "stress-guards")
    }
    "reproduce" {
        # 2026-10-28 research_method §7「重現性」: the deep models' networks and scores are part of a rule's input now
        # (the risk model's refit to 8/31 had changed September under an unchanged input hash, so 222 stale results were
        # never registered again), and the list and the backfill grade each rule on its own universe. The October list's
        # listed-plus-TPEx rules graded again, its holdout, forward and board; the stale results run again; the windows
        # of the TPEx rules' registered results; the stats; the guards' comparison against the fresh originals.
        $avoid = { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" }
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" $avoid 300
        Invoke-Step "1-list" @("-m", "quant_platform.research", "windows2020", "--target", "list", "--other-universe", "--workers", "1", "--broker", "cathay")
        Invoke-Step "2-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "3-forward" @("-m", "quant_platform.research", "forward")
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" $avoid 300
        Invoke-Step "4-stale" @("-m", "quant_platform.research", "daily", "--name", "windows_stale", "--broker", "cathay")
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" $avoid 300
        Invoke-Step "5-registry" @("-m", "quant_platform.research", "windows2020", "--target", "registry", "--workers", "1", "--broker", "cathay")
        Invoke-Step "6-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "7-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
        Invoke-Step "8-guards" @("-m", "quant_platform.research", "stress-guards")
    }
    "rl4" {
        # 2026-10-28 research_method §7「RL 第四版」: the concentration bandit offline, walk-forward by year
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-offline" @("-m", "quant_platform.research", "rl-concentration")
        Invoke-Step "2-online" @("-m", "quant_platform.research", "rl-concentration", "--online")
    }
    "stalefix" {
        # 2026-10-28 research_method §7「重現性」: the stale-listed results checked again on their own universe (the TPEx
        # rules had been run on the listed stocks), the rest run again under a hash marking them stale, the stats
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Wait-While "等重現性流程跑完（reproduce）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name reproduce( |$)" }) } 300
        Invoke-Step "1-recheck" @("-m", "quant_platform.research", "windows2020", "--target", "stale", "--broker", "cathay")
        Invoke-Step "2-rerun" @("-m", "quant_platform.research", "daily", "--name", "windows_stale", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "modelqfix" {
        # 2026-11-18: modelq's month refit of gbm-2.12.0 (11:36) learned the plain labels (model.train_until had its own
        # copy of the label lines) - from the cutoff on it was model K. The file was set aside 11:38 (monthly\
        # 2026-09-30.plain-label-20261118.bak) and the code fixed; after modelq: the refit again, the forward test of
        # the month again, the accounts reading model Q recorded again from their start, the board
        Wait-While "等模型 Q 的流程結束（modelq）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name modelq( |$)" }) } 120
        Invoke-Step "1-refit" @("-m", "quant_platform.research", "rolling", "--step", "models", "--missing-only")
        Invoke-Step "2-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "3-restart" @("-m", "quant_platform.research", "forward", "--restart-uses", "ml_gbm_q", "--reason", "模型 Q 截止日的重訓 11/18 11:36 用錯標籤（等於模型 K），11:38 改正後重訓；讀模型 Q 的帳戶從起算日重新記錄")
        Invoke-Step "4-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "modelr" {
        # 2026-11-19 docs/research/results.md「模型 R」(written before the run): model Q without the paid tables
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-model" @("-m", "quant_platform.research", "model", "--model-version", "gbm-2.13.0")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "modelr", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Wait-While "13:05～14:40：後面的步驟會跨到盤後單時段，等它過了再跑" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:05" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "4-refit" @("-m", "quant_platform.research", "rolling", "--step", "models", "--missing-only")
        Invoke-Step "5-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "6-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "7-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "8-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "modelqparts" {
        # 2026-11-19 docs/research/results.md「模型 Q 靠哪幾份付費表」(written before the run): two trainings, gates only
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-nolong" @("-m", "quant_platform.research", "model", "--model-version", "gbm-2.13.1")
        Invoke-Step "2-noshort" @("-m", "quant_platform.research", "model", "--model-version", "gbm-2.13.2")
    }
    "modelqparts2" {
        # 2026-11-19 docs/research/results.md「分點資料的涵蓋範圍偷看了未來」(written before the run): model Q without
        # low_daytrade_5 only; after modelqparts
        Wait-While "等拆解的流程結束（modelqparts）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name modelqparts( |$)" }) } 120
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-nobranch" @("-m", "quant_platform.research", "model", "--model-version", "gbm-2.13.3")
    }
    "branchfix" {
        # 2026-11-19 docs/research/results.md「分點資料的涵蓋範圍偷看了未來」: the branch tables cover the stocks among the
        # top 300 by turnover in ANY year to 2026 and an uncovered stock has no value — the factors' being there told
        # the future. Fixed (branches.known_then, finmind_daily.usable_from). As leakfix did on 10/26: the old models
        # are copied aside ("*.leaky-20261119"), their month refits moved there, the signals rebuilt, the models
        # retrained (K first: the others' yardstick; R again for its gate against the new K), the rules reading them
        # run again, the month's list regrades them, their forward accounts are recorded again, the board, the checks.
        Wait-While "等量測的流程結束（modelqparts、modelqparts2）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name modelqparts" }) } 120
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        $models = Join-Path $root "instance\research\models"
        foreach ($version in @("gbm-2.7.0", "gbm-2.8.0", "gbm-2.9.0", "gbm-2.10.0", "gbm-2.11.0", "gbm-2.12.0")) {
            $kept = Join-Path $models "$version.leaky-20261119"
            $live = Join-Path $models $version
            if ((Test-Path -LiteralPath $live) -and -not (Test-Path -LiteralPath $kept)) {
                Copy-Item -LiteralPath $live -Destination $kept -Recurse
                Write-Note "舊的 $version 複製到 $version.leaky-20261119"
            }
            $monthly = Join-Path $live "monthly"
            if ((Test-Path -LiteralPath $kept) -and (Test-Path -LiteralPath $monthly)) {
                Get-ChildItem -LiteralPath $monthly -Filter "*.pkl" -File | ForEach-Object { Remove-Item -LiteralPath $_.FullName -Force }   # kept in the copy
            }
        }
        Invoke-Step "1-signals" @("-m", "quant_platform.research", "branches")
        Invoke-Step "2-model-k" @("-m", "quant_platform.research", "model", "--model-version", "gbm-2.7.0")
        Invoke-Step "3-model-l" @("-m", "quant_platform.research", "model", "--model-version", "gbm-2.8.0")
        Invoke-Step "4-model-m" @("-m", "quant_platform.research", "model", "--model-version", "gbm-2.9.0")
        Invoke-Step "5-model-o" @("-m", "quant_platform.research", "model", "--model-version", "gbm-2.10.0")
        Invoke-Step "6-model-p" @("-m", "quant_platform.research", "model", "--model-version", "gbm-2.11.0")
        Invoke-Step "7-model-q" @("-m", "quant_platform.research", "model", "--model-version", "gbm-2.12.0")
        Invoke-Step "8-model-r" @("-m", "quant_platform.research", "model", "--model-version", "gbm-2.13.0")
        Invoke-Step "9-rules" @("-m", "quant_platform.research", "daily", "--name", "branchfix", "--no-half", "--broker", "cathay")
        Invoke-Step "10-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "11-refit" @("-m", "quant_platform.research", "rolling", "--step", "models", "--missing-only")
        Invoke-Step "12-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--regrade-uses", "low_daytrade_5,branch_informed_20,ml_gbm_k,ml_gbm_l,ml_gbm_m,ml_gbm_o,ml_gbm_p,ml_gbm_q", "--workers", "2", "--broker", "cathay")
        Invoke-Step "13-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        # the list before (cutoff 8/31): its month refits and the same rules graded again — only those, not the rules made since
        Invoke-Step "13a-refit-aug" @("-m", "quant_platform.research", "rolling", "--step", "models", "--missing-only", "--cutoff", "2026-08-31")
        Invoke-Step "13b-select-aug" @("-m", "quant_platform.research", "rolling", "--step", "select", "--cutoff", "2026-08-31", "--only-new", "--regrade-uses", "low_daytrade_5,branch_informed_20,ml_gbm_k,ml_gbm_l,ml_gbm_m,ml_gbm_o,ml_gbm_p,ml_gbm_q", "--regrade-only", "--workers", "2", "--broker", "cathay")
        Invoke-Step "14-forward" @("-m", "quant_platform.research", "forward", "--restart-uses", "low_daytrade_5,branch_informed_20,ml_gbm_k,ml_gbm_l,ml_gbm_m,ml_gbm_o,ml_gbm_p,ml_gbm_q", "--reason", "2026-11-19防偷看：分點資料只涵蓋到2026任何一年成交值前300名的股票，改成照當時已知的名單；模型K、L、M、O、P、Q重訓後從起算日重新記錄")
        Invoke-Step "15-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
        Invoke-Step "16-leakcheck" @("-m", "quant_platform.research", "leakcheck")
        Invoke-Step "17-audit" @("-m", "quant_platform.research", "forward-audit")
    }
    "lowbeta" {
        # 2026-11-19 (使用者：繼續研究大量策略，沒叫停；docs/research/results.md「大搜尋改用低連動重挑」): the 10 million
        # candidates the four streamed searches passed, chosen again by low beta and no deeper fall than 0050 over the
        # development period; the engine, then the month's list, its forward test and the board. No screening again.
        Wait-While "等修正的流程結束（branchfix）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name branchfix" }) } 120
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rerank" @("-m", "quant_platform.research", "scan-large", "--broker", "cathay", "--rerank-low-beta", "scan-large-1.0.0-20261020-105730,scan-large-1.0.0-20261021-043258,scan-large-1.0.0-20261022-101142,scan-large-1.0.0-20261022-211830", "--beta-max", "0.65", "--finalists", "80")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "bigscan5" {
        # 2026-11-19 (使用者 D-048；docs/research/results.md「大規模串流搜尋第五輪」): the five model signals no streamed
        # search has held (models M and O retrained today without the coverage look-ahead, the direct deep model, the
        # two technical residual models), sets of 3 and 4 of the 80 signals holding at least one of them, developed to
        # the month's cutoff; then the statistics, the month's list, its forward test and the board
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Wait-While "等修正的流程結束（branchfix）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name branchfix" }) } 120
        Invoke-Step "1-scan" @("-m", "quant_platform.research", "scan-large", "--broker", "cathay", "--signals-min", "3", "--signals-max", "4", "--dev-end", "cutoff", "--require-any", "ml_gbm_m,ml_gbm_o,ml_deep_direct,ml_tech_deep_r,ml_tech_resid", "--finalists", "80")
        Wait-While "等低連動重挑的流程結束（lowbeta）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name lowbeta" }) } 120
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "lowbeta2" {
        # 2026-11-19: lowbeta's first search gave 4 finalists — the 3,000 steadiest low-beta rows were a few signal
        # sets in their 24 settings. Again with one row per signal set (its steadiest setting) and 10,000 sets a search.
        Wait-While "等低連動重挑的流程結束（lowbeta）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match '-Name lowbeta$' }) } 120
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rerank" @("-m", "quant_platform.research", "scan-large", "--broker", "cathay", "--rerank-low-beta", "scan-large-1.0.0-20261020-105730,scan-large-1.0.0-20261021-043258,scan-large-1.0.0-20261022-101142,scan-large-1.0.0-20261022-211830", "--beta-max", "0.65", "--distinct-sets", "--rerank-pool", "10000", "--finalists", "80")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "betascan" {
        # 2026-11-19 (docs/research/results.md「連動因子」): the two beta factors (daily.BETA_FACTORS) against every other
        # signal, sets of 1 to 3 holding at least one, on the processors (the graphics card is the fifth search's);
        # development period 2015-06..2020-09 as the first searches
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-scan" @("-m", "quant_platform.research", "scan", "--broker", "cathay", "--workers", "6", "--require", "low_beta_250,low_down_beta_250", "--finalists", "80")
        Wait-While "等低連動重挑的流程結束（lowbeta、lowbeta2）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name lowbeta" }) } 120
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "bigscan6" {
        # 2026-11-19: the streamed search with the two beta factors, sets of 3 and 4 holding at least one (about 4.2
        # million settings), developed to the month's cutoff; after the fifth search has the graphics card no more
        Wait-While "等第五輪搜尋的第一階段跑完（顯示卡一次一輪）" { [bool](Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" | Where-Object { $_.CommandLine -like "*scan-large*--require-any ml_gbm_m*" }) } 300
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-scan" @("-m", "quant_platform.research", "scan-large", "--broker", "cathay", "--signals-min", "3", "--signals-max", "4", "--dev-end", "cutoff", "--require-any", "low_beta_250,low_down_beta_250", "--finalists", "80")
        Wait-While "等別的搜尋流程的名單步驟結束（bigscan5、betascan、lowbeta）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name (bigscan5|betascan|lowbeta)" }) } 120
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "lowbeta3" {
        # 2026-11-19 (docs/research/results.md「大搜尋改用低連動重挑」第三版): the full search developed to 2026-08-31
        # (110 million settings), its passing settings chosen again by the last five years' beta; on the processors
        Wait-While "等低連動重挑前兩版的流程結束（lowbeta、lowbeta2）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match '-Name lowbeta2?$' }) } 120
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rerank" @("-m", "quant_platform.research", "scan-full", "--broker", "cathay", "--cutoff", "2026-08-31", "--rerank-low-beta", "a", "--finalists", "80")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "betablend" {
        # 2026-11-19 (docs/research/results.md「組合搜尋第十五輪」, written before the run): one attacker with one or two
        # of the pool's lowest-beta rules (60 months to the cutoff), gated as 空頭防護第十二版
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-blends" @("-m", "quant_platform.research", "daily", "--name", "betablend", "--broker", "cathay")
        Wait-While "等別的搜尋流程的名單步驟結束（lowbeta、betascan）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name (betascan|lowbeta)" }) } 120
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "stage2again" {
        # 2026-11-20 (docs/research/results.md「大搜尋第二階段只看前 600 個」): the fifth and sixth searches looked through
        # only the 600 steadiest of 680,204 and 57,837 passing candidates and found 1 and 2 apart from the 4,900 earlier
        # finalists; stage 2 again on their finished folders — one row per signal set, the 20,000 steadiest sets
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-fifth" @("-m", "quant_platform.research", "scan-large", "--broker", "cathay", "--resume", "instance/research/scans/scan-large-1.0.0-20261119-202557", "--dev-end", "cutoff", "--distinct-sets", "--stage2-pool", "20000", "--finalists", "80")
        Invoke-Step "1-sixth" @("-m", "quant_platform.research", "scan-large", "--broker", "cathay", "--resume", "instance/research/scans/scan-large-1.0.0-20261120-044659", "--dev-end", "cutoff", "--distinct-sets", "--stage2-pool", "20000", "--finalists", "80")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "betaguard" {
        # 2026-11-20 (docs/research/results.md「不買連動最高的、依連動配置」, written before the run): 44 rules of six kinds,
        # each with no new buy in the highest-beta fifth and each weighted by 1 / beta; no model is trained
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "betaguard", "--no-half", "--broker", "cathay")
        Wait-While "等別的流程的名單步驟結束（stage2again）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name stage2again" }) } 120
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "bigscan7" {
        # 2026-11-20 (docs/research/results.md「依連動配置的大搜尋」, written before the run): every set of 3 of the 82
        # signals, each pick's money in proportion to 1 / its beta (a weighting no search has had), developed to the
        # month's cutoff; stage 2 one row per signal set over the 20,000 steadiest
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-scan" @("-m", "quant_platform.research", "scan-large", "--broker", "cathay", "--signals-min", "3", "--signals-max", "3", "--dev-end", "cutoff", "--weightings", "inverse_beta", "--distinct-sets", "--stage2-pool", "20000", "--finalists", "80")
        Wait-While "等別的搜尋流程的名單步驟結束（stage2again、betaguard）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name (stage2again|betaguard)" }) } 120
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "volumebias" {
        # 2026-11-20 (D-046 第 3 項, docs/research/results.md「回測用整天成交量的偏差」): 40 listed rules as usual and with
        # every day's turnover the previous session's; nothing registered
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-measure" @("-m", "quant_platform.research", "volume-bias", "--sample", "40", "--broker", "cathay")
    }
    "bigscan8" {
        # 2026-11-20 (docs/research/results.md「依連動配置的大搜尋」第二輪, written before the run): sets of 4 of the 50
        # signals passing bigscan7's first stage most often, weighting inverse_beta; after bigscan7 has the graphics card
        Wait-While "等依連動配置第一輪的第一階段跑完（顯示卡一次一輪）" { [bool](Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" | Where-Object { $_.CommandLine -like "*scan-large*--signals-max 3*--weightings inverse_beta*" }) } 300
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-scan" @("-m", "quant_platform.research", "scan-large", "--broker", "cathay", "--signals-min", "4", "--signals-max", "4", "--dev-end", "cutoff", "--signals-top", "50", "--signals-from", "instance/research/scans/scan-large-1.0.0-20261120-155352", "--weightings", "inverse_beta", "--distinct-sets", "--stage2-pool", "20000", "--finalists", "80")
        Wait-While "等別的搜尋流程的名單步驟結束（stage2again、betaguard、bigscan7）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name (stage2again|betaguard|bigscan7)$" }) } 120
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "volumebias2" {
        # 2026-11-20 (docs/research/results.md「回測用整天成交量的偏差」第二步, written before the run): the same 40 rules
        # with each stock-day's turnover times a ratio drawn from what the 13:50 tables held against the final data
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-measure" @("-m", "quant_platform.research", "volume-bias", "--sample", "40", "--volume-mode", "table", "--broker", "cathay")
    }
    "poolrefresh1" {
        # 2026-11-20 (docs/research/results.md「選手池的結果重算不出來」): the pool's results registered before the
        # statements were downloaded again that read them, in four parts, two chains side by side (at most two batches)
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-part-a" @("-m", "quant_platform.research", "daily", "--name", "poolrefresh_a", "--no-half", "--broker", "cathay")
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "2-part-c" @("-m", "quant_platform.research", "daily", "--name", "poolrefresh_c", "--no-half", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "poolrefresh2" {
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-part-b" @("-m", "quant_platform.research", "daily", "--name", "poolrefresh_b", "--no-half", "--broker", "cathay")
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "2-part-d" @("-m", "quant_platform.research", "daily", "--name", "poolrefresh_d", "--no-half", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "volumebias3" {
        # 2026-11-20 (docs/research/results.md「回測用整天成交量的偏差」第三步, written before the run): the same 40 rules,
        # every stock-day's turnover times the measured median (the bias alone), then the measured ratios over their
        # median (the noise alone)
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-scale" @("-m", "quant_platform.research", "volume-bias", "--sample", "40", "--volume-mode", "scale", "--broker", "cathay")
        Invoke-Step "2-noise" @("-m", "quant_platform.research", "volume-bias", "--sample", "40", "--volume-mode", "noise", "--broker", "cathay")
    }
    "noisecheck" {
        # 2026-11-20 (docs/research/results.md「回測對小雜訊的穩定度能不能預測前向」, written before the run): 400 rules on
        # both lists, as usual and on two noisy panels; nothing registered
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-measure" @("-m", "quant_platform.research", "noise-check", "--sample", "400", "--broker", "cathay")
    }
    "behavior" {
        # 2026-11-20 (docs/research/results.md「新方法：處分效果、扣連動的殘差動能、流動性、配對、偏態」, written before the
        # run): the five factors' strength (weekly from 2015-06, before and after 2020-10) and the novelty gate
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-strength" @("-m", "quant_platform.research", "factors", "--recent", "--only", "cgo_250,beta_resid_mom_12,illiquidity_60,pair_gap_20,low_iskew_250")
        Invoke-Step "2-novelty" @("-m", "quant_platform.research", "factors", "--novelty", "cgo_250,beta_resid_mom_12,illiquidity_60,pair_gap_20,low_iskew_250")
    }
    "inventory" {
        # 2026-11-20 (docs/research/results.md「存貨與應收帳款增加」, written before the run): the two working-capital
        # factors' strength beside the accruals and the novelty gate, after the F-score flow has built the table again
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Wait-While "等重建現金流量表的流程（cashflow、financing、fscore）結束" {
            Get-CimInstance Win32_Process -Filter "Name = 'powershell.exe'" | Where-Object { $_.CommandLine -match "research-pipeline\.ps1.*-Name (cashflow|financing|fscore)\b" } } 60
        Invoke-Step "1-strength" @("-m", "quant_platform.research", "factors", "--recent", "--only", "low_inventory_build,low_receivable_build,low_accruals")
        Invoke-Step "2-novelty" @("-m", "quant_platform.research", "factors", "--novelty", "low_inventory_build,low_receivable_build")
    }
    "fscore" {
        # 2026-11-20 (docs/research/results.md「Piotroski F 分數」, written before the run): the cash flow table again
        # with the balance sheet items the F-score reads (after the financing flow has read it), the strength, the gate
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Wait-While "等外部融資那一個流程（financing）讀完現金流量的表" {
            Get-CimInstance Win32_Process -Filter "Name = 'powershell.exe'" | Where-Object { $_.CommandLine -like "*research-pipeline.ps1*-Name financing*" -or $_.CommandLine -like "*research-pipeline.ps1*-Name cashflow*" } } 60
        Invoke-Step "1-cash" @("-m", "quant_platform.research.history", "cash")
        Invoke-Step "2-strength" @("-m", "quant_platform.research", "factors", "--recent", "--only", "fscore,cash_profit,low_accruals,book_to_price")
        Invoke-Step "3-novelty" @("-m", "quant_platform.research", "factors", "--novelty", "fscore")
    }
    "cashveto3" {
        # 2026-11-22 (docs/research/results.md「不買現金獲利最差的五分之一」第三步, written before the run): the adopted
        # veto on the deep-learning single rules on both lists that never got it (daily.cash_veto_rest_trials); waits
        # for the flows started before it (their list steps read the pool)
        Wait-While "等先開始的流程跑完（bear14、modelv）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name (bear14|modelv)$" }) } 120
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "cashveto3", "--no-half", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Wait-While "13:05～14:40：後面的步驟會跨到盤後單時段，等它過了再跑" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:05" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 30
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "cashveto2" {
        # 2026-11-21 (docs/research/results.md「不買現金獲利最差的五分之一」第二步, written before the run): the same veto
        # on 24 deep-learning rules cashveto never touched (daily.CASH_VETO_DEEP)
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "cashveto2", "--no-half", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Wait-While "13:05～14:40：後面的步驟會跨到盤後單時段，等它過了再跑" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:05" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 30
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "cashveto" {
        # 2026-11-20 (docs/research/results.md「不買現金獲利最差的五分之一」, written before the run): the 44 rules of
        # betaguard with no new buy in the fifth with the least operating cash flow for its assets
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        # the cash flow table is part of the rules' input: not while another flow builds it again
        Wait-While "等重建現金流量表的流程（cashflow、financing、fscore）結束" {
            Get-CimInstance Win32_Process -Filter "Name = 'powershell.exe'" | Where-Object { $_.CommandLine -match "research-pipeline\.ps1.*-Name (cashflow|financing|fscore)\b" } } 60
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "cashveto", "--no-half", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Wait-While "13:05～14:40：後面的步驟會跨到盤後單時段，等它過了再跑" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:05" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 30
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "financing" {
        # 2026-11-20 (docs/research/results.md「新方法：外部融資淨額」, written before the run): the cash flow table again
        # with the financing column, then the factor's strength beside the issuance ones, and the novelty gate
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Wait-While "等應計項目那一個流程（cashflow）讀完現金流量的表" {
            Get-CimInstance Win32_Process -Filter "Name = 'powershell.exe'" | Where-Object { $_.CommandLine -like "*research-pipeline.ps1*-Name cashflow*" } } 60
        Invoke-Step "1-cash" @("-m", "quant_platform.research.history", "cash")
        Invoke-Step "2-strength" @("-m", "quant_platform.research", "factors", "--recent", "--only", "low_net_financing,low_issuance_250,no_cash_issue,dividend_yield")
        Invoke-Step "3-novelty" @("-m", "quant_platform.research", "factors", "--novelty", "low_net_financing")
    }
    "cashflow" {
        # 2026-11-20 (docs/research/results.md「新方法：應計項目與現金獲利」, written before the run): the cash flow
        # table built from the filings (the statements table untouched), then the two factors' strength beside ROE and
        # gross profit over assets, and the novelty gate
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-cash" @("-m", "quant_platform.research.history", "cash")
        Invoke-Step "2-strength" @("-m", "quant_platform.research", "factors", "--recent", "--only", "low_accruals,cash_profit,roe_ttm,gp_assets")
        Invoke-Step "3-novelty" @("-m", "quant_platform.research", "factors", "--novelty", "low_accruals,cash_profit")
    }
    "rankweight" {
        # 2026-11-20 (docs/research/results.md「依分數高低配錢」, written before the run): the 44 rules of betaguard with
        # the picks weighted by their place in the day's ranking; the month's list steps for their forward accounts
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "rankweight", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Wait-While "13:05～14:40：後面的步驟會跨到盤後單時段，等它過了再跑" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:05" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 30
        Invoke-Step "3-refit" @("-m", "quant_platform.research", "rolling", "--step", "models", "--missing-only")
        Invoke-Step "4-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "5-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "6-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "7-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "focus" {
        # 2026-12-04 (docs/research/results.md「只抱 5 檔、抱久一點」, written before the run): the 44 rules of betaguard
        # run again to 2026-10-31 and each holding 5 picks, and holding 5 deciding monthly above the 20-session average
        # (129); the month's list steps for their forward accounts
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "focus", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Wait-While "13:05～14:40：後面的步驟會跨到盤後單時段，等它過了再跑" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:05" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 30
        Invoke-Step "3-refit" @("-m", "quant_platform.research", "rolling", "--step", "models", "--missing-only")
        Invoke-Step "4-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "5-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "6-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "7-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "balance" {
        # 2026-11-20 (docs/research/results.md「新方法：資產成長與毛利÷總資產」, written before the run): the two
        # balance-sheet factors' strength (with ROE and gross margin beside them) and the novelty gate
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-strength" @("-m", "quant_platform.research", "factors", "--recent", "--only", "low_asset_growth,gp_assets,roe_ttm,gross_margin")
        Invoke-Step "2-novelty" @("-m", "quant_platform.research", "factors", "--novelty", "low_asset_growth,gp_assets")
    }
    "shortcover" {
        # 2026-11-20 (docs/research/results.md「新方法：除息前融券強制回補」, written before the run): the factor's
        # strength (weekly from 2015-06, before and after 2020-10) and the novelty gate against the factors in use
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-strength" @("-m", "quant_platform.research", "factors", "--recent", "--only", "short_cover_ahead,dividend_ahead")
        Invoke-Step "2-novelty" @("-m", "quant_platform.research", "factors", "--novelty", "short_cover_ahead")
    }
    "volumebias4" {
        # 2026-11-20 (docs/research/results.md「回測用整天成交量的偏差」第四步, written before the run): the same 40 rules
        # with only the deciding session's own turnover at the 13:50 ratio
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-today" @("-m", "quant_platform.research", "volume-bias", "--sample", "40", "--volume-mode", "today", "--broker", "cathay")
    }
    "speculative2" {
        # 2026-11-21 (docs/research/results.md「投機的特徵反過來用」第二步, written before the run): one of each group,
        # the novelty gate counting only correlations the same way (the searches have no negative weights)
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-novelty" @("-m", "quant_platform.research", "factors", "--novelty", "high_vol_60,industry_leader_5", "--novelty-signed")
    }
    "usmacro" {
        # 2026-11-21 (docs/research/results.md「美股個股、美國就業／通膨／利率／景氣數據」第一部分, written before the run):
        # the market signals' diagnostic with the US statistics and market series of history/us.py
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-market" @("-m", "quant_platform.research", "market-signals")
    }
    "bigscan12" {
        # 2026-11-21 (same section, 「下一輪搜尋（bigscan12）」, written before the run): the leak check with the new
        # factor, then sets of 3 and 4 of the fifth search's 50 most passing signals holding us_sox_beta
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-leakcheck" @("-m", "quant_platform.research", "leakcheck")
        Invoke-Step "2-scan" @("-m", "quant_platform.research", "scan-large", "--broker", "cathay", "--signals-min", "3", "--signals-max", "4", "--dev-end", "cutoff", "--signals-top", "50", "--signals-from", "instance/research/scans/scan-large-1.0.0-20261119-202557", "--require-any", "us_sox_beta", "--distinct-sets", "--stage2-pool", "20000", "--finalists", "80")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "4-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "5-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "6-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "7-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "ussignals" {
        # 2026-11-21 (docs/research/results.md「美股與國際指標能不能提早看出 0050 大跌」, written before the run): the
        # market signals' diagnostic with the US series of the main database (read-only)
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-market" @("-m", "quant_platform.research", "market-signals")
    }
    "modelx" {
        # 2026-11-26 (docs/research/results.md「模型 X：模型 U 加上四個美國特徵」, written before the run): model U's
        # target with the four US features model V used; its three rules only past its gate
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-model" @("-m", "quant_platform.research", "model", "--model-version", "gbm-2.19.0")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "modelx", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Wait-While "13:05～14:40：後面的步驟會跨到盤後單時段，等它過了再跑" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:05" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 30
        Invoke-Step "4-refit" @("-m", "quant_platform.research", "rolling", "--step", "models", "--missing-only")
        Invoke-Step "5-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "6-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "7-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "8-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "modelu" {
        # 2026-11-21 (docs/research/results.md「模型 U：扣掉大盤下跌日的連動」, written before the run): model Q with the
        # beta measured on the days TAIEX fell; its three rules only past its gate
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-model" @("-m", "quant_platform.research", "model", "--model-version", "gbm-2.16.0")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "modelu", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Wait-While "13:05～14:40：後面的步驟會跨到盤後單時段，等它過了再跑" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:05" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 30
        Invoke-Step "4-refit" @("-m", "quant_platform.research", "rolling", "--step", "models", "--missing-only")
        Invoke-Step "5-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "6-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "7-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "8-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "smc" {
        # 2026-11-22 (使用者：SMC加到策略研究裡; docs/research/results.md「SMC（Smart Money Concepts）」, written before
        # the run): the truncation check of the seven factors read from the candles' highs and lows, their event
        # study, strength and novelty, then the 42 rules and the list steps for their forward accounts
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        $smc = "smc_break_up_20,smc_choch_up_20,smc_ob_retest_10,smc_fvg_retest_10,smc_sweep_low_10,smc_setup_10"
        Invoke-Step "1-leakcheck" @("-m", "quant_platform.research", "leakcheck", "--only", "$smc,smc_discount")
        if ($script:StepExit -ne 0) {
            Write-Note "防偷看檢查沒過（結束碼 $($script:StepExit)）：規則不跑，流程標成失敗"
            Write-PipelineRecord "failed"
            exit 1
        }
        Invoke-Step "2-events" @("-m", "quant_platform.research", "factors", "--events", $smc)
        Invoke-Step "3-strength" @("-m", "quant_platform.research", "factors", "--recent", "--only", "smc_discount")
        Invoke-Step "4-novelty" @("-m", "quant_platform.research", "factors", "--novelty", "$smc,smc_discount")
        Invoke-Step "5-rules" @("-m", "quant_platform.research", "daily", "--name", "smc", "--broker", "cathay")
        Invoke-Step "6-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Wait-While "13:05～14:40：後面的步驟會跨到盤後單時段，等它過了再跑" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:05" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 30
        Invoke-Step "7-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "8-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "9-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "10-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "smcexit" {
        # 2026-11-26 (使用者：繼續; docs/research/results.md「SMC 第三版：結構轉空才賣」, written before the run): SMC's own
        # exit (hold "structure": kept while the daily structure is bullish, sold the session it is not) on SMC's own
        # rules (daily.smc3_batch) and, as a holding style, on the 44 betaguard rules (daily.smc_exit_batch), then the
        # list steps for the forward accounts
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "smc3","--broker", "cathay")
        Invoke-Step "2-exit" @("-m", "quant_platform.research", "daily", "--name", "smcexit", "--no-half", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Wait-While "13:05～14:40：後面的步驟會跨到盤後單時段，等它過了再跑" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:05" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 30
        Invoke-Step "4-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "5-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "6-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "7-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "smctiming" {
        # 2026-11-27 (使用者：別人用 SMC 就用得不錯; docs/research/results.md「SMC 第四版：當時機用」, written before the run):
        # SMC among the largest stocks only, a few held (daily.smc4_batch), and as the timing of the rules' own picks
        # (exclude "k2x": no buy while the structure is bearish, a holding sold when it is; daily.smc_timing_batch)
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-large" @("-m", "quant_platform.research", "daily", "--name", "smc4", "--broker", "cathay")
        Invoke-Step "2-timing" @("-m", "quant_platform.research", "daily", "--name", "smctiming", "--no-half", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Wait-While "13:05～14:40：後面的步驟會跨到盤後單時段，等它過了再跑" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:05" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 30
        Invoke-Step "4-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "5-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "6-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "7-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "smcmarket" {
        # 2026-11-27 (使用者：繼續; docs/research/results.md「SMC 第五版」, written before the run): TAIEX's own daily SMC
        # structure as the market switch on the 44 betaguard rules - no stocks, or half, while it is bearish
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-market" @("-m", "quant_platform.research", "daily", "--name", "smcmarket", "--no-half", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Wait-While "13:05～14:40：後面的步驟會跨到盤後單時段，等它過了再跑" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:05" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 30
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "smcveto2" {
        # 2026-11-25 (docs/research/results.md「SMC 第二版」第二步, written before the run): the veto "k2" (no new buy
        # while the daily structure is bearish) on the 24 deep-learning rules the first step never touched
        Wait-While "等先開始的流程跑完（smc2）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name smc2$" }) } 60
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "smcveto2", "--no-half", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Wait-While "13:05～14:40：後面的步驟會跨到盤後單時段，等它過了再跑" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:05" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 30
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "smc2" {
        # 2026-11-25 (使用者：做第二版; docs/research/results.md「SMC 第二版」, written before the run): the truncation
        # check of the six new readings (the structure as a state, the weekly structure), their event study and
        # novelty, model K with the nine SMC readings (its rules only past its gate), the first version's rules
        # decided weekly (and the weekly factors the event study calls strong), the vetoes the event study supports
        # on the 44 betaguard rules, then the list steps for the forward accounts
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        $new = "smc_structure,smc_bearish,smc_w_structure,smc_w_break_up_8,smc_break_up_w,smc_fvg_retest_w"
        Invoke-Step "1-leakcheck" @("-m", "quant_platform.research", "leakcheck", "--only", $new)
        if ($script:StepExit -ne 0) {
            Write-Note "防偷看檢查沒過（結束碼 $($script:StepExit)）：模型不訓練、規則不跑，流程標成失敗"
            Write-PipelineRecord "failed"
            exit 1
        }
        Invoke-Step "2-events" @("-m", "quant_platform.research", "factors", "--events", "smc_sweep_low_10,smc_bearish,smc_w_break_up_8,smc_break_up_w,smc_fvg_retest_w,smc_break_up_20,smc_fvg_retest_10")
        Invoke-Step "3-novelty" @("-m", "quant_platform.research", "factors", "--novelty", "smc_bearish,smc_w_break_up_8,smc_break_up_w,smc_fvg_retest_w")
        Invoke-Step "4-model" @("-m", "quant_platform.research", "model", "--model-version", "gbm-2.18.0")
        Invoke-Step "5-model-rules" @("-m", "quant_platform.research", "daily", "--name", "modelw", "--broker", "cathay")
        Invoke-Step "6-rules" @("-m", "quant_platform.research", "daily", "--name", "smc2", "--broker", "cathay")
        Invoke-Step "7-veto" @("-m", "quant_platform.research", "daily", "--name", "smcveto", "--no-half", "--broker", "cathay")
        Invoke-Step "8-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Wait-While "13:05～14:40：後面的步驟會跨到盤後單時段，等它過了再跑" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:05" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 30
        Invoke-Step "9-refit" @("-m", "quant_platform.research", "rolling", "--step", "models", "--missing-only")
        Invoke-Step "10-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "11-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "12-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "13-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "modelv" {
        # 2026-11-22 (docs/research/results.md「模型 V：模型 K 加上美國那一邊的特徵」, written before the run): the leak
        # check of the new per-stock readings, then model K's way with the 12 US features; its three rules only past
        # its gate
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-leakcheck" @("-m", "quant_platform.research", "leakcheck", "--only", "us_sox_beta,us_peer_mom_20,us_peer_mom_60,us_peer_gap_5,us_rate_move_60,us_dollar_move_60")
        if ($script:StepExit -ne 0) {
            Write-Note "防偷看檢查沒過（結束碼 $($script:StepExit)）：模型不訓練，流程標成失敗"
            Write-PipelineRecord "failed"
            exit 1
        }
        Invoke-Step "2-model" @("-m", "quant_platform.research", "model", "--model-version", "gbm-2.17.0")
        Invoke-Step "3-rules" @("-m", "quant_platform.research", "daily", "--name", "modelv", "--broker", "cathay")
        Invoke-Step "4-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Wait-While "13:05～14:40：後面的步驟會跨到盤後單時段，等它過了再跑" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:05" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 30
        Invoke-Step "5-refit" @("-m", "quant_platform.research", "rolling", "--step", "models", "--missing-only")
        Invoke-Step "6-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "7-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "8-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "9-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "modelt" {
        # 2026-11-21 (docs/research/results.md「模型 T：模型 K 加上 11 月新量的因子」, written before the run): model K's
        # way with the 16 factors measured in November; its three rules only past its gate
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-model" @("-m", "quant_platform.research", "model", "--model-version", "gbm-2.15.0")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "modelt", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Wait-While "13:05～14:40：後面的步驟會跨到盤後單時段，等它過了再跑" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:05" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 30
        Invoke-Step "4-refit" @("-m", "quant_platform.research", "rolling", "--step", "models", "--missing-only")
        Invoke-Step "5-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "6-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "7-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "8-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "speculative" {
        # 2026-11-21 (docs/research/results.md「投機的特徵反過來用」, written before the run): seven factors the other way
        # round - their strength before and after 2020-10, then the novelty gate (not against their own factor)
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-strength" @("-m", "quant_platform.research", "factors", "--recent", "--only", "high_vol_60,momentum_1m,momentum_1w,industry_leader_5,high_max_20,high_ivol_60,high_day_trade_20")
        Invoke-Step "2-novelty" @("-m", "quant_platform.research", "factors", "--novelty", "high_vol_60,momentum_1m,momentum_1w,industry_leader_5,high_max_20,high_ivol_60,high_day_trade_20")
    }
    "bigscan11" {
        # 2026-11-21 (docs/research/results.md「投機的特徵反過來用」第二步, written before the run): sets of 3 and 4 of the
        # fifth search's 50 most passing signals holding industry_leader_5, developed to the month's cutoff; after
        # bigscan10 has had the graphics card
        Wait-While "等存貨那一輪（bigscan10）的第一步搜尋跑完（顯示卡一次一輪）" {
            $log = Get-ChildItem (Join-Path $root "instance\research\logs") -Filter "bigscan10-*-pipeline.log" -ErrorAction SilentlyContinue |
                Sort-Object LastWriteTime | Select-Object -Last 1
            -not $log -or -not (Select-String -LiteralPath $log.FullName -Pattern "步驟 1-scan 結束" -Quiet) } 300
        Wait-While "等存貨那一輪的搜尋程式結束" { [bool](Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" | Where-Object { $_.CommandLine -like "*scan-large*--require-any low_inventory_build*" }) } 300
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-scan" @("-m", "quant_platform.research", "scan-large", "--broker", "cathay", "--signals-min", "3", "--signals-max", "4", "--dev-end", "cutoff", "--signals-top", "50", "--signals-from", "instance/research/scans/scan-large-1.0.0-20261119-202557", "--require-any", "industry_leader_5", "--distinct-sets", "--stage2-pool", "20000", "--finalists", "80")
        Wait-While "等別的搜尋流程的名單步驟結束" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name (bigscan8|bigscan9|bigscan10)$" }) } 120
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "bigscan10" {
        # 2026-11-21 (docs/research/results.md「存貨與應收帳款增加」, written before the run): sets of 3 and 4 of the
        # fifth search's 50 most passing signals holding low_inventory_build, developed to the month's cutoff; after
        # bigscan9 has had the graphics card
        Wait-While "等偏態那一輪（bigscan9）的第一步搜尋跑完（顯示卡一次一輪）" {
            $log = Get-ChildItem (Join-Path $root "instance\research\logs") -Filter "bigscan9-*-pipeline.log" -ErrorAction SilentlyContinue |
                Sort-Object LastWriteTime | Select-Object -Last 1
            -not $log -or -not (Select-String -LiteralPath $log.FullName -Pattern "步驟 1-scan 結束" -Quiet) } 300
        Wait-While "等偏態那一輪的搜尋程式結束" { [bool](Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" | Where-Object { $_.CommandLine -like "*scan-large*--require-any high_iskew_250*" }) } 300
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-scan" @("-m", "quant_platform.research", "scan-large", "--broker", "cathay", "--signals-min", "3", "--signals-max", "4", "--dev-end", "cutoff", "--signals-top", "50", "--signals-from", "instance/research/scans/scan-large-1.0.0-20261119-202557", "--require-any", "low_inventory_build", "--distinct-sets", "--stage2-pool", "20000", "--finalists", "80")
        Wait-While "等別的搜尋流程的名單步驟結束" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name (bigscan8|bigscan9)$" }) } 120
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "bigscan9" {
        # 2026-11-20 (docs/research/results.md「新方法：處分效果、扣連動的殘差動能、流動性、配對、偏態」, written before the
        # run): sets of 3 and 4 of the fifth search's 50 most passing signals holding the high idiosyncratic skewness,
        # developed to the month's cutoff; after bigscan8 has the graphics card
        Wait-While "等依連動配置第二輪的第一階段跑完（顯示卡一次一輪）" { [bool](Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" | Where-Object { $_.CommandLine -like "*scan-large*--signals-min 4 --signals-max 4*--weightings inverse_beta*" }) } 300
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-scan" @("-m", "quant_platform.research", "scan-large", "--broker", "cathay", "--signals-min", "3", "--signals-max", "4", "--dev-end", "cutoff", "--signals-top", "50", "--signals-from", "instance/research/scans/scan-large-1.0.0-20261119-202557", "--require-any", "high_iskew_250", "--distinct-sets", "--stage2-pool", "20000", "--finalists", "80")
        Wait-While "等別的搜尋流程的名單步驟結束" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name (stage2again|betaguard|bigscan7|bigscan8)$" }) } 120
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "models" {
        # 2026-11-20 (docs/research/results.md「模型 S：上市加上櫃一起訓練」, written before the run): model K's way,
        # learning from the TPEx stocks too; its three rules only past its gate
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-model" @("-m", "quant_platform.research", "model", "--model-version", "gbm-2.14.0")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "models", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Wait-While "13:05～14:40：後面的步驟會跨到盤後單時段，等它過了再跑" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:05" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 30
        Invoke-Step "4-refit" @("-m", "quant_platform.research", "rolling", "--step", "models", "--missing-only")
        Invoke-Step "5-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "6-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "7-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "8-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "modelq2" {
        # 2026-11-19 docs/research/results.md「模型 Q 自己的規則：九個框架」(written before the run)
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "modelq2", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "swapq" {
        # 2026-11-19 docs/research/results.md「模型 Q 換進現有的規則」(written before the run): 32 rules with their tree
        # model swapped for model Q; no model is trained
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "swapq", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "guardh1" {
        # 2026-11-18 docs/research/results.md「防護：不買散戶大增的五分之一加到模型類的規則」(written before the run): 36
        # rules of four kinds with the small-holders veto; no model is trained
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "guardh1", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "deeplarge" {
        # 2026-11-26 docs/research/results.md「深度學習第五版：大型 Transformer」(written before the run): dl-2.1.0's
        # inputs, label and walk-forward with a Transformer encoder of 4.9 (dl-5.0.0) and 14.6 (dl-5.1.0) million
        # weights; each gated against dl-2.1.0 on 2021-2025, rules only for a version past its gate
        foreach ($version in @("dl-5.0.0", "dl-5.1.0")) {
            Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
            Invoke-Step "1-train-$version" @("-m", "quant_platform.research", "model", "--model-version", $version)
        }
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "deeplarge", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "4-refit" @("-m", "quant_platform.research", "rolling", "--step", "models", "--missing-only")
        Invoke-Step "5-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "6-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "7-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "8-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "deeppre" {
        # 2026-11-27 docs/research/results.md「深度學習第六版：先預訓練再學選股」(written before the run): dl-5.0.0's
        # network, its encoder pretrained without labels on listed and TPEx sequences before each fold, then
        # fine-tuned; gated against dl-2.1.0 on 2021-2025, rules only past the gate. After deeplarge (one card).
        Wait-While "等大型模型的流程跑完（deeplarge，同一張顯示卡）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name deeplarge" }) } 300
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-train-dl-6.0.0" @("-m", "quant_platform.research", "model", "--model-version", "dl-6.0.0")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "deeppre", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "4-refit" @("-m", "quant_platform.research", "rolling", "--step", "models", "--missing-only")
        Invoke-Step "5-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "6-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "7-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "8-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "deepseeds" {
        # 2026-11-28 docs/research/results.md「深度學習：同一個 dl-2.1.0 換種子差多少」(written before the run): dl-2.1.0
        # again with the same seeds (dl-2.1.1) and with ten others (dl-2.1.2). A measurement: no rules, all five years.
        foreach ($version in @("dl-2.1.1", "dl-2.1.2")) {
            Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
            Invoke-Step "1-train-$version" @("-m", "quant_platform.research", "model", "--model-version", $version)
        }
    }
    "deepresid" {
        # 2026-11-28 docs/research/results.md「深度學習第七版之二：dl-2.1.0 固定不動，新的一路只學剩下的」(written
        # before the run): dl-7.0.0 with the own part's weights dl-2.1.0's trained ones, frozen. Rules only once past
        # the gate (not wired yet). Stopped by hand once two years are not better.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-train-dl-7.1.0" @("-m", "quant_platform.research", "model", "--model-version", "dl-7.1.0")
    }
    "deepcross" {
        # 2026-11-28 docs/research/results.md「深度學習第七版：每檔股票看得到當天整個市場」(written before the run):
        # dl-2.1.0 plus a correction from a Transformer over the day's whole market; gated against dl-2.1.0 on
        # 2021-2025. Rules only once past the gate (not wired yet). Stopped by hand once two years are lost.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-train-dl-7.0.0" @("-m", "quant_platform.research", "model", "--model-version", "dl-7.0.0")
    }
    "deepfine" {
        # 2026-11-27 docs/research/results.md「深度學習第五版之二：一輪之內就停」(written before the run): dl-5.0.0 with
        # the held-out days read four times an epoch; gated against dl-2.1.0 on 2021-2025, rules only past the gate.
        # After deeplarge and deeppre (one card).
        Wait-While "等大型模型的流程跑完（deeplarge、deeppre，同一張顯示卡）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name (deeplarge|deeppre)\b" }) } 300
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-train-dl-5.2.0" @("-m", "quant_platform.research", "model", "--model-version", "dl-5.2.0")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "deepfine", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "4-refit" @("-m", "quant_platform.research", "rolling", "--step", "models", "--missing-only")
        Invoke-Step "5-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "6-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "7-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "8-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "rlselect" {
        # 2026-11-27 docs/research/results.md「RL 第十版：機器人每個月挑規則」(written before the run): offline, on the
        # month-end curves kept for every rule; no graphics card
        Invoke-Step "1-select" @("-m", "quant_platform.research", "rl-select")
    }
    "balance" {
        # 2026-11-20 (docs/research/results.md「新方法：資產成長與毛利÷總資產」, written before the run): the two
        # balance-sheet factors' strength (with ROE and gross margin beside them) and the novelty gate
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-strength" @("-m", "quant_platform.research", "factors", "--recent", "--only", "low_asset_growth,gp_assets,roe_ttm,gross_margin")
        Invoke-Step "2-novelty" @("-m", "quant_platform.research", "factors", "--novelty", "low_asset_growth,gp_assets")
    }
    "shortcover" {
        # 2026-11-20 (docs/research/results.md「新方法：除息前融券強制回補」, written before the run): the factor's
        # strength (weekly from 2015-06, before and after 2020-10) and the novelty gate against the factors in use
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-strength" @("-m", "quant_platform.research", "factors", "--recent", "--only", "short_cover_ahead,dividend_ahead")
        Invoke-Step "2-novelty" @("-m", "quant_platform.research", "factors", "--novelty", "short_cover_ahead")
    }
    "volumebias4" {
        # 2026-11-20 (docs/research/results.md「回測用整天成交量的偏差」第四步, written before the run): the same 40 rules
        # with only the deciding session's own turnover at the 13:50 ratio
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-today" @("-m", "quant_platform.research", "volume-bias", "--sample", "40", "--volume-mode", "today", "--broker", "cathay")
    }
    "speculative2" {
        # 2026-11-21 (docs/research/results.md「投機的特徵反過來用」第二步, written before the run): one of each group,
        # the novelty gate counting only correlations the same way (the searches have no negative weights)
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-novelty" @("-m", "quant_platform.research", "factors", "--novelty", "high_vol_60,industry_leader_5", "--novelty-signed")
    }
    "usmacro" {
        # 2026-11-21 (docs/research/results.md「美股個股、美國就業／通膨／利率／景氣數據」第一部分, written before the run):
        # the market signals' diagnostic with the US statistics and market series of history/us.py
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-market" @("-m", "quant_platform.research", "market-signals")
    }
    "bigscan12" {
        # 2026-11-21 (same section, 「下一輪搜尋（bigscan12）」, written before the run): the leak check with the new
        # factor, then sets of 3 and 4 of the fifth search's 50 most passing signals holding us_sox_beta
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-leakcheck" @("-m", "quant_platform.research", "leakcheck")
        Invoke-Step "2-scan" @("-m", "quant_platform.research", "scan-large", "--broker", "cathay", "--signals-min", "3", "--signals-max", "4", "--dev-end", "cutoff", "--signals-top", "50", "--signals-from", "instance/research/scans/scan-large-1.0.0-20261119-202557", "--require-any", "us_sox_beta", "--distinct-sets", "--stage2-pool", "20000", "--finalists", "80")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "4-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "5-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "6-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "7-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "ussignals" {
        # 2026-11-21 (docs/research/results.md「美股與國際指標能不能提早看出 0050 大跌」, written before the run): the
        # market signals' diagnostic with the US series of the main database (read-only)
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-market" @("-m", "quant_platform.research", "market-signals")
    }
    "modelx" {
        # 2026-11-26 (docs/research/results.md「模型 X：模型 U 加上四個美國特徵」, written before the run): model U's
        # target with the four US features model V used; its three rules only past its gate
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-model" @("-m", "quant_platform.research", "model", "--model-version", "gbm-2.19.0")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "modelx", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Wait-While "13:05～14:40：後面的步驟會跨到盤後單時段，等它過了再跑" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:05" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 30
        Invoke-Step "4-refit" @("-m", "quant_platform.research", "rolling", "--step", "models", "--missing-only")
        Invoke-Step "5-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "6-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "7-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "8-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "modelu" {
        # 2026-11-21 (docs/research/results.md「模型 U：扣掉大盤下跌日的連動」, written before the run): model Q with the
        # beta measured on the days TAIEX fell; its three rules only past its gate
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-model" @("-m", "quant_platform.research", "model", "--model-version", "gbm-2.16.0")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "modelu", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Wait-While "13:05～14:40：後面的步驟會跨到盤後單時段，等它過了再跑" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:05" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 30
        Invoke-Step "4-refit" @("-m", "quant_platform.research", "rolling", "--step", "models", "--missing-only")
        Invoke-Step "5-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "6-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "7-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "8-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "smc" {
        # 2026-11-22 (使用者：SMC加到策略研究裡; docs/research/results.md「SMC（Smart Money Concepts）」, written before
        # the run): the truncation check of the seven factors read from the candles' highs and lows, their event
        # study, strength and novelty, then the 42 rules and the list steps for their forward accounts
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        $smc = "smc_break_up_20,smc_choch_up_20,smc_ob_retest_10,smc_fvg_retest_10,smc_sweep_low_10,smc_setup_10"
        Invoke-Step "1-leakcheck" @("-m", "quant_platform.research", "leakcheck", "--only", "$smc,smc_discount")
        if ($script:StepExit -ne 0) {
            Write-Note "防偷看檢查沒過（結束碼 $($script:StepExit)）：規則不跑，流程標成失敗"
            Write-PipelineRecord "failed"
            exit 1
        }
        Invoke-Step "2-events" @("-m", "quant_platform.research", "factors", "--events", $smc)
        Invoke-Step "3-strength" @("-m", "quant_platform.research", "factors", "--recent", "--only", "smc_discount")
        Invoke-Step "4-novelty" @("-m", "quant_platform.research", "factors", "--novelty", "$smc,smc_discount")
        Invoke-Step "5-rules" @("-m", "quant_platform.research", "daily", "--name", "smc", "--broker", "cathay")
        Invoke-Step "6-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Wait-While "13:05～14:40：後面的步驟會跨到盤後單時段，等它過了再跑" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:05" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 30
        Invoke-Step "7-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "8-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "9-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "10-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "smcexit" {
        # 2026-11-26 (使用者：繼續; docs/research/results.md「SMC 第三版：結構轉空才賣」, written before the run): SMC's own
        # exit (hold "structure": kept while the daily structure is bullish, sold the session it is not) on SMC's own
        # rules (daily.smc3_batch) and, as a holding style, on the 44 betaguard rules (daily.smc_exit_batch), then the
        # list steps for the forward accounts
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "smc3","--broker", "cathay")
        Invoke-Step "2-exit" @("-m", "quant_platform.research", "daily", "--name", "smcexit", "--no-half", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Wait-While "13:05～14:40：後面的步驟會跨到盤後單時段，等它過了再跑" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:05" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 30
        Invoke-Step "4-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "5-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "6-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "7-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "smctiming" {
        # 2026-11-27 (使用者：別人用 SMC 就用得不錯; docs/research/results.md「SMC 第四版：當時機用」, written before the run):
        # SMC among the largest stocks only, a few held (daily.smc4_batch), and as the timing of the rules' own picks
        # (exclude "k2x": no buy while the structure is bearish, a holding sold when it is; daily.smc_timing_batch)
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-large" @("-m", "quant_platform.research", "daily", "--name", "smc4", "--broker", "cathay")
        Invoke-Step "2-timing" @("-m", "quant_platform.research", "daily", "--name", "smctiming", "--no-half", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Wait-While "13:05～14:40：後面的步驟會跨到盤後單時段，等它過了再跑" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:05" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 30
        Invoke-Step "4-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "5-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "6-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "7-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "smcmarket" {
        # 2026-11-27 (使用者：繼續; docs/research/results.md「SMC 第五版」, written before the run): TAIEX's own daily SMC
        # structure as the market switch on the 44 betaguard rules - no stocks, or half, while it is bearish
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-market" @("-m", "quant_platform.research", "daily", "--name", "smcmarket", "--no-half", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Wait-While "13:05～14:40：後面的步驟會跨到盤後單時段，等它過了再跑" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:05" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 30
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "smcveto2" {
        # 2026-11-25 (docs/research/results.md「SMC 第二版」第二步, written before the run): the veto "k2" (no new buy
        # while the daily structure is bearish) on the 24 deep-learning rules the first step never touched
        Wait-While "等先開始的流程跑完（smc2）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name smc2$" }) } 60
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "smcveto2", "--no-half", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Wait-While "13:05～14:40：後面的步驟會跨到盤後單時段，等它過了再跑" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:05" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 30
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "smc2" {
        # 2026-11-25 (使用者：做第二版; docs/research/results.md「SMC 第二版」, written before the run): the truncation
        # check of the six new readings (the structure as a state, the weekly structure), their event study and
        # novelty, model K with the nine SMC readings (its rules only past its gate), the first version's rules
        # decided weekly (and the weekly factors the event study calls strong), the vetoes the event study supports
        # on the 44 betaguard rules, then the list steps for the forward accounts
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        $new = "smc_structure,smc_bearish,smc_w_structure,smc_w_break_up_8,smc_break_up_w,smc_fvg_retest_w"
        Invoke-Step "1-leakcheck" @("-m", "quant_platform.research", "leakcheck", "--only", $new)
        if ($script:StepExit -ne 0) {
            Write-Note "防偷看檢查沒過（結束碼 $($script:StepExit)）：模型不訓練、規則不跑，流程標成失敗"
            Write-PipelineRecord "failed"
            exit 1
        }
        Invoke-Step "2-events" @("-m", "quant_platform.research", "factors", "--events", "smc_sweep_low_10,smc_bearish,smc_w_break_up_8,smc_break_up_w,smc_fvg_retest_w,smc_break_up_20,smc_fvg_retest_10")
        Invoke-Step "3-novelty" @("-m", "quant_platform.research", "factors", "--novelty", "smc_bearish,smc_w_break_up_8,smc_break_up_w,smc_fvg_retest_w")
        Invoke-Step "4-model" @("-m", "quant_platform.research", "model", "--model-version", "gbm-2.18.0")
        Invoke-Step "5-model-rules" @("-m", "quant_platform.research", "daily", "--name", "modelw", "--broker", "cathay")
        Invoke-Step "6-rules" @("-m", "quant_platform.research", "daily", "--name", "smc2", "--broker", "cathay")
        Invoke-Step "7-veto" @("-m", "quant_platform.research", "daily", "--name", "smcveto", "--no-half", "--broker", "cathay")
        Invoke-Step "8-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Wait-While "13:05～14:40：後面的步驟會跨到盤後單時段，等它過了再跑" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:05" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 30
        Invoke-Step "9-refit" @("-m", "quant_platform.research", "rolling", "--step", "models", "--missing-only")
        Invoke-Step "10-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "11-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "12-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "13-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "modelv" {
        # 2026-11-22 (docs/research/results.md「模型 V：模型 K 加上美國那一邊的特徵」, written before the run): the leak
        # check of the new per-stock readings, then model K's way with the 12 US features; its three rules only past
        # its gate
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-leakcheck" @("-m", "quant_platform.research", "leakcheck", "--only", "us_sox_beta,us_peer_mom_20,us_peer_mom_60,us_peer_gap_5,us_rate_move_60,us_dollar_move_60")
        if ($script:StepExit -ne 0) {
            Write-Note "防偷看檢查沒過（結束碼 $($script:StepExit)）：模型不訓練，流程標成失敗"
            Write-PipelineRecord "failed"
            exit 1
        }
        Invoke-Step "2-model" @("-m", "quant_platform.research", "model", "--model-version", "gbm-2.17.0")
        Invoke-Step "3-rules" @("-m", "quant_platform.research", "daily", "--name", "modelv", "--broker", "cathay")
        Invoke-Step "4-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Wait-While "13:05～14:40：後面的步驟會跨到盤後單時段，等它過了再跑" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:05" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 30
        Invoke-Step "5-refit" @("-m", "quant_platform.research", "rolling", "--step", "models", "--missing-only")
        Invoke-Step "6-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "7-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "8-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "9-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "modelt" {
        # 2026-11-21 (docs/research/results.md「模型 T：模型 K 加上 11 月新量的因子」, written before the run): model K's
        # way with the 16 factors measured in November; its three rules only past its gate
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-model" @("-m", "quant_platform.research", "model", "--model-version", "gbm-2.15.0")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "modelt", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Wait-While "13:05～14:40：後面的步驟會跨到盤後單時段，等它過了再跑" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:05" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 30
        Invoke-Step "4-refit" @("-m", "quant_platform.research", "rolling", "--step", "models", "--missing-only")
        Invoke-Step "5-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "6-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "7-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "8-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "speculative" {
        # 2026-11-21 (docs/research/results.md「投機的特徵反過來用」, written before the run): seven factors the other way
        # round - their strength before and after 2020-10, then the novelty gate (not against their own factor)
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-strength" @("-m", "quant_platform.research", "factors", "--recent", "--only", "high_vol_60,momentum_1m,momentum_1w,industry_leader_5,high_max_20,high_ivol_60,high_day_trade_20")
        Invoke-Step "2-novelty" @("-m", "quant_platform.research", "factors", "--novelty", "high_vol_60,momentum_1m,momentum_1w,industry_leader_5,high_max_20,high_ivol_60,high_day_trade_20")
    }
    "bigscan11" {
        # 2026-11-21 (docs/research/results.md「投機的特徵反過來用」第二步, written before the run): sets of 3 and 4 of the
        # fifth search's 50 most passing signals holding industry_leader_5, developed to the month's cutoff; after
        # bigscan10 has had the graphics card
        Wait-While "等存貨那一輪（bigscan10）的第一步搜尋跑完（顯示卡一次一輪）" {
            $log = Get-ChildItem (Join-Path $root "instance\research\logs") -Filter "bigscan10-*-pipeline.log" -ErrorAction SilentlyContinue |
                Sort-Object LastWriteTime | Select-Object -Last 1
            -not $log -or -not (Select-String -LiteralPath $log.FullName -Pattern "步驟 1-scan 結束" -Quiet) } 300
        Wait-While "等存貨那一輪的搜尋程式結束" { [bool](Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" | Where-Object { $_.CommandLine -like "*scan-large*--require-any low_inventory_build*" }) } 300
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-scan" @("-m", "quant_platform.research", "scan-large", "--broker", "cathay", "--signals-min", "3", "--signals-max", "4", "--dev-end", "cutoff", "--signals-top", "50", "--signals-from", "instance/research/scans/scan-large-1.0.0-20261119-202557", "--require-any", "industry_leader_5", "--distinct-sets", "--stage2-pool", "20000", "--finalists", "80")
        Wait-While "等別的搜尋流程的名單步驟結束" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name (bigscan8|bigscan9|bigscan10)$" }) } 120
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "bigscan10" {
        # 2026-11-21 (docs/research/results.md「存貨與應收帳款增加」, written before the run): sets of 3 and 4 of the
        # fifth search's 50 most passing signals holding low_inventory_build, developed to the month's cutoff; after
        # bigscan9 has had the graphics card
        Wait-While "等偏態那一輪（bigscan9）的第一步搜尋跑完（顯示卡一次一輪）" {
            $log = Get-ChildItem (Join-Path $root "instance\research\logs") -Filter "bigscan9-*-pipeline.log" -ErrorAction SilentlyContinue |
                Sort-Object LastWriteTime | Select-Object -Last 1
            -not $log -or -not (Select-String -LiteralPath $log.FullName -Pattern "步驟 1-scan 結束" -Quiet) } 300
        Wait-While "等偏態那一輪的搜尋程式結束" { [bool](Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" | Where-Object { $_.CommandLine -like "*scan-large*--require-any high_iskew_250*" }) } 300
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-scan" @("-m", "quant_platform.research", "scan-large", "--broker", "cathay", "--signals-min", "3", "--signals-max", "4", "--dev-end", "cutoff", "--signals-top", "50", "--signals-from", "instance/research/scans/scan-large-1.0.0-20261119-202557", "--require-any", "low_inventory_build", "--distinct-sets", "--stage2-pool", "20000", "--finalists", "80")
        Wait-While "等別的搜尋流程的名單步驟結束" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name (bigscan8|bigscan9)$" }) } 120
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "bigscan9" {
        # 2026-11-20 (docs/research/results.md「新方法：處分效果、扣連動的殘差動能、流動性、配對、偏態」, written before the
        # run): sets of 3 and 4 of the fifth search's 50 most passing signals holding the high idiosyncratic skewness,
        # developed to the month's cutoff; after bigscan8 has the graphics card
        Wait-While "等依連動配置第二輪的第一階段跑完（顯示卡一次一輪）" { [bool](Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" | Where-Object { $_.CommandLine -like "*scan-large*--signals-min 4 --signals-max 4*--weightings inverse_beta*" }) } 300
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-scan" @("-m", "quant_platform.research", "scan-large", "--broker", "cathay", "--signals-min", "3", "--signals-max", "4", "--dev-end", "cutoff", "--signals-top", "50", "--signals-from", "instance/research/scans/scan-large-1.0.0-20261119-202557", "--require-any", "high_iskew_250", "--distinct-sets", "--stage2-pool", "20000", "--finalists", "80")
        Wait-While "等別的搜尋流程的名單步驟結束" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name (stage2again|betaguard|bigscan7|bigscan8)$" }) } 120
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "models" {
        # 2026-11-20 (docs/research/results.md「模型 S：上市加上櫃一起訓練」, written before the run): model K's way,
        # learning from the TPEx stocks too; its three rules only past its gate
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-model" @("-m", "quant_platform.research", "model", "--model-version", "gbm-2.14.0")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "models", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Wait-While "13:05～14:40：後面的步驟會跨到盤後單時段，等它過了再跑" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:05" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 30
        Invoke-Step "4-refit" @("-m", "quant_platform.research", "rolling", "--step", "models", "--missing-only")
        Invoke-Step "5-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "6-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "7-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "8-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "modelq2" {
        # 2026-11-19 docs/research/results.md「模型 Q 自己的規則：九個框架」(written before the run)
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "modelq2", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "swapq" {
        # 2026-11-19 docs/research/results.md「模型 Q 換進現有的規則」(written before the run): 32 rules with their tree
        # model swapped for model Q; no model is trained
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "swapq", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "guardh1" {
        # 2026-11-18 docs/research/results.md「防護：不買散戶大增的五分之一加到模型類的規則」(written before the run): 36
        # rules of four kinds with the small-holders veto; no model is trained
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "guardh1", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "deeplarge" {
        # 2026-11-26 docs/research/results.md「深度學習第五版：大型 Transformer」(written before the run): dl-2.1.0's
        # inputs, label and walk-forward with a Transformer encoder of 4.9 (dl-5.0.0) and 14.6 (dl-5.1.0) million
        # weights; each gated against dl-2.1.0 on 2021-2025, rules only for a version past its gate
        foreach ($version in @("dl-5.0.0", "dl-5.1.0")) {
            Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
            Invoke-Step "1-train-$version" @("-m", "quant_platform.research", "model", "--model-version", $version)
        }
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "deeplarge", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "4-refit" @("-m", "quant_platform.research", "rolling", "--step", "models", "--missing-only")
        Invoke-Step "5-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "6-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "7-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "8-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "deeppre" {
        # 2026-11-27 docs/research/results.md「深度學習第六版：先預訓練再學選股」(written before the run): dl-5.0.0's
        # network, its encoder pretrained without labels on listed and TPEx sequences before each fold, then
        # fine-tuned; gated against dl-2.1.0 on 2021-2025, rules only past the gate. After deeplarge (one card).
        Wait-While "等大型模型的流程跑完（deeplarge，同一張顯示卡）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name deeplarge" }) } 300
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-train-dl-6.0.0" @("-m", "quant_platform.research", "model", "--model-version", "dl-6.0.0")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "deeppre", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "4-refit" @("-m", "quant_platform.research", "rolling", "--step", "models", "--missing-only")
        Invoke-Step "5-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "6-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "7-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "8-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "deepseeds" {
        # 2026-11-28 docs/research/results.md「深度學習：同一個 dl-2.1.0 換種子差多少」(written before the run): dl-2.1.0
        # again with the same seeds (dl-2.1.1) and with ten others (dl-2.1.2). A measurement: no rules, all five years.
        foreach ($version in @("dl-2.1.1", "dl-2.1.2")) {
            Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
            Invoke-Step "1-train-$version" @("-m", "quant_platform.research", "model", "--model-version", $version)
        }
    }
    "deepresid" {
        # 2026-11-28 docs/research/results.md「深度學習第七版之二：dl-2.1.0 固定不動，新的一路只學剩下的」(written
        # before the run): dl-7.0.0 with the own part's weights dl-2.1.0's trained ones, frozen. Rules only once past
        # the gate (not wired yet). Stopped by hand once two years are not better.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-train-dl-7.1.0" @("-m", "quant_platform.research", "model", "--model-version", "dl-7.1.0")
    }
    "deepcross" {
        # 2026-11-28 docs/research/results.md「深度學習第七版：每檔股票看得到當天整個市場」(written before the run):
        # dl-2.1.0 plus a correction from a Transformer over the day's whole market; gated against dl-2.1.0 on
        # 2021-2025. Rules only once past the gate (not wired yet). Stopped by hand once two years are lost.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-train-dl-7.0.0" @("-m", "quant_platform.research", "model", "--model-version", "dl-7.0.0")
    }
    "deepfine" {
        # 2026-11-27 docs/research/results.md「深度學習第五版之二：一輪之內就停」(written before the run): dl-5.0.0 with
        # the held-out days read four times an epoch; gated against dl-2.1.0 on 2021-2025, rules only past the gate.
        # After deeplarge and deeppre (one card).
        Wait-While "等大型模型的流程跑完（deeplarge、deeppre，同一張顯示卡）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name (deeplarge|deeppre)\b" }) } 300
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-train-dl-5.2.0" @("-m", "quant_platform.research", "model", "--model-version", "dl-5.2.0")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "deepfine", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "4-refit" @("-m", "quant_platform.research", "rolling", "--step", "models", "--missing-only")
        Invoke-Step "5-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "6-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "7-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "8-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "rlselect" {
        # 2026-11-27 docs/research/results.md「RL 第十版：機器人每個月挑規則」(written before the run): offline, on the
        # month-end curves kept for every rule; no graphics card
        Invoke-Step "1-select" @("-m", "quant_platform.research", "rl-select")
    }
    "bear15" {
        # 2026-11-28 docs/research/results.md「空頭防護第十五版」(written before the run): the US-overheating guard on
        # 300 sampled passing rules, each against its original; one process, CPU
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "bear15", "--broker", "cathay", "--no-half")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "rollvote2" {
        # 2026-11-28 docs/research/results.md「滾動共識名單加大盤護欄」(written before the run): the same votes file,
        # four rules (no guard as the reference, three guards) through the engine; CPU
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "rollvote2", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "rollvote" {
        # 2026-11-28 docs/research/results.md「滾動共識名單：投票的規則每月重選，票數看實際持股」(written before the
        # run): the votes from the stored month-end lists, then the two rules through the engine; CPU, no card
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-votes" @("-m", "quant_platform.research", "rolling-vote")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "rollvote", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "rlspread" {
        # 2026-11-28 docs/research/results.md「RL 第十二版：不用學，挑規則時避開持股重複」(written before the run):
        # offline on the stored month-end curves and lists; one process, no card
        Invoke-Step "1-spread" @("-m", "quant_platform.research", "rl-spread")
    }
    "rlholdings" {
        # 2026-11-27 docs/research/results.md「RL 第十一版：機器人看規則當下的持股挑規則」(written before the run): every
        # rule's month-end lists from the engine's rankings (CPU, six processes), then the robot with them; no card
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        # 11/27 18:50: six processes took the machine to 2 GB free and were stopped; measured, one settles near
        # 7.7 GB (the model features it loads, not the factor matrices), so two
        Invoke-Step "1-lists" @("-m", "quant_platform.research", "rl-holdings-lists", "--workers", "2")
        Invoke-Step "2-robot" @("-m", "quant_platform.research", "rl-holdings")
    }
    "rlselect2" {
        # 2026-11-27 the second version (written before its run): the value of the next six months, a wider keep zone
        Invoke-Step "1-select-slow" @("-m", "quant_platform.research", "rl-select-slow")
    }
    "deepnetz" {
        # 2026-11-18 docs/research/results.md「深度學習：扣掉連動後再除以個股自己的波動」(written before the run):
        # dl-2.8.0 did not pass (its picks kept dl-2.1.0's beta); the label in units of the stock's own volatility
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-train" @("-m", "quant_platform.research", "model", "--model-version", "dl-2.8.1")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "deepnetz", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "4-refit" @("-m", "quant_platform.research", "rolling", "--step", "models", "--missing-only")
        Invoke-Step "5-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "6-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "7-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "8-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "deepnet" {
        # 2026-11-18 docs/research/results.md「深度學習：學扣掉大盤連動後的報酬」(written before the run): dl-2.1.0 with
        # the label net of the stock's beta; after modelq (its rule with model Q reads gbm-2.12.0; one flow's closing
        # steps at a time)
        Wait-While "等模型 Q 的流程結束（modelq）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name modelq( |$)" }) } 300
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-train" @("-m", "quant_platform.research", "model", "--model-version", "dl-2.8.0")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "deepnet", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "4-refit" @("-m", "quant_platform.research", "rolling", "--step", "models", "--missing-only")
        Invoke-Step "5-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "6-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "7-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "8-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "modelq" {
        # 2026-11-18 docs/research/results.md「模型 Q」(written before the run): model K's features learning the return
        # net of the stock's beta to TAIEX; its gate by the stretches TAIEX fell (model.down_gate); six rules
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-model" @("-m", "quant_platform.research", "model", "--model-version", "gbm-2.12.0")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "modelq", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "4-refit" @("-m", "quant_platform.research", "rolling", "--step", "models", "--missing-only")
        Invoke-Step "5-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "6-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "7-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "8-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "modelp" {
        # 2026-10-30 research_method §7「模型 P」(written before the run): model O with the paid branch data, once the
        # branches' download is whole and their signals are built (the branches flow's first step); gate on 2021-2025
        # against model O, six rules
        Wait-While "等分點下載完（fmdaily）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match "finmind-daily" -and $_.CommandLine -match "branches" }) } 600
        Wait-While "等分點訊號建好（branches 流程第一步）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match "quant_platform.research branches" }) -or [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name branches( |$)" }) } 300
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-model" @("-m", "quant_platform.research", "model", "--model-version", "gbm-2.11.0")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "modelp", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "4-refit" @("-m", "quant_platform.research", "rolling", "--step", "models", "--missing-only")
        Invoke-Step "5-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "6-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "7-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "8-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "modelo" {
        # 2026-10-28 research_method §7「模型 O」(written before the run): model M with the earnings-news family, its gate on
        # 2021-2025 against model M, six rules; the rules wait for bear9 and surpriseswap (two simulation processes at most)
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-model" @("-m", "quant_platform.research", "model", "--model-version", "gbm-2.10.0")
        Wait-While "等空頭防護第九版與盈餘驚喜比對跑完（bear9、surpriseswap；逐筆模擬同時最多兩個程序）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name (bear9|surpriseswap)( |$)" }) } 300
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "modelo", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "4-refit" @("-m", "quant_platform.research", "rolling", "--step", "models", "--missing-only")
        Invoke-Step "5-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "6-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "7-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "8-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "modelm" {
        # 2026-10-28 research_method §7「模型 M」: model K with the market's state, its gate on 2021-2025, six rules;
        # the rules wait for the reproduce rerun (two simulation processes at most: bear6 runs too)
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-model" @("-m", "quant_platform.research", "model", "--model-version", "gbm-2.9.0")
        Wait-While "等重現性重跑完（reproduce；逐筆模擬同時最多兩個程序）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name reproduce( |$)" }) } 300
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "modelm", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "4-refit" @("-m", "quant_platform.research", "rolling", "--step", "models", "--missing-only")
        Invoke-Step "5-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "6-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "7-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "8-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "modell" {
        # 2026-10-28 research_method §7「模型 L」: model K weighted toward recent weeks, its gate on 2021-2025, six rules;
        # the rules wait for the reproduce rerun (two simulation processes at most: bear6 runs too)
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-model" @("-m", "quant_platform.research", "model", "--model-version", "gbm-2.8.0")
        Wait-While "等重現性重跑完（reproduce；逐筆模擬同時最多兩個程序）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name reproduce( |$)" }) } 300
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "modell", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "4-refit" @("-m", "quant_platform.research", "rolling", "--step", "models", "--missing-only")
        Invoke-Step "5-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "6-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "7-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "8-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "blendfour" {
        # 2026-10-28 (research_method §7 組合搜尋第十一輪, written before the run): round ten with a fourth member on the
        # triples it keeps; after round ten's grading and bear9 (two simulation processes at most, with surpriseswap)
        Wait-While "等組合搜尋第十輪的評分與空頭防護第九版跑完（blendfrontier、bear9）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name (blendfrontier|bear9)( |$)" }) } 300
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-blends" @("-m", "quant_platform.research", "daily", "--name", "blendfour", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "blendsize" {
        # 2026-10-29 (research_method §7 組合搜尋第十二輪, written before the run): round eleven with two, three and four
        # members counted and chosen apart (round eleven had no four-member finalist: they shared three families with
        # the triple they grew from and were always skipped)
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-blends" @("-m", "quant_platform.research", "daily", "--name", "blendsize", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "bear12" {
        # 2026-10-29 (research_method §7「空頭防護第十二版」, written before the run): one attacker with one or two
        # defenders, shares by the loss in 0050's falling months, each finalist with its volatility-shared twin
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-blends" @("-m", "quant_platform.research", "daily", "--name", "bear12", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "bear13" {
        # 2026-10-29 (research_method §7「空頭防護第十三版」, written before the run): 第十二版 with each member adding the
        # same to the blend's loss in its worst 5% of months (CVaR parts, Boudt, Carl & Peterson 2013)
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-blends" @("-m", "quant_platform.research", "daily", "--name", "bear13", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "blendreach" {
        # 2026-10-29 (research_method §7「組合搜尋第十三輪」, written before the run): every pair and triple, the registered
        # blends on the frontier too, the finalists by how far they push it out. Stage one on the GPU (使用者 10/29：不是
        # 叫你也要開 gpu 輔助嗎; the CPU-only run was stopped at 09:45): not while the full search's stage one holds it
        # (10-15 of the 16 GB, no handling of running out) — waiting takes no CPU
        Wait-While "等顯示卡空出來（全段大搜尋第一階段在用，顯示卡記憶體 10～15 GB）" {
            Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" | Where-Object { $_.CommandLine -like "*scan-full*--part*" } } 300
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-blends" @("-m", "quant_platform.research", "daily", "--name", "blendreach", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "paidrestart" {
        # 2026-11-02: once paiddaily has caught the paid tables up (10-22..), the 147 accounts that read them (directly
        # or through models J-P) and decided on "no block trade, no branch buying" since 10-23 are recorded again from
        # their start (records and decisions archived, not deleted), then the board
        Wait-While "等付費資料補齊（paiddaily）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match "research-pipeline\.ps1 -Name paiddaily" }) } 120
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-restart" @("-m", "quant_platform.research", "forward", "--restart-uses", "margin_safe,margin_in_profit,low_pledge_loan_20,block_premium_20,block_volume_20,broker_concentration_5,govbank_net_20,govbank_dip_buy_20,branch_informed_20,low_daytrade_5,ml_gbm_j,ml_gbm_k,ml_gbm_l,ml_gbm_m,ml_gbm_o,ml_gbm_p", "--reason", "付費資料 10/21 起沒更新、10/23 起被當成 0；補齊後從起算日重新記錄")
        Invoke-Step "2-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "usdaily" {
        # 2026-11-22 (使用者 11/21：美股、就業、通膨、利率數據這些都沒有；11/22：把還沒做的都做完): the worker starts
        # this at 07:10 every day - the US sessions closed at 05:00, the market series and the statistics published
        # since the last look (history us is incremental) - before the 13:50 orders and the day's research read them
        Invoke-Step "1-download" @("-m", "quant_platform.research.history", "us")
    }
    "paiddaily" {
        # 2026-11-02 (the paid tables had stopped on 10-21/22 and the forward accounts reading them decided on "no block
        # trade, no branch buying" since): the worker starts this at 07:05 and 22:05 while the FinMind plan is paid —
        # the missing days of the government banks, the four per-stock tables (a session for every stock) and the
        # branches, the tables with the last day each covers, then the branch signals when there are new branch days
        Invoke-Step "1-download" @("-m", "quant_platform.research.history", "paid-daily", "--per-hour", "2900")
        Invoke-Step "2-signals" @("-m", "quant_platform.research", "branches", "--only-new")
        Invoke-Step "3-limits" @("-m", "quant_platform.research", "limits-overrides", "--only-new")
    }
    "branchrefit" {
        # 2026-10-31 (the 10/31 forward audit: 29 accounts reading models K, M and O differ from 9/1, 9/7 and 10/12; the
        # code of 10/28 and of today score them the same on today's data): BranchSignals was rebuilt whole at 01:14 when
        # the branch download finished, and models K, L, M and O had learned low_daytrade_5 from the partial table. Each
        # is trained again on the whole table; its 8/31 monthly refit is set aside (renamed, not deleted) and refit,
        # which records the forward accounts reading these models again from their start. The 1.6.0 rebuild waits.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-model-k" @("-m", "quant_platform.research", "model", "--model-version", "gbm-2.7.0")
        Invoke-Step "2-model-l" @("-m", "quant_platform.research", "model", "--model-version", "gbm-2.8.0")
        Invoke-Step "3-model-m" @("-m", "quant_platform.research", "model", "--model-version", "gbm-2.9.0")
        Invoke-Step "4-model-o" @("-m", "quant_platform.research", "model", "--model-version", "gbm-2.10.0")
        $stamp = Get-Date -Format "yyyyMMdd-HHmmss"
        foreach ($version in @("gbm-2.7.0", "gbm-2.8.0", "gbm-2.9.0", "gbm-2.10.0")) {
            $monthly = Join-Path $Root "instance\research\models\$version\monthly\2026-08-31.pkl"
            if (Test-Path $monthly) { Rename-Item -LiteralPath $monthly -NewName "2026-08-31.pkl.before-branch-refit-$stamp" }
        }
        Invoke-Step "5-monthly" @("-m", "quant_platform.research", "rolling", "--step", "models", "--missing-only", "--refit-accounts", "--cutoff", "2026-08-31")
        Invoke-Step "6-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "7-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "blendreach14" {
        # 2026-10-30 (research_method §7「組合搜尋第十四輪」, written before the run): round thirteen on the money counted
        # at the cutoff's month-end (the reports' counted_curve, written by the engine 1.6.0 rebuild) and finalists that
        # may share families. After the rebuild (all three of its flows), the GPU as round thirteen
        Wait-While "等引擎 1.6.0 重跑選手池（rebuild160_a、_b、end：每個月底的已實現）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name (rebuild160_[ab]|rebuild160end|engine160)( |$)" }) } 600
        Wait-While "等顯示卡空出來（全段大搜尋第一階段在用，顯示卡記憶體 10～15 GB）" {
            Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" | Where-Object { $_.CommandLine -like "*scan-full*--part*" } } 300
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-blends" @("-m", "quant_platform.research", "daily", "--name", "blendreach14", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "techresid" {
        # 2026-10-29 (research_method §7「技術分析機器人第七版」第二步, written before the run): dl-2.5.2, the technical
        # robot learning the excess dl-2.1.0 does not explain; its rules are written after its gate. The GPU: not while
        # the full search's stage one runs on it (its two processes hold 10-15 of the 16 GB, 2026-10-29 05:4x: 1 GB free);
        # the memory gate keeps a second training out
        Wait-While "等顯示卡空出來（全段大搜尋第一階段在用，顯示卡記憶體 10～15 GB）" {
            Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" | Where-Object { $_.CommandLine -like "*scan-full*--part*" } } 300
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-train" @("-m", "quant_platform.research", "model", "--model-version", "dl-2.5.2")
    }
    "techveto" {
        # 2026-10-29 (research_method §7 技術分析機器人第六版, written before the run): #7339's frame on dl-2.1.0, not
        # buying the fifth dl-2.5.1 ranks lowest, the three holding styles
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "techveto", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "techsecond" {
        # 2026-10-29 (research_method §7 技術分析機器人第五版, written before the run): #7339's frame scored by dl-2.1.0
        # and dl-2.5.1 half each, against the same frame on dl-2.1.0 alone, the three holding styles
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "techsecond", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-refit" @("-m", "quant_platform.research", "rolling", "--step", "models", "--missing-only")
        Invoke-Step "4-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "5-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "6-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "7-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "surpriseswap" {
        # 2026-10-28 research_method §7「季報盈餘驚喜家族」(written before the run): the passing rules reading eps_growth
        # again with eps_surprise in its place; after the T2 half twins' grading (bear9 the other simulation process),
        # started outside 12:00-14:40 so its hour does not run into the after-close orders
        Wait-While "等 T2 減碼一半版本的評分跑完（t2halfend）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name t2halfend( |$)" }) } 300
        Wait-While "12:00～14:40 不開始（逐筆模擬約一小時，避開盤後單）" { (Get-Date).TimeOfDay -ge [TimeSpan]"12:00" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "surpriseswap", "--broker", "cathay", "--no-half")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-pairs" @("-m", "quant_platform.research", "factors", "--swap", "eps_growth,eps_surprise")
        Invoke-Step "4-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "5-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "6-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "7-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "earnings" {
        # 2026-10-28 research_method §7「季報盈餘驚喜家族」(written before the run): the three earnings factors' strength
        # (2015-06 on, before and after 2020-10) and the novelty gate; the passing ones join the full search's round
        # with the branch signal
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-strength" @("-m", "quant_platform.research", "factors", "--recent", "--only", "eps_surprise,eps_accel,eps_streak")
        Invoke-Step "2-novelty" @("-m", "quant_platform.research", "factors", "--novelty", "eps_surprise,eps_accel,eps_streak")
    }
    "bear14" {
        # 2026-11-22 docs/research/results.md「空頭防護第十四版」(written before the run; the paper trial passed its
        # 98%): the half guard and the US overheating condition, two ways, on the 55 fixed rules
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "bear14", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-pairs" @("-m", "quant_platform.research", "stress-guards", "--pair", "bear_us_hot")
        Invoke-Step "4-pairs-quarter" @("-m", "quant_platform.research", "stress-guards", "--pair", "bear_us_hot_quarter")
    }
    "bear11" {
        # 2026-10-29 research_method §7「空頭防護第十一版」(written before the run): the half guard and half again while
        # the rule's own account fell behind 0050 over the last year
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "bear11", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-pairs" @("-m", "quant_platform.research", "stress-guards", "--pair", "bear_own_excess")
        Invoke-Step "4-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "5-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "6-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "7-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "bear10" {
        # 2026-10-28 research_method §7「空頭防護第十版」(written before the run): the half guard and half again while the
        # rule's own account is below where it was a year before; after bear9, surpriseswap and blendfour (two simulation
        # processes at most)
        Wait-While "等空頭防護第九版、盈餘驚喜比對與組合搜尋第十一輪跑完（bear9、surpriseswap、blendfour）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name (bear9|surpriseswap|blendfour)( |$)" }) } 300
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "bear10", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-pairs" @("-m", "quant_platform.research", "stress-guards", "--pair", "bear_own_trend")
        Invoke-Step "4-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "5-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "6-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "7-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "bear9" {
        # 2026-10-28 research_method §7「空頭防護第九版」(written before the run): the half guard and the account's own
        # drawdown control; after the T2 half twins and their grading (two simulation processes at most, with blendfrontier)
        Wait-While "等 T2 減碼一半版本與它的評分跑完（t2half_a、t2half_b、t2halfend）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name (t2half_a|t2half_b|t2halfend)( |$)" }) } 300
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "bear9", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-pairs" @("-m", "quant_platform.research", "stress-guards", "--pair", "bear_drawdown")
        Invoke-Step "4-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "5-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "6-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "7-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "bear8" {
        # 2026-10-28 research_method §7「空頭防護第八版」: below TAIEX's 200-session line half held, a quarter back for each
        # of its 1- and 3-month trends turning up; and model M alone with the half guard; waits for bear7
        Wait-While "等空頭防護第七版跑完（bear7）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name bear7( |$)" }) } 300
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "bear8", "--broker", "cathay")
        Invoke-Step "2-modelm" @("-m", "quant_platform.research", "daily", "--name", "modelmhalf", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "4-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "5-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "6-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "7-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
        Invoke-Step "8-guards" @("-m", "quant_platform.research", "stress-guards")
    }
    "bear7" {
        # 2026-10-28 research_method §7「空頭防護第七版」: the cut below TAIEX's 200-session line scaled by TAIEX's own
        # volatility (at most half); waits for bear6 (two simulation processes at most)
        Wait-While "等空頭防護第六版跑完（bear6）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name bear6( |$)" }) } 300
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "bear7", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
        Invoke-Step "7-guards" @("-m", "quant_platform.research", "stress-guards")
    }
    "bear6" {
        # 2026-10-28 research_method §7「空頭防護第六版」: the 55 fixed rules ranking by defensive factors below TAIEX's
        # 200-session line, two defensive sets; graded, listed, forward from the cutoff, compared with the originals
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "bear6", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
        Invoke-Step "7-guards" @("-m", "quant_platform.research", "stress-guards")
    }
    "guardorigins" {
        # 2026-11-22: the 55 fixed rules of the bear-guard trials and their half-guard versions asked for again (run only
        # when an input changed), then bear14's pairs read on results of the same inputs
        Wait-While "等 bear14 跑完" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name bear14$" }) } 60
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "rerun_guardorigins", "--no-half", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-pairs" @("-m", "quant_platform.research", "stress-guards", "--pair", "bear_us_hot")
        Invoke-Step "4-pairs-quarter" @("-m", "quant_platform.research", "stress-guards", "--pair", "bear_us_hot_quarter")
    }
    "poolsweep" {
        # 2026-11-22 (docs/research/results.md「選手池的結果重算不出來」第二次): the whole pool asked for again - a rule
        # whose inputs are unchanged is found, one whose input changed is run; then a sample run again as the check
        Wait-While "等先開始的流程跑完（bear14、modelv、guardorigins）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name (bear14|modelv|guardorigins)$" }) } 120
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:20" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-sweep" @("-m", "quant_platform.research", "daily", "--name", "rerun_poolsweep", "--no-half", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-check" @("-m", "quant_platform.research", "reproduce-check", "--sample", "30", "--broker", "cathay")
    }
    "reproducecheck" {
        # 2026-10-28: the first sample of the pool's results run again, once the stale results are registered again
        Wait-While "等重現性修正的重跑完（reproduce）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name reproduce( |$)" }) } 300
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-check" @("-m", "quant_platform.research", "reproduce-check", "--sample", "30", "--broker", "cathay")
    }
    "bandsells" {
        # 2026-10-28 research_method §7「選股條件的緩衝」: how many holdings the 55 rules (and every blend's sleeves) sold
        # because they stopped meeting the stock lines — as they are, the first version (entry only) and the band
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-sells" @("-m", "quant_platform.research", "stress-guards", "--sells", "band")
    }
    "bearguard4" {
        # 2026-10-25 research_method §7「空頭防護第四版」: the deep risk veto only below TAIEX's 200-session average
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "bearguard4", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
        Invoke-Step "7-guards" @("-m", "quant_platform.research", "stress-guards")
    }
    "bearguard3" {
        # 2026-10-25 research_method §7「空頭減碼第三版」: the half guard on each family's five richest, the staged guard on
        # the stress strategies, graded the usual way, then the steps every batch takes
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "bearguard3", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
        Invoke-Step "7-guards" @("-m", "quant_platform.research", "stress-guards")
    }
    "bearguardpost" {
        # 2026-10-24: after bearguard_a and bearguard_b, the steps every batch takes (as paidveto): the passing rules go
        # onto this month's rolling lists and forward accounts
        Wait-While "等 bearguard_a／bearguard_b 評完" { @(Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match "daily --name bearguard_[ab]" }).Count -gt 0 } 60
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "2-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "3-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "4-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "5-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "fwdminutes" {
        # 2026-10-28 (S9-W37, research_method §7「RL 第八版」): the minute bars of the forward buys since 9/1, then the buy
        # model (learned before 9/1) judged on them; FinMind's quota is left to the daily pipeline 13:30-15:30
        Wait-While "13:30～15:30 FinMind 額度留給每日流程" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"15:30" } 300
        Invoke-Step "1-minutes" @("-m", "quant_platform.research", "forward-minutes", "--since", "2026-09-01")
        Invoke-Step "2-test" @("-m", "quant_platform.research", "rl-execution", "--forward-test")
    }
    "blendfrontier" {
        # 2026-10-28 (research_method §7 組合搜尋第十輪, written before the run): only blends beyond the pool's own frontier,
        # near copies at 0.95; after the T2 half twins (two simulation processes at most)
        Wait-While "等 T2 減碼一半版本跑完（t2half_a、t2half_b）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name t2half_[ab]( |$)" }) } 300
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-blends" @("-m", "quant_platform.research", "daily", "--name", "blendfrontier", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "blendrecent" {
        # 2026-10-28 (research_method §7 組合搜尋第九輪, written before the run): blends gated and ranked on 2020-10 onwards
        # (2015～2020 a quarter of the ranking, as the full search); waits for bear7 (two simulation processes at most)
        Wait-While "等空頭防護第七版跑完（bear7）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name bear7( |$)" }) } 300
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-blends" @("-m", "quant_platform.research", "daily", "--name", "blendrecent", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "blendguard" {
        # 2026-10-25 (research_method §7 組合搜尋第八輪, written before the run): blends of the rules guarded by TAIEX's
        # 200-session line (half or none below it), the development months up to the cutoff
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-blends" @("-m", "quant_platform.research", "daily", "--name", "blendguard", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "blendsteady" {
        # 2026-10-24 (research_method §7 組合搜尋第七輪, written before the run): blends of the rules that beat 0050 in every
        # period up to the cutoff
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-blends" @("-m", "quant_platform.research", "daily", "--name", "blendsteady", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "deephalf" {
        # 2026-10-24 (research_method §7「深度學習一年一訓與每月重訓各半」, written before the run)
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "deephalf", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "robot35s" {
        # 2026-10-24 (research_method §7「RL 機器人 3.5」): the robot 3.5 and its yardstick in the three holding styles,
        # sold at the next open and bought at the next close (the robot is already trained: no training step)
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "robot35s", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "paidveto" {
        # 2026-10-23 (research_method §7「付費資料否決補到趨勢與 RL」, written before the run): the paid vetoes (h2, m1)
        # on the trend family's eight passing rules and h2 on the robot family's six richest
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "paidveto", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "branches" {
        # 2026-10-23 (research_method §7「分點」, written before the run): after the branches' download (fmdaily_a/_b),
        # the branches chosen month by month and their two stock signals (research/branches.py), then the strength
        Wait-While "等分點下載完（fmdaily_a、fmdaily_b）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match "finmind-daily" -and $_.CommandLine -match "branches" }) } 600
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-signals" @("-m", "quant_platform.research", "branches")
        Invoke-Step "2-strength" @("-m", "quant_platform.research", "factors", "--recent", "--only", "branch_informed_20,low_daytrade_5")
    }
    "govbank2" {
        # 2026-10-23 (research_method §7「八大行庫」的下一版): the banks' unusually large buying of a stock as an event
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-events" @("-m", "quant_platform.research", "govbank-events")
    }
    "bigscanroll" {
        # 2026-10-22 (research_method §7 大規模搜尋第四輪): the streamed search with the development months up to the
        # month's cutoff (the monthly list's way); the 50 signals most often past round one's screen, 3-4 a set
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        $round1 = Join-Path $root "instance\research\scans\scan-large-1.0.0-20261020-105730"
        Invoke-Step "1-scan" @("-m", "quant_platform.research", "scan-large", "--broker", "cathay", "--signals-min", "3", "--signals-max", "4", "--universes", "all", "--signals-top", "50", "--signals-from", $round1, "--dev-end", "cutoff", "--finalists", "80")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "blendroll" {
        # 2026-10-22 (research_method §7 組合搜尋第六輪): the blend search on the months up to the month's cutoff
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "blendroll", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "blendscan" {
        # 2026-10-18 (使用者：繼續研究有什麼更好的策略): the search over two- and three-rule accounts — stage 1 on the
        # members' registered development months (research/blend_scan.py), the 20 finalists run as blends and
        # registered; the statistics; the month's rolling selection adds them, their forward test, the forward accounts
        # and the board.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "blendscan", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "insiderdata" {
        # 2026-10-19 (使用者：資料先用免費的): insiders' advance notices of share transfers from the Market Observation
        # Post System, listed and OTC, every weekday since 2015-06 (one request per day and market, 3 s apart; the
        # download itself stops for 13:30–14:40 and resumes where it left off).
        Invoke-Step "1-download" @("-m", "quant_platform.research.history", "insider")
    }
    "buybackdata" {
        # 2026-10-19 (使用者：還有什麼方法可以找到更好的策略): companies' buyback programs from the Market Observation
        # Post System, listed and OTC, one request per market and year since 2015.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-download" @("-m", "quant_platform.research.history", "buyback")
    }
    "disclosurestudy" {
        # 2026-10-19 (使用者：還有什麼方法可以找到更好的策略): once the insiders' notices and the buyback programs are
        # downloaded (their pipelines done), the event study of both factors (research_method §7, criteria written first).
        foreach ($other in @("insiderdata", "buybackdata")) {
            $otherRecord = Join-Path $records "$other.json"
            while ($true) {
                $state = if (Test-Path $otherRecord) { Get-Content $otherRecord -Raw -Encoding UTF8 | ConvertFrom-Json } else { $null }
                $alive = $state -and $state.status -eq "running" -and (Get-Process -Id $state.pid -ErrorAction SilentlyContinue)
                if (-not $alive) { break }
                Start-Sleep -Seconds 120
            }
        }
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-events" @("-m", "quant_platform.research", "factors", "--events", "low_insider_sell_60,buyback_60")
    }
    "factorcorr" {
        # 2026-10-20 (使用者：那些因子有高度相關): every pair of factors' rankings, averaged; the families that move together
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-correlations" @("-m", "quant_platform.research", "factors", "--correlations")
    }
    "modelh" {
        # 2026-10-20 (使用者：持續優化每一個策略): model H (gbm-2.3.0: model G with the insiders' notices and the buybacks),
        # walk-forward; its rules only past its registered gate against gbm-2.2.0; the statistics; the month's rolling
        # selection adds what is new, the forward test, the accounts and the board.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-model" @("-m", "quant_platform.research", "model", "--model-version", "gbm-2.3.0")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "modelh", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "4-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "5-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "6-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "7-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "deep2neutral" {
        # 2026-10-20 (使用者：持續優化每一個策略): the deep rules with the score ranked within each volatility tenth; the
        # statistics; the month's rolling selection adds what is new, the forward test, the accounts and the board.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "deep2neutral", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "deep24" {
        # 2026-10-20 (使用者：持續優化每一個策略): dl-2.4.0 learns the top tenth of the volatility-adjusted excess — the
        # development years first, the rest only past its gate; its rules (only past the gate); the statistics; once the
        # other pipelines that add to the month are done, the month's rolling selection adds what is new and the rest.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-train" @("-m", "quant_platform.research", "model", "--model-version", "dl-2.4.0")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "deep24", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        foreach ($other in @("modelh", "deep2neutral")) {
            $otherRecord = Join-Path $records "$other.json"
            while ($true) {
                $state = if (Test-Path $otherRecord) { Get-Content $otherRecord -Raw -Encoding UTF8 | ConvertFrom-Json } else { $null }
                $alive = $state -and $state.status -eq "running" -and (Get-Process -Id $state.pid -ErrorAction SilentlyContinue)
                if (-not $alive) { break }
                Start-Sleep -Seconds 120
            }
        }
        Invoke-Step "4-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "5-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "6-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "7-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "deep2top10" {
        # 2026-10-20 (使用者：持續優化每一個策略): #4941 holding the deep score's top 10; the statistics
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "deep2top10", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "costall" {
        # 2026-10-20 (使用者：持續優化每一個策略): cost-aware switching on every passing rule that does not switch that way
        # yet; the statistics; once the other pipelines that add to the month are done, the month adds what is new.
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "costall", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        foreach ($other in @("modelh", "deep24", "deep2top10")) {
            $otherRecord = Join-Path $records "$other.json"
            while ($true) {
                $state = if (Test-Path $otherRecord) { Get-Content $otherRecord -Raw -Encoding UTF8 | ConvertFrom-Json } else { $null }
                $alive = $state -and $state.status -eq "running" -and (Get-Process -Id $state.pid -ErrorAction SilentlyContinue)
                if (-not $alive) { break }
                Start-Sleep -Seconds 120
            }
        }
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "robot33" {
        # 2026-10-20: the robot 3.3 (3.2 without the cash years) and its yardstick (research_method §7)
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-train" @("-m", "quant_platform.research", "block-rl33")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "robot33", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "4-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "bigscan" {
        # 2026-10-20 (使用者：沒看到 1 億個策略不要說有在研究): the streamed search: every 3- and 4-signal set x 2
        # universes x 2 weightings x 2 decision calendars x 3 holding styles; a stopped run goes on from its last block
        # (the folder is kept in instance/research/scans/bigscan-current.txt), then the statistics and the board
        $marker = Join-Path $root "instance/research/scans/bigscan-current.txt"
        $arguments = @("-m", "quant_platform.research", "scan-large", "--broker", "cathay", "--signals-min", "3", "--signals-max", "4", "--finalists", "80")
        if (Test-Path $marker) { $arguments += @("--resume", (Get-Content $marker -Raw -Encoding UTF8).Trim()) }
        Invoke-Step "1-scan" $arguments
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "bigscan2" {
        # 2026-10-20 (使用者：沒看到 1 億個策略不要說有在研究): the second round — every 5-signal set of the 50 signals
        # passing the first round's stage 1 most often x the whole market x 2 weightings x 2 calendars x 3 holding styles
        # (25,425,120). It waits for the first round to finish (its summary.json written — 10-20 22:4x the first round
        # stopped on a GPU error and its process was gone without finishing), sends that round's finalists to the month's
        # list and the forward accounts, then searches; a stopped second round goes on from its own folder.
        $first = Join-Path $root "instance/research/scans/scan-large-1.0.0-20261020-105730"
        Wait-While "等大規模搜尋第一輪跑完（summary.json）" { -not (Test-Path (Join-Path $first "summary.json")) } 300
        Invoke-Step "0-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "3", "--broker", "cathay")
        Invoke-Step "0-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "0-forward" @("-m", "quant_platform.research", "forward")
        $arguments = @("-m", "quant_platform.research", "scan-large", "--broker", "cathay", "--signals-min", "5", "--signals-max", "5",
                       "--universes", "all", "--signals-top", "50", "--signals-from", $first, "--finalists", "80")
        $marker = Join-Path $root "instance/research/scans/bigscan-current.txt"
        if (Test-Path $marker) {
            $folder = (Get-Content $marker -Raw -Encoding UTF8).Trim()
            $progress = Join-Path $folder "progress.json"
            if ((Test-Path $progress) -and ((Get-Content $progress -Raw -Encoding UTF8 | ConvertFrom-Json).sizes -contains 5)) {
                $arguments += @("--resume", $folder)
            }
        }
        Invoke-Step "1-scan" $arguments
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "3", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "holding2_a" {
        # 2026-10-20 (使用者：ML、DL、RL、技術分析、LLM 都要加入評估): half of every family's holding styles
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "holding2_a", "--broker", "cathay")
    }
    "holding2_b" {
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "holding2_b", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "3", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "holding3" {
        # 2026-10-20 (使用者：20 天、月線上都沒看到): every passing strategy in the holding styles it has not run, the
        # statistics, the month's list, the forward accounts and the board (research_method §7)
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "holding3", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "3", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "holding4_a" {
        # 2026-10-20 (使用者：持有 20 天、月線上續抱都是策略): half of every other strategy in its two other holding styles
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "holding4_a", "--broker", "cathay")
    }
    "holding4_b" {
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "holding4_b", "--broker", "cathay")
        # the other half first: the statistics and the month's list see both
        Wait-While "等另一半（holding4_a）跑完" {
            Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" | Where-Object { $_.CommandLine -like "*--name holding4_a*" } }
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "3", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "next10blend" {
        # 2026-10-21: #6090 (the deep top 10 filled at the next close) sharing an account with the calm and consensus
        # rules, the statistics, the month's list, the forward accounts and the board (research_method §7)
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "next10blend", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "top10blend" {
        # 2026-10-20: #5983 (the deep model's top 10 held 20 sessions) sharing an account with the calm and consensus
        # rules, the statistics, the month's list, the forward accounts and the board (research_method §7)
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "top10blend", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "llmagent" {
        # 2026-11-20 (18:00: three agents of a check failed to import while another session was halfway through an edit
        # of daily.py; a flow runs the shared working tree): the agents run the last commit — `git archive HEAD src` into
        # build\llmagent-src, PYTHONPATH pointed there for this flow's steps (the data paths stay the working tree's).
        # Without git or the archive the steps run the working tree as before, said in the flow's log.
        $snapshot = Join-Path $root "build\llmagent-src"
        $git = (Get-Command git -ErrorAction SilentlyContinue).Source
        if (-not $git) { $git = "C:\Program Files\Git\cmd\git.exe" }
        Remove-Item -LiteralPath $snapshot -Recurse -Force -ErrorAction SilentlyContinue
        New-Item -ItemType Directory -Force $snapshot | Out-Null
        $archive = Join-Path $snapshot "src.tar"
        & $git -C $root archive --format=tar -o $archive HEAD src 2>$null
        if ($LASTEXITCODE -eq 0) { & "$env:SystemRoot\System32\tar.exe" -xf $archive -C $snapshot 2>$null }
        if ($LASTEXITCODE -eq 0 -and (Test-Path -LiteralPath (Join-Path $snapshot "src\quant_platform"))) {
            $env:PYTHONPATH = Join-Path $snapshot "src"
            Write-Note "代理人從最新的 commit 跑（$(& $git -C $root rev-parse --short HEAD)），不讀工作目錄裡沒 commit 的程式"
        } else {
            Write-Note "取不到最新的 commit，代理人從工作目錄跑"
        }
        # 2026-11-19 (使用者：做一個選股的 AI agent): the stock-picking agent's decision after the close (research/llm_agent.py)
        Invoke-Step "1-decide" @("-m", "quant_platform.research", "llm-agent")
        # 2026-11-20 (使用者：專門針對 AI 代理人做最強的優化): the agent lab's cohort decides the same day's close, then its
        # board (research/agent_lab; docs/agent_lab.md)
        Invoke-Step "2-lab" @("-m", "quant_platform.research.agent_lab", "decide")
        $env:PYTHONPATH = "src"
    }
    "agentlab-replay" {
        # 2026-11-20 (docs/research/results.md「AI 代理人實驗室」): the neutral-instruction agents decided afterwards from the
        # first day a month's list exists, in a replay store (never evidence), then the replay's board from the engine
        # 2026-11-21 (使用者：直接去跑回測跟前向觀察): the same days again with the lab's locked model (Claude Haiku 5.5) and
        # the rules of 11/20 — the picker, the veto and the scorer beside the twin; paid from the replays' own share.
        # (The run of 11/20 with gpt-6-luna, neutral-20261120, stays as it is.)
        # 2026-11-22 (使用者：先調贏 0050; docs/research/results.md「持股經理可以留現金」): the trader that may keep cash, from
        # the same day as the trader of 11/21 (the designs decided then are kept as they are), then the rise of April
        # with the 8/31 list (chosen after those days: only how much it holds is read from that run)
        Invoke-Step "1-replay" @("-m", "quant_platform.research.agent_lab", "decide", "--run", "haiku-20261121", "--from", "2026-09-01", "--day", "2026-11-20", "--only", "plain,veto,score,trade,cash")
        Invoke-Step "2-board" @("-m", "quant_platform.research.agent_lab", "board", "--run", "haiku-20261121")
        Invoke-Step "3-rise" @("-m", "quant_platform.research.agent_lab", "decide", "--run", "cashrise-20261122", "--from", "2026-04-01", "--day", "2026-05-08", "--only", "cash", "--list", "2026-08-31")
    }
    "llmagent-replay" {
        # 2026-11-19: the agent's days from the month's cutoff decided afterwards with each day's information (marked
        # replayed, as the LLM trader's on 10/21), then its pair of forward accounts and the board
        Invoke-Step "1-replay" @("-m", "quant_platform.research", "llm-agent", "--replay-from", "2026-09-30")
        Wait-While "等別的流程的名單與前向步驟結束" { [bool](Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" | Where-Object { $_.CommandLine -match "quant_platform\.research (rolling|forward|forward-board|stats)" }) } 120
        Invoke-Step "2-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "3-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "llmtrader" {
        # 2026-10-20 (使用者：LLM 能不能做成交易 agent): the LLM trader's decision after the close (research/llm_trader.py)
        Invoke-Step "1-decide" @("-m", "quant_platform.research", "llm-trader")
    }
    "holding" {
        # 2026-10-20 (使用者：20 天、月線上都沒看到；持有方式都是策略): the 30 best strategies in all three holding styles,
        # the statistics, the month's list, the forward accounts and the board
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "holding", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "3", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "rolesplit" {
        # 2026-10-20 (使用者：因子、策略、DL、RL、ML 各負責什麼): the two role accounts, the statistics, the month's list,
        # the forward accounts and the board (research_method §7)
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "rolesplit", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "robot34" {
        # 2026-10-20 (使用者：RL 負責什麼): the robot 3.4 over the three roles and its yardstick (research_method §7)
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-train" @("-m", "quant_platform.research", "block-rl34")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "robot34", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "modelgm" {
        # 2026-10-20: model G refitted every month (gbm-2.4.0), its gate against gbm-2.2.0, its rule, the statistics, the
        # month's list, the forward accounts and the board (research_method §7)
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-model" @("-m", "quant_platform.research", "model", "--model-version", "gbm-2.4.0")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "modelgm", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "4-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "5-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "6-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "7-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "retry-check" {
        # 2026-11-13: what trying a refused top-up again the next session would change (research/retry_check.py, a
        # diagnostic, nothing registered) — the guard's first action in the forward period left cash idle for days
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-check" @("-m", "quant_platform.research", "retry-check", "--broker", "cathay", "--per-group", "40")
    }
    "model-month" {
        # 2026-11-11: dl-2.6.0's month refitted now, by the nightly job's own path (model --this-month), after the
        # fix of the KeyError that failed it nine nights (docs/research/results.md)
        Invoke-Step "1-month" @("-m", "quant_platform.research", "model", "--model-version", "dl-2.6.0", "--this-month")
    }
    "deep26" {
        # 2026-10-20: dl-2.1.0 refitted every month (dl-2.6.0), its gate against dl-2.1.0, its two rules, the statistics,
        # the month's list, the forward accounts and the board (research_method §7)
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-train" @("-m", "quant_platform.research", "model", "--model-version", "dl-2.6.0")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "deep26", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "4-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "5-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "6-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "7-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "winner" {
        # 2026-10-20: the frontier's single rules with the winners running on (winner_hold 0.5), the statistics, the
        # month's list and the forward accounts (research_method §7)
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "winner", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "meta1" {
        # 2026-10-20 (使用者：前向都是賠錢；持續優化每一個策略): the meta-label model on the deep model's picks, its
        # registered gate, then the veto on #4941 and #4913 (research_method §7)
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-train" @("-m", "quant_platform.research", "meta-label")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "meta1", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "4-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "robot32" {
        # 2026-10-20 (使用者：RL 你還有沒有在優化？): the robot 3.2 — 3.1's yearly slots with model G and the deep model in
        # the model slot and a defensive slot — its two rules (robot and the nine alike), the statistics, the board
        # (research_method §7)
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-train" @("-m", "quant_platform.research", "block-rl32")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "robot32", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "4-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "techdeep4" {
        # 2026-10-28 (research_method §7「技術分析機器人第四版」, written before the run): dl-2.5.1 gated on 2021-2025,
        # then its three rules; waits for the GPU (the full search's stage one, two processes)
        Wait-While "等顯示卡空出來（全段大搜尋第一階段在用）" {
            Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" | Where-Object { $_.CommandLine -like "*scan-full*--part*" } } 300
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-train" @("-m", "quant_platform.research", "model", "--model-version", "dl-2.5.1")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "techdeep4", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "4-refit" @("-m", "quant_platform.research", "rolling", "--step", "models", "--missing-only")
        Invoke-Step "5-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "6-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "7-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "8-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "deepdirect" {
        # 2026-10-28 (research_method §7「RL 第九版：直接強化學習」, written before the run): dl-4.0.0 learning the portfolio
        # after turnover, gated on 2021-2025 against dl-2.1.0 after cost; after deepregate (the GPU, one at a time)
        Wait-While "等深度學習舊版本重判用完顯示卡（techdeep4、deepregate）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name (techdeep4|deepregate)( |$)" }) } 300
        Wait-While "等顯示卡空出來（全段大搜尋第一階段在用）" {
            Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" | Where-Object { $_.CommandLine -like "*scan-full*--part*" } } 300
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-train" @("-m", "quant_platform.research", "model", "--model-version", "dl-4.0.0")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "deepdirect", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "4-refit" @("-m", "quant_platform.research", "rolling", "--step", "models", "--missing-only")
        Invoke-Step "5-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "6-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "7-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "8-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "regate221" {
        # 2026-10-29: dl-2.2.1 (research_method §7「深度學習舊版本用 2021～2025 重判」) did not finish on 10-28 21:28 — the
        # machine ran out of memory; trained again with the same gate, then the batch's rules (only versions that passed)
        # the GPU: not while the full search's stage one runs on it (the memory gate keeps a second training out)
        Wait-While "等顯示卡空出來（全段大搜尋第一階段在用）" {
            Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" | Where-Object { $_.CommandLine -like "*scan-full*--part*" } } 300
        Invoke-Step "1-train" @("-m", "quant_platform.research", "model", "--model-version", "dl-2.2.1")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "deepregate", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "4-refit" @("-m", "quant_platform.research", "rolling", "--step", "models", "--missing-only")
        Invoke-Step "5-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "6-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "7-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "8-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "deepregate" {
        # 2026-10-28 (research_method §7「深度學習舊版本用 2021～2025 重判」, written before the run): the five versions the
        # 2016-2020 gate stopped, retrained as they were and gated on 2021-2025; after techdeep4 (the GPU, one at a time)
        Wait-While "等技術分析機器人第四版用完顯示卡（techdeep4）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name techdeep4( |$)" }) } 300
        Wait-While "等顯示卡空出來（全段大搜尋第一階段在用）" {
            Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" | Where-Object { $_.CommandLine -like "*scan-full*--part*" } } 300
        foreach ($version in @("dl-2.7.1", "dl-2.2.1", "dl-2.4.1", "dl-3.0.1", "dl-2.0.1")) {
            Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
            Invoke-Step "1-train-$version" @("-m", "quant_platform.research", "model", "--model-version", $version)
        }
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "deepregate", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "4-refit" @("-m", "quant_platform.research", "rolling", "--step", "models", "--missing-only")
        Invoke-Step "5-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "6-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "7-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "8-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "techdeep" {
        # 2026-10-20 (使用者：技術分析機器人有沒有在優化？): the technical robot's third version — dl-2.1.0 on prices and
        # volumes only (dl-2.5.0), its registered gate against gbm-2.1.0, then its two rules (research_method §7). Waits
        # for the month's other model work (the GPU and the rolling list).
        foreach ($other in @("modelh", "deep24", "costall")) {
            $otherRecord = Join-Path $records "$other.json"
            while ($true) {
                $state = if (Test-Path $otherRecord) { Get-Content $otherRecord -Raw -Encoding UTF8 | ConvertFrom-Json } else { $null }
                $alive = $state -and $state.status -eq "running" -and (Get-Process -Id $state.pid -ErrorAction SilentlyContinue)
                if (-not $alive) { break }
                Start-Sleep -Seconds 120
            }
        }
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-train" @("-m", "quant_platform.research", "model", "--model-version", "dl-2.5.0")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "techdeep", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "4-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "5-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "6-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "7-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "industry" {
        # 2026-10-20 (使用者：持續優化每一個策略): the industry family (daily.INDUSTRY_FACTORS) — its strength, then
        # every 1-4 signal set holding one that passes the novelty gate, the statistics, the board and the leak check
        # (research_method §7, criteria written first). Waits for the two model trainings (they use most of the CPU).
        foreach ($other in @("modelh", "deep24")) {
            $otherRecord = Join-Path $records "$other.json"
            while ($true) {
                $state = if (Test-Path $otherRecord) { Get-Content $otherRecord -Raw -Encoding UTF8 | ConvertFrom-Json } else { $null }
                $alive = $state -and $state.status -eq "running" -and (Get-Process -Id $state.pid -ErrorAction SilentlyContinue)
                if (-not $alive) { break }
                Start-Sleep -Seconds 120
            }
        }
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-factors" @("-m", "quant_platform.research", "factors", "--recent")
        Invoke-Step "2-scan" @("-m", "quant_platform.research", "scan", "--broker", "cathay", "--workers", "6", "--finalists", "80", "--signals-min", "1", "--signals-max", "4", "--require-industry")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "4-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
        Invoke-Step "5-leakcheck" @("-m", "quant_platform.research", "leakcheck")
    }
    "pledgestudy" {
        # 2026-10-20 (使用者：持續優化每一個策略): directors' pledged shares, a page a month since 2015; then the event
        # study of heavy pledging (research_method §7, criteria written first)
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-download" @("-m", "quant_platform.research.history", "pledge")
        Invoke-Step "2-events" @("-m", "quant_platform.research", "factors", "--events", "pledge_heavy")
    }
    "threefam" {
        # 2026-10-20 (使用者：持續優化每一個策略): the deep model, the T0 consensus and model G, a third each; the statistics
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "threefam", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "rolling-blends" {
        # 2026-10-18: blends of daily rules (no 0050 part) join the monthly rolling selection — only the rules not yet
        # graded this month are graded on data up to the cutoff and added; then the forward test, the forward accounts
        # (a passing blend from the day after the cutoff) and the common-start board.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "2-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "3-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "4-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "scancalm" {
        # 2026-10-18 (使用者：市場不好時不要比 0050 跌得多；繼續再研究): the two-stage search whose finalists also never
        # fell more than a point further than 0050 in its 10% falls of the development period; then the statistics.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-scan" @("-m", "quant_platform.research", "scan", "--broker", "cathay", "--workers", "2", "--finalists", "40", "--pool", "8000", "--signals-min", "1", "--signals-max", "4", "--prefilter", "--calm")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "forward-rolling" {
        # 2026-10-17 (使用者：前向觀察照現在的月份往前推兩個月起算): once the month's selection is graded and its models
        # are trained (the rolling run has reached its forward test, or finished), every forward account starts again
        # from the day after the cutoff and is recorded through the latest session; then the common-start board.
        $rollingRecord = Join-Path $records "rolling.json"
        while ($true) {
            $state = if (Test-Path $rollingRecord) { Get-Content $rollingRecord -Raw -Encoding UTF8 | ConvertFrom-Json } else { $null }
            $alive = $state -and $state.status -eq "running" -and (Get-Process -Id $state.pid -ErrorAction SilentlyContinue)
            $holdout = Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match "quant_platform\.research rolling --step holdout" }
            if (-not $alive -or $holdout) { break }
            Start-Sleep -Seconds 60
        }
        Invoke-Step "1-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "2-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "monthmodels" {
        # 2026-10-21 (使用者 2026-10-16：每月滾動，模型也要更新；稽核：深度學習只有逐年模型): once the GPU is free (the
        # streamed search uses it), every model the forward accounts read refitted to the month's cutoff, the accounts
        # reading them recorded again from their start, the board
        Wait-While "等顯示卡空出來（大規模搜尋在用）" {
            Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" | Where-Object { $_.CommandLine -like "*scan-large*" } } 300
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-models" @("-m", "quant_platform.research", "rolling", "--step", "models", "--refit-accounts")
        Invoke-Step "2-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "3-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "llmreplay" {
        # 2026-10-21 (使用者：不要跟我說前向觀察只能做一天): the LLM trader's decisions from the cutoff day (8/31) to the
        # latest session, each with that day's information, then the forward accounts from 9/1 and the board
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-replay" @("-m", "quant_platform.research", "llm-trader", "--replay-from", "2026-08-31")
        Invoke-Step "2-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "3-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "exec_a" {
        # 2026-10-21: half of every passing strategy in the fill timings it has not run (daily.execution_all_batch)
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "exec_a", "--broker", "cathay")
    }
    "exec_b" {
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "exec_b", "--broker", "cathay")
        # the other half first: the statistics and the month's list see both
        Wait-While "等另一半（exec_a）跑完" {
            Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" | Where-Object { $_.CommandLine -like "*--name exec_a*" } }
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "3", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "robustfront" {
        # 2026-10-21: the money-against-falls frontier (#5983, #4941, #5050, #6086, #6087, #5054) and the blends they
        # replaced (#5155, #5163) with every cost doubled and filled a session late (a diagnostic, not a trial)
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-check" @("-m", "quant_platform.research", "robustness", "--broker", "cathay", "--trials", "5983,4941,5050,6086,6087,5054,5155,5163")
    }
    "listupdate" {
        # 2026-10-20 23:0x: the month's list already graded (rolling --step select) but its forward test, forward accounts
        # and board stopped (the owner closed the windows): those three steps only
        Invoke-Step "1-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "2-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "3-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "rolling-holdout" {
        # 2026-10-16: the month's passing rules' forward test refreshed through the day (the worker, trading days 22:30)
        Invoke-Step "1-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
    }
    "timing" {
        # 2026-10-16 (使用者：盤前或盤中買會不會比較好？): the strongest T0 candidates filled at the next session's close
        # and at its open, against their own after-hours fills; then the statistics.
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "timing", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "dealer3" {
        # 2026-10-16 (使用者：CPU 一直滿載，可以中止改用 GPU): dealer2's search was stopped at 208,620 of 683,784 on the
        # CPU; its remaining steps again, the searches' first stage on the GPU.
        Invoke-Step "1-scan-dealer" @("-m", "quant_platform.research", "scan", "--broker", "cathay", "--workers", "2", "--finalists", "80", "--pool", "5000", "--signals-min", "1", "--signals-max", "4", "--require-dealer")
        Invoke-Step "2-rule-g" @("-m", "quant_platform.research", "daily", "--name", "modelg", "--broker", "cathay")
        Invoke-Step "3-scan-g" @("-m", "quant_platform.research", "scan", "--broker", "cathay", "--workers", "2", "--finalists", "80", "--pool", "5000", "--signals-min", "1", "--signals-max", "4", "--require", "ml_gbm_ext")
        Invoke-Step "4-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "scan4gpu" {
        # 2026-10-16 (GPU): every signal alone over the development period, then every set of four of those that beat
        # 0050 alone — a depth the CPU could not reach; finalists through the engine as always.
        Invoke-Step "1-scan" @("-m", "quant_platform.research", "scan", "--broker", "cathay", "--workers", "2", "--finalists", "80", "--pool", "5000", "--signals-min", "4", "--signals-max", "4", "--prefilter")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "riskrules" {
        # 2026-10-16: the deep risk model passed its gate (2016-2020 AUC 0.738 against volatility's 0.704): the eight
        # strongest T0 candidates with its two overlays, then the statistics.
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "risk", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "worst" {
        # 2026-10-16 (使用者：訓練一個賠最多的模型，反著做的趣味): the reverse robot (GPU), then the three reverse rules.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-train" @("-m", "quant_platform.research", "worst-rl")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "worst", "--broker", "cathay")
    }
    "forwardaudit2" {
        # 2026-10-28: the forward audit again before the 16:00 check (10/27 20:45 found 8 accounts, restarted since),
        # after bear8 and blendrecent (two simulation processes at most); run again 10/28 10:35 after the 14 RL 3.2/3.3
        # accounts were recorded again, after the T2 half twins
        Wait-While "等空頭防護第八版、組合搜尋第九輪、T2 減碼一半版本跑完（逐筆模擬同時最多兩個程序）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name (bear8|blendrecent|t2half_a|t2half_b)( |$)" }) } 300
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-audit" @("-m", "quant_platform.research", "forward-audit")
    }
    "t2half_a" {
        # 2026-10-28 (research_method §7「T2 規則補減碼一半版本」, written before the run): half of the T2 rules' half-guard
        # twins (by the rule's hash); t2half_b the other half side by side; t2halfend grades the list after both
        Wait-While "等空頭防護第八版、組合搜尋第九輪、前向核對跑完（逐筆模擬同時最多兩個程序）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name (bear8|blendrecent|forwardaudit2)( |$)" }) } 300
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "t2half_a", "--broker", "cathay", "--no-half")
    }
    "t2half_b" {
        Wait-While "等空頭防護第八版、組合搜尋第九輪、前向核對跑完（逐筆模擬同時最多兩個程序）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name (bear8|blendrecent|forwardaudit2)( |$)" }) } 300
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "t2half_b", "--broker", "cathay", "--no-half")
    }
    "t2halfend" {
        Wait-While "等 T2 減碼一半版本跑完（t2half_a、t2half_b）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name t2half_[ab]( |$)" }) } 300
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "2-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "3-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "4-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "5-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "rebuild161_a" {
        # 2026-11-02 (engine 1.6.1; 使用者：你抱的時間長最後賣出也是賺啊，調出個毛啊): every rule again — decisions
        # the same, each cut point (a window's end, the cutoff) judged with the account and 0050 both sold that day.
        # After the 1.6.0 rerun still running (it could not be stopped), half the pool; rebuild161_b the other half
        Wait-While "等引擎 1.6.0 的選手池重跑結束（rebuild160_a、_b）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1 -Name rebuild160_[ab]" }) } 300
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rerun" @("-m", "quant_platform.research", "daily", "--name", "rerun_all_a", "--broker", "cathay")
    }
    "rebuild161_b" {
        Wait-While "等引擎 1.6.0 的選手池重跑結束（rebuild160_a、_b）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1 -Name rebuild160_[ab]" }) } 300
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rerun" @("-m", "quant_platform.research", "daily", "--name", "rerun_all_b", "--broker", "cathay")
    }
    "refitfix" {
        # 2026-11-08: the month's accounts opened on 11-02 before the models' refit to 9/30 (11-03 20:08): 518 differ from
        # the rebuild with no 13:50-table reason, 98 out of step from 11-04. The six models never refitted (regate221's
        # refit died of MemoryError), the accounts audited again and those still differing recorded from their start
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-refit" @("-m", "quant_platform.research", "rolling", "--step", "models", "--missing-only")
        Invoke-Step "2-audit" @("-m", "quant_platform.research", "forward-audit")
        Invoke-Step "3-restart" @("-m", "quant_platform.research", "forward", "--restart-unexplained", "--reason", "2026-11-08帳戶開在模型重訓到9/30之前，從10/1用重訓後的模型重新記錄")
        Invoke-Step "4-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
        Invoke-Step "5-audit" @("-m", "quant_platform.research", "forward-audit")
    }
    "refitfix2" {
        # 2026-11-08: refitfix's restart step stopped on its --reason (Start-Process joins the arguments, a space splits one)
        Wait-While "等 refitfix 結束" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline.ps1 -Name refitfix( |$)" }) } 60
        Invoke-Step "1-restart" @("-m", "quant_platform.research", "forward", "--restart-unexplained", "--reason", "2026-11-08帳戶開在模型重訓到9/30之前，從10/1用重訓後的模型重新記錄")
        Invoke-Step "2-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
        Invoke-Step "3-audit" @("-m", "quant_platform.research", "forward-audit")
    }
    "sizefix" {
        # 2026-11-17: (1) the dl-2.6.0 accounts the audit of 11-15 cannot explain: on 10-21~10-31 they were decided
        # with November's networks (the refit of 11-03 had replaced October's before the accounts were recorded
        # again on 11-08); recorded again from their start with the scores kept on 11-11. (2) The records of 11-16
        # and 11-17 that do not follow from the day before (sizes computed again, decisions.sizing) are marked.
        Invoke-Step "1-restart-rebase" @("-m", "quant_platform.research", "forward", "--restart-uses", "ml_deep2_monthly", "--restart-unexplained", "--reason", "2026-11-17深度2月訓10/21～10/31當時用11月的網路打分，從起算日用10月的網路重新記錄", "--rebase", "2026-11-17比重與減碼沒有照當時存，11/16、11/17的重播把11/10、11/11、11/16的股數算成別的（差1～5股）；之後照當時的存")
        Invoke-Step "2-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
        Invoke-Step "3-audit" @("-m", "quant_platform.research", "forward-audit")
    }
    "regate221b" {
        # 2026-11-04: regate221's dl-2.2.1 training died on CUDA out of memory (11-03 01:54) and the flow went on
        # without its model. Trained again once the list's regrading (rebuild161end) and regate221 are done, no other
        # research step runs, and the GPU has 8 GB free by the driver - then the same steps as regate221
        Wait-While "等 11 月名單重評（rebuild161end）與 regate221 結束" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1 -Name (rebuild161end|regate221)( |$)" }) } 300
        Wait-While "等其他研究步驟結束、顯示卡空出 8 GB（目前 $(Get-GpuFreeGB) GB）" {
            [bool](Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" | Where-Object {
                $_.CommandLine -match "quant_platform\.research" -and $_.CommandLine -notmatch "live-flow" }) -or (Get-GpuFreeGB) -lt 8 } 300
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-train" @("-m", "quant_platform.research", "model", "--model-version", "dl-2.2.1")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "deepregate", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "4-refit" @("-m", "quant_platform.research", "rolling", "--step", "models", "--missing-only")
        Invoke-Step "5-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "6-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "7-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "8-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "rebuild161end" {
        # after both halves: November's list graded again (its cutoff is the pool's end: the pool's runs are read,
        # rolling.pool_run), its forward accounts from 10-01, the board and the audits; then round fourteen of the
        # blend search on the whole pool (it refuses an incomplete one, daily.stale_results)
        Wait-While "等引擎 1.6.1 重跑選手池（rebuild161_a、_b）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1 -Name rebuild161_[ab]" }) } 300
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        # 2026-11-03: the models retrained to 9/30 here, before the list is graded (they were the rolling flow's step 2,
        # which would have run beside this one; rolling was stopped with scripts/stop-research.ps1)
        Invoke-Step "0-models" @("-m", "quant_platform.research", "rolling", "--step", "models")
        Invoke-Step "1-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "2-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--all-rules", "--workers", "2", "--broker", "cathay")
        Invoke-Step "3-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "4-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "5-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
        Invoke-Step "6-forward-audit" @("-m", "quant_platform.research", "forward-audit")
        Invoke-Step "7-blends" @("-m", "quant_platform.research", "daily", "--name", "blendreach14", "--broker", "cathay")
        Invoke-Step "8-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "9-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "10-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "11-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "12-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "rebuild160_a" {
        # 2026-10-28 (engine 1.6.0, switched on 10/31; as every engine change since 1.4.1): half of the pool's latest
        # results not on the current engine run again (by the rule's hash); rebuild160_b the other half side by side
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Wait-While "等分點訊號更新後的模型 K、L、M、O 重訓（branchrefit）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name branchrefit( |$)" }) } 300
        Invoke-Step "1-rerun" @("-m", "quant_platform.research", "daily", "--name", "rerun_all_a", "--broker", "cathay")
    }
    "rebuild160_b" {
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Wait-While "等分點訊號更新後的模型 K、L、M、O 重訓（branchrefit）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name branchrefit( |$)" }) } 300
        Invoke-Step "1-rerun" @("-m", "quant_platform.research", "daily", "--name", "rerun_all_b", "--broker", "cathay")
    }
    "rebuild160end" {
        # after both halves: the statistics, the board, the trade audit, the leak check and the forward audit
        Wait-While "等選手池重跑完（rebuild160_a、rebuild160_b）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "powershell.exe" -and $_.CommandLine -match "research-pipeline\.ps1" -and $_.CommandLine -match "-Name rebuild160_[ab]( |$)" }) } 600
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "2-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
        Invoke-Step "3-audit" @("-m", "quant_platform.research", "trade-audit", "--broker", "cathay")
        Invoke-Step "4-leakcheck" @("-m", "quant_platform.research", "leakcheck")
        Invoke-Step "5-forward-audit" @("-m", "quant_platform.research", "forward-audit")
    }
    "rebuild150" {
        # 2026-10-16 (the mechanism audit): engine 1.5.0 — capital reductions, idle cash reinvested on decision days,
        # refused orders retried alone, the stop-loss and the market filter every session, stock dividends credited on
        # distribution. Every rule not yet on 1.5.0 again, the statistics, the board, the trade audit, the leak check.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rerun-all" @("-m", "quant_platform.research", "daily", "--name", "rerun_all", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
        Invoke-Step "4-audit" @("-m", "quant_platform.research", "trade-audit", "--broker", "cathay")
        Invoke-Step "5-leakcheck" @("-m", "quant_platform.research", "leakcheck")
    }
    "rebuild143" {
        # 2026-10-16: engine 1.4.3 (a trend holding out of the zone and below its average is sold that session, the
        # rule's decision days or not). After tonight's other pipelines: every rule not yet on 1.4.3 again, the
        # statistics, the board, the trade audit and the leak check.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rerun-all" @("-m", "quant_platform.research", "daily", "--name", "rerun_all", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
        Invoke-Step "4-audit" @("-m", "quant_platform.research", "trade-audit", "--broker", "cathay")
        Invoke-Step "5-leakcheck" @("-m", "quant_platform.research", "leakcheck")
    }
    "deep1" {
        # 2026-10-16 (使用者：deep learning 的項目有沒有研究？): the recurrent network over each stock's last 40 sessions,
        # then — only past its registered gate against gbm-2.0.0 — its two rules and every set with it, the statistics.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-train" @("-m", "quant_platform.research", "model", "--model-version", "dl-1.0.0")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "deep", "--broker", "cathay")
        Invoke-Step "3-scan" @("-m", "quant_platform.research", "scan", "--broker", "cathay", "--workers", "4", "--finalists", "80", "--pool", "5000", "--signals-min", "1", "--signals-max", "3", "--require", "ml_deep")
        Invoke-Step "4-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "robot41" {
        # 2026-10-16: the robot 4.1 — the free agent trained in the owner's account — then its rule and the statistics.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-train" @("-m", "quant_platform.research", "free-rl41", "--broker", "cathay")
        Invoke-Step "2-rule" @("-m", "quant_platform.research", "daily", "--name", "robot41", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "reductions" {
        # 2026-10-16 (audit): both exchanges' capital reductions, each TWSE one's details (about 400 requests).
        Invoke-Step "1-fetch" @("-m", "quant_platform.research.history", "reductions")
    }
    "robot31" {
        # 2026-10-16 (the audit: 3.0's blocks were chosen on years it was tested on): the robot 3.1 — each test year's
        # slot factors chosen from what was known before the year — then its rule and its yardstick, the statistics.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-train" @("-m", "quant_platform.research", "block-rl31")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "robot31", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "rebuild141" {
        # 2026-10-14 夜（使用者：到底還有哪些東西是用舊的方式？）: every trained model again on the corrected data —
        # the seven score models, the learned exit, the technical robots 1.0 and 1.1 and the robot 2.1 — then every rule
        # in the registry on engine 1.4.1, the statistics, the board, the trade audit and the leak check.
        foreach ($version in @("gbm-1.0.0", "gbm-1.1.0", "gbm-1.2.0", "gbm-1.3.0", "gbm-1.4.0", "gbm-2.0.0", "gbm-2.1.0")) {
            Invoke-Step "1-model-$version" @("-m", "quant_platform.research", "model", "--model-version", $version)
        }
        Invoke-Step "2-exits" @("-m", "quant_platform.research", "exits")
        Invoke-Step "3-tech-rl-10" @("-m", "quant_platform.research", "tech-rl", "--tech-version", "tech-rl-1.0.0")
        Invoke-Step "4-tech-rl-11" @("-m", "quant_platform.research", "tech-rl", "--tech-version", "tech-rl-1.1.0")
        Invoke-Step "5-robot21" @("-m", "quant_platform.research", "factor-rl21")
        Invoke-Step "6-rerun-all" @("-m", "quant_platform.research", "daily", "--name", "rerun_all", "--broker", "cathay")
        Invoke-Step "7-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "8-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
        Invoke-Step "9-audit" @("-m", "quant_platform.research", "trade-audit", "--broker", "cathay")
        Invoke-Step "10-leakcheck" @("-m", "quant_platform.research", "leakcheck")
    }
    "robot21" {
        # 2026-10-14: the robot 2.1 over every factor and model score, its rule and yardstick, the statistics.
        Invoke-Step "1-train" @("-m", "quant_platform.research", "factor-rl21")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "robot21", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "alerts" { Invoke-Step "alerts" @("-m", "quant_platform.research.history", "alerts") }
    "factors-recent" { Invoke-Step "factors-recent" @("-m", "quant_platform.research", "factors", "--recent") }
    "archive" { Invoke-Step "archive" @("scripts/archive_legacy_tables.py") }
    "seed" {
        # The owner's account: NT$300,000 to start, then NT$10,000 on the 5th of every month (2026-10-04).
        $flow = @("--broker", "cathay", "--initial", "300000", "--monthly", "10000")
        Invoke-Step "1-screen" (@("-m", "quant_platform.research", "stocks", "--period", "development", "--name", "all", "--screen") + $flow)
        Invoke-Step "2-windows" (@("-m", "quant_platform.research", "stocks", "--period", "development", "--name", "all", "--top", "40") + $flow)
        Invoke-Step "3-validation" (@("-m", "quant_platform.research", "stocks", "--period", "validation", "--name", "all", "--passed") + $flow)
        Invoke-Step "4-final" (@("-m", "quant_platform.research", "stocks", "--period", "holdout", "--name", "qualified") + $flow)
    }
    "factors" { Invoke-Step "factors" @("-m", "quant_platform.research", "factors") }
    "finmind" { Invoke-Step "finmind" @("-m", "quant_platform.research.history", "finmind") }
    "finmind-paid" {
        # 2026-10-21 (使用者：FinMind Sponsor 你要做什麼分析; 路線圖 S9-W22): once the token shows a paid plan (the
        # worker checks every evening), the paid tables with each stock's whole history (listed, TPEx and delisted);
        # the holder brackets into one table with the depository's weekly files; the holder factors' strength from
        # 2015-06 (only them, over the latest full report). The rules come after, from what is strong.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-holders" @("-m", "quant_platform.research.history", "finmind", "--codes", "all", "--datasets", "TaiwanStockHoldingSharesPer")
        Invoke-Step "2-build" @("-m", "quant_platform.research.history", "holders")
        Invoke-Step "3-strength" @("-m", "quant_platform.research", "factors", "--recent", "--only", "big_holder_pct,big_holder_up_4w,holders_down_4w,retail_down_4w")
        Invoke-Step "4-download" @("-m", "quant_platform.research.history", "finmind", "--codes", "all", "--datasets", "paid")
        Invoke-Step "5-lists" @("-m", "quant_platform.research.history", "finmind", "--codes", "paid-lists")
        Invoke-Step "6-tables" @("-m", "quant_platform.research.history", "paid")
        Invoke-Step "7-strength" @("-m", "quant_platform.research", "factors", "--recent", "--only", "margin_safe,margin_in_profit,low_pledge_loan_20,block_premium_20,block_volume_20,broker_concentration_5")
    }
    "finmind-paid-rest" {
        # 2026-10-21 00:0x: finmind-paid's fourth and fifth steps again, at 2,900 an hour (it and finmind-paid-b had each
        # waited a full hour on the limit; the wait is now until FinMind's next hour)
        Invoke-Step "1-download" @("-m", "quant_platform.research.history", "finmind", "--codes", "all", "--datasets", "paid", "--per-hour", "2900")
        Invoke-Step "2-lists" @("-m", "quant_platform.research.history", "finmind", "--codes", "paid-lists")
    }
    "finmind-paid-b" {
        # 2026-10-21: a request takes about 2 seconds (a stock's whole history), so one downloader makes about 1,400
        # an hour of the plan's 6,000: the factors' tables fetched alongside the holder brackets (finmind-paid)
        Invoke-Step "1-download" @("-m", "quant_platform.research.history", "finmind", "--codes", "all", "--datasets", "TaiwanStockMarginMaintenance,TaiwanStockBlockTrade,TaiwanStockBrokerDailyConcentration", "--per-hour", "2900")
    }
    "finmind-paid-c" {
        # 2026-10-21: the unrestricted loans, and the exchange's limits and adjusted prices to check the engine against
        Invoke-Step "1-download" @("-m", "quant_platform.research.history", "finmind", "--codes", "all", "--datasets", "TaiwanStockLoanCollateralBalance,TaiwanStockPriceLimit,TaiwanStockPriceAdj")
    }
    "finmind-paid-c2" {
        # 2026-10-21: once finmind-paid-b is done, the adjusted prices (the last of the paid tables) alongside
        # finmind-paid's own fourth step (the loans and the limits), the two within the plan's 6,000 an hour
        Wait-While "等 finmind-paid-b 下載完（每小時上限）" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match "TaiwanStockMarginMaintenance,TaiwanStockBlockTrade" }) } 120
        Invoke-Step "1-download" @("-m", "quant_platform.research.history", "finmind", "--codes", "all", "--datasets", "TaiwanStockPriceAdj", "--per-hour", "2900")
    }
    "paid-factors" {
        # 2026-10-21: once no FinMind download runs, the paid tables into history/paid and the six factors' strength
        Wait-While "等 FinMind 付費資料下載完" { [bool](Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match "quant_platform\.research\.history finmind" }) } 120
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-lists" @("-m", "quant_platform.research.history", "finmind", "--codes", "paid-lists")
        Invoke-Step "2-tables" @("-m", "quant_platform.research.history", "paid")
        Invoke-Step "3-strength" @("-m", "quant_platform.research", "factors", "--recent", "--only", "margin_safe,margin_in_profit,low_pledge_loan_20,block_premium_20,block_volume_20,broker_concentration_5")
    }
    "limitscheck" {
        # 2026-10-21 (使用者 2026-10-14：確實照當時的台股規則): once the paid downloads are done, the engine's limit-up and
        # limit-down prices and locks against the exchange's (FinMind TaiwanStockPriceLimit) from 2015-06
        $paidRecord = Join-Path $records "paid-factors.json"
        Wait-While "等 FinMind 付費資料下載與分析（paid-factors）" { $state = if (Test-Path $paidRecord) { Get-Content $paidRecord -Raw -Encoding UTF8 | ConvertFrom-Json } else { $null }; -not $state -or $state.status -eq "running" } 120
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-check" @("-m", "quant_platform.research", "limits-check")
    }
    "intraday" {
        # 2026-10-21 (使用者 2026-10-16：盤中買會不會比較有效; research_method §7「盤中成交時機」): once the paid downloads
        # are done (the plan's hourly requests are theirs until then), the strongest rules' decisions and the next
        # session's minute bars (about 4,000 requests).
        $paidRecord = Join-Path $records "paid-factors.json"
        Wait-While "等 FinMind 付費資料下載與分析（paid-factors）" { $state = if (Test-Path $paidRecord) { Get-Content $paidRecord -Raw -Encoding UTF8 | ConvertFrom-Json } else { $null }; -not $state -or $state.status -eq "running" } 120
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-study" @("-m", "quant_platform.research", "intraday")
    }
    "knowledge" {
        # 2026-10-22 (使用者：失敗紀錄都要記起來，作為知識庫; 向量資料庫可用 BGE-M3、Qdrant): the knowledge base rebuilt
        # and its new or changed entries encoded as BGE-M3 vectors into the embedded Qdrant, on the CPU (the scheduler
        # starts it hourly at :45 when a record changed)
        Invoke-Step "1-index" @("-m", "quant_platform.research", "knowledge", "--index", "--device", "cpu")
    }
    "forwardfix" {
        # 2026-10-25 (使用者：最強的策略 9/7 到 10/5 都沒交易，怪怪的；所有策略確定合理嗎): the forward accounts had loaded
        # prices from 2024 only, so cost-aware switching never swapped; every live account recorded again from its start
        # with the backtest's years (old records and decisions archived), then the board, the full decision check and
        # the monthly list's forward refreshed from the new records
        Invoke-Step "1-restart" @("-m", "quant_platform.research", "forward", "--restart-live", "--reason", "2026-10-25修正：前向只載入2024年起的股價，看成本才換股找不到2015到2020的資料而從不換股；改成和回測一樣從2013年載入，全部帳戶封存後從起算日重新記錄")
        Invoke-Step "2-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
        Invoke-Step "3-audit" @("-m", "quant_platform.research", "forward-audit")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
    }
    "forwardrepair" {
        # 2026-10-22 (194 forward accounts out of step after the 10-21 23:31 refit race): those accounts archived and
        # recorded again from their start (stock_forward.restart_accounts; the old records kept in log-archive.jsonl),
        # then the board
        Invoke-Step "1-restart" @("-m", "quant_platform.research", "forward", "--restart-broken", "--reason", "2026-10-22修復：10/21晚上模型重訓重來時，另一個研究流程把舊的決定寫回去，紀錄與決定不一致；封存後從起算日重新記錄")
        Invoke-Step "2-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "veto6" {
        # 2026-10-22 (research_method §7「否決第六版」): holders and earnings together on 8; the lending vetoes on 20 each
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "veto6", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "veto5" {
        # 2026-10-22 (research_method §7「否決第五版」): the price and earnings vetoes on the 20 richest deep-learning rules,
        # after the blend vetoes (at most two simulation batches at once)
        Wait-While "等組合否決（vetoblends）跑完" {
            Get-CimInstance Win32_Process -Filter "Name = 'powershell.exe'" | Where-Object { $_.CommandLine -like "*-Name vetoblends_*" } } 120
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "veto5", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "veto4" {
        # 2026-10-22 (research_method §7「否決第三版」的下一版): the holders' veto on the other 29 passing deep-learning
        # top-20 rules; the statistics, the month's list (only the new rules), its forward test, accounts and board
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "veto4", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "vetoblends_a" {
        # 2026-10-22 (research_method §7「否決第三版」的組合): half of the passing blends with their sleeves' holders'-veto
        # versions (same shares); waits for veto3 (its versions are the twins)
        Wait-While "等否決第三版（veto3_b）跑完" {
            Get-CimInstance Win32_Process -Filter "Name = 'powershell.exe'" | Where-Object { $_.CommandLine -like "*-Name veto3_b*" } } 120
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "vetoblends_a", "--broker", "cathay")
    }
    "vetoblends_b" {
        Wait-While "等否決第三版（veto3_b）跑完" {
            Get-CimInstance Win32_Process -Filter "Name = 'powershell.exe'" | Where-Object { $_.CommandLine -like "*-Name veto3_b*" } } 120
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "vetoblends_b", "--broker", "cathay")
        Wait-While "等另一半（vetoblends_a）跑完" {
            Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" | Where-Object { $_.CommandLine -like "*--name vetoblends_a*" } }
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "veto3_a" {
        # 2026-10-22 (research_method §7「否決第三版」): half of the holders' veto on the 120 richest passing top-20 single
        # rules and of both vetoes together on 23
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "veto3_a", "--broker", "cathay")
    }
    "veto3_b" {
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "veto3_b", "--broker", "cathay")
        # the other half first: the statistics and the month's list see both
        Wait-While "等另一半（veto3_a）跑完" {
            Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" | Where-Object { $_.CommandLine -like "*--name veto3_a*" } }
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "veto2" {
        # 2026-10-22 (research_method §7「否決第二版」, written before the run): the margin veto (m1) on the ten richest
        # passing single rules without a veto and the holders' veto (h2) on three; the statistics, the month's list
        # (only the new rules), its forward test, the forward accounts and the board
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "veto2", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "engine160" {
        # 2026-10-22 (engine 1.6.0, roadmap S9-W23): the overrides (the exchange's limits where the engine's reckoning
        # differs), then the limits check with them for this process only — the switch itself goes on 10-31
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-overrides" @("-m", "quant_platform.research", "limits-overrides")
        Invoke-Step "2-check" @("-m", "quant_platform.research", "limits-check", "--official")
    }
    "govbank" {
        # 2026-10-22 (research_method §7「八大行庫」, written before the run): the government banks' table from the day
        # files, the two stock factors' strength (short history) and the market-wide net buying as a market signal
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-table" @("-m", "quant_platform.research.history", "paid", "--datasets", "TaiwanStockGovernmentBankBuySell")
        Invoke-Step "2-strength" @("-m", "quant_platform.research", "factors", "--recent", "--only", "govbank_net_20,govbank_dip_buy_20")
        Invoke-Step "3-market" @("-m", "quant_platform.research", "market-signals")
    }
    "opentight" {
        # 2026-10-22 (開盤賣做不做得到): the frontier's rules that sell at the open (#6490, #6759, #6695) with costs doubled
        # and the opening-auction fill capped at 0.2% of the day instead of 0.5% (a diagnostic, not a trial)
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-check" @("-m", "quant_platform.research", "robustness", "--broker", "cathay", "--trials", "6490,6759,6695")
    }
    "openfeas" {
        # 2026-10-22 (開盤賣做不做得到): the sampled sells' opening auction against the first odd-lot match and the
        # auction's depth (research/intraday.py feasibility; the stored minute bars, no download)
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-check" @("-m", "quant_platform.research", "open-feasibility")
    }
    "fmdaily_a" {
        # 2026-10-22 (使用者：還有什麼要加入分析的; FinMind Sponsor until 11-21): the government banks' days (one request
        # a session), then half of the branches' stock-days (history/finmind_daily.py), 2,700 requests an hour
        Invoke-Step "1-govbank" @("-m", "quant_platform.research.history", "finmind-daily", "--kind", "govbank", "--per-hour", "2700")
        Invoke-Step "2-branches" @("-m", "quant_platform.research.history", "finmind-daily", "--kind", "branches", "--part", "0/2", "--per-hour", "2700")
    }
    "fmdaily_b" {
        # the other half of the branches' stock-days, alongside (together with fmdaily_a under the plan's 6,000 an hour)
        Invoke-Step "1-branches" @("-m", "quant_platform.research.history", "finmind-daily", "--kind", "branches", "--part", "1/2", "--per-hour", "2700")
    }
    "bigscan3" {
        # 2026-10-22 (research_method §7「大規模串流搜尋第三輪：新資訊」): the 50 signals passing round one most often and
        # the five new ones (fewer holders, small holders leaving, margin maintenance, models I and J), sets of 3 and 4
        # holding at least one new signal; then the statistics, the month's list, its forward test, accounts and board
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        $first = Join-Path $root "instance/research/scans/scan-large-1.0.0-20261020-105730"
        Invoke-Step "1-scan" @("-m", "quant_platform.research", "scan-large", "--broker", "cathay", "--signals-min", "3", "--signals-max", "4", "--universes", "all", "--signals-top", "50", "--signals-from", $first, "--require-any", "holders_down_4w,retail_down_4w,margin_safe,ml_gbm_i,ml_gbm_j", "--finalists", "80")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "splitblends_a" {
        # 2026-10-22 (research_method §7): half of the passing blends with their sleeves' split versions
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "splitblends_a", "--broker", "cathay")
    }
    "splitblends_b" {
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "splitblends_b", "--broker", "cathay")
        Wait-While "等另一半（splitblends_a）跑完" {
            Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" | Where-Object { $_.CommandLine -like "*--name splitblends_a*" } }
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "splitblends" {
        # 2026-10-22 (research_method §7): every passing blend with its sleeves' split versions (same shares);
        # the statistics, the month's list, its forward test, accounts and board.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "splitblends", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "splitblend" {
        # 2026-10-22 (research_method §7): the frontier's blends with their sleeves' split versions; the
        # statistics, the month's list, its forward test, accounts and board.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "splitblend", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "split_a" {
        # 2026-10-22 (research_method §7「開盤賣、收盤買」): half of every passing single rule without a split version
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "split_a", "--broker", "cathay")
    }
    "split_b" {
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "split_b", "--broker", "cathay")
        # the other half first: the statistics and the month's list see both
        Wait-While "等另一半（split_a）跑完" {
            Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" | Where-Object { $_.CommandLine -like "*--name split_a*" } }
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "split" {
        # 2026-10-22 (盤中成交時機研究; research_method §7): the strongest single rules selling at the next open and
        # buying at the next close; the statistics, the month's list, its forward test, accounts and board.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "split", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "jdeep" {
        # 2026-10-22 (research_method §7): model J with the deep model in the four strongest deep rules' frames;
        # the statistics, the month's list, its forward test, accounts and board.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "jdeep", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "modelj" {
        # 2026-10-22 (FinMind 付費資料; research_method §7): model J (gbm-2.6.0: model I with the paid tables'
        # factors), walk-forward; its rules only past its gate against gbm-2.5.0; the month's list, forward test
        # and accounts; the new model refitted to the month's cutoff with its accounts recorded again; the board.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-model" @("-m", "quant_platform.research", "model", "--model-version", "gbm-2.6.0")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "modelj", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "4-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "5-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "6-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "7-models" @("-m", "quant_platform.research", "rolling", "--step", "models", "--missing-only", "--refit-accounts")
        Invoke-Step "8-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "9-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "deep27" {
        # 2026-10-22 (集保因子第五版; research_method §7): dl-2.7.0 (dl-2.1.0 with model I's features), the
        # development years first, the rest only past its gate against dl-2.1.0; its rules in the four strongest
        # deep rules' frames; the statistics; the month's list, forward test and accounts; the new model refitted
        # to the month's cutoff with its accounts recorded again; the board.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-train" @("-m", "quant_platform.research", "model", "--model-version", "dl-2.7.0")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "deep27", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "4-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "5-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "6-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "7-models" @("-m", "quant_platform.research", "rolling", "--step", "models", "--missing-only", "--refit-accounts")
        Invoke-Step "8-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "9-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "monthfill" {
        # 2026-10-22: a model made mid-month (its rules already have forward accounts from the cutoff) refitted to the
        # month's cutoff — only the models without it — and its accounts recorded again from their start
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-models" @("-m", "quant_platform.research", "rolling", "--step", "models", "--missing-only", "--refit-accounts")
        Invoke-Step "2-forward" @("-m", "quant_platform.research", "forward")
    }
    "modeli" {
        # 2026-10-22 (集保因子第四版; research_method §7): model I (gbm-2.5.0: model H with the holder brackets),
        # walk-forward; its rules only past its gate against gbm-2.3.0; the statistics; the month's list (only the new
        # rules), its forward test, the accounts and the board.
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-model" @("-m", "quant_platform.research", "model", "--model-version", "gbm-2.5.0")
        Invoke-Step "2-rules" @("-m", "quant_platform.research", "daily", "--name", "modeli", "--broker", "cathay")
        Invoke-Step "3-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "4-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "5-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "6-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "7-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "liveflow" {
        # 2026-10-22 (使用者 2026-10-20：我也要這個——盤中資金流向): the worker starts it at 08:57 on trading days; the
        # whole market's snapshot every 15 seconds until 13:30 (research/live_flow.py; the page /live)
        Invoke-Step "1-session" @("-m", "quant_platform.research", "live-flow")
    }
    "holders3" {
        # 2026-10-22 (research_method §7「集保因子第三版」): the four strongest deep rules, no new buys of the fifth whose
        # chips disperse most; the statistics, the month's list (only the new rules), its forward test, accounts, board
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "holders3", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "holders2" {
        # 2026-10-22 (research_method §7「集保因子第二版」): the four strongest deep rules' frames with the holder factors;
        # the statistics, the month's list (only the new rules), its forward test, the forward accounts and the board
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "holders2", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
    "newdata-now" {
        # 2026-10-21: the holder factors' strength came first (two strong) — their rules now; newdata later adds the paid
        # factors' (the rules run here are reused there)
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "newdata", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
    }
    "newdata" {
        # 2026-10-21 (使用者付了 FinMind Sponsor：請繼續研究; research_method §7「FinMind 付費資料的因子與策略」): once the
        # paid factors' strength is in (the paid-factors pipeline done), the strong new factors' rules
        # (daily.new_data_batch), the statistics, the month's list (only the new rules), its forward test, the forward
        # accounts and the board.
        $paidRecord = Join-Path $records "paid-factors.json"
        Wait-While "等付費資料的因子強弱分析（paid-factors）" { $state = if (Test-Path $paidRecord) { Get-Content $paidRecord -Raw -Encoding UTF8 | ConvertFrom-Json } else { $null }; -not $state -or $state.status -eq "running" } 120
        Wait-While "13:30～14:40 盤後單時段，研究程式避開" { (Get-Date).TimeOfDay -ge [TimeSpan]"13:30" -and (Get-Date).TimeOfDay -lt [TimeSpan]"14:40" } 300
        Invoke-Step "1-rules" @("-m", "quant_platform.research", "daily", "--name", "newdata", "--broker", "cathay")
        Invoke-Step "2-stats" @("-m", "quant_platform.research", "stats", "--family", "daily")
        Invoke-Step "3-select" @("-m", "quant_platform.research", "rolling", "--step", "select", "--only-new", "--workers", "2", "--broker", "cathay")
        Invoke-Step "4-holdout" @("-m", "quant_platform.research", "rolling", "--step", "holdout", "--broker", "cathay")
        Invoke-Step "5-forward" @("-m", "quant_platform.research", "forward")
        Invoke-Step "6-board" @("-m", "quant_platform.research", "forward-board", "--broker", "cathay")
    }
}
Complete-Pipeline
