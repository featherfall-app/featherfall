<#
  Featherfall installer. Double-click Install.bat to run it. It needs no administrator rights, and everything stays in this folder.

  What it does, in this order:
    1. Python, only if this PC has none (from the Python Software Foundation, through winget, for you only)
    2. the Python packages Featherfall needs, in the folder .venv
    3. Electron, which draws on the screen (from github.com/electron, checked against its fingerprint)
    4. the speech models (from github.com/k2-fsa). They run on your PC, your voice never leaves it
    5. a shortcut on the desktop and in the start menu

  Install.bat -Small     without the strong ears: 500 MB less to download, but it mishears more
  Uninstall.bat          takes the shortcuts and the saved AI keys away again. The folder itself you delete yourself
#>
param([switch]$Remove, [switch]$NoStart, [switch]$Small)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$env:PYTHONUTF8 = '1'
$Again = if ($env:FEATHERFALL_SETUP) { 'the setup' } else { 'Install.bat' }
$Root = Split-Path -Parent $PSScriptRoot
$Venv = Join-Path $Root '.venv'
$VenvPython = Join-Path $Venv 'Scripts\python.exe'
$ElectronVersion = '45.8.2'
$Fingerprint = @{ x64 = '995589212d0daceb6e37e828dcc565765c343aba9bf2b7acbc4f912c8b1be3b3'; arm64 = '5d12016a128e277d8f765daccd6102ceae349f526b6f77879fb7b75fe8a55e94' }

function Say($text) { Write-Host "`n$text" -ForegroundColor Magenta }
function Fine($text) { Write-Host "  $text" }

function Run($what, $exe, $arguments) {
  # The program writes straight into this window (no pipe), so progress bars move and every character can be shown. Only the exit code counts
  $line = (@($arguments) | ForEach-Object { if ("$_" -match '\s') { '"' + $_ + '"' } else { "$_" } }) -join ' '
  $p = Start-Process -FilePath $exe -ArgumentList $line -NoNewWindow -Wait -PassThru
  if ($p.ExitCode -ne 0) { throw "$what didn't work (code $($p.ExitCode)). Is the internet on? Then run $Again again: it goes on where it stopped." }
}

function Find-Python {
  $before = $ErrorActionPreference; $ErrorActionPreference = 'SilentlyContinue'
  $check = 'import sys,struct;print(sys.executable if (3,12)<=sys.version_info[:2]<=(3,14) and struct.calcsize(''P'')==8 else '''')'
  $found = ''
  $tries = @()
  $launchers = @((Get-Command py.exe -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty Source), (Join-Path $env:LOCALAPPDATA 'Programs\Python\Launcher\py.exe')) | Where-Object { $_ -and (Test-Path $_) } | Select-Object -Unique
  foreach ($l in $launchers) { foreach ($v in '-3.13', '-3.14', '-3.12') { $tries += [pscustomobject]@{ Exe = $l; First = @($v) } } }
  foreach ($key in 'HKCU:\Software\Python\PythonCore\*\InstallPath', 'HKLM:\Software\Python\PythonCore\*\InstallPath') {
    foreach ($k in (Get-Item $key -ErrorAction SilentlyContinue)) { $exe = Join-Path ([string]$k.GetValue('')) 'python.exe'; if (Test-Path $exe) { $tries += [pscustomobject]@{ Exe = $exe; First = @() } } }
  }
  foreach ($t in $tries) {
    $first = $t.First
    $out = & $t.Exe @first -c $check 2>$null
    if ($LASTEXITCODE -eq 0 -and "$out".Trim()) { $found = "$out".Trim(); break }
  }
  $ErrorActionPreference = $before
  return $found
}

function Get-File($url, $file) {
  if (Get-Command curl.exe -ErrorAction SilentlyContinue) { Run 'The download' 'curl.exe' @('-L', '--fail', '--retry', '3', '--progress-bar', '-o', $file, $url) }
  else { Invoke-WebRequest -Uri $url -OutFile $file -UseBasicParsing }
}

function Set-Shortcuts([switch]$Off) {
  $shell = New-Object -ComObject WScript.Shell
  foreach ($place in [Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs')) {
    if (-not $place) { continue }
    $link = Join-Path $place 'Featherfall.lnk'
    if ($Off) { if (Test-Path $link) { Remove-Item $link }; continue }
    $s = $shell.CreateShortcut($link)
    $s.TargetPath = Join-Path $Venv 'Scripts\pythonw.exe'
    $s.Arguments = '"' + (Join-Path $Root 'brain\featherfall.py') + '"'
    $s.WorkingDirectory = Join-Path $Root 'brain'
    $s.IconLocation = Join-Path $Root 'src\assets\featherfall.ico'
    $s.Description = 'Say "Featherfall", then what you want'
    $s.Save()
  }
}

if ($Remove) {
  Set-Shortcuts -Off
  if (Test-Path $VenvPython) { & $VenvPython (Join-Path $Root 'brain\keys.py') --forget }
  Say 'The shortcuts and the saved AI keys are gone. To remove the rest, delete this folder:'
  Fine $Root
  return
}

Write-Host "`n  Featherfall" -ForegroundColor Magenta
Fine 'Downloads about 1.2 GB the first time (mostly the speech models) and needs about 2.5 GB on the disk.'
if ([Environment]::OSVersion.Version.Major -lt 10 -or -not [Environment]::Is64BitOperatingSystem) { throw 'Featherfall needs a 64-bit Windows 10 or 11.' }
$free = (Get-PSDrive -Name (Split-Path -Qualifier $Root).TrimEnd(':')).Free / 1GB
if ($free -lt 3.5) { throw ('This disk has only {0:N1} GB free. Featherfall needs 3.5 GB while installing.' -f $free) }

Say '1 of 5  Python'
if (-not (Test-Path $VenvPython)) {
  $python = Find-Python
  if (-not $python) {
    if (-not (Get-Command winget.exe -ErrorAction SilentlyContinue)) { Start-Process 'https://www.python.org/downloads/windows/'; throw ('This PC has no Python. Install version 3.13 from the page that just opened, then run ' + $Again + ' again.') }
    Fine 'This PC has no Python yet: installing version 3.13 for you only.'
    Run 'Installing Python' 'winget.exe' @('install', '--id', 'Python.Python.3.13', '--exact', '--source', 'winget', '--scope', 'user', '--silent', '--accept-package-agreements', '--accept-source-agreements')
    $python = Find-Python
    if (-not $python) { throw ('Python is installed, but Windows needs a moment. Close this window and run ' + $Again + ' again.') }
  }
  Fine "using $python"
  Run 'Preparing Python' $python @('-m', 'venv', $Venv)
}
Fine 'ready'

Say '2 of 5  Packages'
Run 'Installing the packages' $VenvPython @('-m', 'pip', 'install', '--quiet', '--disable-pip-version-check', '-r', (Join-Path $Root 'brain\requirements.txt'))
$before = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
& $VenvPython -c 'import sherpa_onnx, sounddevice, comtypes' 2>$null
$missing = $LASTEXITCODE -ne 0
$ErrorActionPreference = $before
if ($missing) {
  Fine 'Windows misses the Visual C++ runtime from Microsoft. Windows will ask you to allow it.'
  Run 'Installing the Visual C++ runtime' 'winget.exe' @('install', '--id', 'Microsoft.VCRedist.2015+.x64', '--exact', '--source', 'winget', '--silent', '--accept-package-agreements', '--accept-source-agreements')
}
Fine 'ready'

Say '3 of 5  The part that draws on the screen'
$electron = Join-Path $Root 'runtime\electron'
if (-not (Test-Path (Join-Path $electron 'electron.exe'))) {
  $arch = if ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64') { 'arm64' } else { 'x64' }
  $zip = Join-Path $Root 'runtime\electron.zip'
  New-Item -ItemType Directory -Force (Split-Path $zip) | Out-Null
  Get-File "https://github.com/electron/electron/releases/download/v$ElectronVersion/electron-v$ElectronVersion-win32-$arch.zip" $zip
  if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne $Fingerprint[$arch]) { Remove-Item $zip; throw ('The download was damaged, so it was thrown away. Run ' + $Again + ' again.') }
  Expand-Archive -Path $zip -DestinationPath $electron -Force
  Remove-Item $zip
}
Fine 'ready'

Say '4 of 5  The ears and the voice'
$models = Join-Path $Root 'brain\setup_models.py'
Run 'The speech models' $VenvPython @($models)
if ($Small) { Run 'The voice' $VenvPython @($models, '--voice') } else { Run 'The speech models' $VenvPython @($models, '--all') }

Say '5 of 5  Shortcuts'
Set-Shortcuts
Fine 'on the desktop and in the start menu'

Say 'Installed.'
Fine 'Start it with the Featherfall icon on the desktop. The first time, it asks for your AI key.'
Fine 'Then say: "Featherfall, open Notepad"'
if (-not $NoStart) { Start-Process -FilePath (Join-Path $Venv 'Scripts\pythonw.exe') -ArgumentList ('"' + (Join-Path $Root 'brain\featherfall.py') + '"') -WorkingDirectory (Join-Path $Root 'brain') }
