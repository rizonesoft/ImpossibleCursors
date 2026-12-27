# Installs and removes packed sets as a person does and compares every value of the registry and every file.
#   pwsh tests/install_windows.ps1 -Sets <folder with extracted archives> [-Shell powershell.exe] [-Real]
# Without -Real all of it happens in a part of the registry of its own and in a folder of its own, so nobody's pointers
# change. -Real is for a machine that is thrown away: there Windows also has to draw the arrow of the set.
param([Parameter(Mandatory)][string]$Sets, [string]$Shell = 'powershell.exe', [switch]$Real, [string]$One = 'mac', [string]$Other = 'desktop')
$ErrorActionPreference = 'Stop'
if ($Real -and $env:RUNNER_ENVIRONMENT -ne 'github-hosted') { throw '-Real changes the pointers of this person: only for a machine of GitHub' }
$work = Join-Path ([IO.Path]::GetTempPath()) "impossible cursors $([Guid]::NewGuid().ToString('N').Substring(0, 8))"
$place = "Software\ImpossibleCursorsTest\$([Guid]::NewGuid().ToString('N'))"
$base = if ($Real) { '' } else { "$place\" }
$user = [Microsoft.Win32.Registry]::CurrentUser
[void][IO.Directory]::CreateDirectory($work)
$local = if ($Real) { $env:LOCALAPPDATA } else { Join-Path $work 'local' }
[void][IO.Directory]::CreateDirectory($local)
$root = Join-Path $local 'Impossible Cursors'
$names = 'Arrow', 'Help', 'AppStarting', 'Wait', 'Crosshair', 'IBeam', 'NWPen', 'No', 'SizeNS', 'SizeWE', 'SizeNWSE', 'SizeNESW', 'SizeAll', 'UpArrow', 'Hand', 'Pin', 'Person'
$files = 'arrow.cur', 'help.cur', 'working.ani', 'busy.ani', 'crosshair.cur', 'text.cur', 'pen.cur', 'unavailable.cur', 'vertical.cur', 'horizontal.cur', 'nwse.cur', 'nesw.cur', 'move.cur', 'alternate.cur', 'hand.cur', 'pin.cur', 'person.cur'

# Starts the installer in a process of its own. LINE: the process ends there, as by a power cut. MINE: it goes on, and a person has
# written this file just before.
$starter = Join-Path $work 'start.ps1'
@'
param([string]$Script, [string]$Part, [int]$Line, [string]$Mine, [switch]$Remove, [switch]$Yes)
if ($Part) {
  Add-Type -Namespace Test -Name Part -MemberDefinition '[DllImport("advapi32.dll")] public static extern int RegOverridePredefKey(IntPtr key, IntPtr other); [DllImport("advapi32.dll", CharSet = CharSet.Unicode)] public static extern int RegOpenKeyExW(IntPtr key, string name, int options, int access, out IntPtr result);'
  $opened = [IntPtr]::Zero; $me = [IntPtr]::new(-2147483647)
  if ([Test.Part]::RegOpenKeyExW($me, $Part, 0, 0xF003F, [ref]$opened) -or [Test.Part]::RegOverridePredefKey($me, $opened)) { Write-Output 'NO PART'; exit 99 }
  $sign = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey('This is a test')
  if (!$sign) { Write-Output 'NOT THE PART'; exit 99 }
  $sign.Close()
}
$global:late = $Mine; $global:put = $false
if ($Line) { [void](Set-PSBreakpoint -Script $Script -Line $Line -Action { if (!$global:late) { [Environment]::Exit(77) }; if (!$global:put) { $global:put = $true; [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($global:late)); [IO.File]::WriteAllText($global:late, 'mine') } }) }
& $Script -Remove:$Remove -Yes:$Yes
exit $LASTEXITCODE
'@ | Set-Content -LiteralPath $starter -Encoding ascii
if (!$Real) { $user.CreateSubKey("${base}This is a test").Close() }

function Start-Installer($folder, [switch]$Remove, [int]$Line, [string]$Mine, [string]$Answer) {
  $words = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $starter, '-Script', (Join-Path $folder 'install.ps1'))
  if (!$Real) { $words += '-Part', $place }
  if ($Line) { $words += '-Line', $Line }
  if ($Mine) { $words += '-Mine', $Mine }
  if ($Remove) { $words += '-Remove' }
  if (!$Answer) { $words += '-Yes' }
  $before = $env:LOCALAPPDATA; $env:LOCALAPPDATA = $local
  try { $script:said = (($(if ($Answer) { $Answer } else { '' }) | & $Shell @words 2>&1) -join "`n") } finally { $env:LOCALAPPDATA = $before }
  if ($LASTEXITCODE -eq 99) { throw $script:said }
  $LASTEXITCODE
}

function Read-All {
  # Every value of the pointers, the schemes and our lines in Installed apps, with its kind.
  $all = [ordered]@{}
  foreach ($path in 'Control Panel\Cursors', 'Control Panel\Cursors\Schemes') {
    $key = $user.OpenSubKey("$base$path"); if (!$key) { continue }
    foreach ($name in ($key.GetValueNames() | Sort-Object)) { $all["$path|$name"] = "$($key.GetValueKind($name)) $($key.GetValue($name, $null, 'DoNotExpandEnvironmentNames'))" }
    $key.Close()
  }
  $apps = $user.OpenSubKey("${base}Software\Microsoft\Windows\CurrentVersion\Uninstall")
  if ($apps) { foreach ($name in $apps.GetSubKeyNames()) { if ($name -like 'Impossible*') { $all["app|$name"] = '' } }; $apps.Close() }
  $all
}
function Show($all) { ($all.Keys | ForEach-Object { "$_ = $($all[$_])" }) -join "`n" }
function Same($what, $one, $two) {
  $other = @(Compare-Object @((Show $one) -split "`n") @((Show $two) -split "`n") | ForEach-Object { "$($_.SideIndicator) $($_.InputObject)" })
  if ($other) { throw "$what`: the registry is another (<= before, => now): $($other -join '; '). It said: $said" }
}
function Is($what, $holds) { if (!$holds) { throw "$what. It said: $said" } ; $script:count++ }
function Set-Role($name, $value, $kind = 'ExpandString') { $key = $user.CreateSubKey("${base}Control Panel\Cursors"); if ($null -eq $value) { $key.DeleteValue($name, $false) } else { $key.SetValue($name, $value, $kind) }; $key.Close() }
function Get-Role($name) { $key = $user.OpenSubKey("${base}Control Panel\Cursors"); try { $key.GetValue($name, $null, 'DoNotExpandEnvironmentNames') } finally { $key.Close() } }

function Set-Start($kind) {
  # The three people: nothing was ever chosen, a scheme of Windows, and pointers of their own under a name of their own.
  $user.DeleteSubKeyTree("${base}Control Panel\Cursors\Schemes", $false)
  foreach ($name in $names + '', 'Scheme Source') { Set-Role $name $null }
  $folder = '%SystemRoot%\cursors'
  if ($kind -eq 'windows') {
    foreach ($name in $names) { Set-Role $name "$folder\aero_arrow.cur" }
    Set-Role '' 'Windows Aero' 'String'; Set-Role 'Scheme Source' 2 'DWord'
  }
  if ($kind -eq 'own') {
    foreach ($name in $names) { Set-Role $name "$env:SystemRoot\Cursors\arrow_r.cur" $(if ($name -eq 'Hand') { 'String' } else { 'ExpandString' }) }
    Set-Role 'Pin' ''; Set-Role '' 'My pointers, "red"' 'String'; Set-Role 'Scheme Source' 1 'DWord'
    $key = $user.CreateSubKey("${base}Control Panel\Cursors\Schemes"); $key.SetValue('My pointers, "red"', (',' * 16)); $key.Close()
  }
}

function Confirm-Installed($set) {
  $from = Join-Path $Sets $set; $to = Join-Path $root $set
  for ($i = 0; $i -lt 17; $i++) { if ((Get-Role $names[$i]) -cne (Join-Path $to $files[$i])) { throw "$set`: $($names[$i]) is $(Get-Role $names[$i])" } }
  if ((Get-Role '') -cne "Impossible $($set -replace '(?<=mac|desktop)-', ' ' -replace '(?<=yellow)-', ' ')") { throw "$set`: the scheme is $(Get-Role '')" }
  $key = $user.OpenSubKey("${base}Control Panel\Cursors\Schemes"); $scheme = $key.GetValue((Get-Role ''), $null, 'DoNotExpandEnvironmentNames'); $key.Close()
  if ($scheme -cne (($files | ForEach-Object { Join-Path $to $_ }) -join ',')) { throw "$set`: the scheme has other files: $scheme" }
  $here = @(Get-ChildItem -LiteralPath $to -Force | ForEach-Object Name | Sort-Object); $there = @(Get-ChildItem -LiteralPath $from -Force | ForEach-Object Name | Sort-Object)
  if (($here -join ' ') -cne ($there -join ' ')) { throw "$set`: other files: $here" }
  foreach ($name in $here) { if ((Get-FileHash -LiteralPath (Join-Path $to $name)).Hash -ne (Get-FileHash -LiteralPath (Join-Path $from $name)).Hash) { throw "$set`: another $name" } }
  if ($Real) { Confirm-Drawn (Join-Path $from 'arrow.cur') }
  $script:count++
}

function Confirm-Drawn($file) {
  # The arrow that Windows gives every program now, drawn beside the one of the file in the same size.
  if (!('Test.Drawn' -as [type])) {
    Add-Type -Namespace Test -Name Drawn -MemberDefinition @"
[DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern IntPtr LoadImageW(IntPtr module, IntPtr name, uint type, int wide, int high, uint how);
[DllImport("user32.dll", CharSet = CharSet.Unicode, EntryPoint = "LoadImageW")] public static extern IntPtr LoadFileW(IntPtr module, string name, uint type, int wide, int high, uint how);
[DllImport("user32.dll")] static extern bool DrawIconEx(IntPtr dc, int x, int y, IntPtr icon, int wide, int high, uint step, IntPtr brush, uint how);
[DllImport("user32.dll")] static extern IntPtr GetDC(IntPtr window);
[DllImport("gdi32.dll")] static extern IntPtr CreateCompatibleDC(IntPtr dc);
[DllImport("gdi32.dll")] static extern IntPtr SelectObject(IntPtr dc, IntPtr what);
[DllImport("gdi32.dll")] static extern IntPtr CreateDIBSection(IntPtr dc, int[] head, uint use, out IntPtr bits, IntPtr section, uint offset);
public static string Picture(IntPtr cursor, int size) {
  if (cursor == IntPtr.Zero) return "none";
  IntPtr bits, dc = CreateCompatibleDC(GetDC(IntPtr.Zero)), map = CreateDIBSection(dc, new int[] {40, size, -size, 1 | (32 << 16), 0, 0, 0, 0, 0, 0, 0}, 0, out bits, IntPtr.Zero, 0);
  SelectObject(dc, map); DrawIconEx(dc, 0, 0, cursor, size, size, 0, IntPtr.Zero, 3);
  byte[] all = new byte[size * size * 4]; Marshal.Copy(bits, all, 0, all.Length); int set = 0; foreach (byte b in all) if (b != 0) set++;
  using (var sha = System.Security.Cryptography.SHA256.Create()) return set + " " + BitConverter.ToString(sha.ComputeHash(all));
}
"@
  }
  $drawn = [Test.Drawn]::Picture([Test.Drawn]::LoadImageW([IntPtr]::Zero, [IntPtr]::new(32512), 2, 0, 0, 0x8000), 32)
  $wanted = [Test.Drawn]::Picture([Test.Drawn]::LoadFileW([IntPtr]::Zero, $file, 2, 32, 32, 0x10), 32)
  if ($drawn -ne $wanted -or $drawn.StartsWith('0 ')) { throw "Windows draws another arrow than $file`: $drawn, not $wanted" }
  $script:count++
}

$count = 0
$first = Join-Path $Sets $One; $second = Join-Path $Sets $Other
$installed = Join-Path $root $One
try {
  # Each set, for each of the three people, on and off again, from the download and from the installed folder.
  foreach ($kind in 'none', 'windows', 'own') {
    foreach ($set in (Get-ChildItem -LiteralPath $Sets -Directory | ForEach-Object Name)) {
      if ($kind -ne 'own' -and $set -ne $One) { continue }
      Set-Start $kind; $before = Read-All
      Is "$set does not install" ((Start-Installer (Join-Path $Sets $set)) -eq 0); Confirm-Installed $set
      Is 'It is not in Installed apps' (Read-All).Contains("app|Impossible Cursors $set")
      Is "$set does not install twice" ((Start-Installer (Join-Path $Sets $set)) -eq 0); Confirm-Installed $set
      Is "$set does not go" ((Start-Installer (Join-Path $root $set) -Remove) -eq 0); Same "$set, $kind" $before (Read-All)
      Is 'The folder stays' (!(Test-Path -LiteralPath $root))
      Is "$set, which is gone, does not say so" ((Start-Installer (Join-Path $Sets $set) -Remove) -eq 0 -and $said -like '*is not installed*'); Same "$set, twice" $before (Read-All)
    }
  }
  # No changes nothing.
  Set-Start 'own'; $before = Read-All
  Is 'No is not no' ((Start-Installer $first -Answer 'n') -eq 0 -and $said -like '*Nothing was changed*'); Same 'no' $before (Read-All); Is 'No left files' (!(Test-Path -LiteralPath $root))
  # Two sets, removed in both orders.
  foreach ($order in @(@($first, $second), @($second, $first))) {
    [void](Start-Installer $first); [void](Start-Installer $second); Confirm-Installed $Other
    [void](Start-Installer $order[0] -Remove)
    if ($order[0] -eq $first) { Confirm-Installed $Other }
    [void](Start-Installer $order[1] -Remove); Same "two sets, $($order[0]) first" $before (Read-All); $count++
  }
  # Another set that was chosen between two of ours comes back.
  [void](Start-Installer $first)
  foreach ($name in $names) { Set-Role $name 'C:\other\blue.cur' }; Set-Role '' 'Blue' 'String'
  [void](Start-Installer $second); [void](Start-Installer $second -Remove)
  Is 'The set chosen between two of ours is lost' ((Get-Role 'Arrow') -eq 'C:\other\blue.cur' -and (Get-Role 'Person') -eq 'C:\other\blue.cur' -and (Get-Role '') -eq 'Blue')
  [void](Start-Installer $first -Remove); Is 'Removing a set that is not used changed the pointers' ((Get-Role 'Hand') -eq 'C:\other\blue.cur')
  # One pointer that was exchanged stays, the other 16 go back.
  Set-Start 'own'; $before = Read-All; [void](Start-Installer $first); Set-Role 'Hand' 'C:\other\hand.cur'; [void](Start-Installer $first -Remove)
  Is 'The exchanged pointer is lost' ((Get-Role 'Hand') -eq 'C:\other\hand.cur'); Set-Role 'Hand' "$env:SystemRoot\Cursors\arrow_r.cur" 'String'; Same 'the other 16' $before (Read-All)
  # A scheme of the same name, as install.inf writes it, is named and comes back.
  $key = $user.CreateSubKey("${base}Control Panel\Cursors\Schemes"); $key.SetValue("Impossible $One", 'C:\Windows\Cursors\old.cur' + (',' * 16)); $key.Close(); $before = Read-All
  Is 'The scheme of this name is not named' ((Start-Installer $first) -eq 0 -and $said -like '*There is a scheme*'); [void](Start-Installer $first -Remove); Same 'a scheme of the same name' $before (Read-All)
  # What is not ours is not touched: a file nobody knows, a file that was changed, a folder without a list, a link.
  [void](Start-Installer $first); $held = Read-All
  Set-Content -LiteralPath (Join-Path $installed 'mine.txt') 'mine'; Add-Content -LiteralPath (Join-Path $installed 'hand.cur') 'x'
  Is 'It wrote over what is not its own' ((Start-Installer $first) -eq 1 -and $said -like '*hand.cur*mine.txt*'); Same 'foreign files' $held (Read-All)
  Is 'The removal does not name what stays' ((Start-Installer $first -Remove) -eq 0 -and $said -like '*hand.cur*mine.txt*'); Same 'removal beside foreign files' $before (Read-All)
  Is 'The removal took what is not its own' ((@(Get-ChildItem -LiteralPath $installed | ForEach-Object Name | Sort-Object) -join ' ') -eq 'hand.cur mine.txt')
  Is 'It took a folder that is not its own' ((Start-Installer $first) -eq 1); Same 'a folder with foreign files' $before (Read-All)
  Remove-Item -LiteralPath $installed -Recurse
  # The same files, copied by hand: no list of ours names them. An empty folder holds nothing of anybody.
  Copy-Item -LiteralPath $first -Destination $installed -Recurse; Remove-Item -LiteralPath (Join-Path $installed 'files.sha256')
  Is 'It took a folder without a list' ((Start-Installer $first) -eq 1 -and $said -like '*hand.cur*'); Same 'a folder without a list' $before (Read-All)
  Is 'The removal took files that no list names' ((Start-Installer $first -Remove) -eq 0 -and @(Get-ChildItem -LiteralPath $installed).Count -eq @(Get-ChildItem -LiteralPath $first).Count - 1)
  Remove-Item -LiteralPath $installed -Recurse
  # A copy that a person keeps beside a pointer.
  [void](Start-Installer $first); $copy = Join-Path $installed 'arrow.cur.new'; Set-Content -LiteralPath $copy 'mine'
  Is 'It wrote over a copy of a person' ((Start-Installer $first) -eq 1 -and $said -like '*arrow.cur.new*'); Is 'The removal took a copy of a person' ((Start-Installer $first -Remove) -eq 0 -and (Get-Content -LiteralPath $copy) -eq 'mine')
  Remove-Item -LiteralPath $installed -Recurse; Same 'a copy of a person' $before (Read-All)
  # A file of a person whose name is one that this program gives too, in an installed set and in a folder of their own.
  foreach ($name in 'arrow.cur.impossible-new', 'files.sha256.impossible-new', 'new.impossible-new', 'files.sha256') {
    foreach ($there in $true, $false) {
      if ($there -and $name -eq 'files.sha256') { continue }
      if ($there) { [void](Start-Installer $first) } else { [void][IO.Directory]::CreateDirectory($installed) }
      $copy = Join-Path $installed $name; Set-Content -LiteralPath $copy 'mine'
      Is "It wrote over $name of a person" ((Start-Installer $first) -eq 1 -and $said -like "*$name*" -and (Get-Content -LiteralPath $copy) -eq 'mine')
      [void](Start-Installer $first -Remove); Is "The removal took $name of a person" ((Get-Content -LiteralPath $copy) -eq 'mine')
      Remove-Item -LiteralPath $root -Recurse; Same "$name of a person" $before (Read-All)
    }
  }
  # A file of a person that comes after a run was cut off, in the set and in the folder that was left; and a folder and a record of theirs
  # with names as this program gives them.
  $lines = Get-Content -LiteralPath (Join-Path $first 'install.ps1'); $cut = 1 + [array]::IndexOf($lines, ($lines | Where-Object { $_ -like '*what was there before, for every pointer*' })) + 1
  foreach ($again in 'install', 'remove') {
    Is 'The run was not cut off' ((Start-Installer $first -Line $cut) -eq 77); $left = @(Get-ChildItem -LiteralPath $root -Directory -Force | Where-Object Name -like '.*')[0].FullName
    foreach ($copy in (Join-Path $installed 'arrow.cur.impossible-new'), (Join-Path $left 'mine.txt')) { Set-Content -LiteralPath $copy 'mine' }
    $changed = Join-Path $left 'hand.cur'; Add-Content -LiteralPath $changed 'x'; $sum = (Get-FileHash -LiteralPath $changed).Hash; [IO.File]::WriteAllBytes((Join-Path $left 'help.cur'), [byte[]]@()); [IO.File]::WriteAllBytes((Join-Path $left 'last'), [byte[]]@()); Set-Content -LiteralPath (Join-Path $left 'before.json') '{"pointers": [], "schemes": []}'
    if ($again -eq 'install') { Is 'It took a file that came after a cut' ((Start-Installer $first) -eq 1 -and $said -like '*arrow.cur.impossible-new*') } else { [void](Start-Installer $first -Remove) }
    Is 'A file that came after a cut is gone' ((Get-Content -LiteralPath (Join-Path $installed 'arrow.cur.impossible-new')) -eq 'mine'); Remove-Item -LiteralPath $installed -Recurse
    Is 'It does not go on beside such a file' ((Start-Installer $first) -eq 0 -and (Start-Installer $first -Remove) -eq 0); Is 'A file in the folder that was left is gone' ((Get-Content -LiteralPath (Join-Path $left 'mine.txt')) -eq 'mine')
    Is 'A file that was changed in the folder that was left is gone' ((Get-FileHash -LiteralPath $changed).Hash -eq $sum); Is 'More than the files of a person was left' ((@(Get-ChildItem -LiteralPath $left | ForEach-Object Name | Sort-Object) -join ' ') -eq 'before.json files.sha256 hand.cur help.cur last mine.txt owner.txt')
    Remove-Item -LiteralPath $root -Recurse; Same "a file after a cut, then $again" $before (Read-All)
  }
  $theirs = Join-Path $root ".$One.$('a' * 32)"; [void][IO.Directory]::CreateDirectory($theirs); foreach ($name in 'owner.txt', 'last', 'files.sha256') { Set-Content -LiteralPath (Join-Path $theirs $name) 'mine' }
  Is 'A folder of a person stops it' ((Start-Installer $first) -eq 0 -and (Start-Installer $first -Remove) -eq 0); Is 'A folder of a person was changed' (@(Get-ChildItem -LiteralPath $theirs | Where-Object { (Get-Content -LiteralPath $_.FullName) -eq 'mine' }).Count -eq 3)
  Remove-Item -LiteralPath $root -Recurse; Same 'names of ours beside the sets' $before (Read-All)
  # Each name that this program gives a file, where a person has something of that name: empty, foreign, ours and more in it, a link to
  # a whole one, and a folder. It stays as it is through an install and a removal. A link needs a right that not every user has.
  $whole = Join-Path $work 'whole'
  function As-Is($path) { $it = Get-Item -LiteralPath $path -Force; "$($it.Attributes) " + $(if ($it.PSIsContainer) { @(Get-ChildItem -LiteralPath $path -Force).Count } else { (Get-FileHash -LiteralPath $path).Hash }) + ' ' + (Get-FileHash -LiteralPath $whole).Hash }
  foreach ($name in 'record', 'list', 'owner', 'staged') {
    foreach ($kind in 'empty', 'foreign', 'mixed', 'link', 'folder') {
      $ends = 1; $removed = 1; $more = "`r`nmine"
      switch ($name) {
        'record' { $at = Join-Path $root 'before.json'; [void][IO.Directory]::CreateDirectory($root); [IO.File]::WriteAllText($whole, '{"pointers": [], "schemes": []}'); $more = $null }
        'list' { $at = Join-Path $installed 'files.sha256'; [void][IO.Directory]::CreateDirectory($installed); [IO.File]::Copy((Join-Path $first 'files.sha256'), $whole, $true); $removed = 0 }
        default {
          Is 'The run was not cut off' ((Start-Installer $first -Line $cut) -eq 77); Remove-Item -LiteralPath $installed -Recurse; $ends = 0; $removed = 0
          $left = @(Get-ChildItem -LiteralPath $root -Directory -Force | Where-Object Name -like '.*')[0].FullName; $at = Join-Path $left $(if ($name -eq 'owner') { 'owner.txt' } else { 'files.sha256' })
          [IO.File]::Copy($at, $whole, $true); [IO.File]::Delete($at)
        }
      }
      $held = [IO.File]::ReadAllText($whole)
      switch ($kind) {
        'empty' { [IO.File]::WriteAllText($at, '') }
        'foreign' { [IO.File]::WriteAllText($at, 'mine') }
        'mixed' { [IO.File]::WriteAllText($at, $(if ($more) { $held + $more } else { '{"pointers": [], "schemes": [], "mine": 1}' })) }
        'link' { try { [void](New-Item -ItemType SymbolicLink -Path $at -Target $whole -ErrorAction Stop) } catch { Write-Host "No right to make a link: $name is not tried behind one."; $at = $null } }
        'folder' { [void][IO.Directory]::CreateDirectory($at) }
      }
      if ($at) {
        $was = As-Is $at
        Is "$name, ${kind}: the install" ((Start-Installer $first) -eq $ends -and (As-Is $at) -eq $was)
        Is "$name, ${kind}: the removal" ((Start-Installer $first -Remove) -eq $removed -and (As-Is $at) -eq $was)
      }
      Remove-Item -LiteralPath $root -Recurse -Force; Same "$name, $kind" $before (Read-All)
    }
  }
  # A file of a person that comes while the installer waits for the answer, or just before it writes: on a free place, and in the place
  # of one of ours.
  function Get-LineOf($text) { $at = @(0..($lines.Count - 1) | Where-Object { $lines[$_].Contains($text) }); Is "One line with $text" ($at.Count -eq 1); $at[0] + 1 }
  foreach ($name in 'before.json', 'arrow.cur') {
    $at = if ($name -eq 'arrow.cur') { Join-Path $installed $name } else { Join-Path $root $name }
    foreach ($when in 'question', 'write') {
      $line = Get-LineOf $(if ($when -eq 'question') { '$answer = Read-Host' } elseif ($name -eq 'arrow.cur') { 'foreach ($name in $files.Keys) { Move-Over' } else { 'Move-Over $new $Record' })
      foreach ($there in $false, $true) {
        if ($there) { [void](Start-Installer $first); [IO.File]::Copy($at, $whole, $true) }
        $ends = Start-Installer $first -Line $line -Mine $at -Answer 'y'
        Is "$name of a person that came at the $when was written over, ours there before: $there" ($ends -eq 1 -and $said -like "*$name*" -and [IO.File]::ReadAllText($at) -ceq 'mine')
        if ($there) { [IO.File]::Copy($whole, $at, $true) } else { [IO.File]::Delete($at) }
        Is "It does not go on after $name at the $when" ((Start-Installer $first) -eq 0 -and (Start-Installer $first -Remove) -eq 0); Same "$name at the $when, $there" $before (Read-All)
      }
    }
  }
  # Pointers of a person in a folder beside ours come back.
  $personal = Join-Path $root 'Personal\arrow.cur'; [void][IO.Directory]::CreateDirectory((Split-Path $personal)); Copy-Item -LiteralPath (Join-Path $first 'arrow.cur') -Destination $personal
  $held = Get-Role 'Arrow'; Set-Role 'Arrow' $personal; $own = Read-All; [void](Start-Installer $first); Confirm-Installed $One; [void](Start-Installer $first -Remove); Same 'pointers of a person beside ours' $own (Read-All)
  Is 'The folder of a person is gone' (Test-Path -LiteralPath $personal); Set-Role 'Arrow' $held; Same 'the start' $before (Read-All); Remove-Item -LiteralPath $root -Recurse
  # A line of another program in Installed apps with our name.
  $line = "${base}Software\Microsoft\Windows\CurrentVersion\Uninstall\Impossible Cursors $One"
  $key = $user.CreateSubKey($line); $key.SetValue('DisplayName', 'Another program'); $key.SetValue('InstallLocation', 'C:\another'); $key.Close()
  Is 'It wrote over the line of another program' ((Start-Installer $first) -eq 1 -and $said -like '*Another program*'); [void](Start-Installer $first -Remove)
  $key = $user.OpenSubKey($line); Is 'The line of another program is gone' ($key -and $key.GetValue('DisplayName') -eq 'Another program' -and $key.ValueCount -eq 2); $key.Close(); $user.DeleteSubKeyTree($line); Same 'the line of another program' $before (Read-All)
  # Install.cmd as a person starts it, with Enter as the answer. Then Remove.cmd in the installed folder, started there as by a
  # double click: it takes the folder that it stands in.
  if ($Real) {
    $enter = Join-Path $work 'enter.txt'; [IO.File]::WriteAllText($enter, "`r`n")
    $done = Start-Process -FilePath $env:ComSpec -ArgumentList "/d /c `"`"$(Join-Path $first 'Install.cmd')`" < `"$enter`"`"" -WorkingDirectory $first -NoNewWindow -Wait -PassThru
    Is "Install.cmd ends with $($done.ExitCode)" ($done.ExitCode -eq 0); Confirm-Installed $One
    $done = Start-Process -FilePath $env:ComSpec -ArgumentList "/d /c `"`"$(Join-Path $installed 'Remove.cmd')`" < nul`"" -WorkingDirectory $installed -NoNewWindow -Wait -PassThru
    Is "Remove.cmd ends with $($done.ExitCode)" ($done.ExitCode -eq 0); Same 'Remove.cmd' $before (Read-All); Is 'Remove.cmd left files' (!(Test-Path -LiteralPath $root))
    [void](Start-Installer $first); Set-Content -LiteralPath (Join-Path $installed 'arrow.cur') 'x'; Remove-Item -LiteralPath (Join-Path $installed 'install.inf')
    $done = Start-Process -FilePath $env:ComSpec -ArgumentList "/d /c `"`"$(Join-Path $installed 'Remove.cmd')`" < nul`"" -WorkingDirectory $installed -NoNewWindow -Wait -PassThru
    Is 'Remove.cmd says that all is well when it is not' ($done.ExitCode -eq 1); [void](Start-Installer $first -Remove); Remove-Item -LiteralPath $root -Recurse; Same 'Remove.cmd without a set' $before (Read-All)
  }
  $elsewhere = Join-Path $work 'elsewhere'; [void][IO.Directory]::CreateDirectory($elsewhere); [void](New-Item -ItemType Junction -Path $installed -Value $elsewhere)
  Is 'It followed a link' ((Start-Installer $first) -eq 1 -and $said -like '*link*' -and !(Get-ChildItem -LiteralPath $elsewhere)); Same 'a link' $before (Read-All)
  [IO.Directory]::Delete($installed)
  # A download that is not whole changes nothing.
  $broken = Join-Path $work 'broken'
  foreach ($case in 'missing', 'changed', 'list', 'path', 'alone') {
    Copy-Item -LiteralPath $first -Destination $broken -Recurse
    if ($case -eq 'missing') { Remove-Item -LiteralPath (Join-Path $broken 'pin.cur') }
    if ($case -eq 'changed') { Copy-Item -LiteralPath (Join-Path $broken 'arrow.cur') -Destination (Join-Path $broken 'hand.cur') -Force }
    if ($case -eq 'list') { Set-Content -LiteralPath (Join-Path $broken 'files.sha256') 'nothing' }
    if ($case -eq 'path') { Add-Content -LiteralPath (Join-Path $broken 'files.sha256') "$('0' * 64)  ..\outside.cur" }
    if ($case -eq 'alone') { Get-ChildItem -LiteralPath $broken | Where-Object Name -ne 'install.ps1' | Remove-Item }
    Is "A download with something $case is installed" ((Start-Installer $broken) -eq 1); Same $case $before (Read-All); Is "$case left files" (!(Test-Path -LiteralPath $installed))
    Remove-Item -LiteralPath $broken -Recurse
  }
  # A file that another program holds, and a second window beside the first.
  [void](Start-Installer $first); $held = Read-All
  $open = [IO.File]::Open((Join-Path $installed 'busy.ani'), 'Open', 'Read', 'Read')
  try { Is 'A locked file is not told' ((Start-Installer $first -Remove) -eq 1) } finally { $open.Close() }
  Same 'the pointers beside a locked file' (@{ hand = $before['Control Panel\Cursors|Hand'] }) (@{ hand = (Read-All)['Control Panel\Cursors|Hand'] })
  Is 'The removal does not go on' ((Start-Installer $first -Remove) -eq 0); Same 'after a locked file' $before (Read-All)
  $lock = New-Object Threading.Mutex($true, 'Local\Impossible Cursors')
  try { Is 'Two windows work at once' ((Start-Installer $first) -eq 1 -and $said -like '*Another window*') } finally { $lock.ReleaseMutex(); $lock.Dispose() }
  Same 'a second window' $before (Read-All)
  # A power cut at each step: every pointer has its file, and the same command goes on.
  $lines = [IO.File]::ReadAllLines((Join-Path $first 'install.ps1')); $where = 'Install'
  for ($i = 0; $i -lt $lines.Count; $i++) {
    if ($lines[$i] -like 'function *') { $where = $lines[$i] }
    if ($lines[$i] -notlike '  # step:*' -and $lines[$i] -notmatch '^\s+(Update-Pointers|Move-Over .*List.*|foreach \(\$name in \$wanted.*)$') { continue }
    if ($lines[$i] -like '*catch*') { continue }     # the way back when Windows refuses a pointer: no run here comes to it
    $at = $i + 1; while ($lines[$at - 1] -match '^\s*(#|$)') { $at++ }
    $removing = $where -like '*Remove-Set*'
    foreach ($again in 'the same', 'back') {
      if ($removing -or $where -like '*Set-Used*') { [void](Start-Installer $first) }
      # The process ended at this line and nowhere else, or the cut proves nothing.
      Is "Line $at was not reached: $($lines[$at - 1])" ((Start-Installer $first -Remove:$removing -Line $at) -eq 77)
      foreach ($name in $names) { $path = "$(Get-Role $name)"; if ($path.StartsWith($root) -and !(Test-Path -LiteralPath $path)) { throw "Line $at`: $name has no file after a power cut" } }
      if ($removing -and $again -eq 'the same' -and (Read-All).Contains("app|Impossible Cursors $One")) {
        # The download is gone, and only Installed apps is left to go on with.
        Is "Line $at`: Installed apps starts a program that is not whole" ((Start-Installer $installed -Remove) -eq 0); Same "Installed apps after a power cut at line $at" $before (Read-All); Is "Line $at left files after Installed apps" (!(Test-Path -LiteralPath $root))
      }
      if ($again -eq 'the same' -and !$removing) { Is "Line $at`: it does not go on" ((Start-Installer $first) -eq 0); Confirm-Installed $One }
      if ((Start-Installer $first -Remove) -ne 0) { throw "Line $at`: it does not go back: $said" }
      Same "a power cut at line $at" $before (Read-All); Is "Line $at left files" (!(Test-Path -LiteralPath $root))
    }
  }
  Write-Output "$Shell`: $count checks of the installer, all right$(if ($Real) { ', with what Windows draws' })"
} finally {
  if ($Real) { Set-Start 'none' } else { $user.DeleteSubKeyTree($place, $false) }
  if (Test-Path -LiteralPath $work) { Remove-Item -LiteralPath $work -Recurse -Force }
}
