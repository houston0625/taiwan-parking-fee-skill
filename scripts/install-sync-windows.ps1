# Run as your normal Windows user, from a trusted repository checkout.
param([switch]$ReplaceExisting)
$ErrorActionPreference = 'Stop'
$state = Join-Path $HOME '.parking-skill-sync'
New-Item -ItemType Directory -Force -Path $state | Out-Null
$script = Join-Path $state 'sync-release.py'
Copy-Item (Join-Path $PSScriptRoot 'sync-release.py') $script -Force
$py = Get-Command python.exe -ErrorAction Stop
& $py.Source --version
if ($LASTEXITCODE -ne 0) { throw 'Python 3 is required.' }
$argsList = @($script, '--target', 'both')
if ($ReplaceExisting) { $argsList += '--replace-existing' }
& $py.Source @argsList
if ($LASTEXITCODE -ne 0) { throw 'Initial sync failed; scheduled task was not registered.' }
$action = New-ScheduledTaskAction -Execute $py.Source -Argument ('"' + $script + '" --target both')
$trigger = New-ScheduledTaskTrigger -Daily -At 10am
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName 'TaiwanParkingSkillSync' -Action $action -Trigger $trigger -Settings $settings -Description 'Verify and install published GitHub Skill releases for Codex and Claude Code.' -Force
