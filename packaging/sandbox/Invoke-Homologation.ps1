# Host side of the clean-Windows homologation. Stages ONLY the installer, the in-sandbox script and a
# synthetic R-code sample (never referencias/), starts a Windows Sandbox with no network through the
# `wsb` CLI, runs homologate.ps1 inside it as the sandbox user, waits for homologation.json and
# validates it. The VM is ALWAYS stopped in a finally block. Exit code 0 only when the validated
# report says pass.
[CmdletBinding()]
param(
    [string]$Installer = "",
    [string]$Python = "python",
    [int]$LogonTimeoutSeconds = 240,
    [int]$ScriptTimeoutSeconds = 600
)

$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
if (-not $Installer) { $Installer = Join-Path $Root "installer-output\progress-r-inspector-setup.exe" }
$Packaging = Join-Path $Root "packaging"
$SandboxScript = "C:\Users\WDAGUtilityAccount\Desktop\hom-in\homologate.ps1"

$wsb = Get-Command "wsb.exe" -ErrorAction SilentlyContinue
if (-not $wsb) { throw "wsb.exe (Windows Sandbox CLI) not found; enable Windows Sandbox on Windows 11 24H2 or later" }
if (-not (Test-Path -LiteralPath $Installer -PathType Leaf)) {
    throw "Installer not found: $Installer (run packaging\build_release.ps1 first)"
}

# Run wsb with a hard timeout; returns @{ ExitCode; Output } and never hangs the host.
function Invoke-Wsb([string]$Arguments, [int]$TimeoutSeconds, [string]$Capture) {
    $out = "$Capture.out"; $err = "$Capture.err"
    $process = Start-Process -FilePath $wsb.Source -ArgumentList $Arguments -PassThru -WindowStyle Hidden `
        -RedirectStandardOutput $out -RedirectStandardError $err
    $null = $process.Handle
    if (-not $process.WaitForExit($TimeoutSeconds * 1000)) {
        & taskkill.exe /PID $process.Id /T /F 2>&1 | Out-Null
        return @{ ExitCode = -1; Output = "timeout after $TimeoutSeconds s: wsb $Arguments" }
    }
    $text = ((Get-Content -LiteralPath $out -Raw -ErrorAction SilentlyContinue), (Get-Content -LiteralPath $err -Raw -ErrorAction SilentlyContinue)) -join "`n"
    return @{ ExitCode = $process.ExitCode; Output = $text }
}

# Synthetic R-code sample: NUL, 'PROC Sample 1,,', NUL. Written here, not copied from the corpus.
$sampleBytes = [byte[]](0x00, 0x50, 0x52, 0x4F, 0x43, 0x20, 0x53, 0x61, 0x6D, 0x70, 0x6C, 0x65, 0x20, 0x31, 0x2C, 0x2C, 0x00)

$run = Join-Path $env:TEMP ("progress-r-homologation-" + (Get-Date -Format "yyyyMMdd-HHmmss"))
$inputDirectory = Join-Path $run "input"
$resultDirectory = Join-Path $run "result"
$wsbFile = Join-Path $run "homologation.wsb"
New-Item -ItemType Directory -Path $inputDirectory, $resultDirectory | Out-Null

Copy-Item -LiteralPath $Installer -Destination (Join-Path $inputDirectory "progress-r-inspector-setup.exe")
Copy-Item -LiteralPath (Join-Path $PSScriptRoot "homologate.ps1") -Destination (Join-Path $inputDirectory "homologate.ps1")
[System.IO.File]::WriteAllBytes((Join-Path $inputDirectory "sample.r"), $sampleBytes)
$installerSha256 = (Get-FileHash -LiteralPath $Installer -Algorithm SHA256).Hash.ToLowerInvariant()

& $Python (Join-Path $Packaging "sandbox_config.py") --input-dir $inputDirectory --result-dir $resultDirectory --output $wsbFile --no-logon-command
if ($LASTEXITCODE -ne 0) { throw "Sandbox configuration failed with exit code $LASTEXITCODE" }
$configuration = Get-Content -LiteralPath $wsbFile -Raw

Write-Output "Installer sha256: $installerSha256"
Write-Output "Run directory:    $run"

$sandboxId = $null
$connect = $null
$code = 1
try {
    $start = Invoke-Wsb ("start --raw --config `"" + ($configuration -replace '"', '\"') + "`"") 120 (Join-Path $run "wsb-start")
    if ($start.ExitCode -ne 0) { throw "wsb start failed: $($start.Output.Trim())" }
    $sandboxId = ($start.Output | ConvertFrom-Json).Id
    if (-not $sandboxId) { throw "wsb start returned no sandbox id: $($start.Output.Trim())" }
    Write-Output "Sandbox started (network disabled): $sandboxId"

    # `exec -r ExistingLogin` needs an interactive sandbox session, which `connect` creates.
    $connect = Start-Process -FilePath $wsb.Source -ArgumentList "connect --id $sandboxId" -PassThru -WindowStyle Hidden
    $ready = $false
    $deadline = (Get-Date).AddSeconds($LogonTimeoutSeconds)
    while (-not $ready -and (Get-Date) -lt $deadline) {
        Start-Sleep -Seconds 5
        $probe = Invoke-Wsb "exec --id $sandboxId -r ExistingLogin -c `"cmd.exe /c exit 0`"" 30 (Join-Path $run "wsb-probe")
        $ready = ($probe.ExitCode -eq 0)
    }
    if (-not $ready) { throw "sandbox user session not ready after $LogonTimeoutSeconds s" }

    $command = "powershell.exe -NoProfile -ExecutionPolicy Bypass -File $SandboxScript"
    $exec = Invoke-Wsb "exec --id $sandboxId -r ExistingLogin -c `"$command`"" $ScriptTimeoutSeconds (Join-Path $run "wsb-exec")
    Write-Output "In-sandbox script ended: $($exec.Output.Trim())"

    $report = Join-Path $resultDirectory "homologation.json"
    if (-not (Test-Path -LiteralPath $report)) {
        $log = Join-Path $resultDirectory "homologation.progress.log"
        if (Test-Path -LiteralPath $log) { Get-Content -LiteralPath $log | Select-Object -Last 5 | ForEach-Object { Write-Output "  log: $_" } }
        throw "homologation.json was not produced in $resultDirectory"
    }
    & $Python (Join-Path $Packaging "homologation_report.py") $report --installer-sha256 $installerSha256
    $code = $LASTEXITCODE
    Write-Output "Report: $report"
} finally {
    if ($connect -and -not $connect.HasExited) { Stop-Process -Id $connect.Id -Force -ErrorAction SilentlyContinue }
    if ($sandboxId) {
        $stop = Invoke-Wsb "stop --id $sandboxId" 60 (Join-Path $run "wsb-stop")
        Write-Output "Sandbox stopped (exit $($stop.ExitCode))."
    }
}
exit $code
