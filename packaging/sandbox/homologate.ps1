# Runs INSIDE Windows Sandbox at logon. Installs the release installer silently, proves the
# installed executable inspects a synthetic R-code file, launches it, uninstalls it, and
# writes homologation.json (validated on the host by packaging/homologation_report.py).
#
# Every child process runs with a hard timeout (never `Start-Process -Wait`, which also waits for
# grandchildren and can hang forever), every step is logged to homologation.progress.log, and the
# report is written in a `finally` block so a stuck step still yields an honest `fail` report.
[CmdletBinding()]
param(
    [string]$InputDirectory = "C:\Users\WDAGUtilityAccount\Desktop\hom-in",
    [string]$ResultDirectory = "C:\Users\WDAGUtilityAccount\Desktop\hom-out",
    [switch]$Shutdown
)

$ErrorActionPreference = "Stop"
$InstallerName = "progress-r-inspector-setup.exe"
$ExecutableName = "progress-r-inspector.exe"
$Installer = Join-Path $InputDirectory $InstallerName
$Sample = Join-Path $InputDirectory "sample.r"
$AppDirectory = Join-Path $env:LOCALAPPDATA "Programs\Progress R Inspector"
$Executable = Join-Path $AppDirectory $ExecutableName
$Work = Join-Path $env:TEMP "hom-work"
$ProgressLog = Join-Path $ResultDirectory "homologation.progress.log"
$Steps = New-Object System.Collections.Generic.List[object]
$script:SelfTest = $null

function Log([string]$Message) {
    $line = "{0} {1}" -f (Get-Date -Format "HH:mm:ss"), $Message
    try { Add-Content -LiteralPath $ProgressLog -Value $line -Encoding ASCII } catch { }
}

function Quote([string]$Value) { return '"' + $Value + '"' }

# Start a process and wait for THAT process only, up to $TimeoutSeconds; kill its tree on timeout.
function Invoke-Bounded([string]$FilePath, [string[]]$Arguments, [int]$TimeoutSeconds) {
    $process = if ($Arguments.Count -gt 0) {
        Start-Process -FilePath $FilePath -ArgumentList $Arguments -PassThru
    } else {
        Start-Process -FilePath $FilePath -PassThru
    }
    $null = $process.Handle
    if (-not $process.WaitForExit($TimeoutSeconds * 1000)) {
        & taskkill.exe /PID $process.Id /T /F 2>&1 | Out-Null
        throw "timeout after $TimeoutSeconds s: $(Split-Path -Leaf $FilePath)"
    }
    return $process.ExitCode
}

function Add-Step([string]$Name, [scriptblock]$Body) {
    Log "step ${Name}: start"
    try {
        $detail = (& $Body) -join "; "
        $status = "pass"
    } catch {
        $detail = $_.Exception.Message
        $status = "fail"
    }
    Log "step ${Name}: $status - $detail"
    $Steps.Add([ordered]@{ name = $Name; status = $status; detail = [string]$detail })
}

function Stop-App {
    Get-Process -Name "progress-r-inspector" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
}

$installerHash = $null
try {
    Log "homologation start"
    # Start from a clean work directory: the self-test never overwrites, so a reused VM must not leak state.
    if (Test-Path -LiteralPath $Work) { Remove-Item -LiteralPath $Work -Recurse -Force }
    New-Item -ItemType Directory -Force -Path $Work | Out-Null
    $installerHash = (Get-FileHash -LiteralPath $Installer -Algorithm SHA256).Hash.ToLowerInvariant()
    Log "installer sha256 $installerHash"

    Add-Step "install" {
        $code = Invoke-Bounded $Installer @(
            "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", ("/LOG=" + (Quote (Join-Path $Work "install.log")))
        ) 180
        if ($code -ne 0) { throw "installer exit code $code" }
        "installer exit code 0"
    }

    Add-Step "executable_present" {
        $item = Get-Item -LiteralPath $Executable
        if ($item.Length -le 0) { throw "installed executable is empty" }
        "$($item.Length) bytes at $Executable"
    }

    Add-Step "self_test" {
        $out = Join-Path $Work "self-test-out"
        $code = Invoke-Bounded $Executable @("--self-test", (Quote $Sample), (Quote $out)) 120
        if ($code -ne 0) { throw "self-test exit code $code" }
        $result = Get-Content -LiteralPath (Join-Path $out "self-test.json") -Raw | ConvertFrom-Json
        if ($result.status -ne "pass") { throw "self-test result status is $($result.status)" }
        $textFile = Get-ChildItem -LiteralPath $out -Filter "*.textos.txt" -File | Select-Object -First 1
        if (-not $textFile) { throw "text candidates file (*.textos.txt) missing from self-test output" }
        $textHash = (Get-FileHash -LiteralPath $textFile.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($result.text_candidates.sha256 -ne $textHash) { throw "text candidates sha256 does not match the file" }
        $script:SelfTest = $result
        Copy-Item -LiteralPath $out -Destination (Join-Path $ResultDirectory "self-test-out") -Recurse
        "exit code 0; source_sha256=$($result.source_sha256)"
    }

    Add-Step "gui_launch" {
        $process = Start-Process -FilePath $Executable -PassThru
        Start-Sleep -Seconds 5
        if ($process.HasExited) { throw "exited early with code $($process.ExitCode)" }
        Stop-App
        "process alive after 5 seconds"
    }

    Add-Step "uninstall" {
        Stop-App
        $uninstaller = Get-ChildItem -LiteralPath $AppDirectory -Filter "unins*.exe" | Select-Object -First 1
        if (-not $uninstaller) { throw "uninstaller not found in $AppDirectory" }
        $code = Invoke-Bounded $uninstaller.FullName @("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART") 120
        "uninstaller exit code $code"
    }

    Add-Step "app_directory_removed" {
        # The Inno uninstaller relaunches itself from a temp copy, so the first process can return early.
        $deadline = (Get-Date).AddSeconds(90)
        while ((Test-Path -LiteralPath $AppDirectory) -and ((Get-Date) -lt $deadline)) { Start-Sleep -Seconds 2 }
        if (Test-Path -LiteralPath $AppDirectory) {
            $left = (Get-ChildItem -LiteralPath $AppDirectory -Recurse -Name) -join ","
            throw "application directory remains: $left"
        }
        $config = Join-Path $env:APPDATA "ProgressRInspector\config.json"
        "application directory removed; user config present: $(Test-Path -LiteralPath $config)"
    }
} catch {
    Log "unexpected failure: $($_.Exception.Message)"
} finally {
  try {
    # Steps that never ran (an unexpected failure above) are recorded as failed, keeping the contract order.
    foreach ($name in "install", "executable_present", "self_test", "gui_launch", "uninstall", "app_directory_removed") {
        if (-not ($Steps | Where-Object { $_.name -eq $name })) {
            $Steps.Add([ordered]@{ name = $name; status = "fail"; detail = "not executed" })
        }
    }
    $allPass = (@($Steps | Where-Object { $_.status -ne "pass" }).Count -eq 0)
    $pythonOnPath = [bool](Get-Command "python.exe", "python3.exe", "py.exe" -ErrorAction SilentlyContinue)
    $selfTestOk = ($null -ne $script:SelfTest) -and ($script:SelfTest.status -eq "pass")
    $overall = if ($allPass -and $installerHash -and (-not $pythonOnPath) -and $selfTestOk) { "pass" } else { "fail" }

    $os = Get-CimInstance Win32_OperatingSystem
    $report = [ordered]@{
        schema      = "progress_r_inspector_homologation_v1"
        status      = $overall
        installer   = [ordered]@{ name = $InstallerName; sha256 = $installerHash }
        environment = [ordered]@{
            os             = "$($os.Caption) build $($os.BuildNumber)"
            user           = $env:USERNAME
            python_on_path = $pythonOnPath
        }
        # .ToArray(): Windows PowerShell 5.1 ConvertTo-Json throws "Argument types do not match" on @($List).
        steps       = $Steps.ToArray()
        self_test   = $script:SelfTest
    }
    $json = $report | ConvertTo-Json -Depth 6
    [System.IO.File]::WriteAllText((Join-Path $ResultDirectory "homologation.json"), $json, (New-Object System.Text.UTF8Encoding($false)))
    Copy-Item -LiteralPath (Join-Path $Work "install.log") -Destination $ResultDirectory -ErrorAction SilentlyContinue
    Log "homologation end: $overall"
  } catch {
    Log "report failed at line $($_.InvocationInfo.ScriptLineNumber): $($_.Exception.Message)"
  }
  if ($Shutdown) { Stop-Computer -Force }
}
