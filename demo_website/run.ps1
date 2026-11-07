param([ValidateSet('backend','frontend','build','test')][string]$Action = 'frontend')
$appPath = $PSScriptRoot
Push-Location $appPath
try {
    switch ($Action) {
        'backend' { & .\.venv\Scripts\python.exe -B -m backend.run }
        'frontend' { & npm.cmd run dev }
        'build' { & npm.cmd run build }
        'test' { & node node_modules/playwright/cli.js test }
    }
    if ($LASTEXITCODE -ne 0) { throw "Demo action failed: $Action" }
} finally { Pop-Location }
