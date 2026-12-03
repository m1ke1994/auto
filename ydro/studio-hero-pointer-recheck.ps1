[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$RunDirectory,
    [ValidateSet('standard','premium','cinema')][string]$Profile='cinema'
)
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$original=(Resolve-Path -LiteralPath $RunDirectory).Path
$archive=Join-Path $original 'tracknode-agent-site.zip'
if(!(Test-Path -LiteralPath $archive -PathType Leaf)){throw 'Missing source archive'}
foreach($folder in @('pending','running')){
    if(@(Get-ChildItem -LiteralPath (Join-Path $PSScriptRoot ('studio-jobs/'+$folder)) -Filter '*.json' -File).Count){throw 'Finish active jobs first'}
}
$out=(New-Item -ItemType Directory -Path (Join-Path $PSScriptRoot ('studio-agent-output/pointer-recheck-'+[guid]::NewGuid().ToString('N')))).FullName
$source=Join-Path $out 'site'
$dist=(New-Item -ItemType Directory -Path (Join-Path $out 'dist')).FullName
Expand-Archive -LiteralPath $archive -DestinationPath $source
$runtime=Join-Path $PSScriptRoot 'docker/studio-agent'
foreach($file in @('CinemaModel.vue','cinematic-motion.js')){
    $target=if($file -eq 'CinemaModel.vue'){'src/components/CinemaModel.vue'}else{'src/cinematic-motion.js'}
    if(!(Test-Path -LiteralPath (Join-Path $source $target) -PathType Leaf)){throw "Missing trusted runtime: $target"}
    Copy-Item -LiteralPath (Join-Path $runtime $file) -Destination (Join-Path $source $target) -Force
}
Write-Host "POINTER_RECHECK_OUTPUT: $out"
# Apply exactly the trusted navigation normalization used by the regular build.
docker run --pull never --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges --memory 256m --cpus 1 --pids-limit 64 --user 10001:10001 --tmpfs "/tmp:rw,size=32m" -v "$($source):/source:rw" --entrypoint python tracknode20-agent-openhands /opt/studio-agent/navigation_runtime.py /source | Out-Host
if($LASTEXITCODE -ne 0){throw "Offline navigation normalization failed: $out"}
docker run --pull never --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges --memory 1g --cpus 2 --pids-limit 128 --tmpfs "/work:rw,exec,size=256m,uid=1000,gid=1000" --tmpfs "/tmp:rw,size=64m" -v "$($source):/source:ro" -v "$($dist):/output" tracknode-studio-build | Out-Host
if($LASTEXITCODE -ne 0){throw "Offline build failed: $out"}
& (Join-Path $PSScriptRoot 'studio-audit-existing.ps1') -RunDirectory $out -Profile $Profile
$report=Get-ChildItem -LiteralPath $out -Directory -Filter 'audit-recheck-*' | Select-Object -First 1
$result=Get-Content -LiteralPath (Join-Path $report.FullName 'quality-report.json') -Raw -Encoding UTF8 | ConvertFrom-Json
if(@($result.checks).Count -ne 2 -or @($result.checks | Where-Object {$_.checks.heroPointer -ne $true}).Count){throw 'Pointer runtime not verified on both viewports'}
Write-Host "HERO_POINTER_RECHECK_PASSED: $out" -ForegroundColor Green
Write-Host "PREVIEW: $dist"
Write-Host 'Original project and DB unchanged. No paid API request.'
