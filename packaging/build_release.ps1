[CmdletBinding()]
param(
    [string]$Python = "python",
    [string]$Iscc = "iscc",
    [string]$Version = ""
)

$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$Dist = Join-Path $Root "dist"
$Build = Join-Path $Root "build"
$Installer = Join-Path $Root "packaging\installer.iss"
$Executable = Join-Path $Dist "progress-r-inspector.exe"
$InstallerOutput = Join-Path $Root "installer-output\progress-r-inspector-setup.exe"

if (-not (Test-Path -LiteralPath $Installer -PathType Leaf)) {
    throw "Installer script missing: $Installer"
}

& $Python (Join-Path $Root "packaging\verify_release.py")
if ($LASTEXITCODE -ne 0) {
    throw "Release manifest verification failed with exit code $LASTEXITCODE"
}

# Syntax-check every packaging script (they are only run later, inside a clean VM).
$parseFailures = @()
$scripts = @($PSCommandPath) + @(Get-ChildItem -LiteralPath (Join-Path $Root "packaging\sandbox") -Filter "*.ps1" | ForEach-Object { $_.FullName })
foreach ($script in $scripts) {
    $tokens = $null
    $parseErrors = $null
    [void][System.Management.Automation.Language.Parser]::ParseFile($script, [ref]$tokens, [ref]$parseErrors)
    foreach ($parseError in $parseErrors) { $parseFailures += "${script}: $($parseError.Message)" }
}
if ($parseFailures.Count -gt 0) {
    throw ("PowerShell syntax errors:`n" + ($parseFailures -join "`n"))
}

# The release version lives only in pyproject.toml [project].version; -Version may repeat it but never change it.
$VersionScript = Join-Path $Root "packaging\version_info.py"
$ProjectVersion = (& $Python $VersionScript --print-version).Trim()
if ($LASTEXITCODE -ne 0 -or -not $ProjectVersion) {
    throw "Cannot read release version from pyproject.toml"
}
if (-not $Version) {
    $Version = $ProjectVersion
}
if ($Version -ne $ProjectVersion) {
    throw "-Version $Version differs from pyproject.toml version $ProjectVersion; change pyproject.toml instead"
}
$VersionResource = Join-Path $Build "version-info.txt"
& $Python $VersionScript --output $VersionResource
if ($LASTEXITCODE -ne 0) {
    throw "Version resource generation failed with exit code $LASTEXITCODE"
}

& $Python -m PyInstaller --noconfirm --clean `
    --distpath $Dist `
    --workpath $Build `
    (Join-Path $Root "packaging\progress_r_inspector.spec")
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller failed with exit code $LASTEXITCODE"
}

& $Python (Join-Path $Root "packaging\verify_release.py") --artifact $Executable --product-exe $Executable
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller artifact verification failed with exit code $LASTEXITCODE"
}

$resolvedIscc = $null
$isccCommand = Get-Command $Iscc -ErrorAction SilentlyContinue
if ($isccCommand) {
    $resolvedIscc = $isccCommand.Source
}
if (-not $resolvedIscc) {
    $candidates = @(
        (Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe"),
        (Join-Path $env:ProgramFiles "Inno Setup 6\ISCC.exe")
    )
    foreach ($candidate in $candidates) {
        if ($candidate -and (Test-Path -LiteralPath $candidate -PathType Leaf)) {
            $resolvedIscc = $candidate
            break
        }
    }
}
if (-not $resolvedIscc) {
    throw "Inno Setup compiler not found; pass -Iscc or add ISCC.exe to PATH"
}
& $resolvedIscc "/DMyAppVersion=$Version" $Installer
if ($LASTEXITCODE -ne 0) {
    throw "Inno Setup failed with exit code $LASTEXITCODE"
}

& $Python (Join-Path $Root "packaging\verify_release.py") --artifact $Executable --artifact $InstallerOutput
if ($LASTEXITCODE -ne 0) {
    throw "Installer artifact verification failed with exit code $LASTEXITCODE"
}

Write-Output "Release built: $Executable"
Write-Output "Installer built: $InstallerOutput"
