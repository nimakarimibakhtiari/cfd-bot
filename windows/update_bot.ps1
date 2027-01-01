# Gets the newest bot code from your GitHub. Leaves your .env, config.toml, state folder and .venv folders alone.
param([string]$Branch = "main")
$ErrorActionPreference = "Stop"; $ProgressPreference = "SilentlyContinue"
$bot = (Resolve-Path "$PSScriptRoot\..").Path; $x = Join-Path $env:TEMP ("cfdbot-" + [guid]::NewGuid().ToString("N"))
Invoke-WebRequest -UseBasicParsing "https://github.com/nimakarimibakhtiari/cfd-bot/archive/refs/heads/$Branch.zip" -OutFile "$x.zip"
Expand-Archive "$x.zip" $x
$src = (Get-ChildItem $x -Directory | Select-Object -First 1).FullName
if ((Test-Path "$bot\config.toml") -and -not (Select-String -Path "$bot\config.toml" -Pattern "^\[funded\]" -Quiet)) { Copy-Item "$bot\config.toml" "$bot\config.before-update.toml" -Force; Copy-Item "$src\config.toml" "$bot\config.toml" -Force; "config.toml was replaced (the old one is config.before-update.toml)" }
Get-ChildItem $src -Force | Where-Object { $_.Name -notin "config.toml", ".env" } | ForEach-Object { Copy-Item $_.FullName $bot -Recurse -Force }
if (-not (Select-String -Path "$bot\config.toml" -Pattern "^\[isa\]" -Quiet)) { Add-Content "$bot\config.toml" "`n[isa]`nmode = `"practice`"`nuse_gbp = 300" -Encoding Ascii; "Added the [isa] settings to config.toml" }
& "$bot\.venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -e "$bot[dev]"
"Updated from $Branch"
