# The funded-account bot. Use the three .cmd files beside this one.
# MetaTrader 5 must be open and logged in by you, with the Algo Trading button on. This computer must be on, with you logged in to Windows, from 1:15pm to 9pm UK time.
# While the bot runs it stops the computer from falling asleep by itself. Closing a laptop's lid can still put it to sleep.
param([ValidateSet("check", "run", "install", "remove")][string]$do = "check")
Set-Location $PSScriptRoot\..
$py = ".\.venv-mt5\Scripts\python.exe"; $task = "cfd-bot funded account"
if (-not (Test-Path $py)) { uv venv .venv-mt5 --python 3.13; uv pip install --python $py MetaTrader5 }
uv pip install -q --python $py -e .
switch ($do) {
  "check"   { & $py -m cfdbot.cli funded-check }
  "run"     { & $py -m cfdbot.cli funded 2>&1 | Out-File state\funded.log -Append -Encoding utf8 }
  "install" {
    $r = & $py -m cfdbot.cli funded-check | ConvertFrom-Json
    $bad = $r.checks.PSObject.Properties | Where-Object { -not $_.Value -and $_.Name -ne "prices are live" } | ForEach-Object Name
    if (-not $r -or -not $r.checks) { "Not installed. $($r.result)"; exit 1 }
    if ($bad) { "Not installed. Still to fix: $($bad -join ', ')"; exit 1 }
    $a = New-ScheduledTaskAction -Execute powershell.exe -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$PSCommandPath`" run"
    $t = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday, Tuesday, Wednesday, Thursday, Friday -At 1:15pm
    # again every ten minutes until 9:45pm, so a crash or a restart costs ten minutes and not the day. Windows ignores it while the bot is already running
    $t.Repetition = (New-ScheduledTaskTrigger -Once -At 1:15pm -RepetitionInterval (New-TimeSpan -Minutes 10) -RepetitionDuration (New-TimeSpan -Hours 8 -Minutes 30)).Repetition
    $s = New-ScheduledTaskSettingsSet -StartWhenAvailable -WakeToRun -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 9) -MultipleInstances IgnoreNew
    Register-ScheduledTask -TaskName $task -Action $a -Trigger $t -Settings $s -Force | Out-Null; "Installed. It starts at 1:15pm UK time every weekday, and starts again by itself after a crash or a restart."
  }
  "remove"  { Unregister-ScheduledTask -TaskName $task -Confirm:$false; "Removed." }
}
