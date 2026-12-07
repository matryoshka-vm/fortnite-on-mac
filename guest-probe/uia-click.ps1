# Find a UI element by (partial) name in a process's windows via UI Automation
# and invoke it (button/link) -- lets SSH press a button in a desktop app.
# Run on the interactive desktop (host-probe/vm-gui). -List prints candidates.
param([string]$Process = "EpicGamesLauncher", [string]$Name = "Fortnite", [switch]$List, [int]$Index = 0)
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
$A = [System.Windows.Automation.AutomationElement]
$ids = (Get-Process $Process -EA Stop).Id
$cond = New-Object System.Windows.Automation.PropertyCondition($A::ProcessIdProperty, [int]$ids[0])
$wins = $A::RootElement.FindAll([System.Windows.Automation.TreeScope]::Children, $cond)
$hits = @()
foreach ($w in $wins) {
  $all = $w.FindAll([System.Windows.Automation.TreeScope]::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
  foreach ($e in $all) {
    $n = $e.Current.Name
    if ($n -and $n -like "*$Name*") { $hits += $e }
  }
}
$i = 0
foreach ($e in $hits) { "{0}: [{1}] '{2}' {3}" -f $i, $e.Current.ControlType.ProgrammaticName, $e.Current.Name, $e.Current.BoundingRectangle; $i++ }
if ($List -or $hits.Count -eq 0) { return }
$e = $hits[$Index]
$p = $null
if ($e.TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern, [ref]$p)) { $p.Invoke(); "invoked $Index" }
elseif ($e.TryGetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern, [ref]$p)) { $p.Select(); "selected $Index" }
else { "no invoke pattern on $Index" }
