param(
 [Parameter(Mandatory)][string]$RunnerPython,
 [Parameter(Mandatory)][ValidatePattern('^nd058-[0-9]+$')][string]$RunId,
 [Parameter(Mandatory)][ValidateSet("knowledge","competency","assessment","practice","advice","reader","access","history","resume")][string[]]$Cases,
 [string]$Control=''
)
$ErrorActionPreference='Stop'
$tv=$RunnerPython
$q=(Get-Location).Path
. ./stand/local.ps1
Set-Location $q
$env:TESTENCE_DEBUG_PORT='0'
$env:PYTHONUTF8='1'
$env:TEMP=(Resolve-Path .local/tmp).Path
$env:TMP=$env:TEMP
. ./stand/credentials.ps1 -AppRoot $Root -RunnerPython $tv
$id=$RunId
$env:ND058_RUN_ID=$id
if((Test-Path "runs/$id") -or (Test-Path ".local/tmp/$id") -or (Test-Path ".local/$id-replay.log")){throw 'used ID'}
if($env:PYTEST_ADDOPTS -or $env:ND_HEAD_TRACE){throw 'unexpected probe'}
if(Get-NetTCPConnection -State Listen -LocalPort 15166,18066,15167,18067 -ErrorAction SilentlyContinue){throw 'private port busy'}
$prefix=@('run','--no-project','--python',$tv)
$nodes=@()
Get-Date -Format o
foreach($case in $Cases){
 $suite=if($case -eq 'reader'){'academy'}else{'learner'}
 foreach($task in 'validate','prepare'){
  $proof=".local/$id-$case-$task.json"
  if(Test-Path $proof){throw 'receipt exists'}
  uv @prefix testence plan $task "specs/$suite-$case.md" --json > $proof
  if($LASTEXITCODE){throw $task}
  $receipt=Get-Content $proof -Raw|ConvertFrom-Json
  if(($task -eq 'validate' -and !$receipt.valid) -or ($task -eq 'prepare' -and $receipt.status -ne 'ready')){throw 'plan blocked'}
 }
 $nodes+="test_${suite}_${case}.py::test_${suite}_$case"
}
$opt=@(if($Control){'--control';$Control})
Get-Date -Format o
uv @prefix testence run --project . --run-id $id @opt -- @nodes --testence-headless --testence-browser-reuse --basetemp=".local/tmp/$id" -q --tb=short --durations=4 *> ".local/$id-replay.log"
$rc=$LASTEXITCODE
Get-Content ".local/$id-replay.log"|Where-Object {$_ -match '^[= ]*\d+ (failed|passed)' -and $_ -notmatch 'password|secret|token|key|\@|dsn|://'}|Select-Object -Last 1
if(!(Test-Path "runs/$id")){throw "missing run"}
uv @prefix testence inspect "runs/$id" --json > ".local/$id-inspect.json"
$inspection=Get-Content ".local/$id-inspect.json" -Raw|ConvertFrom-Json
$inspection|Select-Object run_id,tests,execution,assurance,@{n='integrity';e={$_.integrity_errors.Count}}|ConvertTo-Json -Compress
if(Get-NetTCPConnection -State Listen -LocalPort 15166,18066,15167,18067 -ErrorAction SilentlyContinue){throw 'private port remains'}
Get-Date -Format o
exit $rc
