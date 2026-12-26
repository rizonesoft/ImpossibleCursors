# Installs the set of pointers that lies in this folder for the person who is signed in, and removes it again. It needs no
# administrator. Install.cmd and Remove.cmd start it; by hand:
#   powershell -ExecutionPolicy Bypass -File install.ps1 [-Yes]
#   powershell -ExecutionPolicy Bypass -File install.ps1 -Remove
# -Yes asks nothing, and -Wait keeps the window until a key is pressed.
param([switch]$Remove, [switch]$Yes, [switch]$Wait)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 2

$Root = Join-Path $env:LOCALAPPDATA 'Impossible Cursors'
$Record = Join-Path $Root 'before.json'
$List = 'files.sha256'
$Fresh = '.impossible-new'     # the end of the name of a file that is still being written; it is ours only while Test-Busy says so
$Pointers = 'Control Panel\Cursors'
$Schemes = 'Control Panel\Cursors\Schemes'
$Apps = 'Software\Microsoft\Windows\CurrentVersion\Uninstall'
# The value of each role in the registry, and its file in the set, in the order in which Windows keeps a scheme.
$Roles = [ordered]@{
  Arrow = 'arrow.cur'; Help = 'help.cur'; AppStarting = 'working.ani'; Wait = 'busy.ani'; Crosshair = 'crosshair.cur'; IBeam = 'text.cur'
  NWPen = 'pen.cur'; No = 'unavailable.cur'; SizeNS = 'vertical.cur'; SizeWE = 'horizontal.cur'; SizeNWSE = 'nwse.cur'; SizeNESW = 'nesw.cur'
  SizeAll = 'move.cur'; UpArrow = 'alternate.cur'; Hand = 'hand.cur'; Pin = 'pin.cur'; Person = 'person.cur'
}
$Named = '', 'Scheme Source'     # the name of the scheme that is used, and where it is from

# --- the registry of this person ---

function Read-Value($path, $name) {
  # @{kind; value} as it is stored, or nothing.
  $key = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey($path)
  if (!$key) { return $null }
  try {
    if (@($key.GetValueNames()) -notcontains $name) { return $null }
    @{ kind = "$($key.GetValueKind($name))"; value = $key.GetValue($name, $null, 'DoNotExpandEnvironmentNames') }
  } finally { $key.Close() }
}

function Write-Value($path, $name, $what) {
  # Writes what Read-Value gave; nothing takes the value away.
  $key = [Microsoft.Win32.Registry]::CurrentUser.CreateSubKey($path)
  try {
    if (!$what) { $key.DeleteValue($name, $false) }
    elseif ($what.kind -eq 'DWord') { $key.SetValue($name, [int]$what.value, 'DWord') }
    else { $key.SetValue($name, [string]$what.value, $what.kind) }
  } finally { $key.Close() }
  if (!(Test-Same (Read-Value $path $name) $what)) { throw "Windows did not take the setting '$name' in $path." }
}

function Test-Same($one, $other) {
  if (!$one -or !$other) { return !$one -and !$other }
  $one.kind -eq $other.kind -and "$($one.value)" -ceq "$($other.value)"
}

function Test-Inside($what, $folder) {
  # Whether a value, or one of the paths in a scheme, leads into the folder.
  if (!$what) { return $false }
  foreach ($path in "$($what.value)".Split(',')) {
    if ([Environment]::ExpandEnvironmentVariables($path).StartsWith("$folder\", 'OrdinalIgnoreCase')) { return $true }
  }
  $false
}

function Test-Ours($what) {
  # Whether a value, or one of the paths in a scheme, leads into a set that this program installed. A folder that a person made
  # beside ours has no list. A folder that is gone was ours: nobody has pointers in it to go back to.
  if (!$what) { return $false }
  foreach ($path in "$($what.value)".Split(',')) {
    $path = [Environment]::ExpandEnvironmentVariables($path)
    if (!$path.StartsWith("$Root\", 'OrdinalIgnoreCase')) { continue }
    $folder = Join-Path $Root $path.Substring($Root.Length + 1).Split('\')[0]
    if (!(Test-Path -LiteralPath $folder) -or (Test-List (Join-Path $folder $List))) { return $true }
  }
  $false
}

function Update-Pointers {
  # Windows reads the pointers again, for every program and at once.
  if (!('ImpossibleCursors.Native' -as [type])) {
    Add-Type -Namespace ImpossibleCursors -Name Native -MemberDefinition '[DllImport("user32.dll", SetLastError = true)] public static extern bool SystemParametersInfoW(uint action, uint number, IntPtr data, uint change);'
  }
  # 2 tells every program. With 1, which would write the setting, Windows answers no: these settings are written above.
  if (![ImpossibleCursors.Native]::SystemParametersInfoW(0x57, 0, [IntPtr]::Zero, 2)) { throw 'Windows did not read the pointers again.' }
}

# --- files ---

function Test-Link($path) { (Test-Path -LiteralPath $path) -and ((Get-Item -LiteralPath $path -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) }

function Get-Sum($path) {
  # Not Get-FileHash: Windows PowerShell does not find it when a window of PowerShell 7 started it.
  $sha = [Security.Cryptography.SHA256]::Create(); $file = [IO.File]::OpenRead($path)
  try { [BitConverter]::ToString($sha.ComputeHash($file)).Replace('-', '').ToLowerInvariant() } finally { $file.Close(); $sha.Dispose() }
}

function Read-List($path) {
  # {name: sum} of a list of files. A name is a plain one, so nothing in a list leads out of its folder.
  $files = @{}
  foreach ($line in [IO.File]::ReadAllLines($path)) {
    if ($line -cnotmatch '^([0-9a-f]{64})  ([A-Za-z0-9][A-Za-z0-9._-]*)$' -or $files.ContainsKey($Matches[2])) { throw "The list $path is damaged." }
    $files[$Matches[2]] = $Matches[1]
  }
  $files
}

function Test-List($path) {
  # Whether a file is the list of one of our sets: its name alone does not say that.
  if (!(Test-Path -LiteralPath $path -PathType Leaf)) { return $false }
  try { $files = Read-List $path } catch { return $false }
  !@(@($Roles.Values) + 'install.inf', 'install.ps1' | Where-Object { !$files.ContainsKey($_) })
}

# While a set is being written there is a file beside its folder. It is made after a look that found no other file in the folder,
# so what ends with $Fresh there is ours as long as this file is there, and never without it.
function Test-Busy($folder) { Test-Path -LiteralPath "$folder.writing" }

function Save-Text($path, $text) {
  # The old file stays until the new one is whole.
  [IO.File]::WriteAllText("$path$Fresh", $text)
  Move-Over "$path$Fresh" $path
}

function Move-Over($from, $to) {
  if (Test-Path -LiteralPath $to) { [IO.File]::Replace($from, $to, [NullString]::Value) } else { [IO.File]::Move($from, $to) }
}

function Get-Set($folder) {
  # What the set in a folder is called. The names come from its install.inf, as administrators get them.
  $inf = Join-Path $folder 'install.inf'
  if (!(Test-Path -LiteralPath $inf)) { throw "There is no set of pointers beside this program. Extract the whole folder of the download first, then start it there." }
  $text = [IO.File]::ReadAllText($inf)
  if ($text -cnotmatch 'Cursors\\Impossible-([a-z0-9]+(?:-[a-z0-9]+)*)"') { throw "$inf names no set." }
  $id = $Matches[1]
  if ($text -cnotmatch 'Schemes","(Impossible [a-z0-9]+(?:[ -][a-z0-9]+)*)"') { throw "$inf names no scheme." }
  $scheme = $Matches[1]; $title = $id; $version = ''
  $about = Join-Path $folder 'VERSION.txt'
  if (Test-Path -LiteralPath $about) {
    $words = [IO.File]::ReadAllText($about)
    if ($words -match '(?m)^Set: ([^\r\n]+)') { $title = $Matches[1] }
    if ($words -match '^Impossible Cursors ([0-9.]+)') { $version = $Matches[1] }
  }
  @{ id = $id; scheme = $scheme; title = $title; version = $version; folder = Join-Path $Root $id }
}

function Get-Known($folder) {
  # {name: sums} of the lists in a folder: its own, and that of a run that was cut off, which also has what the older one names.
  $known = @{}
  $lists = @()
  if (Test-List (Join-Path $folder $List)) { $lists += Join-Path $folder $List }
  if ((Test-Busy $folder) -and (Test-Path -LiteralPath (Join-Path $folder "$List$Fresh"))) { $lists += Join-Path $folder "$List$Fresh" }
  foreach ($path in $lists) {
    foreach ($line in [IO.File]::ReadAllLines($path)) {
      if ($line -cmatch '^([0-9a-f]{64})  ([A-Za-z0-9][A-Za-z0-9._-]*)$') { $known[$Matches[2]] = @($known[$Matches[2]]) + $Matches[1] }     # a line that was cut off names nothing
    }
  }
  $known
}

function Get-Own($folder) {
  # Of a folder that is there: own, the files that its lists name and that are as they say, and other, all the rest. Without a
  # list every file is another's, also one with the bytes of ours.
  $known = Get-Known $folder; $busy = Test-Busy $folder
  $own = @(); $other = @()
  foreach ($file in @(Get-ChildItem -LiteralPath $folder -Force)) {
    $name = $file.Name
    if ($file.PSIsContainer -or (Test-Link $file.FullName)) { $other += $name }
    elseif (($busy -and $name.EndsWith($Fresh)) -or ($name -eq $List -and (Test-List $file.FullName))) { $own += $name }
    elseif ($known.ContainsKey($name) -and $known[$name] -contains (Get-Sum $file.FullName)) { $own += $name }
    else { $other += $name }
  }
  @{ own = $own; other = $other }
}

# --- what was there before ---

function Read-Record {
  if (!(Test-Path -LiteralPath $Record)) { return @{ pointers = @{}; schemes = @{} } }
  $held = @{ pointers = @{}; schemes = @{} }
  $said = [IO.File]::ReadAllText($Record) | ConvertFrom-Json
  foreach ($part in 'pointers', 'schemes') {
    foreach ($row in @($said.$part)) { $held[$part][$row.name] = if ($row.there) { @{ kind = $row.kind; value = $row.value } } else { $null } }
  }
  $held
}

function Save-Record($held) {
  $said = @{}
  foreach ($part in 'pointers', 'schemes') {
    $said[$part] = @($held[$part].Keys | Sort-Object | ForEach-Object {
      $what = $held[$part][$_]
      if ($what) { @{ name = $_; there = $true; kind = $what.kind; value = $what.value } } else { @{ name = $_; there = $false } }
    })
  }
  Save-Text $Record (ConvertTo-Json $said -Depth 5)
}

function Get-Used {
  $used = @{}
  foreach ($name in @($Roles.Keys) + $Named) { $used[$name] = Read-Value $Pointers $name }
  $used
}

function Get-Title($used) {
  $name = if ($used['']) { "$($used[''].value)" } else { '' }
  if ($name) { "'$name'" } elseif (@($Roles.Keys | Where-Object { $used[$_] -and "$($used[$_].value)" })) { 'pointers of your own choice' } else { 'the pointers of Windows' }
}

function Set-Used($wanted) {
  # Writes these pointers and lets Windows read them. When one is not taken, all are as they were.
  $before = Get-Used
  try {
    foreach ($name in $wanted.Keys) { if (!(Test-Same $before[$name] $wanted[$name])) { Write-Value $Pointers $name $wanted[$name] } }
    Update-Pointers
  } catch {
    $why = $_
    foreach ($name in $wanted.Keys) { try { Write-Value $Pointers $name $before[$name] } catch { } }
    try { Update-Pointers } catch { }
    throw $why
  }
}

function Get-Line($set) {
  # The line of a set in Installed apps: ours, none, or that of another program with the same name.
  $app = "$Apps\Impossible Cursors $($set.id)"
  $key = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey($app)
  if (!$key) { return @{ path = $app; is = 'none' } }
  try { $empty = !$key.ValueCount -and !$key.SubKeyCount } finally { $key.Close() }
  $place = Read-Value $app 'InstallLocation'     # the first value that is written
  @{ path = $app; is = if ($empty -or ($place -and "$($place.value)" -eq $set.folder)) { 'ours' } else { 'foreign' } }
}

# --- the two ways ---

function Install-Set($from) {
  $set = Get-Set $from
  $files = Read-List (Join-Path $from $List)
  foreach ($name in @($Roles.Values) + 'install.inf', 'install.ps1') { if (!$files.ContainsKey($name)) { throw "The list of this download does not name $name. Download it again." } }
  foreach ($name in $files.Keys) {
    $path = Join-Path $from $name
    if (!(Test-Path -LiteralPath $path -PathType Leaf)) { throw "$name is missing. Extract the whole folder of the download, or download it again." }
    if ((Get-Sum $path) -ne $files[$name]) { throw "$name is not as it was made. Download the set again." }
  }
  $to = $set.folder
  foreach ($folder in $Root, $to) { if (Test-Link $folder) { throw "$folder is a link to another place. Nothing was changed." } }
  $there = $null
  if (Test-Path -LiteralPath $to) {
    $there = Get-Own $to
    if ($there.other) { throw "In $to there is something that this program did not put there: $($there.other -join ', '). Move it away and start again. Nothing was changed." }
  }
  $app = Get-Line $set
  if ($app.is -eq 'foreign') { throw "Another program has a line of this name in Installed apps: HKEY_CURRENT_USER\$($app.path). Nothing was changed." }
  $paths = [ordered]@{}
  foreach ($role in $Roles.Keys) { $paths[$role] = @{ kind = 'ExpandString'; value = Join-Path $to $Roles[$role] } }
  $scheme = @{ kind = 'ExpandString'; value = @($paths.Values | ForEach-Object { $_.value }) -join ',' }
  $old = Read-Value $Schemes $set.scheme
  $used = Get-Used

  Write-Host "You use $(Get-Title $used) now. This installs $($set.title) and uses it, only for you."
  if ($old -and !(Test-Inside $old $to)) { Write-Host "There is a scheme '$($set.scheme)' already. It is kept, and comes back when you remove this set." }
  if (!$Yes) {
    $answer = Read-Host 'Go on? [Y/n]'
    if ($answer -and $answer -notmatch '^\s*(y|yes)?\s*$') { Write-Host 'Nothing was changed.'; return }
  }

  # step: the files, first all of them beside the old ones
  [void][IO.Directory]::CreateDirectory($Root)
  if ($from.TrimEnd('\') -ne $to) {
    [IO.File]::WriteAllText("$to.writing", '')
    [void][IO.Directory]::CreateDirectory($to)
    # The new list also keeps what the lists there name, so after a power cut each file is still known.
    $known = Get-Known $to; $all = @($files.Keys | ForEach-Object { "$($files[$_])  $_" }) + @($known.Keys | ForEach-Object { $name = $_; $known[$name] | Where-Object { $_ } | ForEach-Object { "$_  $name" } })
    [IO.File]::WriteAllText((Join-Path $to "$List$Fresh"), "$(($all | Sort-Object -Unique) -join "`n")`n")
    foreach ($name in $files.Keys) {
      $new = Join-Path $to "$name$Fresh"
      [IO.File]::WriteAllBytes($new, [IO.File]::ReadAllBytes((Join-Path $from $name)))     # without the mark of a download
      if ((Get-Sum $new) -ne $files[$name]) { throw "$name was not written whole. Is the disk full?" }
    }
  }

  # step: what was there before, for every pointer that is not one of ours already
  $held = Read-Record
  $names = @($Named)
  $ours = $used[''] -and (Test-Ours (Read-Value $Schemes $used[''].value))
  foreach ($role in $Roles.Keys) { if (!(Test-Ours $used[$role])) { $names += $role } }
  foreach ($name in $names) { if ($name -in $Named -and $ours) { continue }; $held.pointers[$name] = $used[$name] }
  if (!(Test-Inside $old $to)) { $held.schemes[$set.scheme] = $old }
  Save-Record $held

  # step: the files take their places
  if ($from.TrimEnd('\') -ne $to) {
    foreach ($name in $files.Keys) { Move-Over (Join-Path $to "$name$Fresh") (Join-Path $to $name) }
    if ($there) { foreach ($name in $there.own) { if (!$files.ContainsKey($name) -and $name -notlike "$List*") { Remove-Item -LiteralPath (Join-Path $to $name) -Force -ErrorAction SilentlyContinue } } }
    [IO.File]::WriteAllBytes((Join-Path $to "new$Fresh"), [IO.File]::ReadAllBytes((Join-Path $from $List)))
    Move-Over (Join-Path $to "new$Fresh") (Join-Path $to $List)
    foreach ($file in @(Get-ChildItem -LiteralPath $to -Force -File | Where-Object { $_.Name.EndsWith($Fresh) })) { Remove-Item -LiteralPath $file.FullName -Force }
    Remove-Item -LiteralPath "$to.writing" -Force
  }

  # step: the scheme, and a line in Installed apps
  Write-Value $Schemes $set.scheme $scheme
  $run = "`"$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe`" -NoProfile -ExecutionPolicy Bypass -File `"$(Join-Path $to 'install.ps1')`" -Remove"
  $size = [int]((Get-ChildItem -LiteralPath $to | Measure-Object -Property Length -Sum).Sum / 1KB)
  foreach ($row in @(@('InstallLocation', $to), @('DisplayName', "$($set.title) pointers, Impossible Cursors"), @('DisplayVersion', $set.version), @('DisplayIcon', (Join-Path $to 'arrow.cur')), @('Publisher', 'Impossible Cursors'),
      @('URLInfoAbout', 'https://cursors.impossibleos.co/'), @('UninstallString', "$run -Wait"), @('QuietUninstallString', $run))) {
    Write-Value $app.path $row[0] @{ kind = 'String'; value = $row[1] }
  }
  foreach ($row in @(@('EstimatedSize', $size), @('NoModify', 1), @('NoRepair', 1))) { Write-Value $app.path $row[0] @{ kind = 'DWord'; value = $row[1] } }

  # step: use it
  $wanted = @{ '' = @{ kind = 'String'; value = $set.scheme }; 'Scheme Source' = @{ kind = 'DWord'; value = 1 } }
  foreach ($role in $Roles.Keys) { $wanted[$role] = $paths[$role] }
  Set-Used $wanted
  Write-Host "$($set.title) is installed, and Windows uses it now."
  Write-Host "To go back, remove '$($set.title) pointers, Impossible Cursors' in Settings, Apps, Installed apps, or start Remove.cmd."
}

function Remove-Set($from) {
  $set = Get-Set $from
  $to = $set.folder
  foreach ($folder in $Root, $to) { if (Test-Link $folder) { throw "$folder is a link to another place. Nothing was changed." } }
  $used = Get-Used
  $held = Read-Record
  $mine = Read-Value $Schemes $set.scheme
  $wanted = @{}

  # step: every pointer of this set becomes the one before it
  foreach ($role in $Roles.Keys) {
    if (Test-Inside $used[$role] $to) { $wanted[$role] = if ($held.pointers.ContainsKey($role)) { $held.pointers[$role] } else { @{ kind = 'String'; value = '' } } }
  }
  if ($used[''] -and "$($used[''].value)" -eq $set.scheme -and ((Test-Inside $mine $to) -or $wanted.Count)) {
    foreach ($name in $Named) { $wanted[$name] = $held.pointers[$name] }
  }
  $app = Get-Line $set
  $was = (Test-Path -LiteralPath $to) -or (Test-Busy $to) -or (Test-Inside $mine $to) -or $wanted.Count -or $app.is -eq 'ours'
  if (!$was) { Write-Host "$($set.title) is not installed. Nothing was changed."; return }
  if ($wanted.Count) { Set-Used $wanted }

  # step: the scheme of its name
  if (Test-Inside $mine $to) { Write-Value $Schemes $set.scheme $held.schemes[$set.scheme] }

  # step: its files, without those that a removal needs which was cut off
  $kept = @(); $last = @()
  if (Test-Path -LiteralPath $to) {
    $there = Get-Own $to
    $kept = @($there.other)
    $last = @('Remove.cmd', 'install.inf', 'VERSION.txt', 'install.ps1', "$List$Fresh", $List | Where-Object { $_ -in $there.own })
    foreach ($name in $there.own) { if ($name -notin $last) { Remove-Item -LiteralPath (Join-Path $to $name) -Force } }
  }

  # step: the record, after the last set
  if (Test-Path -LiteralPath $Root) {
    $left = @(Get-ChildItem -LiteralPath $Root -Directory -Force | Where-Object { $_.FullName -ne $to -and (Test-Path -LiteralPath (Join-Path $_.FullName $List)) })
    if (!$left) { Remove-Item -LiteralPath $Record, "$Record$Fresh" -Force -ErrorAction SilentlyContinue }
    elseif ($held.schemes.ContainsKey($set.scheme)) { $held.schemes.Remove($set.scheme); Save-Record $held }
  }

  # step: the line in Installed apps, as long as the program that it starts is whole
  if ($app.is -eq 'ours') { [Microsoft.Win32.Registry]::CurrentUser.DeleteSubKeyTree($app.path, $false) }

  # step: the last files, and the folders
  foreach ($name in $last) { Remove-Item -LiteralPath (Join-Path $to $name) -Force }
  foreach ($folder in $to, $Root) {
    if ($folder -eq $Root) { Remove-Item -LiteralPath "$to.writing" -Force -ErrorAction SilentlyContinue }
    if ((Test-Path -LiteralPath $folder) -and !@(Get-ChildItem -LiteralPath $folder -Force)) { [IO.Directory]::Delete($folder) }
  }
  Write-Host "$($set.title) is removed. You use $(Get-Title (Get-Used)) now."
  if ($kept) { Write-Host "In $to these files stay, because this program did not put them there or they were changed: $($kept -join ', ')." }
}

$code = 0
$lock = New-Object Threading.Mutex($false, 'Local\Impossible Cursors')
$mine = $false
try {
  try { $mine = $lock.WaitOne(0) } catch [Threading.AbandonedMutexException] { $mine = $true }
  if (!$mine) { throw 'Another window of this program is still at work. Finish that one first.' }
  if ($Remove) { Remove-Set $PSScriptRoot } else { Install-Set $PSScriptRoot }
} catch {
  Write-Host "$($_.Exception.Message)" -ForegroundColor Red
  Write-Host $(if ($Remove) { 'It is not removed whole. Start this again when that is repaired.' } else { 'It is not installed. Start this again when that is repaired.' })
  $code = 1
} finally {
  if ($mine) { $lock.ReleaseMutex() }
  $lock.Dispose()
}
if ($Wait -and ![Console]::IsInputRedirected) { Write-Host ''; Write-Host 'Press a key to close this window.'; [void][Console]::ReadKey($true) }
exit $code
