# Study Desk for Windows: what "Study Desk.cmd" runs (the Windows counterpart of macapp/launcher.sh).
# First run: copies the code to %LOCALAPPDATA%\Study Desk\app\<version>, installs uv, Python and the packages there,
# a browser for IntoStudy if there is no Google Chrome, a Start menu shortcut and autostart at sign-in (run.pyw,
# no console window), then opens Study Desk in the browser. Later runs: a newer version from this folder replaces
# the one in use (an update from Settings may already have put it there). Your data is never touched.
# Testing: STUDY_HOME / STUDY_PORT (and AGY_HOME) point it at a separate copy.
# Keep this file ASCII: Windows PowerShell 5.1 reads scripts without a byte-order mark as ANSI.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'                    # Invoke-WebRequest is very slow with its progress bar
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

$UvVersion = '0.13.8'
$UvSha = @{ 'x86_64'  = '529e78a9cec6cd7e3e014f7ecd8bda0c113969d4ed0f2efeedb85c30943325b8'
            'aarch64' = '59e6d919bed1f72035e622a7c930058f08a8931c4c78ceaf9f56e7fb74dd2c48' }

$Src = Split-Path -Parent $PSScriptRoot                     # ...\study-app (this file is study-app\winapp\setup.ps1)
$HomeDir = if ($env:STUDY_HOME) { $env:STUDY_HOME } else { Join-Path $env:LOCALAPPDATA 'Study Desk' }
$Port = if ($env:STUDY_PORT) { [int]$env:STUDY_PORT } else { 8890 }
$Versions = Join-Path $HomeDir 'app'
$Venv = Join-Path $HomeDir 'venv'
$Py = Join-Path $Venv 'Scripts\python.exe'
$PyW = Join-Path $Venv 'Scripts\pythonw.exe'
$Bin = Join-Path $HomeDir 'bin'
$Data = Join-Path $HomeDir 'data'
$Uv = Join-Path $Bin 'uv.exe'
New-Item -ItemType Directory -Force -Path $Bin, $Data, $Versions | Out-Null
$Log = Join-Path $Data 'install.log'
$Utf8 = New-Object System.Text.UTF8Encoding $false

function Log($m) { [IO.File]::AppendAllText($Log, "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') $m`r`n", $Utf8) }
function Say($m) { Write-Host $m; Log $m }
function Fail($m) {
  Log "FAILED: $m"
  Add-Type -AssemblyName System.Windows.Forms
  [System.Windows.Forms.MessageBox]::Show("$m`n`nDetails are in: $Log", "Study Desk couldn't start", 'OK', 'Error') | Out-Null
  exit 1
}
function Write-Text($path, $text) { [IO.File]::WriteAllText($path, $text, $Utf8) }
function Run($exe, $argLine) {     # a program's output into the log; its exit code back (stderr must not stop us)
  $o = Join-Path $Data 'install-out.tmp'; $e = Join-Path $Data 'install-err.tmp'
  $p = Start-Process -FilePath $exe -ArgumentList $argLine -NoNewWindow -Wait -PassThru -RedirectStandardOutput $o -RedirectStandardError $e
  foreach ($f in @($o, $e)) { if (Test-Path $f) { [IO.File]::AppendAllText($Log, [IO.File]::ReadAllText($f), $Utf8); Remove-Item $f } }
  return $p.ExitCode
}
function Ver($v) { try { [version]($v.Trim()) } catch { [version]'0.0' } }
function Under($text) { $text -and $text.IndexOf($HomeDir, [StringComparison]::OrdinalIgnoreCase) -ge 0 }
function Stop-Old {     # the running Study Desk and everything it started (they lock files uv must replace)
  $Old = Get-CimInstance Win32_Process | Where-Object { (Under $_.ExecutablePath) -or ((Under $_.CommandLine) -and $_.Name -like 'python*') }
  foreach ($P in $Old) { Log "stopping $($P.Name) $($P.ProcessId)"; Stop-Process -Id $P.ProcessId -Force -ErrorAction SilentlyContinue }
  if ($Old) { Start-Sleep -Seconds 2 }
}

if (-not (Test-Path -LiteralPath (Join-Path $Src 'server.py'))) { Fail 'The download is incomplete. Download Study Desk again and unzip all of it.' }
$Mine = (Get-Content -LiteralPath (Join-Path $Src 'VERSION') -Raw).Trim()
Log "=== Study Desk $Mine from $Src ($env:PROCESSOR_ARCHITECTURE)"
Write-Host "Study Desk $Mine"
Write-Host 'Setting up. The first time takes a few minutes; this window closes by itself.'

# 1. the code: a folder per version (Windows can't replace a folder that a running program uses)
$CurFile = Join-Path $Versions 'current.txt'
$Have = if (Test-Path $CurFile) { (Get-Content $CurFile -Raw).Trim() } else { '' }
$Restart = $false
if (-not $Have -or -not (Test-Path (Join-Path $Versions "$Have\server.py")) -or (Ver $Mine) -gt (Ver $Have)) {
  Say "Copying Study Desk $Mine (had: $(if ($Have) { $Have } else { 'none' }))"
  $Target = Join-Path $Versions $Mine
  $Tmp = "$Target.new"
  try {
    if (Test-Path $Tmp) { Remove-Item -Recurse -Force $Tmp }
    Copy-Item -Recurse -Force -LiteralPath $Src -Destination $Tmp
    Get-ChildItem -Recurse -File $Tmp | Unblock-File       # drop the "downloaded from the internet" mark
    if (Test-Path $Target) { Remove-Item -Recurse -Force $Target }
    Rename-Item $Tmp $Target
    Write-Text $CurFile $Mine
  } catch { Fail "Couldn't copy Study Desk's files: $_" }
  $Restart = [bool]$Have
}
$Code = Join-Path $Versions ((Get-Content $CurFile -Raw).Trim())

# 2. uv (it installs Python and the packages): x64 or ARM
if (-not (Test-Path $Uv)) {
  $Arch = if ($env:PROCESSOR_ARCHITEW6432 -eq 'ARM64' -or $env:PROCESSOR_ARCHITECTURE -eq 'ARM64') { 'aarch64' } else { 'x86_64' }
  Say "Downloading uv $UvVersion ($Arch)..."
  $T = Join-Path ([IO.Path]::GetTempPath()) ("studydesk-" + [guid]::NewGuid())
  New-Item -ItemType Directory -Path $T | Out-Null
  $Zip = Join-Path $T 'uv.zip'
  try { Invoke-WebRequest -UseBasicParsing -Uri "https://github.com/astral-sh/uv/releases/download/$UvVersion/uv-$Arch-pc-windows-msvc.zip" -OutFile $Zip }
  catch { Fail "Couldn't download uv. Check the internet connection and open Study Desk again. ($_)" }
  if ((Get-FileHash -Algorithm SHA256 $Zip).Hash.ToLower() -ne $UvSha[$Arch]) { Fail 'The uv download was damaged. Open Study Desk again.' }
  Expand-Archive -Force $Zip $T
  Copy-Item (Join-Path $T 'uv.exe') $Uv
  Remove-Item -Recurse -Force $T
}

# 3. Python 3.12 and the packages, only when the lock file changed
$env:UV_PYTHON_INSTALL_DIR = Join-Path $HomeDir 'python'
$env:UV_CACHE_DIR = Join-Path $HomeDir 'cache\uv'
$env:UV_PROJECT_ENVIRONMENT = $Venv
$env:UV_PYTHON_PREFERENCE = 'only-managed'                    # its own Python, never another one on this computer
$env:PLAYWRIGHT_BROWSERS_PATH = Join-Path $HomeDir 'browsers'
$Stamp = (Get-FileHash -Algorithm SHA256 (Join-Path $Code 'uv.lock')).Hash.ToLower()
$StampFile = Join-Path $Venv '.study-desk-lock'
$NeedSync = -not (Test-Path $Py) -or -not (Test-Path $StampFile) -or (Get-Content $StampFile -Raw).Trim() -ne $Stamp
if ($Restart -or $NeedSync) { Stop-Old }                     # before uv replaces files the old one has open
if ($NeedSync) {
  Say 'Installing Python and the parts Study Desk needs...'
  if ((Run $Uv "sync --frozen --project `"$Code`" --python 3.12") -ne 0) { Fail "Couldn't install Python and the packages (see the log)." }
  Write-Text $StampFile $Stamp
}

# 4. a browser for IntoStudy and OneDrive: your Google Chrome, or Playwright's Chromium if there is no Chrome
$Chrome = @($env:ProgramFiles, ${env:ProgramFiles(x86)}, $env:LOCALAPPDATA) | Where-Object { $_ } |
  ForEach-Object { Join-Path $_ 'Google\Chrome\Application\chrome.exe' } | Where-Object { Test-Path $_ } | Select-Object -First 1
$BrowserStamp = Join-Path $env:PLAYWRIGHT_BROWSERS_PATH '.study-desk-lock'
if (-not $Chrome -and (-not (Test-Path $BrowserStamp) -or (Get-Content $BrowserStamp -Raw).Trim() -ne $Stamp)) {
  Say 'Downloading a browser for IntoStudy (no Google Chrome found)...'
  if ((Run $Py '-m playwright install chromium') -ne 0) { Fail "Couldn't download the browser. Install Google Chrome and open Study Desk again." }
  Write-Text $BrowserStamp $Stamp
}

# 5. the starter (run.pyw) and its settings, a Start menu shortcut, and autostart when you sign in to Windows
$Name = if ($env:STUDY_HOME) { "Study Desk $Port" } else { 'Study Desk' }   # a test copy doesn't replace the real one
$Conf = @{ port = $Port; name = $Name }                       # name: Settings -> Remove Study Desk deletes these shortcuts
if ($env:AGY_HOME) { $Conf.agy_home = $env:AGY_HOME }
Write-Text (Join-Path $HomeDir 'launch.json') ($Conf | ConvertTo-Json)
Copy-Item -Force (Join-Path $Code 'winapp\run.pyw') (Join-Path $HomeDir 'run.pyw')
$Ico = Join-Path $HomeDir 'icon.ico'                          # outside app\<version>: old versions get removed
if (Test-Path (Join-Path $Code 'winapp\icon.ico')) { Copy-Item -Force (Join-Path $Code 'winapp\icon.ico') $Ico }
$Shell = New-Object -ComObject WScript.Shell
$Places = @{ ([Environment]::GetFolderPath('Programs')) = ' --open'; ([Environment]::GetFolderPath('Startup')) = '' }
foreach ($Dir in $Places.Keys) {
  $Lnk = $Shell.CreateShortcut((Join-Path $Dir "$Name.lnk"))
  $Lnk.TargetPath = $PyW
  $Lnk.Arguments = "-X utf8 `"$(Join-Path $HomeDir 'run.pyw')`"" + $Places[$Dir]
  $Lnk.WorkingDirectory = $HomeDir
  $Lnk.Description = 'Study Desk'
  if (Test-Path $Ico) { $Lnk.IconLocation = $Ico }
  $Lnk.Save()
}

# 6. start it (if it isn't running) and open it; the first time it opens the setup guide by itself
Say 'Opening Study Desk...'
Start-Process -FilePath $PyW -ArgumentList @('-X', 'utf8', "`"$(Join-Path $HomeDir 'run.pyw')`"", '--open') -WorkingDirectory $HomeDir
Log "started on $Port"
