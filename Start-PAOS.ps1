$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $PSScriptRoot
try {
    $paosPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
    if (!(Test-Path -LiteralPath $paosPython)) {
        python -m venv .venv
        if ($LASTEXITCODE -ne 0) { throw 'Could not create the Python environment.' }
    }
    & $paosPython -c 'from importlib.util import find_spec; import sys; sys.exit(not (find_spec("serial") and find_spec("platformio")))'
    if ($LASTEXITCODE -ne 0) {
        & $paosPython -m pip install -r requirements.txt
        if ($LASTEXITCODE -ne 0) { throw 'Could not install the PA OS Python dependencies.' }
    }
    if (!(Test-Path -LiteralPath 'node_modules/@angular/cli/bin/ng.js')) {
        npm.cmd ci
        if ($LASTEXITCODE -ne 0) { throw 'Could not install the PA OS frontend dependencies.' }
    }
    npm.cmd run build
    if ($LASTEXITCODE -ne 0) { throw 'Could not build the PA OS frontend.' }
    & $paosPython -m engine.server
} finally {
    Pop-Location
}
