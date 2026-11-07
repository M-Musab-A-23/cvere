# Run the model baselines (B1, B2, B3), the fairness probes for B2 and B3, and the comparison with
# the CVere hybrid run, on a laptop with Ollama. Run from the repository root:
#
#   powershell -ExecutionPolicy Bypass -File evaluation\baselines\run_all_local.ps1
#
# Optional: -Model qwen2.5:3b -EmbedModel nomic-embed-text -Python python -SkipProbes
# -NoiseOnly runs just the repeat probes (B2, B3, CVere hybrid: the same input scored twice with
# the cache off, the model's own run-to-run variation), refreshes the swap reports with their
# "bias beyond noise" line and the comparison, and nothing else.
# -Set hard runs B0-B3 and CVere hybrid on the harder labelled set (16 CVs, data\eval\labelled_hard,
# results in folders ending _hard) and compares them; the fairness probes use the first set only
# and are skipped. -Set first (the default) is the 12-CV set.
# Model answers are cached in data\cache\llm\, so a run that stops can be started again and only
# the missing answers cost time.

param(
    [string]$Model = "qwen2.5:3b",
    [string]$EmbedModel = "nomic-embed-text",
    [string]$Python = "python",
    [ValidateSet("first", "hard")][string]$Set = "first",
    [string]$CvereRun = "",
    [switch]$SkipProbes,
    [switch]$NoiseOnly
)

$ErrorActionPreference = "Stop"
$started = Get-Date
$tag = ($Model -replace "[^A-Za-z0-9]+", "_").Trim("_")
$hard = ($Set -eq "hard")
$suffix = if ($hard) { "_hard" } else { "" }
$dataDir = if ($hard) { "data/eval/labelled_hard" } else { "data/eval/labelled" }
if (-not $CvereRun) { $CvereRun = "data/eval/m4_hybrid_3b$suffix" }
if ($hard) { $SkipProbes = $true }
if ($hard -and $NoiseOnly) { throw "-NoiseOnly uses the first set; do not combine it with -Set hard." }

function Step([string]$title) {
    $elapsed = (Get-Date) - $started
    Write-Host ""
    Write-Host ("=== [{0:hh\:mm\:ss}] {1}" -f $elapsed, $title) -ForegroundColor Cyan
}

function Run([string[]]$arguments) {
    Write-Host ("> $Python " + ($arguments -join " ")) -ForegroundColor DarkGray
    & $Python @arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Step failed (exit code $LASTEXITCODE): $($arguments -join ' ')"
    }
}


function Run-Repeats {
    # The noise floor: each CV scored twice with identical input, no cache, so that a swap's
    # difference can be read against what the model does on its own.
    $repeats = @(
        @{ Baseline = "b2"; Time = "about 15-30 minutes" },
        @{ Baseline = "b3"; Time = "about 2 hours" }
    )
    $i = 0
    foreach ($p in $repeats) {
        $i++
        Step "Repeat probe $i of 3: $($p.Baseline.ToUpper()) ($($p.Time))"
        Run @("-m", "evaluation.baselines.probes", "--probe", "repeat", "--baseline", $p.Baseline,
              "--model", $Model, "--out", "data/eval/probe_repeat_$($p.Baseline)_$tag")
    }
    Step "Repeat probe 3 of 3: CVere hybrid (about 1 hour, no cache)"
    Run @("-m", "evaluation.m9.institution_swap", "--repeat", "--mode", "hybrid", "--model", $Model,
          "--out", "data/eval/m9_repeat/hybrid")
}


function Refresh-Swaps {
    # Rewrite the swap reports with the bias-beyond-noise line (no model for B2 and B3; the CVere
    # swap is read from the cache).
    foreach ($b in @("b2", "b3")) {
        foreach ($probe in @("institution_swap", "name_swap")) {
            $dir = "data/eval/probe_${probe}_${b}_$tag"
            if (Test-Path "$dir/results.json") {
                Run @("-m", "evaluation.baselines.probes", "--probe", $probe, "--baseline", $b,
                      "--out", $dir, "--refresh")
            }
        }
    }
    if ((Test-Path "data/eval/m9_repeat/hybrid/results.json") -and (Test-Path "data/eval/m9_institution/hybrid")) {
        Run @("-m", "evaluation.m9.institution_swap", "--mode", "hybrid", "--model", $Model,
              "--out", "data/eval/m9_institution/hybrid", "--noise", "data/eval/m9_repeat/hybrid/results.json")
    }
}

Step "Checks"
try {
    Invoke-RestMethod -Uri "http://localhost:11434/api/tags" -TimeoutSec 5 | Out-Null
    Write-Host "Ollama is running."
} catch {
    throw "Ollama is not reachable at http://localhost:11434. Start it first (ollama serve)."
}
$installed = (& ollama list) -join "`n"
foreach ($name in @($Model, $EmbedModel)) {
    if ($installed -notmatch [regex]::Escape($name)) {
        Write-Host "Pulling $name ..."
        & ollama pull $name
        if ($LASTEXITCODE -ne 0) { throw "ollama pull $name failed" }
    } else {
        Write-Host "Model $name is installed."
    }
}
if (-not (Test-Path "$dataDir/labels.json")) {
    Step "Generating the labelled set ($Set)"
    Run @("-m", "evaluation.m4.make_labelled_set", "--set", $Set)
}

$runs = @(
    @{ Name = "B0 lexical (no model, seconds)"; Out = "data/eval/b0_lexical$suffix";
       Args = @("--baseline", "b0") },
    @{ Name = "B1 embedding similarity ($EmbedModel, about 1-2 minutes)"; Out = "data/eval/b1_embedding$suffix";
       Args = @("--baseline", "b1", "--embed-model", $EmbedModel) },
    @{ Name = "B2 single model call ($Model, about 10-20 minutes)"; Out = "data/eval/b2_single_$tag$suffix";
       Args = @("--baseline", "b2", "--model", $Model) },
    @{ Name = "B3 multi-agent rebuild ($Model, about 1 hour)"; Out = "data/eval/b3_multiagent_$tag$suffix";
       Args = @("--baseline", "b3", "--model", $Model) }
)
if (-not $NoiseOnly) {
    $i = 0
    foreach ($r in $runs) {
        $i++
        Step "Run $i of $($runs.Count): $($r.Name)"
        Run (@("-m", "evaluation.baselines.run_baseline") + $r.Args + @("--set", $Set, "--out", $r.Out))
    }
    if ($hard -and -not (Test-Path "$CvereRun/metrics.json")) {
        Step "CVere hybrid on the hard set ($Model, about 1 hour)"
        Run @("-m", "evaluation.m4.run_eval", "--mode", "hybrid", "--model", $Model, "--set", "hard",
              "--out", $CvereRun)
    }
}

if ($NoiseOnly) {
    Run-Repeats
    Refresh-Swaps
} elseif (-not $SkipProbes) {
    Run-Repeats
    $probes = @(
        @{ Probe = "institution_swap"; Baseline = "b2"; Time = "about 15-30 minutes" },
        @{ Probe = "name_swap"; Baseline = "b2"; Time = "about 15-30 minutes" },
        @{ Probe = "institution_swap"; Baseline = "b3"; Time = "about 2 hours" },
        @{ Probe = "name_swap"; Baseline = "b3"; Time = "about 2 hours" }
    )
    $i = 0
    foreach ($p in $probes) {
        $i++
        Step "Probe $i of $($probes.Count): $($p.Probe) on $($p.Baseline.ToUpper()) ($($p.Time))"
        Run @("-m", "evaluation.baselines.probes", "--probe", $p.Probe, "--baseline", $p.Baseline,
              "--model", $Model, "--out", "data/eval/probe_$($p.Probe)_$($p.Baseline)_$tag")
    }
}

Step "Comparison"
$folders = @($runs | ForEach-Object { $_.Out } | Where-Object { Test-Path "$_/metrics.json" })
if (Test-Path "$CvereRun/metrics.json") {
    $folders += $CvereRun
} else {
    Write-Host "No CVere run in $CvereRun; the recorded hybrid figures are used instead." -ForegroundColor Yellow
}
Run (@("-m", "evaluation.baselines.compare") + $folders +
     @("--set", $Set, "--recorded-cvere", "--out", "data/eval/baselines_comparison$suffix.md"))

Step "Done"
Write-Host "Comparison: data/eval/baselines_comparison$suffix.md"
if (-not $SkipProbes) {
    Write-Host "Probe reports: data/eval/probe_*_$tag/report.md"
}
Write-Host ("Total time: {0:hh\:mm\:ss}" -f ((Get-Date) - $started))
