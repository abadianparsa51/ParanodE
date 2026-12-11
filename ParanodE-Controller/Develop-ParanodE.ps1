param([ValidateSet('run','init','status','stop')][string]$Action='run')
$ErrorActionPreference='Stop'
$paosDevelopmentRoot=if($PSScriptRoot){$PSScriptRoot}else{(Get-Location).Path}
$paosDevelopmentPython=Join-Path $paosDevelopmentRoot '.venv\Scripts\python.exe'
if(!(Test-Path -LiteralPath $paosDevelopmentPython)){throw 'The existing project Python environment is unavailable.'}
& $paosDevelopmentPython (Join-Path $paosDevelopmentRoot 'tools\dev_controller.py') $Action
exit $LASTEXITCODE
