# Paired component authoring trials

This benchmark measures one-shot authoring of **actions** on five local UI builds.
It does not measure end-to-end autonomous planning, backend persistence or release readiness.
See the [measured results](../../docs/audits/2026-12-13/terra/README.md).

[Cases](cases.py) fixes the instruction, unique case ID, route, expected result,
scope and reference implementation. The model receives the instruction and a
sanitized healthy map. It never receives the reference, the defect switch or
the expected event from the scorer. Navigation and assertions are identical
in both arms. No model is involved in pytest replay.

| IDs | Events checked independently of the interaction |
| --- | --- |
| kbq1–6 | Koobiq Mode and Color selections and Accept terms |
| mui1–3 | MUI City selection from the popup |
| antd1–3 | Ant Design Open button for keys ORD-1, ORD-11, ORD-2 |
| vue1–6 | Accept, Review, Reject scoped to Invoice or Shipment outside the app root |
| angular1–6 | Rome, Riga, Paris in either Origin or Destination |

The first six cases use the checked-in Koobiq build. React MUI and Ant Design
form the second group of six. The other two groups cover Vue and Angular.
The new controls record the first committed event in `#result` and show
`duplicate` on a second commit. Koobiq reports its own events in `#log`.
The local server changes only the reported text on the stale route.

## Reproduce from the repository root

Use PowerShell 7, Python 3.13 with the repository dev dependencies, Chromium,
Node and npm. Use a new directory for every batch. Keep raw maps, model output,
copied source snapshots and browser artifacts in ignored storage.

```powershell
$k='bench/kit_trials'
$w='outputs/terra-' + (Get-Date -Format yyyyMMdd-HHmmss)
$env:TESTENCE_DEBUG_PORT='0'
New-Item -ItemType Directory "$w/ui","$w/base","$w/tmp" -ErrorAction Stop
$env:TEMP=(Resolve-Path "$w/tmp").Path
$env:TMP=$env:TEMP
git archive -o "$w/base.tar" 0dee9532f153dbbd8a7eb211596d903f8a895c5c src
tar -xf "$w/base.tar" -C "$w/base"
Copy-Item "$k/ui/*" "$w/ui/"
npm.cmd ci --prefix "$w/ui" --ignore-scripts --no-fund --no-audit
& "$w/ui/node_modules/.bin/vite.cmd" build "$w/ui" --target esnext --base ./
$server=Start-Process -FilePath (Resolve-Path .venv/Scripts/python.exe) -ArgumentList "$k/server.py",$w,"18884" -PassThru -WindowStyle Hidden -RedirectStandardOutput "$w/server.log" -RedirectStandardError "$w/server.err"
$url='http://127.0.0.1:18884'
```

Wait for `Serving` in `server.log`. Run [proof.py](proof.py) on the reference
before interpreting any model results. The reference command works without a
Codex account. The same project generator validates and prepares `kits.ui`
and runs a fresh pytest process per phase with isolated contexts and one
browser per process. Expect pytest exit codes 0, 1, 0. Check the harness exit
code and `result.json`. A violation must occur on `Result for <id>` and agree
with the bound UI assertion, its claim and the run inspection.

```powershell
.venv/Scripts/python "$k/proof.py" "$w/reference-proof" $url "$w/reference.json" *> "$w/reference-proof.log"
$prev=$env:PYTHONPATH
try {
    foreach ($arm in 'full','kits') {
        $env:PYTHONPATH=if ($arm -eq 'full') {(Resolve-Path "$w/base/src").Path} else {(Resolve-Path src).Path}
        .venv/Scripts/python "$k/maps.py" "$w/maps" $url $arm *> "$w/maps-$arm.log"
        if ($LASTEXITCODE) {throw $arm}
    }
} finally {$env:PYTHONPATH=$prev}
```

The full map comes from the pinned base version with its existing Koobiq kit.
The second arm uses `components_only` plus the four new kit signatures. Check
the module paths in the map logs. [maps.py](maps.py) requires identical ARIA
trees and the intended kit hints on all routes.

## Model trial and scoring

The next command uses **48 model calls** on an authenticated Codex CLI.
[author.py](author.py) fixes the seed and balances which arm goes first in each
group. Each attempt uses `gpt-6.1-terra`, low effort, an empty working directory,
a read-only sandbox, one structured reply, a 90-second client limit and no
tool calls. A timeout, client error or unsupported expression counts as an
incomplete attempt. Two consecutive client failures stop the batch. Keep
the partial log. Do not retry failed generations or edit responses.

```powershell
.venv/Scripts/python "$k/author.py" "$w/trials" "$w/maps" *> "$w/trials.log"
foreach ($arm in 'full','kits') {
    .venv/Scripts/python "$k/proof.py" "$w/$arm-proof" $url "$w/trials/$arm.json" *> "$w/$arm-proof.log"
}
```

[actions.py](actions.py) accepts a restricted expression grammar with names
and literal arguments. Both generation and replay enforce it. Only synthetic
stands belong here. [report.py](report.py) retains every attempt, checks the
replayed actions against the model log and joins them with JUnit timing.
`seconds` measures wall time around one CLI call, including startup.
`active_s` adds the three per-case JUnit durations on completed attempts.
This excludes queue time, map acquisition, shared preparation, and batch overhead.
The token counts come from CLI usage. Cached input is a subset of input.
The paired interval resamples 24 task pairs 10,000 times with replacement,
using the fixed seed. Similar cases share screens, so interpret it descriptively.

### Optional page batches

The separate `--batch` experiment uses ten additional calls, two per page.
Each prompt groups three or six independent cases on the same initial screen.
The scorer still validates and executes each test separately. Finish the batch
before generating the report if you start it. The individual experiment can
also run on its own.

```powershell
.venv/Scripts/python "$k/author.py" "$w/batch" "$w/maps" --batch *> "$w/batch.log"
foreach ($arm in 'full','kits') {
    .venv/Scripts/python "$k/proof.py" "$w/batch-$arm-proof" $url "$w/batch/$arm.json" *> "$w/batch-$arm-proof.log"
}
```

### Summarize and stop the local server

```powershell
.venv/Scripts/python "$k/report.py" $w > "$w/receipt.json"
Get-CimInstance Win32_Process -Filter "ParentProcessId=$($server.Id)" |
    Where-Object { $_.CommandLine -like "*bench/kit_trials/server.py $w 18884" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId }
if (-not $server.HasExited) { Stop-Process -InputObject $server }
```

The report keeps grouped wall times separate from individual calls. Compare
the sum for the same 24 tasks. Dividing a batch time among its tasks would
not measure each task's latency.
