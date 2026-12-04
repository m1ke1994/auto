param(
    [Parameter(Mandatory=$true)][string]$RunDirectory,
    [Parameter(Mandatory=$true)][string]$Checkpoint
)
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$original=(Resolve-Path -LiteralPath (Join-Path $RunDirectory 'tracknode-agent-site.zip')).Path
$saved=(Resolve-Path -LiteralPath $Checkpoint).Path
foreach($folder in @('pending','running')){
    $queue=Join-Path $PSScriptRoot ('studio-jobs/'+$folder)
    if((Test-Path -LiteralPath $queue) -and @(Get-ChildItem -LiteralPath $queue -Filter '*.json' -File).Count){throw 'Finish active jobs first'}
}
$out=(New-Item -ItemType Directory -Path (Join-Path $PSScriptRoot ('studio-agent-output/photo-recovery-'+[guid]::NewGuid().ToString('N')))).FullName
docker run --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges --memory 1g --pids-limit 128 --tmpfs '/tmp:rw,size=64m' -v "$($original):/recovery-source.zip:ro" -v "$($saved):/photo-checkpoint.zip:ro" -v "$($out):/output" --entrypoint python tracknode20-agent-openhands /opt/studio-agent/photo_recovery.py | Out-Host
if($LASTEXITCODE -ne 0){throw "Offline photo repair rejected; original and checkpoint preserved. $out"}
$passed=& (Join-Path $PSScriptRoot 'studio-technical.ps1') -RunDirectory $out -Prompt 'Offline editorial photography recovery' -Profile cinema -MaxTechnicalRepairs 0
Write-Host "OFFLINE_PHOTO_AUDIT_PASSED: $passed"
Write-Host "PREVIEW: $(Join-Path $passed 'dist')"
Write-Host 'Technical candidate only. No API calls; original project unchanged.'
