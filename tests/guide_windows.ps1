# Does what docs/use.md tells an administrator, with the windows of Windows. Only for a machine that is thrown away.
param([Parameter(Mandatory)][string]$Archives)
$ErrorActionPreference = 'Stop'
if ($env:RUNNER_ENVIRONMENT -ne 'github-hosted') { throw 'This changes the pointers of this person: only for a machine of GitHub' }
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
$auto = [Windows.Automation.AutomationElement]; $all = [Windows.Automation.TreeScope]::Descendants
$guide = Get-Content -LiteralPath (Join-Path $PSScriptRoot '..\docs\use.md') -Raw
foreach ($word in 'right-click `install.inf` and choose "Install"', '`main.cpl`', 'goes to "Pointers"', 'presses "Apply"', 'choose "Windows Default"') { if (!$guide.Contains($word)) { throw "The guide no longer says: $word" } }

function Wait-For($what, $look) {
  for ($i = 0; $i -lt 150; $i++) { $found = & $look; if ($found) { return $found }; Start-Sleep -Milliseconds 200 }
  $names = @($auto::RootElement.FindAll('Children', [Windows.Automation.Condition]::TrueCondition) | ForEach-Object { "'$($_.Current.Name)'" }) -join ', '
  throw "$what is not there. The windows are: $names"
}
function Find-In($within, $name) { $within.FindFirst($all, (New-Object Windows.Automation.PropertyCondition $auto::NameProperty, $name)) }
function Read-Arrow { "$((Get-Item -LiteralPath 'HKCU:\Control Panel\Cursors').GetValue('Arrow'))" }
function Set-Scheme($like) {
  $before = Read-Arrow
  Start-Process main.cpl
  $window = Wait-For 'Mouse Properties' { $auto::RootElement.FindFirst('Children', (New-Object Windows.Automation.PropertyCondition $auto::NameProperty, 'Mouse Properties')) }
  $tab = Wait-For 'Pointers' { Find-In $window 'Pointers' }; $tab.GetCurrentPattern([Windows.Automation.SelectionItemPattern]::Pattern).Select()
  $box = Wait-For 'The list of schemes' { $window.FindFirst($all, (New-Object Windows.Automation.PropertyCondition $auto::ControlTypeProperty, ([Windows.Automation.ControlType]::ComboBox))) }
  $box.GetCurrentPattern([Windows.Automation.ExpandCollapsePattern]::Pattern).Expand()
  $row = Wait-For "The scheme $like" { $box.FindAll($all, (New-Object Windows.Automation.PropertyCondition $auto::ControlTypeProperty, ([Windows.Automation.ControlType]::ListItem))) | Where-Object { $_.Current.Name -like $like } | Select-Object -First 1 }
  $row.GetCurrentPattern([Windows.Automation.SelectionItemPattern]::Pattern).Select(); $box.GetCurrentPattern([Windows.Automation.ExpandCollapsePattern]::Pattern).Collapse()
  $apply = Wait-For 'Apply' { $button = Find-In $window 'Apply'; if ($button -and $button.Current.IsEnabled) { $button } }
  $apply.GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke()
  [void](Wait-For "Another arrow than $before" { (Read-Arrow) -ne $before })
  $window.GetCurrentPattern([Windows.Automation.WindowPattern]::Pattern).Close()
}

Expand-Archive -LiteralPath (Join-Path $Archives 'desktop-windows.zip') -DestinationPath extracted
$start = Read-Arrow
Start-Process -FilePath (Resolve-Path 'extracted\install.inf').Path -Verb Install
[void](Wait-For 'The scheme of install.inf' { (Get-Item -LiteralPath 'HKCU:\Control Panel\Cursors\Schemes' -ErrorAction SilentlyContinue).GetValue('Impossible desktop') })
Start-Sleep 1
Set-Scheme 'Impossible desktop'
$arrow = [Environment]::ExpandEnvironmentVariables((Read-Arrow)); if ((Get-FileHash -LiteralPath $arrow).Hash -ne (Get-FileHash -LiteralPath 'extracted\arrow.cur').Hash) { throw "The arrow is $arrow" }
Write-Output "chosen: $arrow"
Set-Scheme 'Windows Default*'
Write-Output "back: from '$start' to '$(Read-Arrow)'"; if ((Read-Arrow) -like '*Impossible*') { throw 'It did not go back' }
