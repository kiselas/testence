# Run once on the checkout drive and once on the user temp drive if different.
param([switch]$UserTemp)
$ErrorActionPreference='Stop'
$root=(Get-Location).Path
$base=if($UserTemp){Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'Temp'}else{Join-Path $root 'outputs'}
$work=Join-Path $base ("source-path-"+[guid]::NewGuid().ToString('N'))
$python=Join-Path $root '.venv/Scripts/python.exe'
$env:PYTHONPATH=Join-Path $root 'src'
$env:PYTHONUTF8='1'
if ((Test-Path -LiteralPath $work) -or !(Test-Path -LiteralPath $python)) {throw 'Expected fresh worktree output'}
$alias=Join-Path $work 'suite'
New-Item -ItemType Directory -Path $work | Out-Null
foreach ($target in 'First','Second') {
    $dir=Join-Path $work $target
    New-Item -ItemType Directory -Path $dir | Out-Null
    New-Item -ItemType File -Path (Join-Path $dir 'Test Menu Source.py') | Out-Null
    New-Item -ItemType Junction -Path $alias -Target $dir | Out-Null
    try {
        @'
import ctypes
import os
import sys
from pathlib import Path
from testence.oracle import _source_path

work=Path(sys.argv[1])
expected=sys.argv[2]
os.chdir(work)
alias=work/"suite"
file=alias/"Test Menu Source.py"
short=ctypes.create_unicode_buffer(32768)
result=ctypes.windll.kernel32.GetShortPathNameW(str(file),short,len(short))
if not 0 < result < len(short):
    raise ValueError("short path unavailable")
paths=[file,alias/"TEST MENU SOURCE.PY",Path(short.value)]
for cwd in [work,alias,work/expected,work.parent]:
    os.chdir(cwd)
    for filename in paths:
        try:
            old=filename.resolve().relative_to(Path.cwd().resolve()).as_posix()
        except (ValueError,OSError):
            old=filename.name
        current=_source_path(str(filename))
        if current!=old or Path(current).is_absolute():
            raise ValueError("source changed")
        if cwd==work and current!=expected+"/Test Menu Source.py":
            raise ValueError("wrong junction")
print(expected,"checks",len(paths)*4,"alternate short name",Path(short.value).name!=file.name)
'@ | & $python - $work $target
        if($LASTEXITCODE){throw 'source comparison failed'}
    } finally {
        $entry=Get-Item -LiteralPath $alias
        if($entry.LinkType -ne 'Junction' -or $entry.FullName -ne $alias -or $entry.Target -ne $dir){
            throw 'unexpected junction'
        }
        Remove-Item -LiteralPath $alias
        Remove-Item -LiteralPath (Join-Path $dir 'Test Menu Source.py')
        Remove-Item -LiteralPath $dir
    }
}
Remove-Item -LiteralPath $work
