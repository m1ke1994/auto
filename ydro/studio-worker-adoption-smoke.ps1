# Real Windows processes, isolated workspace, no Docker or paid AI calls.
[CmdletBinding()]
param()
$ErrorActionPreference='Stop'
$tmp=Join-Path ([IO.Path]::GetTempPath()) ('tn-worker-adoption-'+[guid]::NewGuid().ToString('N'))
$oldLocation=Get-Location
$watcher=$null
$supervisor=$null
$exe=(Get-Process -Id $PID).Path
function Stop-FixtureProcess($Process){
    if($Process){
        try{if(!$Process.HasExited){$Process.Kill();if(!$Process.WaitForExit(10000)){throw 'Fixture process did not exit'}}}finally{$Process.Dispose()}
    }
}
function Wait-Fixture([scriptblock]$Check,[string]$Description){
    $deadline=[DateTimeOffset]::UtcNow.AddSeconds(35)
    do{
        try{if(& $Check){return}}catch{}
        Start-Sleep -Milliseconds 250
    }while([DateTimeOffset]::UtcNow -lt $deadline)
    throw "Timeout: $Description"
}
try{
    $null=New-Item -ItemType Directory -Path $tmp
    $scripts=@(Get-ChildItem -LiteralPath $PSScriptRoot -Filter 'studio-*.ps1' -File)
    $scripts+=Get-Item -LiteralPath (Join-Path $PSScriptRoot 'start-studio.ps1')
    foreach($script in $scripts){Copy-Item -LiteralPath $script.FullName -Destination $tmp}
    $jobs=Join-Path $tmp 'studio-jobs'
    $watcher=Start-Process -FilePath $exe -ArgumentList @('-NoProfile','-ExecutionPolicy','Bypass','-File',('"'+(Join-Path $tmp 'studio-watch.ps1')+'"')) -WorkingDirectory $tmp -RedirectStandardOutput (Join-Path $tmp 'watcher.out') -RedirectStandardError (Join-Path $tmp 'watcher.err') -PassThru
    Wait-Fixture { $ack=Get-Content -LiteralPath (Join-Path $jobs 'watcher-ready.json') -Raw | ConvertFrom-Json; $ack.pid -eq $watcher.Id } 'actual watcher ready'
    $watcherId=$watcher.Id
    foreach($attempt in @(1,2)){
        $supervisor=Start-Process -FilePath $exe -ArgumentList @('-NoProfile','-ExecutionPolicy','Bypass','-File',('"'+(Join-Path $tmp 'studio-worker-supervisor.ps1')+'"')) -WorkingDirectory $tmp -RedirectStandardOutput (Join-Path $tmp "supervisor-$attempt.out") -RedirectStandardError (Join-Path $tmp "supervisor-$attempt.err") -PassThru
        Wait-Fixture {
            $h=Get-Content -LiteralPath (Join-Path $jobs 'worker-health.json') -Raw | ConvertFrom-Json
            $h.state -eq 'ready' -and $h.pid -eq $watcherId -and $h.supervisor_pid -eq $supervisor.Id -and $h.adopted -eq $true -and $h.supervisor_version -eq 2
        } "actual supervisor adoption $attempt"
        if(!$IsLinux){& (Join-Path $tmp 'studio-worker.ps1') -VerifyOnly}
        if($watcher.HasExited){throw 'Adoption stopped the original watcher'}
        Stop-FixtureProcess $supervisor
        $supervisor=$null
    }
    if($watcher.HasExited){throw 'Original watcher was lost during supervisor replacement'}
    if(@(Get-ChildItem -LiteralPath (Join-Path $jobs 'pending'),(Join-Path $jobs 'running') -Filter '*.json').Count){throw 'Unexpected jobs'}
    Write-Host 'STUDIO_WORKER_ADOPTION_OK'
}catch{
    foreach($file in @(Get-ChildItem -LiteralPath $tmp -File -Filter '*.err' -ErrorAction SilentlyContinue)){Write-Host $file.Name;Get-Content -LiteralPath $file.FullName -Tail 10}
    $log=Join-Path $tmp 'studio-jobs/supervisor.log'
    if(Test-Path -LiteralPath $log){Get-Content -LiteralPath $log -Tail 15}
    throw
}finally{
    Stop-FixtureProcess $supervisor
    Stop-FixtureProcess $watcher
    Set-Location $oldLocation
    if(Test-Path -LiteralPath $tmp){Remove-Item -LiteralPath $tmp -Recurse -Force}
}
