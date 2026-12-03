# Rebuild a previously generated cinema site with the corrected trusted camera.
param([Parameter(Mandatory=$true)][string]$RunDirectory,[switch]$RefreshHero,[ValidateRange(0,2)][int]$MaxTechnicalRepairs=0)
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$original=(Resolve-Path -LiteralPath $RunDirectory).Path
$archive=Join-Path $original 'tracknode-agent-site.zip'
if(!(Test-Path -LiteralPath $archive -PathType Leaf)){throw 'Original source export not found'}
foreach($folder in @('pending','running')){
    if(@(Get-ChildItem -LiteralPath (Join-Path $PSScriptRoot ('studio-jobs/'+$folder)) -Filter '*.json' -File).Count){throw 'Finish active jobs first'}
}
$mode=if($RefreshHero){'hero'}else{'camera'}
$out=(New-Item -ItemType Directory -Path (Join-Path $PSScriptRoot ('studio-agent-output/camera-recovery-'+[guid]::NewGuid().ToString('N')))).FullName
& docker run --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges --memory 1g --pids-limit 128 --tmpfs '/tmp:rw,size=64m' -v "$($archive):/recovery-source.zip:ro" -v "$($out):/output" --entrypoint python tracknode20-agent-openhands /opt/studio-agent/offline_recovery.py $mode cinema | Out-Host
if($LASTEXITCODE -ne 0){throw "Offline recovery could not prepare source; original preserved. $out"}
$passed=& (Join-Path $PSScriptRoot 'studio-technical.ps1') -RunDirectory $out -Prompt 'Offline camera recovery' -Profile cinema -MaxTechnicalRepairs $MaxTechnicalRepairs
Write-Host "OFFLINE_CAMERA_AUDIT_PASSED: $passed"
if($RefreshHero){Write-Host "OFFLINE_HERO_AUDIT_PASSED: $passed"}
Write-Host 'This is a technical candidate only; the original project and version remain unchanged.'
Write-Host "PREVIEW: $(Join-Path $passed 'dist')"
