<#
.SYNOPSIS
    EventFlow project cleanup: removes obsolete artifacts and dead files.

.DESCRIPTION
    Deletes:
      - eventflow-onefile.html          old one-file front (React CDN + Babel)
      - front/standalone.html           old single-file front (replaced by vite SPA)
      - front/_extract.py, _check_babel.cjs, _run_jsdom.cjs,
        _inline.js, _inline.compiled.js  scratch scripts from the old build
      - front/tsconfig.tsbuildinfo      build artifact (regenerated on build)
      - __pycache__ and .pytest_cache   Python/pytest caches
      - old design files replaced by the new UI:
        pages/HomePage.tsx, pages/MyEventsPage.tsx,
        components/SettingsModal.tsx, components/EventFire.tsx,
        state/SettingsContext.tsx

    Keeps: .venv, node_modules, data/*.db, front/dist, design mockups in
    D:\Eventflow\front, EventFlow.pdf, Backup-codes-*.txt.

.PARAMETER WhatIf
    Show what would be removed, change nothing.

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\scripts\cleanup.ps1 -WhatIf
    powershell -ExecutionPolicy Bypass -File .\scripts\cleanup.ps1
#>
[CmdletBinding()]
param([switch]$WhatIf)

$ErrorActionPreference = 'Continue'
$root = Split-Path -Parent $PSScriptRoot   # ...\eventflow_b
$front = Join-Path $root 'front'

$targets = @(
    (Join-Path $root  'eventflow-onefile.html')
    (Join-Path $front 'standalone.html')
    (Join-Path $front '_extract.py')
    (Join-Path $front '_check_babel.cjs')
    (Join-Path $front '_run_jsdom.cjs')
    (Join-Path $front '_inline.js')
    (Join-Path $front '_inline.compiled.js')
    (Join-Path $front 'tsconfig.tsbuildinfo')
    (Join-Path $front 'src\pages\HomePage.tsx')
    (Join-Path $front 'src\pages\MyEventsPage.tsx')
    (Join-Path $front 'src\components\SettingsModal.tsx')
    (Join-Path $front 'src\components\EventFire.tsx')
    (Join-Path $front 'src\state\SettingsContext.tsx')
    'D:\Eventflow\_dsh_write_test.txt'
)

$removed = 0
$bytes = 0

foreach ($path in $targets) {
    if (-not (Test-Path -LiteralPath $path)) { continue }
    $item = Get-Item -LiteralPath $path -Force
    if ($item.PSIsContainer) {
        $size = (Get-ChildItem -LiteralPath $path -Recurse -Force | Measure-Object Length -Sum).Sum
    } else {
        $size = $item.Length
    }
    if ($WhatIf) {
        Write-Host ('[whatif] would delete {0} ({1:N0} B)' -f $path, $size) -ForegroundColor DarkYellow
    } else {
        Remove-Item -LiteralPath $path -Recurse -Force
        if (-not (Test-Path -LiteralPath $path)) {
            Write-Host ('deleted  {0} ({1:N0} B)' -f $path, $size) -ForegroundColor Green
            $removed++
            $bytes += $size
        } else {
            Write-Host ('FAILED   {0}' -f $path) -ForegroundColor Red
        }
    }
}

# Python / pytest caches (skip .venv and node_modules)
$cacheDirs = Get-ChildItem -LiteralPath $root -Recurse -Directory -Force -ErrorAction SilentlyContinue |
    Where-Object {
        ($_.Name -eq '__pycache__' -or $_.Name -eq '.pytest_cache') -and
        $_.FullName -notmatch '\\(node_modules|\.venv)\\'
    }

foreach ($dir in $cacheDirs) {
    $size = (Get-ChildItem -LiteralPath $dir.FullName -Recurse -Force -ErrorAction SilentlyContinue |
        Measure-Object Length -Sum).Sum
    if ($WhatIf) {
        Write-Host ('[whatif] would delete {0} ({1:N0} B)' -f $dir.FullName, $size) -ForegroundColor DarkYellow
        continue
    }
    Remove-Item -LiteralPath $dir.FullName -Recurse -Force -ErrorAction SilentlyContinue
    if (-not (Test-Path -LiteralPath $dir.FullName)) {
        Write-Host ('deleted  {0} ({1:N0} B)' -f $dir.FullName, $size) -ForegroundColor Green
        $removed++
        $bytes += $size
    }
}

if ($WhatIf) {
    Write-Host ''
    Write-Host 'WhatIf mode: nothing was changed.' -ForegroundColor Cyan
} else {
    Write-Host ''
    Write-Host ('Done: removed {0} objects, freed ~{1:N0} KB.' -f $removed, ($bytes / 1KB)) -ForegroundColor Cyan
    Write-Host 'Next: cd front; npm run build' -ForegroundColor DarkGray
}
