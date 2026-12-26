# Fresh pwsh, isolated ND058 worktree, existing local fixture files and dependencies.
param([Parameter(Mandatory)][string]$Suite,[Parameter(Mandatory)][string]$RunnerPython,
      [Parameter(Mandatory)][string]$Out,[ValidateRange(1,48)][int]$Pairs=6,[switch]$Reverse,
      [switch]$CompareFrontend,[switch]$Replay,
      [ValidateSet('serial','paired','paireddev','pairedcss','presence','preparation')][string]$ModuleMode,
      [ValidateSet(1,2)][int]$ReadinessWorkers=1,
      [ValidateSet('raw','strict','early','first','ahead')][string]$Loyalty,
      [ValidateSet(1,2)][int]$LoyaltyWorkers=1,
      [ValidateSet('spend-amount','reward-again')][string]$LoyaltyControl)
$ErrorActionPreference='Stop'
$standTimer=[Diagnostics.Stopwatch]::StartNew()
$tv=(Resolve-Path $RunnerPython).Path
$s=(Resolve-Path $Suite).Path
if($LoyaltyControl -and !$Loyalty){throw 'Use a loyalty mode for loyalty controls'}
$trial=(Split-Path $Out -Leaf) -cmatch '^s8364-[a-z0-9]+$'
if($trial -and $Loyalty -notin 'strict','first','ahead'){throw 'Use an instrumented loyalty mode'}
if(!$trial -and ($LoyaltyWorkers -ne 1 -or $Loyalty -in 'first','ahead')){throw 'Use s8364 for reader timing'}
if($LoyaltyWorkers -eq 2 -and ($LoyaltyControl -or $Loyalty -eq 'ahead')){throw 'Use two independent cases'}
if($Loyalty -and (!$Replay -or $ModuleMode -or ($Reverse -and $LoyaltyControl) -or $CompareFrontend -or
    (!$trial -and (Split-Path $Out -Leaf) -cnotmatch '^s8361-[a-z0-9]+$'))){throw 'Use one loyalty mode on a fresh stand'}
$pattern=switch($ModuleMode){
    'presence' {'^s8296-[a-z0-9]+$'}
    'preparation' {'^s8297-[a-z0-9]+$'}
    default {'^s8295-[a-z0-9]+$'}
}
if($ReadinessWorkers -ne 1 -and (!$ModuleMode -or $ModuleMode -eq 'preparation')){throw 'Unexpected probe workers'}
if($ModuleMode -and (!$Replay -or $Reverse -or $CompareFrontend -or
    (Split-Path $Out -Leaf) -cnotmatch $pattern)){throw 'Use one module mode on a fresh stand'}
if((Split-Path $Out -Leaf) -match '^s829[567]-' -and !$ModuleMode){throw 'Missing module mode'}
if(Test-Path $Out){throw 'Use a fresh output directory'}
$output=(New-Item -ItemType Directory -Path $Out).FullName
if((git -C $s rev-parse HEAD) -ne '135437be8b459b826ef19cc776fbc177b5686580' -or
   (git -C $s status --porcelain) -or !(Test-Path "$s/.local/stand-token")){throw 'Unexpected stand'}
if(Get-NetTCPConnection -State Listen -LocalPort 55458,55678,56388,15166,18066,18067,15167,15158,18058 -ErrorAction SilentlyContinue){throw 'Stand busy'}
$env:TESTENCE_DEBUG_PORT='0'
$env:PYTHONPATH=(Resolve-Path "$s/.local/qr").Path
. "$s/stand/local.ps1"
. "$s/stand/credentials.ps1" -AppRoot $Root -RunnerPython $tv
if(!$env:ND058_APP_PYTHON){throw 'Missing app interpreter'}
$env:ND058_BANQUET_READS='0'
$name='s8291-'+[guid]::NewGuid().ToString('N')
$compose=@('compose','-p',$name,'-f',"$s/stand/compose.yaml")
Get-Date -Format o
try {
    docker @compose up -d --wait --pull never *> "$output/compose.log"
    if($LASTEXITCODE){throw 'Isolated services failed'}
    foreach($module in 'alembic','scripts.seed_dev_data'){
        $extra=@(if($module -eq 'alembic'){'upgrade';'head'})
        uv run --no-project --python $env:ND058_APP_PYTHON python -m $module @extra *> "$output/$module.log"
        if($LASTEXITCODE){throw $module}
    }
    if($Replay){
        # Prepare every required fixture without replacing stand files.
        @'
import asyncio
from pathlib import Path
import sys
from tests_e2e.testence.stand import seed, seed_reader
target = Path(sys.argv[1]) / "fixtures"
target.mkdir()
seed.OWNER_FILE = target / "owner-email"
seed_reader.FILE = target / "reader-email"
asyncio.run(seed.main())
asyncio.run(seed_reader.main())
'@ | uv run --no-project --python $env:ND058_APP_PYTHON python - $output *> "$output/fixtures.log"
        if($LASTEXITCODE){throw 'Fixture setup'}
        foreach($key in 'OWNER','BISTRO','READER','OPERATOR','REWARD','STAFF'){
            $var="ND058_${key}_FILE"
            $leaf=Split-Path ([Environment]::GetEnvironmentVariable($var)) -Leaf
            [Environment]::SetEnvironmentVariable($var,(Resolve-Path "$output/fixtures/$leaf").Path)
        }
        $env:ND058_SEARCH_TABLE=Get-Content "$output/fixtures/search-table" -Raw
    }else{
    # team.owner_venue needs the reference reader. Do not write main stand fixture files.
    @'
import asyncio
from tests_e2e.testence.stand.seed_reader import reader, db
async def setup():
    url = db.engine.url
    if (url.host, url.port, url.database, url.username) != ("127.0.0.1",55458,"nd058","nd058"):
        raise RuntimeError("Unexpected database")
    try:
        async with db.AsyncSessionMaker() as session:
            await reader(session)
            await session.commit()
    finally:
        await db.engine.dispose()
asyncio.run(setup())
'@ | uv run --no-project --python $env:ND058_APP_PYTHON python - *> "$output/reader.log"
    if($LASTEXITCODE){throw 'Reader setup'}
    }
    $extra=@(if($Reverse){'--reverse'})
    if($CompareFrontend -or $Replay){
        . "$s/stand/frontend.ps1"
        $Local=$output
        $build=[Diagnostics.Stopwatch]::StartNew()
        $uiArgs=Get-Nd058FrontendArguments -BuiltFrontend
        $build.Stop()
        $dist=$uiArgs[3].Trim('"')
        if(!(Test-Path "$dist/index.html") -or (Split-Path $dist -Parent) -ne $output){throw 'Build path'}
        $build.ElapsedMilliseconds | Set-Content "$output/build-ms.txt"
        $extra+=@('--dist',$dist)
    }
    Set-Location $s
    if($Replay){
        $env:PYTHONPATH="$PSScriptRoot;$env:PYTHONPATH"
        $runner='bundle_replay.py'
        if($Loyalty){
            $runner='loyalty_replay.py'
            $extra+=@('--mode',$Loyalty)
            if($trial){$extra+=@('--workers',"$LoyaltyWorkers")}
            if($LoyaltyControl){$extra+=@('--control',$LoyaltyControl)}
        }
        if($ModuleMode){
            $runner='module_replay.py'
            $extra+=@('--mode',$ModuleMode,'--readiness-workers',"$ReadinessWorkers")
        }
        & $tv -u "$PSScriptRoot/$runner" $output @extra *> "$output/local.log"
    }else{
        & $tv -u "$PSScriptRoot/late_field.py" "$output/field" --pairs $Pairs @extra *> "$output/local.log"
    }
    $rc=$LASTEXITCODE
    Get-Content "$output/local.log" | Where-Object {$_ -match '^(verified|fresh|repeat|phase) [a-z0-9 .-]+$'}
    if($rc -and $Replay -and $runner -in 'module_replay.py','loyalty_replay.py' -and (Test-Path "$output/completed.json")){
        Write-Warning 'Module failed. Inspect the original run and compare outcomes.'
        exit $rc
    }
    if($rc){throw 'Field measurement failed'}
} finally {
    docker @compose down --volumes *> "$output/stop.log"
    if($LASTEXITCODE){throw "Check isolated project $name"}
    if(($ModuleMode -or $Loyalty) -and (Test-Path "$output/completed.json")){
        $standTimer.Stop()
        $standTimer.ElapsedMilliseconds | Set-Content "$output/stand-ms.txt"
    }
    Get-Date -Format o
}
