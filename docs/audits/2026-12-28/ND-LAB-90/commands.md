# PowerShell

Run in the repository root with a fresh output directory. Set the shared lock path for the host before running. All browser series run sequentially.

```powershell
$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$env:TESTENCE_DEBUG_PORT='0'
$d='docs/audits/2026-12-28/ND-LAB-90'
$z="$PWD/outputs/nd-lab90"
New-Item -ItemType Directory -Path "$z/tmp" | Out-Null
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
function Invoke-SerialLab([scriptblock]$body) {
    $path='D:/Projects/testence-s873/outputs/s8155-20261221/serial-lab.lock'
    $until=(Get-Date).AddMinutes(100)
    while($true){
        try {
            $lock=[IO.File]::Open($path,'OpenOrCreate','ReadWrite','None')
            break
        } catch [IO.IOException] {
            if ((Get-Date) -ge $until) {throw}
            Start-Sleep -Seconds 4
        }
    }
    try { & $body } finally { $lock.Dispose(); $env:NO_PROXY=$original }
}
$original=$env:NO_PROXY
Invoke-SerialLab {
uv run --no-sync ruff format $d
if($LASTEXITCODE){exit $LASTEXITCODE}
uv run --no-sync ruff check --fix $d
if($LASTEXITCODE){exit $LASTEXITCODE}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/series90.py" "$z/pairs" prepare *> "$z/prepare.log"
$r=$LASTEXITCODE
Get-Content "$z/prepare.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/series90.py" "$z/pairs" pilot save 1 overhead *> "$z/pilot.log"
$r=$LASTEXITCODE
Get-Content "$z/pilot.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/../ND-LAB-89/review89.py" "$z/pairs" pilot save 1 overhead *> "$z/check-pilot.log"
$r=$LASTEXITCODE
Get-Content "$z/check-pilot.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/review90.py" "$z/pairs" pilot save 1 overhead *> "$z/pilot-join.log"
$r=$LASTEXITCODE
Get-Content "$z/pilot-join.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/series90.py" "$z/pairs" sample save 6 overhead *> "$z/sample.log"
$r=$LASTEXITCODE
Get-Content "$z/sample.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/../ND-LAB-89/review89.py" "$z/pairs" sample save 6 overhead *> "$z/check-sample.log"
$r=$LASTEXITCODE
Get-Content "$z/check-sample.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/review90.py" "$z/pairs" sample save 6 overhead *> "$z/join-sample.log"
$r=$LASTEXITCODE
Get-Content "$z/join-sample.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/series90.py" "$z/pairs" later late 2 overhead *> "$z/later.log"
$r=$LASTEXITCODE
Get-Content "$z/later.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/../ND-LAB-89/review89.py" "$z/pairs" later late 2 overhead *> "$z/check-later.log"
$r=$LASTEXITCODE
Get-Content "$z/check-later.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/review90.py" "$z/pairs" later late 2 overhead *> "$z/join-later.log"
$r=$LASTEXITCODE
Get-Content "$z/join-later.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/batch90.py" "$z/pairs" trial 1 *> "$z/trial.log"
$r=$LASTEXITCODE
Get-Content "$z/trial.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/batch90.py" "$z/pairs" repeat 4 *> "$z/repeat.log"
$r=$LASTEXITCODE
Get-Content "$z/repeat.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/against90.py" "$z/versions" prepare *> "$z/vs-prepare.log"
$r=$LASTEXITCODE
Get-Content "$z/vs-prepare.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
$env:NO_PROXY='127.0.0.1,localhost'
uv run --no-sync python -B "$d/against90.py" "$z/versions" release 6 *> "$z/vs-release.log"
$r=$LASTEXITCODE
Get-Content "$z/vs-release.log" -Tail 14
if($r){exit $r}
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/compare90.py" "$z/versions" release 6
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/compare90.py" "$z/pairs" trial 1
uv run --no-sync python -B "$d/tails90.py" "$z/pairs/trial" 1
}
Invoke-SerialLab {
uv run --no-sync python -B "$d/compare90.py" "$z/pairs" repeat 4
uv run --no-sync python -B "$d/tails90.py" "$z/pairs/repeat" 4
}
```
