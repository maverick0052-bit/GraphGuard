param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('start', 'stop', 'status')]
    [string]$Action
)

$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location $root
$local = Join-Path $root '.local'
$bin = Join-Path $local 'pg17\pgsql\bin'
$data = Join-Path $local 'pgdata'
$archive = Join-Path $local 'postgresql-17.12-2-windows-x64-binaries.zip'
$url = 'https://get.enterprisedb.com/postgresql/postgresql-17.12-2-windows-x64-binaries.zip'

if ($Action -eq 'start') {
    New-Item -ItemType Directory -Force $local | Out-Null
    if (-not (Test-Path (Join-Path $bin 'postgres.exe'))) {
        curl.exe --fail --location --silent --show-error --continue-at - --retry 3 --speed-limit 1000 --speed-time 30 --output $archive $url
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        uv run python scripts/pg_local_extract.py
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }
    if (-not (Test-Path $data)) {
        $passwordFile = Join-Path $local 'pgpass'
        [IO.File]::WriteAllText($passwordFile, 'graphguard_local', [Text.UTF8Encoding]::new($false))
        & (Join-Path $bin 'initdb.exe') -D $data -U graphguard -A scram-sha-256 --pwfile=$passwordFile --encoding=UTF8 --locale=C
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }
    & (Join-Path $bin 'pg_isready.exe') -h 127.0.0.1 -p 54329 | Out-Null
    if ($LASTEXITCODE -ne 0) {
        & (Join-Path $bin 'pg_ctl.exe') -D $data -l (Join-Path $local 'pg.log') -o '-h 127.0.0.1 -p 54329' start
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }
    $env:PGPASSWORD = 'graphguard_local'
    & (Join-Path $bin 'psql.exe') -h 127.0.0.1 -p 54329 -U graphguard -d graphguard -tAc 'SELECT 1' 2>$null | Out-Null
    if ($LASTEXITCODE -ne 0) {
        & (Join-Path $bin 'createdb.exe') -h 127.0.0.1 -p 54329 -U graphguard graphguard
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }
    Write-Output 'Project-local PostgreSQL is ready on 127.0.0.1:54329'
} elseif ($Action -eq 'stop') {
    if (-not (Test-Path (Join-Path $bin 'pg_ctl.exe'))) { throw 'Local PostgreSQL is not installed' }
    & (Join-Path $bin 'pg_ctl.exe') -D $data stop
    exit $LASTEXITCODE
} else {
    if (-not (Test-Path (Join-Path $bin 'pg_isready.exe'))) { throw 'Local PostgreSQL is not installed' }
    & (Join-Path $bin 'pg_isready.exe') -h 127.0.0.1 -p 54329
    exit $LASTEXITCODE
}
