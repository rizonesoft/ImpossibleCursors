# Does what docs/use.md tells an administrator, with the windows of Windows. Only for a machine that is thrown away.
param([Parameter(Mandatory)][string]$Archives)
$ErrorActionPreference = 'Stop'
if ($env:RUNNER_ENVIRONMENT -ne 'github-hosted') { throw 'This changes the pointers of this person: only for a machine of GitHub' }
# The mouse and the keys of a person: the programs for people with a screen reader do not name these old controls here.
Add-Type -Namespace Guide -Name Screen -MemberDefinition @'
[DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern IntPtr FindWindowW(string kind, string title);
[DllImport("user32.dll")] static extern bool SetCursorPos(int x, int y);
[DllImport("user32.dll")] static extern void mouse_event(uint what, int x, int y, uint data, UIntPtr more);
[DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr window, out Box box);
[DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr window);
struct Box { public int Left, Top, Right, Bottom; }
public static void Click(IntPtr window) { Box box; GetWindowRect(window, out box); SetCursorPos((box.Left + box.Right) / 2, (box.Top + box.Bottom) / 2); System.Threading.Thread.Sleep(200); mouse_event(2, 0, 0, 0, UIntPtr.Zero); mouse_event(4, 0, 0, 0, UIntPtr.Zero); System.Threading.Thread.Sleep(400); }
[DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr window);
[DllImport("user32.dll")] public static extern bool IsWindowEnabled(IntPtr window);
[DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetClassNameW(IntPtr window, System.Text.StringBuilder text, int size);
[DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetWindowTextW(IntPtr window, System.Text.StringBuilder text, int size);
delegate bool Each(IntPtr window, IntPtr more);
[DllImport("user32.dll")] static extern bool EnumChildWindows(IntPtr window, Each each, IntPtr more);
public static string Kind(IntPtr window) { var text = new System.Text.StringBuilder(200); GetClassNameW(window, text, 200); return text.ToString(); }
public static string Title(IntPtr window) { var text = new System.Text.StringBuilder(500); GetWindowTextW(window, text, 500); return text.ToString(); }
public static IntPtr[] Inside(IntPtr window) { var all = new System.Collections.Generic.List<IntPtr>(); EnumChildWindows(window, (one, more) => { if (IsWindowVisible(one)) all.Add(one); return true; }, IntPtr.Zero); return all.ToArray(); }
'@
$screen = [Guide.Screen]; $none = [IntPtr]::Zero
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$guide = Get-Content -LiteralPath (Join-Path $PSScriptRoot '..\docs\use.md') -Raw
foreach ($word in 'right-click `install.inf` and choose "Install"', '`main.cpl`', 'goes to "Pointers"', 'presses "Apply"', 'choose "Windows Default (system scheme)"') { if (!$guide.Contains($word)) { throw "The guide no longer says: $word" } }

function Wait-For($what, $look) {
  for ($i = 0; $i -lt 150; $i++) { $found = & $look; if ($found) { return $found }; Start-Sleep -Milliseconds 200 }
  if ($env:PICTURE) {
    $size = [Windows.Forms.Screen]::PrimaryScreen.Bounds
    $picture = New-Object Drawing.Bitmap $size.Width, $size.Height; [Drawing.Graphics]::FromImage($picture).CopyFromScreen(0, 0, 0, 0, $picture.Size); $picture.Save($env:PICTURE)
  }
  throw "$what is not there. In the window: $(if ($window) { @($screen::Inside($window) | ForEach-Object { "$($screen::Kind($_)) '$($screen::Title($_))'" }) -join ', ' })"
}
function Read-Arrow { "$((Get-Item -LiteralPath 'HKCU:\Control Panel\Cursors').GetValue('Arrow'))" }
function Set-Scheme($like) {
  $before = Read-Arrow
  Start-Process main.cpl
  $window = Wait-For 'Mouse Properties' { $found = $screen::FindWindowW('#32770', 'Mouse Properties'); if ($found -ne $none) { $found } }
  [void]$screen::SetForegroundWindow($window); Start-Sleep -Milliseconds 500; [Windows.Forms.SendKeys]::SendWait('^{TAB}')     # to "Pointers"
  [void](Wait-For 'The page "Pointers"' { $screen::Inside($window) | Where-Object { $screen::Title($_) -eq '&Scheme' } })
  $box = Wait-For 'The list of schemes' { $screen::Inside($window) | Where-Object { $screen::Kind($_) -eq 'ComboBox' } | Select-Object -First 1 }
  Write-Host "The page is open. Looking for $like"
  # The list opens, its first letters go to the scheme, and Enter takes it.
  $screen::Click($box); [Windows.Forms.SendKeys]::SendWait(($like -replace '[()]', '{$0}')); Start-Sleep -Milliseconds 300; [Windows.Forms.SendKeys]::SendWait('{ENTER}')
  $apply = Wait-For 'Apply' { $screen::Inside($window) | Where-Object { $screen::Title($_) -eq '&Apply' -and $screen::IsWindowEnabled($_) } }
  $screen::Click($apply)
  [void](Wait-For "Another arrow than $before" { (Read-Arrow) -ne $before })
  $screen::Click((Wait-For 'OK' { $screen::Inside($window) | Where-Object { $screen::Title($_) -eq 'OK' } }))
  [void](Wait-For 'The end of the window' { $screen::FindWindowW('#32770', 'Mouse Properties') -eq $none })
}

Expand-Archive -LiteralPath (Join-Path $Archives 'desktop-windows.zip') -DestinationPath extracted
$start = Read-Arrow
# The set of the one step stays in the list: a person goes to the pointers of Windows and back to it by hand.
function Use-Installer($more) { & powershell.exe -NoProfile -ExecutionPolicy Bypass -File 'extracted\install.ps1' @more; if ($LASTEXITCODE) { throw "install.ps1 $more ended with $LASTEXITCODE" } }
Use-Installer @('-Yes'); $mine = Read-Arrow
Set-Scheme 'Windows Default (system scheme)'
Set-Scheme 'Impossible desktop'
Write-Output "again: from '$mine' to '$(Read-Arrow)'"; if ([Environment]::ExpandEnvironmentVariables((Read-Arrow)) -ne [Environment]::ExpandEnvironmentVariables($mine)) { throw 'It is another arrow' }
Use-Installer @('-Remove', '-Yes')
Start-Process -FilePath (Resolve-Path 'extracted\install.inf').Path -Verb Install
[void](Wait-For 'The scheme of install.inf' { $key = Get-Item -LiteralPath 'HKCU:\Control Panel\Cursors\Schemes' -ErrorAction SilentlyContinue; if ($key) { $key.GetValue('Impossible desktop') } })
Start-Sleep 1
Set-Scheme 'Impossible desktop'
$arrow = [Environment]::ExpandEnvironmentVariables((Read-Arrow)); if ((Get-FileHash -LiteralPath $arrow).Hash -ne (Get-FileHash -LiteralPath 'extracted\arrow.cur').Hash) { throw "The arrow is $arrow" }
Write-Output "chosen: $arrow"
Set-Scheme 'Windows Default (system scheme)'
Write-Output "back: from '$start' to '$(Read-Arrow)'"; if ((Read-Arrow) -notlike '*\aero_arrow.cur') { throw 'It did not go back' }
