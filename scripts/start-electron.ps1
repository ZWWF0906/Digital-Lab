# DL-DEV-ICON-01: launch through the per-user development shortcut when it
# points at this project's branded runtime.
#
# Windows chooses a launched application's taskbar identity/icon from the
# shortcut used to start it. Launching the branded electron.exe directly (as an
# npm child) can still fall back to the generic document icon even though the
# window/exe icons are branded. Start-Process on the prepared .lnk keeps that
# shortcut association, and removing ELECTRON_RUN_AS_NODE keeps main.js in GUI
# mode when the caller (IDE/agent shell) exported it.
$ErrorActionPreference = 'Stop'

$root = Split-Path -Parent $PSScriptRoot
$exe = Join-Path $root 'node_modules\electron\dist\branded\electron.exe'
$shortcut = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\DigitalLab.lnk'

Remove-Item Env:ELECTRON_RUN_AS_NODE -ErrorAction SilentlyContinue

$useShortcut = $false
if ((Test-Path -LiteralPath $shortcut) -and (Test-Path -LiteralPath $exe)) {
  try {
    $sh = New-Object -ComObject WScript.Shell
    $link = $sh.CreateShortcut($shortcut)
    $target = [string]$link.TargetPath
    if ($target -and $target -ieq $exe) { $useShortcut = $true }
  } catch { $useShortcut = $false }
}

if ($useShortcut) {
  $child = Start-Process -FilePath $shortcut -WorkingDirectory $root -PassThru
  if ($child) {
    $child.WaitForExit()
    exit $child.ExitCode
  }
}

if (-not (Test-Path -LiteralPath $exe)) {
  Write-Error 'Branded Electron runtime missing; run npm start again after npm ci.'
  exit 1
}
& $exe $root
exit $LASTEXITCODE
