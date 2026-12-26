# Chapter 098. Launch as a separate process. Use a trusted PATH and private output directory.
[CmdletBinding()]
param(
  [Parameter(Mandatory=$true)][string]$SqlPath,
  [Parameter(Mandatory=$true)][string]$OutputDirectory
)
$ErrorActionPreference = 'Stop'
$process = $null
$temp = $null
$code = 1
$stage = 'target'
try {
  foreach ($key in 'PGHOST','PGPORT','PGDATABASE','PGUSER') {
    if ([string]::IsNullOrWhiteSpace([Environment]::GetEnvironmentVariable($key))) {
      throw 'Missing target'
    }
  }
  if ($env:PGSERVICE -or $env:PGHOSTADDR -or $env:PGHOST -match '[,\s]' -or
      $env:PGDATABASE -notmatch '^[a-zA-Z0-9_.-]+$' -or
      $env:PGPORT -notmatch '^[0-9]{1,5}$' -or [int]$env:PGPORT -lt 1 -or [int]$env:PGPORT -gt 65535) {
    throw 'Unsupported target'
  }
  $stage = 'prerequisites'
  $exe = (Get-Command psql -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
  $sqlFile = Get-Item -LiteralPath $SqlPath -ErrorAction Stop
  $sql = [IO.File]::ReadAllText($sqlFile.FullName).Replace("`r`n","`n")
  $utf8 = [Text.UTF8Encoding]::new($false)
  $sha = [Security.Cryptography.SHA256]::Create()
  try {
    $digest = [BitConverter]::ToString($sha.ComputeHash($utf8.GetBytes($sql))).Replace('-','')
  } finally { $sha.Dispose() }
  if ($digest -ne '8d846aff5b96b910be5cde5d6f0789f0c0fd2e0b29feaffeb77bc3fed8d6aece') { throw 'Unreviewed SQL' }
  $dir = Get-Item -LiteralPath $OutputDirectory -ErrorAction Stop
  if (-not $dir.PSIsContainer) { throw 'Directory required' }
  $run = [DateTime]::UtcNow.ToString('yyyyMMddTHHmmssfffZ') + '-' + [Guid]::NewGuid().ToString('N')
  $final = Join-Path $dir.FullName ("pg098-" + $run + ".txt")
  $stage = 'collection'
  $info = [Diagnostics.ProcessStartInfo]::new()
  $info.FileName = $exe
  $info.Arguments = '-X -w -q -v ON_ERROR_STOP=1 -v require_activity_stats=on -P pager=off -f -'
  $info.UseShellExecute = $false
  $info.RedirectStandardInput = $true
  $info.RedirectStandardOutput = $true
  $info.RedirectStandardError = $true
  $info.StandardOutputEncoding = $utf8
  $info.EnvironmentVariables['PGCLIENTENCODING'] = 'UTF8'
  $info.EnvironmentVariables['PGCONNECT_TIMEOUT'] = '5'
  $info.EnvironmentVariables['PGOPTIONS'] = '-c default_transaction_read_only=on -c statement_timeout=15000 -c lock_timeout=3000'
  $process = [Diagnostics.Process]::Start($info)
  $stdout = $process.StandardOutput.ReadToEndAsync()
  $stderr = $process.StandardError.ReadToEndAsync()
  $process.StandardInput.Write($sql)
  $process.StandardInput.Close()
  if (-not $process.WaitForExit(60000)) { throw 'Deadline exceeded' }
  $report = $stdout.GetAwaiter().GetResult().Trim()
  $null = $stderr.GetAwaiter().GetResult()
  if ($process.ExitCode -ne 0 -or $report -cnotmatch '(?s)^PG098_BEGIN\r?\n.+\r?\nPG098_COMPLETE$') {
    throw 'Incomplete collection'
  }
  $stage = 'output'
  $temp = $final + '.partial'
  [IO.File]::WriteAllText($temp, $report + [Environment]::NewLine, $utf8)
  [IO.File]::Move($temp,$final)
  $temp = $null
  Write-Output "COLLECTED $final"
  $code = 0
} catch {
  [Console]::Error.WriteLine("PG098 FAILED stage=$stage. Health UNKNOWN. Check restricted diagnostics.")
} finally {
  if ($null -ne $process) {
    if (-not $process.HasExited) { $process.Kill() }
    $process.Dispose()
  }
  if ($null -ne $temp -and [IO.File]::Exists($temp)) { [IO.File]::Delete($temp) }
}
exit $code
