# Windows task action: supervise the queue worker independently of the editor/terminal.
[CmdletBinding()]
param()
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$root=Join-Path $PSScriptRoot 'studio-jobs'
foreach($dir in @('pending','running','status','logs')){$null=New-Item -ItemType Directory -Force -Path (Join-Path $root $dir)}
. (Join-Path $PSScriptRoot 'studio-worker-io.ps1')
$lock=[IO.File]::Open((Join-Path $root 'supervisor.lock'),[IO.FileMode]::OpenOrCreate,[IO.FileAccess]::ReadWrite,[IO.FileShare]::None)
$heartbeat=Join-Path $root 'worker-health.json'
$readyFile=Join-Path $root 'watcher-ready.json'
$supervisorLog=Join-Path $root 'supervisor.log'
$worker=$null
$adopted=$false
function Log-Worker([string]$Message){
    try{Add-Content -LiteralPath $supervisorLog -Encoding UTF8 -Value ("{0:o} {1}" -f [DateTimeOffset]::Now,$Message) -ErrorAction Stop}catch{Write-Warning 'Supervisor log unavailable; supervision continues.'}
}
function Report-Worker([string]$State,[int]$WorkerId=0,[string]$Reason=''){
    try {
        Write-StudioJson $heartbeat @{protocol=1;state=$State;pid=$WorkerId;supervisor_pid=$PID;supervisor_version=2;adopted=$adopted;updated_at=[DateTimeOffset]::UtcNow.ToString('o');reason=$Reason}
    } catch { Write-Warning 'Heartbeat write failed; supervision continues.' }
}
function Find-ExistingWatcher {
    $pidFile=Join-Path $root 'watcher.pid'
    if(!(Test-Path -LiteralPath $pidFile)){return $null}
    $oldId=0
    if(![int]::TryParse((Get-Content -LiteralPath $pidFile -Raw).Trim(),[ref]$oldId) -or $oldId -le 0){return $null}
    $old=Get-CimInstance Win32_Process -Filter "ProcessId=$oldId" -ErrorAction Stop
    if(!$old -or !$old.CommandLine -or $old.CommandLine.IndexOf((Join-Path $PSScriptRoot 'studio-watch.ps1'),[StringComparison]::OrdinalIgnoreCase) -lt 0){return $null}
    # Require the matching acknowledgement AND the actual exclusive watcher
    # lock. Never start another watcher or kill this one if adoption is unsafe.
    $ack=Get-Content -LiteralPath $readyFile -Raw -Encoding UTF8 | ConvertFrom-Json
    if($ack.protocol -ne 1 -or $ack.pid -ne $oldId -or $ack.features -notcontains 'multipage-v1'){throw 'Existing watcher acknowledgement is missing or incompatible; safe adoption deferred'}
    $probe=$null
    try {
        $probe=[IO.File]::Open((Join-Path $root 'watcher.lock'),[IO.FileMode]::Open,[IO.FileAccess]::ReadWrite,[IO.FileShare]::None)
    }catch [IO.IOException]{
        if(($_.Exception.HResult -band 0xffff) -notin @(32,33)){throw}
    }finally{if($probe){$probe.Dispose()}}
    if($probe){throw 'Existing watcher does not hold its workspace lock; adoption deferred'}
    $candidate=Get-Process -Id $oldId -ErrorAction Stop
    try{
        $null=$candidate.Handle
        if($candidate.HasExited){$candidate.Dispose();return $null}
        $identity=Get-CimInstance Win32_Process -Filter "ProcessId=$oldId" -ErrorAction Stop
        if(!$identity -or $identity.CreationDate -ne $old.CreationDate){throw 'Watcher identity changed during adoption'}
        return $candidate
    }catch{$candidate.Dispose();throw}
}
try {
    while($true){
        $adopted=$false
        Report-Worker 'starting' 0 'Waiting for queue worker'
        try {
            # Adopt first: Docker may be unavailable temporarily, and an
            # existing watcher may still be completing a paid request.
            $worker=Find-ExistingWatcher
            if($worker){
                $adopted=$true
                Log-Worker "Watcher adopted: PID $($worker.Id)"
            }else{
                & docker info --format '{{.ServerVersion}}' 2>$null | Out-Null
                if($LASTEXITCODE -ne 0){throw 'Docker Desktop is not ready'}
                $stamp=[DateTime]::UtcNow.ToString('yyyyMMdd-HHmmssfff')
                foreach($name in @('watcher.log','watcher-error.log')){
                    $path=Join-Path $root $name
                    if(Test-Path -LiteralPath $path -PathType Leaf){
                        Move-Item -LiteralPath $path -Destination ($path+'.'+$stamp+'.old') -ErrorAction Stop
                    }
                }
                $exe=(Get-Process -Id $PID).Path
                $script=Join-Path $PSScriptRoot 'studio-watch.ps1'
                $startArgs=@{FilePath=$exe;ArgumentList=@('-NoLogo','-NoProfile','-ExecutionPolicy','Bypass','-File',('"'+$script+'"'));WorkingDirectory=$PSScriptRoot;RedirectStandardOutput=(Join-Path $root 'watcher.log');RedirectStandardError=(Join-Path $root 'watcher-error.log');PassThru=$true}
                if($IsWindows){$startArgs.WindowStyle='Hidden'}
                $worker=Start-Process @startArgs
                Log-Worker "Watcher started: PID $($worker.Id)"
            }
            while(!$worker.HasExited){
                try{
                    $ready=Get-Content -LiteralPath $readyFile -Raw -Encoding UTF8 | ConvertFrom-Json
                    if($ready -and $ready.pid -eq $worker.Id -and $ready.protocol -eq 1){
                        $age=([DateTimeOffset]::UtcNow-[DateTimeOffset]::Parse($ready.updated_at)).TotalSeconds
                        $running=@(Get-ChildItem -LiteralPath (Join-Path $root 'running') -Filter '*.json' -File -ErrorAction Stop)
                        if($running.Count -gt 0){Report-Worker 'busy' $worker.Id}
                        elseif($age -ge -5 -and $age -le 15){Report-Worker 'ready' $worker.Id}
                        else{Report-Worker 'blocked' $worker.Id 'Watcher alive, no recent idle acknowledgement'}
                    }else{Report-Worker 'starting' $worker.Id 'Waiting for watcher readiness'}
                }catch{
                    # A transient sharing/JSON/telemetry failure must not
                    # terminate supervision or cause a second paid request.
                    Report-Worker 'blocked' $worker.Id 'Watcher telemetry temporarily unavailable'
                }
                Start-Sleep -Seconds 2
                $worker.Refresh()
            }
            $code='unknown'
            try{$code=$worker.ExitCode}catch{}
            Log-Worker "Watcher exited: code $code"
            $worker.Dispose()
            $worker=$null
            Report-Worker 'recovering' 0 'Watcher exited; safe restart scheduled'
        }catch{
            Log-Worker ("Worker supervisor: "+$_.Exception.Message)
            # Leave any live watcher alone. The next iteration will adopt it
            # via its PID, acknowledgement and exclusive workspace lock.
            if($worker){$worker.Dispose();$worker=$null}
            Report-Worker 'recovering' 0 'Worker unavailable; retrying startup'
        }
        Start-Sleep -Seconds 10
    }
}finally{
    if($worker){$worker.Dispose()}
    Report-Worker 'offline' 0 'Supervisor stopped'
    $lock.Dispose()
}
