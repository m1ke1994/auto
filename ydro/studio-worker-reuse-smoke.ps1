# Isolated test of repeated startup with an already supervised watcher.
[CmdletBinding()]
param()
$ErrorActionPreference='Stop'
$tmp=Join-Path ([IO.Path]::GetTempPath()) ('tn-worker-reuse-'+[guid]::NewGuid().ToString('N'))
$oldLocation=Get-Location
if(Get-Variable -Name TNWorkerReuseFixture -Scope Global -ErrorAction SilentlyContinue){throw 'Worker reuse fixture already active'}
$global:TNWorkerReuseFixture=@{root=$tmp;state='Ready';parent=12001;features=@('multipage-v1');calls=0}
try{
    $null=New-Item -ItemType Directory -Path $tmp
    # Mirror the validator's complete script inventory, not a manually
    # maintained subset. Copy source scripts only, never live jobs or secrets.
    $scripts=@(Get-ChildItem -LiteralPath $PSScriptRoot -Filter 'studio-*.ps1' -File)
    $scripts+=Get-Item -LiteralPath (Join-Path $PSScriptRoot 'start-studio.ps1')
    foreach($script in $scripts){
        Copy-Item -LiteralPath $script.FullName -Destination $tmp
    }
    $jobs=Join-Path $tmp 'studio-jobs'
    $null=New-Item -ItemType Directory -Path $jobs
    [IO.File]::WriteAllText((Join-Path $jobs 'watcher.pid'),'12002')
    function Get-ScheduledTask {param($TaskName,$ErrorAction) [pscustomobject]@{State=$global:TNWorkerReuseFixture.state}}
    function Get-CimInstance {
        param($ClassName,$Filter,$ErrorAction)
        $f=$global:TNWorkerReuseFixture
        if($Filter -eq 'ProcessId=12001'){return [pscustomobject]@{ProcessId=12001;CommandLine=('powershell -File "'+(Join-Path $f.root 'studio-worker-supervisor.ps1')+'"')}}
        if($Filter -eq 'ProcessId=12002'){return [pscustomobject]@{ProcessId=12002;ParentProcessId=$f.parent;CommandLine=('powershell -File "'+(Join-Path $f.root 'studio-watch.ps1')+'"')}}
    }
    function Register-ScheduledTask {throw 'Unexpected task registration'}
    function Start-ScheduledTask {throw 'Unexpected task start'}
    function docker {throw 'Unexpected Docker command'}
    function Start-Sleep {throw 'Fixture: verification waiting'}
    function Write-FixtureHeartbeat {
        $now=[DateTimeOffset]::UtcNow.ToString('o')
        $data=@{protocol=1;state='ready';pid=12002;supervisor_pid=12001;updated_at=$now}
        $ack=@{protocol=1;pid=12002;features=$global:TNWorkerReuseFixture.features;updated_at=$now}
        [IO.File]::WriteAllText((Join-Path $jobs 'worker-health.json'),($data|ConvertTo-Json -Compress))
        [IO.File]::WriteAllText((Join-Path $jobs 'watcher-ready.json'),($ack|ConvertTo-Json -Compress))
    }
    foreach($state in @('Ready','Running')){
        $global:TNWorkerReuseFixture.state=$state
        Write-FixtureHeartbeat
        & (Join-Path $tmp 'studio-worker.ps1')
        & (Join-Path $tmp 'studio-worker.ps1') -VerifyOnly
    }
    # Parent PID mismatch or missing feature must not be accepted as ready.
    foreach($case in @('parent','feature')){
        $global:TNWorkerReuseFixture.parent=12001
        $global:TNWorkerReuseFixture.features=@('multipage-v1')
        if($case -eq 'parent'){$global:TNWorkerReuseFixture.parent=99999}
        else{$global:TNWorkerReuseFixture.features=@('visual-text-v1')}
        Write-FixtureHeartbeat
        $rejected=$false
        try{& (Join-Path $tmp 'studio-worker.ps1') -VerifyOnly}catch{
            if($_.Exception.Message -ne 'Fixture: verification waiting'){throw}
            $rejected=$true
        }
        if(!$rejected){throw "Invalid worker accepted: $case"}
    }
    Write-Host 'STUDIO_WORKER_REUSE_OK'
}finally{
    Set-Location $oldLocation
    Remove-Variable -Name TNWorkerReuseFixture -Scope Global -ErrorAction SilentlyContinue
    if(Test-Path -LiteralPath $tmp){Remove-Item -LiteralPath $tmp -Recurse -Force}
}
