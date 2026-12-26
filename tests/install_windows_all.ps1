# Extracts the archives of a build of the website and runs tests/install_windows.ps1 on them as a person without the rights of
# an administrator; then sets and installers that are wrong have to fail. Only for a machine that is thrown away.
param([Parameter(Mandatory)][string]$Archives, [string]$Shell = 'powershell.exe')
$ErrorActionPreference = 'Stop'
if ($env:RUNNER_ENVIRONMENT -ne 'github-hosted') { throw 'This changes the pointers of this person: only for a machine of GitHub' }
$work = Join-Path $env:PUBLIC 'cursors'; $sets = Join-Path $work 'sets'
foreach ($zip in Get-ChildItem -LiteralPath $Archives -Filter '*-windows.zip') { Expand-Archive -LiteralPath $zip.FullName -DestinationPath (Join-Path $sets ($zip.Name -replace '-windows\.zip$')) }
& icacls.exe $work /grant '*S-1-1-0:(OI)(CI)F' /q | Out-Null
$test = Join-Path $PSScriptRoot 'install_windows.ps1'

# runas starts a program with the token of an ordinary person, and says nothing of how it ended: the words go into a file.
function Test-Sets($folder, $minutes) {
  $said = Join-Path $work 'said.txt'; $ended = Join-Path $work 'ended.txt'; Remove-Item -LiteralPath $said, $ended -Force -ErrorAction SilentlyContinue
  $line = Join-Path $work 'start.cmd'
  Set-Content -LiteralPath $line -Encoding ascii -Value @('@echo off', "whoami /groups | findstr /c:`"S-1-5-32-544`" > `"$work\groups.txt`"", "pwsh.exe -NoProfile -ExecutionPolicy Bypass -File `"$test`" -Sets `"$folder`" -Shell $Shell -Real > `"$said`" 2>&1", "echo %errorlevel% > `"$ended`"")
  & runas.exe /trustlevel:0x20000 "cmd.exe /c $line" | Out-Null
  for ($i = 0; $i -lt 60 * $minutes -and !(Test-Path -LiteralPath $ended); $i++) { Start-Sleep 1 }
  if (!(Test-Path -LiteralPath $ended)) { throw "No end after $minutes minutes: $(Get-Content -LiteralPath $said -Raw -ErrorAction SilentlyContinue)" }
  Start-Sleep 1
  if ((Get-Content -LiteralPath "$work\groups.txt" -Raw) -notlike '*deny*') { throw "This was not an ordinary person: $(Get-Content -LiteralPath "$work\groups.txt" -Raw)" }
  @{ code = [int](Get-Content -LiteralPath $ended -Raw).Trim(); said = "$(Get-Content -LiteralPath $said -Raw)" }
}

$good = Test-Sets $sets 20
Write-Output $good.said
if ($good.code) { exit 1 }

# What is wrong, how, and what the test has to say. The list of sums is made anew, so only the test can find it.
$swap = { param($p) (Get-Content -LiteralPath $p -Raw).Replace("Arrow = 'arrow.cur'", "Arrow = 'hand.cur'").Replace("; Hand = 'hand.cur'", "; Hand = 'arrow.cur'") }
$cases = @(
  @('two roles exchanged', $swap, '*Arrow is *hand.cur*'),
  @('a role that is missing', { param($p) (Get-Content -LiteralPath $p -Raw).Replace("; Person = 'person.cur'", '') }, '*Person is*'),
  @('a set that is not selected', { param($p) (Get-Content -LiteralPath $p -Raw).Replace('  Set-Used $wanted', '  # nothing') }, '*Arrow is *'),
  @('what was there before is not brought back', { param($p) (Get-Content -LiteralPath $p -Raw).Replace('if ($held.pointers.ContainsKey($role)) { $held.pointers[$role] } else', 'if ($false) { } else') }, '*mac, *'),
  @('a file with another drawing', $null, '*Windows draws another arrow*'))
foreach ($case in $cases) {
  $folder = Join-Path $work 'wrong'; [void][IO.Directory]::CreateDirectory($folder)
  foreach ($set in 'mac', 'desktop') { Copy-Item -LiteralPath (Join-Path $sets $set) -Destination $folder -Recurse }
  $mac = Join-Path $folder 'mac'; $script = Join-Path $mac 'install.ps1'; $before = Get-Content -LiteralPath $script -Raw
  if ($case[1]) {
    $now = & $case[1] $script; if ($now -ceq $before) { throw "$($case[0]) is not planted" }
    [IO.File]::WriteAllText($script, $now)
  } else {
    # The installer puts another drawing into the place of the arrow after it has compared the files.
    $now = $before.Replace('  Set-Used $wanted', "  [IO.File]::Copy((Join-Path `$to 'hand.cur'), (Join-Path `$to 'arrow.cur'), `$true); Set-Used `$wanted"); if ($now -ceq $before) { throw "$($case[0]) is not planted" }
    [IO.File]::WriteAllText($script, $now); $case[2] = '*another arrow.cur*'
  }
  $rows = Get-ChildItem -LiteralPath $mac -File | Where-Object Name -ne 'files.sha256' | ForEach-Object { "$((Get-FileHash -LiteralPath $_.FullName).Hash.ToLower())  $($_.Name)" }
  [IO.File]::WriteAllText((Join-Path $mac 'files.sha256'), (($rows -join "`n") + "`n"))
  $bad = Test-Sets $folder 5
  if (!$bad.code) { throw "$($case[0]) was not noticed" }
  if ($bad.said -notlike $case[2]) { throw "$($case[0]): it said $($bad.said)" }
  Write-Output "refused: $($case[0])"
  Remove-Item -LiteralPath $folder -Recurse -Force
}
