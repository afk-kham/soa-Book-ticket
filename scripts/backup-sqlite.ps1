param(
    [string]$OutDir = ""
)

$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
if (-not $OutDir) {
    $Stamp = Get-Date -Format "yyyyMMdd_HHmmss"
    $OutDir = Join-Path (Join-Path $RootDir "backups") $Stamp
}
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

$Services = @("movie", "showtime", "user", "booking", "payment", "notification")
$Count = 0

foreach ($svc in $Services) {
    $Src = Join-Path $RootDir "services-py\$svc\data\$svc.db"
    if (-not (Test-Path $Src)) {
        Write-Host "[SKIP] ${svc}: chưa có $Src"
        continue
    }
    $Dst = Join-Path $OutDir "$svc.db"
    if (Get-Command sqlite3 -ErrorAction SilentlyContinue) {
        & sqlite3 $Src ".backup '$Dst'"
        if ($LASTEXITCODE -ne 0) { throw "sqlite3 .backup thất bại cho $svc" }
        $Status = & sqlite3 $Dst "PRAGMA integrity_check;"
    } else {
        $Status = & python -c "import sqlite3, sys; s=sqlite3.connect(sys.argv[1], timeout=10.0); d=sqlite3.connect(sys.argv[2]); s.backup(d); d.close(); s.close(); c=sqlite3.connect(sys.argv[2]); print(c.execute('PRAGMA integrity_check;').fetchone()[0]); c.close()" $Src $Dst
        if ($LASTEXITCODE -ne 0) { throw "Python sqlite3 backup thất bại cho $svc" }
    }
    if ($Status.Trim() -ne "ok") {
        throw "Kiểm tra toàn vẹn $svc thất bại: $Status"
    }
    Write-Host "[OK] $svc -> $Dst (integrity_check=ok)"
    $Count++
}

Write-Host "Hoàn tất sao lưu $Count CSDL tại: $OutDir"
