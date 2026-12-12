# Build standalone Windows portable .zip and graphical LibreQuad-Setup.exe via PyInstaller + Inno Setup 6
param(
    [string]$Version = "0.1.0"
)
$ErrorActionPreference = "Stop"

$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Push-Location $RepoRoot
try {
    python -m PyInstaller --noconfirm --clean packaging/pyinstaller/librequad.spec

    New-Item -ItemType Directory -Force -Path "dist" | Out-Null
    $ZipPath = Join-Path $RepoRoot "dist\LibreQuad-$Version-win64-portable.zip"
    if (Test-Path $ZipPath) { Remove-Item $ZipPath -Force }
    Compress-Archive -Path "dist\LibreQuad\*" -DestinationPath $ZipPath
    Write-Host "Built portable Windows archive: $ZipPath"

    $IsccCandidates = @(
        "iscc.exe",
        "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
        "${env:ProgramFiles}\Inno Setup 6\ISCC.exe"
    )
    foreach ($Cand in $IsccCandidates) {
        if (Get-Command $Cand -ErrorAction SilentlyContinue) {
            & $Cand "/DMyAppVersion=$Version" "packaging\windows\LibreQuad.iss"
            Write-Host "Built Windows installer: dist\LibreQuad-Setup.exe"
            break
        }
    }
} finally {
    Pop-Location
}
