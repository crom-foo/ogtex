$ErrorActionPreference = 'Stop'
$viewer = $PSScriptRoot
$output = Join-Path $viewer 'portable'
$config = Get-Content -LiteralPath (Join-Path $viewer 'src-tauri/tauri.conf.json') -Raw | ConvertFrom-Json
$version = $config.version
if ($version -notmatch '^\d+\.\d+\.\d+([\-+][0-9A-Za-z.-]+)?$') { throw 'Invalid viewer version.' }

Push-Location $viewer
try {
    if (-not (Test-Path -LiteralPath 'node_modules/.bin/tauri.cmd')) {
        & npm.cmd ci --no-audit --no-fund
        if ($LASTEXITCODE -ne 0) { throw 'npm ci failed.' }
    }
    & npm.cmd run tauri build -- --no-bundle
    if ($LASTEXITCODE -ne 0) { throw 'Viewer build failed.' }

    $source = Join-Path $viewer 'src-tauri/target/release/ogtex-viewer.exe'
    if (-not (Test-Path -LiteralPath $source)) { throw 'Built executable was not found.' }
    New-Item -ItemType Directory -Path $output -Force | Out-Null
    $executable = Join-Path $output 'OGTEX-Viewer.exe'
    $license = Join-Path $output 'LICENSE.txt'
    $readme = Join-Path $output 'README.txt'
    Copy-Item -LiteralPath $source -Destination $executable -Force
    Copy-Item -LiteralPath (Join-Path $viewer '../LICENSE') -Destination $license -Force
    Copy-Item -LiteralPath (Join-Path $viewer 'PORTABLE-README.txt') -Destination $readme -Force
    $archive = Join-Path $output "OGTEX-Viewer-$version-portable.zip"
    Compress-Archive -LiteralPath $executable, $license, $readme -DestinationPath $archive -Force
    Write-Host "Executable: $executable"
    Write-Host "Archive: $archive"
}
finally {
    Pop-Location
}
