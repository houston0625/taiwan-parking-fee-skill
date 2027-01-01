# Run as your normal Windows user, from a trusted repository checkout.
param([switch]$ReplaceExisting)
$ErrorActionPreference = 'Stop'
$state = Join-Path $HOME '.parking-skill-sync'
New-Item -ItemType Directory -Force -Path $state | Out-Null
$script = Join-Path $state 'sync-release.py'
Copy-Item (Join-Path $PSScriptRoot 'sync-release.py') $script -Force
# Prefer the py launcher; skip the Microsoft Store placeholder under WindowsApps, which is not a real interpreter.
$exe = $null; $pre = @()
$launcher = Get-Command py.exe -ErrorAction SilentlyContinue
if ($launcher) { $exe = $launcher.Source; $pre = @('-3') }
else {
  $real = Get-Command python.exe -All -ErrorAction SilentlyContinue | Where-Object { $_.Source -notlike '*\WindowsApps\*' } | Select-Object -First 1
  if ($real) { $exe = $real.Source }
}
if (-not $exe) { throw 'Python 3 is required (install from python.org; the Microsoft Store placeholder does not count).' }
& $exe @pre --version
if ($LASTEXITCODE -ne 0) { throw 'Python 3 is required.' }
$argsList = $pre + @($script, '--target', 'both')
if ($ReplaceExisting) { $argsList += '--replace-existing' }
& $exe @argsList
if ($LASTEXITCODE -ne 0) { throw 'Initial sync failed; scheduled task was not registered.' }
$action = New-ScheduledTaskAction -Execute $exe -Argument ((($pre -join ' ') + ' "' + $script + '" --target both').Trim())
$trigger = New-ScheduledTaskTrigger -Daily -At 10am
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName 'TaiwanParkingSkillSync' -Action $action -Trigger $trigger -Settings $settings -Description 'Verify and install published GitHub Skill releases for Codex and Claude Code.' -Force
