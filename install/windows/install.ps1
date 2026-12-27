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

function Write-Value($path, $name, $what, $was) {
  # Writes what Read-Value gave; nothing takes the value away. WAS: what this program saw there when it decided on that. Something
  # else that came since then is not ours to write over or to take away.
  $is = Read-Value $path $name
  if (!(Test-Same $is $was)) { throw "The setting '$name' in HKEY_CURRENT_USER\$path is not as it was when this looked at it, so it is left as it is. Start this again." }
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

function Test-Plain($path) {
  # A file that can be ours at all: before.json, files.sha256 and owner.txt are never a link, a folder or empty. Then the whole file is read,
  # and one line or one name of somebody else in it is enough: it stays, and nothing is written over it.
  (Test-Path -LiteralPath $path -PathType Leaf) -and !(Test-Link $path) -and (Get-Item -LiteralPath $path -Force).Length -gt 0
}

function Test-List($path) {
  # Whether a file is the list of one of our sets: its name alone does not say that.
  if (!(Test-Plain $path)) { return $false }
  try { $files = Read-List $path } catch { return $false }
  !@(@($Roles.Values) + 'install.inf', 'install.ps1' | Where-Object { !$files.ContainsKey($_) })
}

# What is being written lies in a folder of its own until it is whole. Its name is a new one each time. A file in it says whose it is
# and has the sum of the list beside it, and the list has the sum of each file: only what this chain proves is ours. No name says
# that, and no file that is empty or written by half. A run that was cut off leaves such a folder, and the next one takes it.
function Get-Owner($path, $id, $sum) { "Impossible Cursors writes $id in $(Split-Path $path -Leaf) by the list $sum, and takes it away again" }

function Write-New($path, $bytes) {
  # What was not written whole goes while it is known whose it is.
  try { [IO.File]::WriteAllBytes($path, $bytes) } catch { $why = $_; try { [IO.File]::Delete($path) } catch { }; throw $why }
}

function Get-SumOf($bytes) {
  $sha = [Security.Cryptography.SHA256]::Create()
  try { [BitConverter]::ToString($sha.ComputeHash($bytes)).Replace('-', '').ToLowerInvariant() } finally { $sha.Dispose() }
}

function New-Work($id, $listed) {
  $path = Join-Path $Root ".$id.$([Guid]::NewGuid().ToString('N'))"
  if (Test-Path -LiteralPath $path) { throw "$path is there already." }
  [void][IO.Directory]::CreateDirectory($path)
  Write-New (Join-Path $path 'owner.txt') ([Text.Encoding]::UTF8.GetBytes((Get-Owner $path $id (Get-SumOf $listed))))
  Write-New (Join-Path $path $List) $listed
  $path
}

function Get-Said($path, $id) {
  # The sum in the owner.txt of a folder, when it is as New-Work writes it.
  $file = Join-Path $path 'owner.txt'
  if (!(Test-Plain $file)) { return '' }
  $text = [IO.File]::ReadAllText($file)
  if ($text -cmatch ' by the list ([0-9a-f]{64}), ' -and $text -ceq (Get-Owner $path $id $Matches[1])) { return $Matches[1] }
  ''
}

function Read-Work($path, $id) {
  # {name: sum} of the list in such a folder, when it is the one that its owner.txt names.
  $file = Join-Path $path $List; $sum = Get-Said $path $id
  if ($sum -and (Test-Plain $file) -and (Get-Sum $file) -eq $sum) { return (Read-Known $file) }
  $null
}

function Get-Work($id) {
  # The folders for $id that say so, or that are empty.
  if (!(Test-Path -LiteralPath $Root)) { return }
  foreach ($folder in @(Get-ChildItem -LiteralPath $Root -Directory -Force)) {
    if ($folder.Name -cnotmatch "^\.$id\.[0-9a-f]{32}$" -or (Test-Link $folder.FullName)) { continue }
    if (!@(Get-ChildItem -LiteralPath $folder.FullName -Force) -or (Get-Said $folder.FullName $id)) { $folder.FullName }
  }
}

function Clear-Work($id) {
  # Takes away from them what is there as this program wrote it, and the folder when nothing else is in it.
  foreach ($path in @(Get-Work $id)) {
    $known = Read-Work $path $id
    if ($known) {
      foreach ($name in $known.Keys) { $file = Join-Path $path $name; if ((Test-Path -LiteralPath $file -PathType Leaf) -and !(Test-Link $file) -and (Get-Sum $file) -eq $known[$name]) { [IO.File]::Delete($file) } }
      if (!@(Get-ChildItem -LiteralPath $path -Force | Where-Object { $_.Name -notin 'owner.txt', $List })) { [IO.File]::Delete((Join-Path $path $List)) }
    }
    $others = @(Get-ChildItem -LiteralPath $path -Force | Where-Object { $_.Name -ne 'owner.txt' })
    if ($others) { Write-Host "$path stays, because this is not as this program wrote it: $(@($others | Where-Object { !$known -or $_.Name -ne $List } | ForEach-Object Name) -join ', '). Delete it when you do not need it."; continue }
    [IO.File]::Delete((Join-Path $path 'owner.txt')); [IO.Directory]::Delete($path)
  }
}

function Move-Over($from, $to, $sum) {
  # SUM: what lay there when it was looked at, nothing for a free place. Something else that came since then is not ours, and stays.
  $is = if (Test-Path -LiteralPath $to) { if (Test-Plain $to) { Get-Sum $to } else { 'other' } }
  if ("$is" -ne "$sum") { throw "$to is not as it was when this began, so it is left as it is. Move it away and start again." }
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

function Read-Known($path) {
  # {name: sum} of a list that may be cut off: such a line names nothing.
  $known = @{}
  if (Test-Path -LiteralPath $path -PathType Leaf) {
    foreach ($line in [IO.File]::ReadAllLines($path)) { if ($line -cmatch '^([0-9a-f]{64})  ([A-Za-z0-9][A-Za-z0-9._-]*)$') { $known[$Matches[2]] = $Matches[1] } }
  }
  $known
}

function Get-Known($folder) {
  # {name: sums} of what is known of a folder: its own list, and that of a run that was cut off.
  $known = @{}
  $lists = @(); $id = Split-Path $folder -Leaf
  if (Test-List (Join-Path $folder $List)) { $lists += Read-Known (Join-Path $folder $List) }
  foreach ($path in @(Get-Work $id)) { $said = Read-Work $path $id; if ($said) { $lists += $said } }
  foreach ($said in $lists) { foreach ($name in $said.Keys) { $known[$name] = @($known[$name]) + $said[$name] } }
  $known
}

function Get-Own($folder) {
  # Of a folder that is there: own, the files that its lists name and that are as they say, their sums, and other, all the rest. Without a
  # list every file is another's, also one with the bytes of ours.
  $known = Get-Known $folder
  $own = @(); $other = @(); $sums = @{}
  foreach ($file in @(Get-ChildItem -LiteralPath $folder -Force)) {
    $name = $file.Name
    if ($file.PSIsContainer -or (Test-Link $file.FullName)) { $other += $name; continue }
    # The sum that is judged is the one that is kept: a file that changes after this is not the one that was found to be ours.
    $sum = Get-Sum $file.FullName
    $ours = if ($name -eq $List) { (Test-List $file.FullName) -and (Get-Sum $file.FullName) -eq $sum } else { $known.ContainsKey($name) -and $known[$name] -contains $sum }
    if (!$ours) { $other += $name; continue }
    $own += $name; $sums[$name] = $sum
  }
  @{ own = $own; other = $other; sums = $sums }
}

function Remove-Own($folder, $there, $names) {
  # Deletes files that Get-Own found to be ours, and gives the names of those that are not as they were then: they stay.
  foreach ($name in $names) {
    $file = Join-Path $folder $name; if ((Test-Plain $file) -and (Get-Sum $file) -eq $there.sums[$name]) { Remove-Item -LiteralPath $file -Force } elseif (Test-Path -LiteralPath $file) { $name }
  }
}

# --- what was there before ---

function Read-Record {
  $script:Seen = ''     # the sum of the record as it was read, for the one that is written over it
  if (!(Test-Path -LiteralPath $Record)) { return @{ pointers = @{}; schemes = @{} } }
  $held = @{ pointers = @{}; schemes = @{} }
  $names = { param($row) @($row.PSObject.Properties | ForEach-Object Name | Sort-Object) -join ' ' }
  try {
    if (!(Test-Plain $Record)) { throw 'not ours' }
    $bytes = [IO.File]::ReadAllBytes($Record); $script:Seen = Get-SumOf $bytes
    $said = [Text.Encoding]::UTF8.GetString($bytes) | ConvertFrom-Json
    if ((& $names $said) -cne 'pointers schemes') { throw 'not ours' }
    foreach ($part in 'pointers', 'schemes') {
      foreach ($row in @($said.$part)) {
        if ((& $names $row) -cnotin 'name there', 'kind name there value') { throw 'not ours' }
        $held[$part][$row.name] = if ($row.there) { @{ kind = $row.kind; value = $row.value } } else { $null }
      }
    }
  } catch { throw "$Record is not a file of this program, and it should say which pointers you had. Move it away and start again. Nothing was changed." }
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
  $bytes = [Text.Encoding]::UTF8.GetBytes((ConvertTo-Json $said -Depth 5))
  $work = New-Work 'record' ([Text.Encoding]::ASCII.GetBytes("$(Get-SumOf $bytes)  before.json`n")); $new = Join-Path $work 'before.json'
  Write-New $new $bytes; Move-Over $new $Record $Seen     # the old one stays until the new one is whole
  Clear-Work 'record'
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

function Set-Used($wanted, $before) {
  # Writes these pointers over the ones of BEFORE and lets Windows read them. When one is not taken, the others go back.
  $done = @()
  try {
    foreach ($name in $wanted.Keys | Sort-Object) { if (Test-Same $before[$name] $wanted[$name]) { continue }; $done += $name; Write-Value $Pointers $name $wanted[$name] $before[$name] }
    Update-Pointers
  } catch {
    $why = "$_"
    foreach ($name in $done) {
      try { Write-Value $Pointers $name $before[$name] $wanted[$name] } catch { if (!(Test-Same (Read-Value $Pointers $name) $before[$name])) { $why += " The pointer '$name' was not set back." } }
    }
    try { Update-Pointers } catch { }
    throw $why
  }
}

# The values of a line in Installed apps, in the order in which they are written. They go the other way round: the first says whose it is.
$LineNames = 'InstallLocation', 'DisplayName', 'DisplayVersion', 'DisplayIcon', 'Publisher', 'URLInfoAbout', 'UninstallString', 'QuietUninstallString', 'EstimatedSize', 'NoModify', 'NoRepair'

function Get-Line($set) {
  # The line of a set in Installed apps: ours, none, or that of another program with the same name, and what is in it.
  $app = "$Apps\Impossible Cursors $($set.id)"; $was = @{}
  $key = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey($app)
  if (!$key) { return @{ path = $app; is = 'none'; was = $was } }
  try { $more = $key.SubKeyCount; $all = @($key.GetValueNames()) } finally { $key.Close() }
  foreach ($name in $all) { $was[$name] = Read-Value $app $name }
  @{ path = $app; is = if (!($more + $all.Count) -or ($was['InstallLocation'] -and "$($was['InstallLocation'].value)" -eq $set.folder)) { 'ours' } else { 'foreign' }; was = $was }
}

function Confirm-Line($set, $app) {
  # The line is still as it was.
  $is = Get-Line $set
  foreach ($name in @($is.was.Keys) + @($app.was.Keys)) {
    if (!(Test-Same $is.was[$name] $app.was[$name])) { throw "The line of this name in Installed apps changed while this waited or wrote ('$name' in HKEY_CURRENT_USER\$($app.path)). It is left as it is. Start this again." }
  }
}

function Remove-Line($app) {
  # Takes away the values that this program writes, as they were, and the line when nothing else is in it.
  $left = @()
  foreach ($name in $LineNames[($LineNames.Count - 1)..0]) { if ($app.was[$name]) { try { Write-Value $app.path $name $null $app.was[$name] } catch { $left += "$_" } } }
  $key = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey($app.path)
  if (!$key) { return }
  try { $more = @($key.GetValueNames()) + @($key.GetSubKeyNames()) } finally { $key.Close() }
  if ($more) { Write-Host "The line in Installed apps stays, because this in it is not from this program or was changed: $($more -join ', ') in HKEY_CURRENT_USER\$($app.path). $left" }
  else { [Microsoft.Win32.Registry]::CurrentUser.DeleteSubKey($app.path, $false) }
}

# --- the two ways ---

function Get-State($set) {
  # What is there now, or why nothing can be installed beside it. It is asked before the question and once more after it, because
  # nobody knows how long an answer takes and what happens until then.
  $to = $set.folder
  foreach ($folder in $Root, $to) { if (Test-Link $folder) { throw "$folder is a link to another place. Nothing was changed." } }
  $there = $null
  if (Test-Path -LiteralPath $to) {
    $there = Get-Own $to
    if ($there.other) { throw "In $to there is something that this program did not put there: $($there.other -join ', '). Move it away and start again. Nothing was changed." }
  }
  $app = Get-Line $set
  if ($app.is -eq 'foreign') { throw "Another program has a line of this name in Installed apps: HKEY_CURRENT_USER\$($app.path). Nothing was changed." }
  $used = Get-Used; $ours = @{}
  foreach ($role in $Roles.Keys) { $ours[$role] = Test-Ours $used[$role] }
  foreach ($name in $Named) { $ours[$name] = $used[''] -and (Test-Ours (Read-Value $Schemes $used[''].value)) }
  @{ there = $there; app = $app; old = Read-Value $Schemes $set.scheme; used = $used; ours = $ours; held = Read-Record }
}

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
  $now = Get-State $set
  $paths = [ordered]@{}
  foreach ($role in $Roles.Keys) { $paths[$role] = @{ kind = 'ExpandString'; value = Join-Path $to $Roles[$role] } }
  $scheme = @{ kind = 'ExpandString'; value = @($paths.Values | ForEach-Object { $_.value }) -join ',' }

  Write-Host "You use $(Get-Title $now.used) now. This installs $($set.title) and uses it, only for you."
  if ($now.old -and !(Test-Inside $now.old $to)) { Write-Host "There is a scheme '$($set.scheme)' already. It is kept, and comes back when you remove this set." }
  if (!$Yes) {
    $answer = Read-Host 'Go on? [Y/n]'
    if ($answer -and $answer -notmatch '^\s*(y|yes)?\s*$') { Write-Host 'Nothing was changed.'; return }
    $asked = $now; Confirm-Line $set $asked.app; $now = Get-State $set
    if (!(Test-Same $now.old $asked.old)) { throw "A scheme '$($set.scheme)' came or changed while this waited for the answer. It is left as it is. Start this again, and it is kept. Nothing was changed." }
  }
  $there = $now.there; $app = $now.app; $old = $now.old; $used = $now.used; $held = $now.held

  # step: the files, first all of them in a folder of their own. Their list comes first, so after a power cut each is still known.
  [void][IO.Directory]::CreateDirectory($Root)
  if ($from.TrimEnd('\') -ne $to) {
    [void][IO.Directory]::CreateDirectory($to)
    $work = New-Work $set.id ([IO.File]::ReadAllBytes((Join-Path $from $List)))
    foreach ($name in $files.Keys) {
      $new = Join-Path $work $name
      Write-New $new ([IO.File]::ReadAllBytes((Join-Path $from $name)))     # without the mark of a download
      if ((Get-Sum $new) -ne $files[$name]) { [IO.File]::Delete($new); throw "$name was not written whole. Is the disk full?" }
    }
  }

  # step: what was there before, for every pointer that is not one of ours already
  foreach ($name in $used.Keys) { if (!$now.ours[$name]) { $held.pointers[$name] = $used[$name] } }
  if (!(Test-Inside $old $to)) { $held.schemes[$set.scheme] = $old }
  Save-Record $held

  # step: the files take their places
  if ($from.TrimEnd('\') -ne $to) {
    foreach ($name in $files.Keys) { Move-Over (Join-Path $work $name) (Join-Path $to $name) $(if ($there) { $there.sums[$name] }) }
    if ($there) { [void](Remove-Own $to $there @($there.own | Where-Object { !$files.ContainsKey($_) -and $_ -ne $List })) }
    Move-Over (Join-Path $work $List) (Join-Path $to $List) $(if ($there) { $there.sums[$List] })
    Clear-Work $set.id
  }

  # step: the scheme, and a line in Installed apps
  Write-Value $Schemes $set.scheme $scheme $old
  Confirm-Line $set $app
  $run = "`"$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe`" -NoProfile -ExecutionPolicy Bypass -File `"$(Join-Path $to 'install.ps1')`" -Remove"
  $size = [int]((Get-ChildItem -LiteralPath $to | Measure-Object -Property Length -Sum).Sum / 1KB)
  foreach ($row in @(@('InstallLocation', $to), @('DisplayName', "$($set.title) pointers, Impossible Cursors"), @('DisplayVersion', $set.version), @('DisplayIcon', (Join-Path $to 'arrow.cur')), @('Publisher', 'Impossible Cursors'),
      @('URLInfoAbout', 'https://cursors.impossibleos.co/'), @('UninstallString', "$run -Wait"), @('QuietUninstallString', $run))) {
    Write-Value $app.path $row[0] @{ kind = 'String'; value = $row[1] } $app.was[$row[0]]
  }
  foreach ($row in @(@('EstimatedSize', $size), @('NoModify', 1), @('NoRepair', 1))) { Write-Value $app.path $row[0] @{ kind = 'DWord'; value = $row[1] } $app.was[$row[0]] }

  # step: use it
  $wanted = @{ '' = @{ kind = 'String'; value = $set.scheme }; 'Scheme Source' = @{ kind = 'DWord'; value = 1 } }
  foreach ($role in $Roles.Keys) { $wanted[$role] = $paths[$role] }
  Set-Used $wanted $used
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
  $was = (Test-Path -LiteralPath $to) -or @(Get-Work $set.id).Count -or (Test-Inside $mine $to) -or $wanted.Count -or $app.is -eq 'ours'
  if (!$was) { Write-Host "$($set.title) is not installed. Nothing was changed."; return }
  if ($wanted.Count) { Set-Used $wanted $used }

  # step: the scheme of its name
  if (Test-Inside $mine $to) { Write-Value $Schemes $set.scheme $held.schemes[$set.scheme] $mine }

  # step: its files, without those that a removal needs which was cut off
  $kept = @(); $last = @()
  if (Test-Path -LiteralPath $to) {
    $there = Get-Own $to
    $kept = @($there.other)
    $last = @('Remove.cmd', 'install.inf', 'VERSION.txt', 'install.ps1', $List | Where-Object { $_ -in $there.own })
    $kept += @(Remove-Own $to $there @($there.own | Where-Object { $_ -notin $last }))
  }

  # step: the record, after the last set
  if (Test-Path -LiteralPath $Root) {
    $left = @(Get-ChildItem -LiteralPath $Root -Directory -Force | Where-Object { $_.FullName -ne $to -and !$_.Name.StartsWith('.') -and (Test-Path -LiteralPath (Join-Path $_.FullName $List)) })
    if (!$left) { if (Remove-Own $Root @{ sums = @{ 'before.json' = $Seen } } 'before.json') { Write-Host "$Record stays, because it is not as it was when this began." } }
    elseif ($held.schemes.ContainsKey($set.scheme)) { $held.schemes.Remove($set.scheme); Save-Record $held }
  }

  # step: the line in Installed apps, as long as the program that it starts is whole
  if ($app.is -eq 'ours') { Remove-Line $app }

  # step: the last files, and the folders
  if ($last) { $kept += @(Remove-Own $to $there $last) }
  Clear-Work $set.id; Clear-Work 'record'
  foreach ($folder in $to, $Root) {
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
