# Pretend money only: updates prices, runs the trend bot's pretend account, scores the same-day method and the Discord alerts. Results go to state\daily.log
Set-Location $PSScriptRoot\..
$bot = ".\.venv\Scripts\cfdbot.exe"
"==== $(Get-Date -Format 'yyyy-MM-dd HH:mm')" | Out-File state\daily.log -Append -Encoding utf8
foreach ($c in "update", "run", "sameday-paper", "alerts") { "-- $c" | Out-File state\daily.log -Append -Encoding utf8; & $bot $c 2>&1 | Out-File state\daily.log -Append -Encoding utf8 }
