$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$envFile = Join-Path $root '.env.local'
if (Test-Path $envFile) {
    foreach ($line in Get-Content $envFile -Encoding UTF8) {
        if ($line -match '^\s*#' -or $line -notmatch '=') { continue }
        $key, $value = $line -split '=', 2
        Set-Item -Path ('env:' + $key.Trim()) -Value $value.Trim()
    }
}
& (Join-Path $root '.venv\Scripts\python.exe') (Join-Path $root 'manage.py') runserver 127.0.0.1:8000
