# Chapter 084. Run as a standalone PowerShell process on a disposable local cluster.
[CmdletBinding()]
param(
  [Parameter(Mandatory=$true)][string]$Database,
  [switch]$Execute,
  [switch]$DryRun,
  [ValidateRange(1,65535)][int]$Port = 5432
)
$ErrorActionPreference = "Stop"
$previous = @{}
$code = 1
try {
  Write-Output ("START_UTC=" + [DateTime]::UtcNow.ToString("o"))
  if ($Database -cne "ch084_lab") { throw "Only ch084_lab is permitted." }
  if ($Execute -and $DryRun) { throw "Choose one mode." }
  Write-Output "TARGET=127.0.0.1:$Port/ch084_lab ROLE=ch084_maint TABLE=public.ch084_events"
  if (!$Execute) {
    Write-Output "RESULT=DRY_RUN"
    $code = 0
  } else {
    foreach ($key in 'PGHOSTADDR','PGSERVICE','PGOPTIONS','PGCONNECT_TIMEOUT') {
      $previous[$key] = [Environment]::GetEnvironmentVariable($key)
      [Environment]::SetEnvironmentVariable($key, $null)
    }
    $env:PGCONNECT_TIMEOUT = "5"
    $file = Join-Path $PSScriptRoot "../sql/084-maintenance-run.sql"
    $lines = @()
    & psql -X -w -h 127.0.0.1 -p $Port -U ch084_maint -d $Database -v ON_ERROR_STOP=1 -f $file |
      Tee-Object -Variable lines
    $status = $LASTEXITCODE
    if ($status -ne 0 -or $lines -cnotcontains 'CH084_VERIFIED') {
      throw "psql exit $status. Verify server state before any retry."
    }
    Write-Output "RESULT=SQL_VERIFIED"
    $code = 0
  }
}
catch {
  [Console]::Error.WriteLine("RESULT=FAILED " + $_.Exception.Message)
}
finally {
  foreach ($key in $previous.Keys) {
    [Environment]::SetEnvironmentVariable($key, $previous[$key])
  }
  Write-Output ("END_UTC=" + [DateTime]::UtcNow.ToString("o"))
}
exit $code
