# Start/inspect a persistent per-user Windows Task Scheduler worker. No paid retry.
[CmdletBinding()]
param([switch]$Restart,[switch]$Status,[switch]$VerifyOnly)
$ErrorActionPreference='Stop'
if($Restart -and $VerifyOnly){throw 'Restart and VerifyOnly are mutually exclusive.'}
Set-Location $PSScriptRoot
$root=Join-Path $PSScriptRoot 'studio-jobs'
foreach($dir in @('pending','running','status','logs')){$null=New-Item -ItemType Directory -Force -Path (Join-Path $root $dir)}
$sha=[Security.Cryptography.SHA256]::Create()
try{$key=([BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($PSScriptRoot.ToLowerInvariant())))).Replace('-','').Substring(0,16)}finally{$sha.Dispose()}
$name='TrackNode-Studio-'+$key
$health=Join-Path $root 'worker-health.json'
$task=Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
if($Status){
    if($task){$task | Select-Object TaskName,State;Get-ScheduledTaskInfo -TaskName $name | Select-Object LastRunTime,LastTaskResult}
    else{Write-Host 'Persistent worker task is not registered.'}
    if(Test-Path -LiteralPath $health){Get-Content -LiteralPath $health -Raw -Encoding UTF8}
    $ack=Join-Path $root 'watcher-ready.json'
    if(Test-Path -LiteralPath $ack){Get-Content -LiteralPath $ack -Raw -Encoding UTF8}
    Get-ChildItem -LiteralPath (Join-Path $root 'pending'),(Join-Path $root 'running') -Filter '*.json' -File | Select-Object Name,DirectoryName,LastWriteTime
    return
}
& (Join-Path $PSScriptRoot 'studio-validate-scripts.ps1') -Quiet
$watcherPath=Join-Path $PSScriptRoot 'studio-watch.ps1'
$replacedId=0
$supervisorPath=Join-Path $PSScriptRoot 'studio-worker-supervisor.ps1'
function Get-WorkspaceProcess([int]$ProcessId,[string]$ScriptPath){
    if($ProcessId -le 0){return $null}
    $process=Get-CimInstance Win32_Process -Filter "ProcessId=$ProcessId" -ErrorAction Stop
    if($process -and $process.CommandLine -and $process.CommandLine.IndexOf($ScriptPath,[StringComparison]::OrdinalIgnoreCase) -ge 0){return $process}
    return $null
}
function Get-WorkspaceSupervisor {
    try{
        $data=Get-Content -LiteralPath $health -Raw -Encoding UTF8 | ConvertFrom-Json
        if($data.protocol -ne 1){return $null}
        return Get-WorkspaceProcess ([int]$data.supervisor_pid) $supervisorPath
    }catch{return $null}
}
$script:workerReadinessReason='not checked'
function Get-ReadyWorker {
    $script:workerReadinessReason='heartbeat missing or unreadable'
    try{
        $data=Get-Content -LiteralPath $health -Raw -Encoding UTF8 | ConvertFrom-Json
        $script:workerReadinessReason='invalid heartbeat timestamp'
        $age=([DateTimeOffset]::UtcNow-[DateTimeOffset]::Parse($data.updated_at)).TotalSeconds
        if($data.protocol -ne 1){$script:workerReadinessReason='unsupported heartbeat protocol';return $null}
        if($data.state -notin @('ready','busy')){$script:workerReadinessReason="supervisor state=$($data.state), pid=$($data.supervisor_pid)";return $null}
        if($age -lt -5 -or $age -gt 12){$script:workerReadinessReason="heartbeat stale or clock mismatch, age=$([Math]::Round($age,1))s";return $null}
        if($data.pid -eq $replacedId -or [int]$data.pid -le 0){$script:workerReadinessReason='waiting for a new watcher PID';return $null}
        $script:workerReadinessReason='watcher acknowledgement missing or unreadable'
        $ready=Get-Content -LiteralPath (Join-Path $root 'watcher-ready.json') -Raw -Encoding UTF8 | ConvertFrom-Json
        if($ready.protocol -ne 1 -or $ready.pid -ne $data.pid){$script:workerReadinessReason="watcher acknowledgement mismatch, heartbeat PID=$($data.pid), ack PID=$($ready.pid)";return $null}
        if($ready.features -notcontains 'multipage-v1'){$script:workerReadinessReason='watcher lacks multipage-v1; restart required';return $null}
        $script:workerReadinessReason="cannot query supervisor PID=$($data.supervisor_pid)"
        $supervisor=Get-WorkspaceProcess ([int]$data.supervisor_pid) $supervisorPath
        if(!$supervisor){$script:workerReadinessReason="supervisor PID=$($data.supervisor_pid) absent or workspace command line not confirmed";return $null}
        $script:workerReadinessReason="cannot query watcher PID=$($data.pid)"
        $child=Get-WorkspaceProcess ([int]$data.pid) $watcherPath
        if(!$child){$script:workerReadinessReason="watcher PID=$($data.pid) absent or workspace command line not confirmed";return $null}
        if($child.ParentProcessId -ne $supervisor.ProcessId){
            # A replacement supervisor can explicitly adopt the same running
            # watcher after acquiring the exclusive supervisor workspace lock.
            if($data.adopted -ne $true -or $data.supervisor_version -ne 2){
                $script:workerReadinessReason="watcher parent PID=$($child.ParentProcessId), expected supervisor PID=$($supervisor.ProcessId)";return $null
            }
        }
        $script:workerReadinessReason='ready'
        return $data
    }catch{
        $script:workerReadinessReason+=" ($($_.Exception.GetType().Name))"
        return $null
    }
}
function Write-WorkerReady($Data){
    Write-Host "STUDIO_WORKER_READY: $($Data.state), PID $($Data.pid), task $name"
}
# Task Scheduler state is not a reliable ownership check by itself. A current
# handshake from this workspace's supervisor and its actual child is enough
# to reuse the worker, even if the scheduler temporarily reports Ready.
if(!$Restart){
    $existing=Get-ReadyWorker
    if($existing){Write-WorkerReady $existing;return}
}
function Stop-IdleWorkspaceWatcher {
    # The caller must stop only this local backend before any forced idle restart.
    $compose=@('compose','-p','tracknode20','-f','docker-compose.yml','-f','docker-compose.studio.yml')
    if(Test-Path '.env.studio.local' -PathType Leaf){$compose+=@('--env-file','.env.studio.local')}
    $backends=@(& docker @compose ps --status running -q backend)
    if($LASTEXITCODE -ne 0 -or $backends.Count){throw 'Stop the local Studio backend before restarting a watcher. Use start-studio.ps1 -RestartWatcher.'}
    $remaining=@(Get-ChildItem -LiteralPath (Join-Path $root 'pending'),(Join-Path $root 'running') -Filter '*.json' -File)
    if($remaining.Count){throw 'Do not restart with queued or running jobs.'}
    $pidPath=Join-Path $root 'watcher.pid'
    if(!(Test-Path -LiteralPath $pidPath)){return 0}
    $oldId=0
    if(![int]::TryParse((Get-Content -LiteralPath $pidPath -Raw).Trim(),[ref]$oldId)){return 0}
    $process=Get-Process -Id $oldId -ErrorAction SilentlyContinue
    if(!$process){return 0}
    try {
        $null=$process.Handle
        if($process.HasExited){return 0}
        $identity=Get-CimInstance Win32_Process -Filter "ProcessId=$oldId"
        if(!$identity -or !$identity.CommandLine -or $identity.CommandLine.IndexOf($watcherPath,[StringComparison]::OrdinalIgnoreCase) -lt 0){return 0}
        $remaining=@(Get-ChildItem -LiteralPath (Join-Path $root 'pending'),(Join-Path $root 'running') -Filter '*.json' -File)
        if($remaining.Count){throw 'A job appeared; restart refused.'}
        if(!$process.HasExited){$process.Kill()}
        if(!$process.WaitForExit(15000)){throw 'Idle watcher did not exit.'}
        Write-Host "Idle watcher stopped: $oldId"
        return $oldId
    }finally{$process.Dispose()}
}
$active=@(Get-ChildItem -LiteralPath (Join-Path $root 'pending'),(Join-Path $root 'running') -Filter '*.json' -File)
if($VerifyOnly){
    # The earlier maintenance phase has already started the worker. Never
    # register, restart or replace a process during final verification.
}elseif(($task -and $task.State -eq 'Running') -or (Get-WorkspaceSupervisor)){
    if($Restart){
        if($active.Count){throw 'Do not restart the worker with queued or running jobs.'}
        $replacedId=Stop-IdleWorkspaceWatcher
    }
}else{
    $pidPath=Join-Path $root 'watcher.pid'
    if(Test-Path -LiteralPath $pidPath){
        $oldId=0
        if([int]::TryParse((Get-Content -LiteralPath $pidPath -Raw).Trim(),[ref]$oldId)){
            $old=Get-CimInstance Win32_Process -Filter "ProcessId=$oldId"
            if($old -and $old.CommandLine -and $old.CommandLine.IndexOf($watcherPath,[StringComparison]::OrdinalIgnoreCase) -ge 0){
                if($Restart){
                    if($active.Count){throw 'Do not restart with queued or running jobs.'}
                    $replacedId=Stop-IdleWorkspaceWatcher
                }else{
                    Write-Host "Existing watcher PID $oldId will be inspected by the replacement supervisor; no job will be restarted."
                }
            }
        }
    }
    $user=[Security.Principal.WindowsIdentity]::GetCurrent().Name
    $exe=(Get-Process -Id $PID).Path
    $script=Join-Path $PSScriptRoot 'studio-worker-supervisor.ps1'
    $action=New-ScheduledTaskAction -Execute $exe -Argument ('-NoLogo -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "'+$script+'"') -WorkingDirectory $PSScriptRoot
    $logonTrigger=New-ScheduledTaskTrigger -AtLogOn -User $user
    # A terminated task can report Ready even after a clean exit. Periodic
    # activation recovers that case; IgnoreNew and the exclusive lock prevent
    # two supervisors from running. Omitted duration repeats indefinitely.
    $retryTrigger=New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 2)
    $trigger=@($logonTrigger,$retryTrigger)
    $principal=New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
    $settings=New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
    $null=Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Force
    Start-ScheduledTask -TaskName $name
}
# A live process or PID alone is not sufficient. Require a recent protocol handshake.
$deadline=[DateTimeOffset]::UtcNow.AddSeconds(35)
do{
    $data=Get-ReadyWorker
    if($data){Write-WorkerReady $data;return}
    Start-Sleep -Seconds 2
}while([DateTimeOffset]::UtcNow -lt $deadline)
throw "Worker not ready: $script:workerReadinessReason. Run .\studio-worker.ps1 -Status and inspect studio-jobs\supervisor.log and watcher-error.log."
