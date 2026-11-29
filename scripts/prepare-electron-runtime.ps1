# DL-RECOVERY-02: keep Electron's GUI runtime off the workspace's Low integrity label.
# The DSH workspace-write sandbox labels the workspace root Low and the label is
# inherited by node_modules/electron/dist. Electron 43 crashes during GUI startup
# when its own runtime files carry that Low label. Only the runtime directory is
# relabeled Medium; the workspace root and its write-isolation label stay intact.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$dist = Join-Path $root 'node_modules\electron\dist'
$exe = Join-Path $dist 'electron.exe'
if (-not (Test-Path -LiteralPath $exe)) {
  Write-Host 'Electron runtime missing; run npm ci first.'
  exit 1
}
# Build/refresh the branded developer launcher so the process image icon is
# DigitalLab, not Electron. resedit edits a copy without touching Electron.exe.
node (Join-Path $PSScriptRoot 'prepare-electron-runtime.js')
if ($LASTEXITCODE -ne 0) {
  Write-Error 'Failed to prepare the branded developer Electron launcher.'
  exit 1
}
# Explorer resolves the development taskbar icon through a per-user shortcut.
# Failure must not prevent the application from starting.
try {
  & (Join-Path $PSScriptRoot 'create-dev-shortcut.ps1')
} catch {
  Write-Host ('Development shortcut preparation skipped: ' + $_.Exception.Message)
}
$acl = & icacls.exe $dist 2>&1 | Out-String
if ($acl -match 'Low Mandatory Level') {
  Write-Host 'Relabeling Electron runtime Medium for GUI startup...'
  & icacls.exe $dist /setintegritylevel '(OI)(CI)M' /T /C /Q | Out-Null
  if ($LASTEXITCODE -ne 0) {
    Write-Error 'Failed to relabel Electron runtime; refusing to start.'
    exit 1
  }
  $after = & icacls.exe $dist 2>&1 | Out-String
  if ($after -match 'Low Mandatory Level') {
    Write-Error 'Electron runtime still carries Low Mandatory Level.'
    exit 1
  }
}
exit 0