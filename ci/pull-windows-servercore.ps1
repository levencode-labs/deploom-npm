param([string] $ResultDirectory)

$ErrorActionPreference = 'Stop'
if ($ResultDirectory) {
    # Redirecting Start-Process in the workflow keeps its step's output pipe open.
    Start-Transcript -LiteralPath (Join-Path $ResultDirectory 'pull.log') -NoClobber | Out-Null
}
$base = 'mcr.microsoft.com/windows/servercore:ltsc2025'
# A fresh hosted runner can accept a job before its Windows Docker pipe exists.
$service = Get-Service -Name docker -ErrorAction SilentlyContinue
if ($service -and $service.Status -eq 'Stopped') { Start-Service -InputObject $service }
$deadline = [datetime]::UtcNow.AddMinutes(2)
do {
    $engine = docker info --format '{{.OSType}}' 2>$null
    if ($LASTEXITCODE -eq 0 -and $engine -eq 'windows') { break }
    if ([datetime]::UtcNow -ge $deadline) { throw 'The Windows Docker engine did not become ready within two minutes' }
    Start-Sleep -Seconds 4
} while ($true)
$pullTime = [Diagnostics.Stopwatch]::StartNew()
docker pull $base | Out-Host
if ($LASTEXITCODE) { throw "Windows Server Core pull failed with exit code $LASTEXITCODE" }
Write-Host "Windows Server Core pull took $($pullTime.ElapsedMilliseconds) ms"
$id = docker image inspect $base --format '{{.Id}}'
if ($LASTEXITCODE -or $id -isnot [string] -or $id -cnotmatch '^sha256:[0-9a-f]{64}$') { throw 'Could not resolve the pulled Windows Server Core image ID' }
if ($ResultDirectory) {
    Set-Content -LiteralPath (Join-Path $ResultDirectory 'image-id') -Value $id
} else {
    $id
}
