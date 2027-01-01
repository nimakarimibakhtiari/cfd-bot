# The funded-account bot. First time: .\windows\funded.ps1 check     To run it every weekday: .\windows\funded.ps1 install     To stop that: .\windows\funded.ps1 remove
# MetaTrader 5 must be open and logged in by you, with the Algo Trading button on. This computer must stay awake from 1:15pm to 9pm UK time.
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
    if (-not $r -or $bad) { "Not installed. Still to fix: $($bad -join ', ')"; exit 1 }
    $a = New-ScheduledTaskAction -Execute powershell.exe -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$PSCommandPath`" run"
    $t = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday, Tuesday, Wednesday, Thursday, Friday -At 1:15pm
    $s = New-ScheduledTaskSettingsSet -StartWhenAvailable -WakeToRun -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 9) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
    Register-ScheduledTask -TaskName $task -Action $a -Trigger $t -Settings $s -Force | Out-Null; "Installed. It starts at 1:15pm UK time every weekday."
  }
  "remove"  { Unregister-ScheduledTask -TaskName $task -Confirm:$false; "Removed." }
}
