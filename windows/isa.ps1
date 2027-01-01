# The ISA bot: the S&P 500 and gold on Trading 212. Use the .cmd files beside this one. Keys go in the .env file, never in a chat.
param([ValidateSet("check", "run", "install", "remove", "start", "unlock")][string]$do = "check")
Set-Location $PSScriptRoot\..
$bot = ".\.venv\Scripts\cfdbot.exe"; $task = "cfd-bot ISA"
switch ($do) {
  "check"   { & $bot isa-check }
  "run"     { "==== $(Get-Date -Format 'yyyy-MM-dd HH:mm')" | Out-File state\isa.log -Append -Encoding utf8; & $bot isa 2>&1 | Out-File state\isa.log -Append -Encoding utf8 }
  "start"   { & $bot isa-keys practice; if ($LASTEXITCODE -eq 0) { & $PSCommandPath install; & $PSCommandPath check } }
  "unlock"  { & $bot isa-unlock }
  "install" {
    $r = & $bot isa-check | ConvertFrom-Json
    if (-not $r.ready) { "Not installed. $($r.problem)"; exit 1 }
    $a = New-ScheduledTaskAction -Execute powershell.exe -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$PSCommandPath`" run"
    $t = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday, Tuesday, Wednesday, Thursday, Friday -At 10:05am
    $s = New-ScheduledTaskSettingsSet -StartWhenAvailable -WakeToRun -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 1) -MultipleInstances IgnoreNew
    Register-ScheduledTask -TaskName $task -Action $a -Trigger $t -Settings $s -Force | Out-Null; "Installed in $($r.mode) mode. It looks at 10:05am UK time every weekday and trades about once a month."
  }
  "remove"  { Unregister-ScheduledTask -TaskName $task -Confirm:$false; "Removed." }
}
