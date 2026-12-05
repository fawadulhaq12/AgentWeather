# Register an hourly current-user task without a password or billing service.
$ErrorActionPreference = 'Stop'
$taskName = 'AgentWeatherHourlySnapshots'
if (Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue) {
    throw 'An AgentWeatherHourlySnapshots task already exists. Inspect it before changing it.'
}
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$python = (Resolve-Path (Join-Path $root 'venv/Scripts/python.exe')).Path
$action = New-ScheduledTaskAction -Execute $python -Argument '-B -m pipelines.collect_snapshots' -WorkingDirectory $root
$first = (Get-Date).Date.AddHours((Get-Date).Hour).AddMinutes(50)
if ($first -le (Get-Date)) { $first = $first.AddHours(1) }
$trigger = New-ScheduledTaskTrigger -Once -At $first -RepetitionInterval (New-TimeSpan -Hours 1)
$options = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 10)
$task = @{
    TaskName = $taskName; Action = $action; Trigger = $trigger; Settings = $options
    User = [Security.Principal.WindowsIdentity]::GetCurrent().Name
    RunLevel = 'Limited'; Description = 'Capture free AgentWeather forecasts into local ignored Parquet'
}
Register-ScheduledTask @task | Out-Null
Get-ScheduledTask -TaskName $taskName | Select-Object TaskName, State
Get-ScheduledTaskInfo -TaskName $taskName | Select-Object NextRunTime
