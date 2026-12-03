# Exercise the real watcher failure path with a deterministic fake pipeline.
# Uses a temporary workspace; never invokes Docker or any AI provider.
[CmdletBinding()]
param()
$ErrorActionPreference='Stop'
$tmp=Join-Path ([IO.Path]::GetTempPath()) ('tn-pipeline-failure-'+[guid]::NewGuid().ToString('N'))
$oldLocation=Get-Location
try{
    $null=New-Item -ItemType Directory -Path $tmp
    foreach($name in @('studio-watch.ps1','studio-worker-io.ps1')){
        Copy-Item -LiteralPath (Join-Path $PSScriptRoot $name) -Destination $tmp
    }
    $null=New-Item -ItemType Directory -Force -Path (Join-Path $tmp 'studio-agent-output')
    @'
$ErrorActionPreference='Stop'
'@ | Set-Content -LiteralPath (Join-Path $tmp 'studio-validate-scripts.ps1') -Encoding UTF8
    @'
param(
    [string]$Prompt,[string]$Profile,[string]$AssetStyle,[string]$HeroMode,
    [string]$ResultFile,[string]$ProgressFile,[int]$MaxRepairs,[int]$MaxTechnicalRepairs,[int]$MaxGenerationRetries,
    [switch]$AllowVisualWarnings
)
if(!$PSBoundParameters.ContainsKey('MaxGenerationRetries') -or $MaxGenerationRetries -ne 0 -or $MaxTechnicalRepairs -ne 2){throw 'Unexpected bounded targeted repair policy'}
$run=Join-Path $PSScriptRoot 'studio-agent-output/failed-attempt-fixture'
$null=New-Item -ItemType Directory -Force -Path (Join-Path $run 'quality-report')
[IO.File]::WriteAllText((Join-Path $run 'quality-report/quality-report.json'),'{"error":"simulated"}',[Text.UTF8Encoding]::new($false))
[IO.File]::WriteAllText($ResultFile,$run,[Text.UTF8Encoding]::new($false))
throw 'Simulated OpenHands failure after checkpoint'
'@ | Set-Content -LiteralPath (Join-Path $tmp 'studio-quality.ps1') -Encoding UTF8
    . (Join-Path $tmp 'studio-worker-io.ps1')
    $jobs=Join-Path $tmp 'studio-jobs'
    foreach($name in @('pending','running','status','logs')){$null=New-Item -ItemType Directory -Force -Path (Join-Path $jobs $name)}
    $id=[guid]::NewGuid().ToString()
    Write-StudioJson (Join-Path $jobs "pending/$id.json") @{
        version=1;project_id=$id;name='Failure fixture';prompt='Build a test site';kind='initial'
        profile='standard';asset_style='realistic';hero_mode='auto';require_model=$false
    }
    function docker { $global:LASTEXITCODE=0; if($args[0] -ne 'info'){throw 'Unexpected Docker command in failure test'} }
    & (Join-Path $tmp 'studio-watch.ps1') -Once
    $state=Get-Content -LiteralPath (Join-Path $jobs "status/$id.json") -Raw -Encoding UTF8 | ConvertFrom-Json
    if($state.status -ne 'failed'){throw "Expected failed state, got $($state.status)"}
    if($state.run_directory -ne 'failed-attempt-fixture'){throw 'Failed attempt directory was not retained in status'}
    if(!(Test-Path -LiteralPath (Join-Path $tmp 'studio-agent-output/failed-attempt-fixture/quality-report/quality-report.json'))){throw 'Diagnostic report was not preserved'}
    if(!(Test-Path -LiteralPath (Join-Path $jobs "running/$id.json.done"))){throw 'Claimed job envelope was not retained'}
    Write-Host 'STUDIO_PIPELINE_FAILURE_PRESERVATION_OK'
}finally{
    Set-Location $oldLocation
    if(Test-Path -LiteralPath $tmp){Remove-Item -LiteralPath $tmp -Recurse -Force}
}
