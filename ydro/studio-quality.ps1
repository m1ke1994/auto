param(
    [Parameter(Mandatory=$true)][string]$Prompt,
    [ValidateSet("standard","premium","cinema")][string]$Profile="cinema",
    [ValidateSet("realistic","stylized")][string]$AssetStyle="realistic",
    [switch]$SkipVisualReview,
    [switch]$RebuildImages,
    [switch]$AllowVisualWarnings,
    [ValidateRange(0,1)][int]$MaxRepairs=0,
    [ValidateRange(0,10)][int]$MaxTechnicalRepairs=0,
    [ValidateRange(0,1)][int]$MaxGenerationRetries=0,
    [ValidateSet("auto","immersive","product","split","cinematic","editorial","environment")][string]$HeroMode="auto",
    [switch]$RequireModel,
    [string]$PreflightDirectory="",
    [string]$ResultFile="",
    [string]$ProgressFile="",
    [string]$ContactsJson="",
    [string]$PagesJson=""
)
$ErrorActionPreference = "Stop"
if ($PagesJson -and $PagesJson.Trim() -ne "[]") { throw "New multipage generation is disabled; no paid request started." }
Set-Location $PSScriptRoot
. (Join-Path $PSScriptRoot "studio-progress.ps1")
if ($AllowVisualWarnings -and $MaxRepairs -gt 0) { throw "Preview mode does not allow automatic paid visual repairs." }
. (Join-Path $PSScriptRoot "studio-visual-policy.ps1")
if (!(Test-Path .env.studio.local)) { throw "Missing .env.studio.local" }
$compose = @("compose","--env-file",".env.studio.local","-p","tracknode20-agent","-f","docker-compose.openhands.yml")
function Assert-Exit([string]$Step) {
    if ($LASTEXITCODE -ne 0) { throw "$Step failed ($LASTEXITCODE)" }
}
function Write-RunPointer([string]$Directory) {
    if (!$ResultFile) { return }
    $target=[IO.Path]::GetFullPath($ResultFile)
    $parent=Split-Path -Parent $target
    if (!(Test-Path -LiteralPath $parent -PathType Container)) { throw "ResultFile parent does not exist: $parent" }
    $temp=$target+".tmp"
    [IO.File]::WriteAllText($temp,[IO.Path]::GetFullPath($Directory),[Text.UTF8Encoding]::new($false))
    Move-Item -LiteralPath $temp -Destination $target -Force
}
$jobClock=[Diagnostics.Stopwatch]::StartNew()
$stageClock=[Diagnostics.Stopwatch]::StartNew()
Write-StudioProgress $ProgressFile "preparing"
function Get-StudioContextLatestWriteTimeUtc([string]$ContextPath) {
    if (!(Test-Path -LiteralPath $ContextPath -PathType Container)) { throw "Studio image build context is missing: $ContextPath" }
    $files=@(Get-ChildItem -LiteralPath $ContextPath -File -Recurse | Where-Object {
        $_.FullName -notmatch '[\\/](node_modules|__pycache__|\.git|\.venv)[\\/]'
    })
    if (!$files.Count) { return [DateTime]::MinValue }
    return ($files | Sort-Object LastWriteTimeUtc -Descending | Select-Object -First 1).LastWriteTimeUtc
}
function Ensure-StudioImage([string]$Image,[scriptblock]$Build,[string]$Label,[string]$ContextPath) {
    $exists=$false
    if (!$RebuildImages) {
        & docker image inspect $Image *> $null
        $exists=($LASTEXITCODE -eq 0)
    }
    if ($exists -and $ContextPath) {
        $createdText=& docker image inspect --format '{{.Created}}' $Image 2>$null
        if ($LASTEXITCODE -ne 0) { $exists=$false }
        else {
            try {
                $created=[DateTimeOffset]::Parse([string]$createdText)
                $latest=Get-StudioContextLatestWriteTimeUtc $ContextPath
                if ($created.UtcDateTime -lt $latest) {
                    $exists=$false
                    Write-Host "IMAGE_STALE: $Image; build context changed after the image. Rebuilding."
                }
            } catch {
                $exists=$false
                Write-Warning "IMAGE_STALE: cannot verify build timestamp for $Image; rebuilding safely."
            }
        }
    }
    if ($exists) {
        Write-Host "IMAGE_READY: $Image (source context verified; reuse local image)"
        return
    }
    Write-Host "IMAGE_BUILD: $Label"
    & $Build
    Assert-Exit "$Label build"
}
Ensure-StudioImage "tracknode20-agent-openhands:latest" { & docker @compose build openhands } "Agent" (Join-Path $PSScriptRoot "docker/studio-agent")
Ensure-StudioImage "tracknode-studio-build:latest" { docker build -t tracknode-studio-build -f docker/studio-build/Dockerfile docker/studio-build } "Site builder" (Join-Path $PSScriptRoot "docker/studio-build")
Ensure-StudioImage "tracknode-studio-audit:latest" { docker build -t tracknode-studio-audit docker/studio-audit } "Browser audit" (Join-Path $PSScriptRoot "docker/studio-audit")
$previousNativePreference=$ErrorActionPreference
$ErrorActionPreference='Continue'
& docker @compose run --rm --no-deps openhands --check 2>&1 | Out-Host
$sdkExit=$LASTEXITCODE
$ErrorActionPreference=$previousNativePreference
if($sdkExit -ne 0){throw "SDK check failed ($sdkExit)"}
Write-Host ("STUDIO_TIMING: preparing; seconds="+[Math]::Round($stageClock.Elapsed.TotalSeconds,1))
$stageClock.Restart()
Write-StudioProgress $ProgressFile "assets"
if ($PreflightDirectory) {
    $preflight=(Resolve-Path -LiteralPath $PreflightDirectory).Path
} else {
    $preflight=& (Join-Path $PSScriptRoot "studio-preflight.ps1") -Prompt $Prompt -Profile $Profile -AssetStyle $AssetStyle -HeroMode $HeroMode -RequireModel:$RequireModel -NoBuild -ReturnResult
}
$selection=Get-Content -LiteralPath (Join-Path $preflight "selection.json") -Raw -Encoding UTF8 | ConvertFrom-Json
if ($selection.status -notin @("approved","no_model")) { throw "Preflight did not approve generation" }
if ($RequireModel -and $selection.status -ne "approved") { throw "Required model not approved" }
$out = (New-Item -ItemType Directory -Path (Join-Path $PWD ("studio-agent-output/" + [guid]::NewGuid().ToString())) -Force).FullName
Write-Host "Output: $out"
Write-RunPointer $out
Write-Host ("STUDIO_TIMING: assets; seconds="+[Math]::Round($stageClock.Elapsed.TotalSeconds,1))
$stageClock.Restart()
Write-StudioProgress $ProgressFile "generating"
$prompt64=[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($Prompt))
$contactArgs=@()
if ($ContactsJson -and $ContactsJson -ne '{}') {
    if ($ContactsJson.Length -gt 3000) { throw 'Contact data exceeds limit' }
    $contactArgs=@('--contacts-b64',[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($ContactsJson)))
}
$generationAttempt=0
while ($true) {
    $generationLog=Join-Path $out "generation.log"
    $previousPreference=$ErrorActionPreference
    try {
        # Preserve native stderr in the attempt log without treating successful
        # provider/BuildKit diagnostics as terminating PowerShell errors.
        $ErrorActionPreference="Continue"
        $modelArgs=@()
        if($RequireModel){$modelArgs=@('--require-model')}
        & docker @compose run --rm --no-deps -v "$($preflight):/preflight:ro" -v "$($out):/output" openhands --preflight --profile $Profile --asset-style $AssetStyle --prompt-b64 $prompt64 @modelArgs @contactArgs 2>&1 |
            ForEach-Object { "$_" } | Tee-Object -FilePath $generationLog | Out-Host
        $generationExit=$LASTEXITCODE
    } finally { $ErrorActionPreference=$previousPreference }

    $checkpoint=Join-Path $out "source-checkpoint.zip"
    $sourceFailure=Join-Path $out "source-failure.json"
    $generationLogText=if(Test-Path -LiteralPath $generationLog -PathType Leaf){Get-Content -LiteralPath $generationLog -Raw -Encoding UTF8}else{""}
    if ($generationExit -ne 0 -and (Test-Path -LiteralPath $checkpoint -PathType Leaf) -and !(Test-Path -LiteralPath (Join-Path $out 'tracknode-agent-site.zip'))) {
        Write-Host "OFFLINE_SOURCE_RECOVERY_START: generator exit=$generationExit; no paid retry"
        & docker run --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges --memory 1g --pids-limit 128 --tmpfs '/tmp:rw,size=64m' -v "$($checkpoint):/recovery-source.zip:ro" -v "$($out):/output" --entrypoint python tracknode20-agent-openhands /opt/studio-agent/offline_recovery.py checkpoint $Profile | Out-Host
        $recoveryExit=$LASTEXITCODE
        if($recoveryExit -eq 0 -and (Test-Path -LiteralPath (Join-Path $out 'tracknode-agent-site.zip') -PathType Leaf)){$generationExit=0}
        else{Write-Warning 'Saved source is not complete enough for safe offline recovery; original checkpoint retained.'}
    }
    if ($generationExit -eq 0 -or ($generationExit -eq 42 -and (Test-Path -LiteralPath $sourceFailure -PathType Leaf))) { break }

    $nonRecoverablePattern='(?i)(AuthenticationError|status_code\s*=\s*(401|403)|invalid api key|unauthorized|ENOSPC|ENOMEM|EACCES|EPERM|out of memory|no space left|docker daemon|OCI runtime|failed to start container)'
    if ($generationLogText -match $nonRecoverablePattern) {
        throw "AI generation stopped on an authentication or infrastructure error ($generationExit); no paid retry. Diagnostics preserved: $out"
    }

    if ($generationExit -in @(1,124) -and (Test-Path -LiteralPath $checkpoint -PathType Leaf)) {
        if (!(Test-Path -LiteralPath $sourceFailure -PathType Leaf)) {
            $details=@($generationLogText -split "\r?\n" | Where-Object { $_ -match '(?i)(OpenHands generation failed|LLM request failed|exception_type=|status_code=|STUDIO_SOURCE_ISSUE|STUDIO_FAILURE)' } | Select-Object -Last 12) -join [Environment]::NewLine
            if ($details.Length -gt 4000) { $details=$details.Substring($details.Length-4000) }
            $diagnostic="OpenHands stopped with exit code $generationExit after saving a recoverable checkpoint. Continue from this checkpoint, preserve completed source and approved assets, complete missing source-contract requirements, run quality_check and record the final review. Do not restart art direction or repeat asset searches."
            if ($details) { $diagnostic+=[Environment]::NewLine+"Provider/runner diagnostics: "+$details }
            $failurePayload=@{kind="tracknode-technical-failure";stage="source";diagnostic=$diagnostic}
            [IO.File]::WriteAllText($sourceFailure,($failurePayload | ConvertTo-Json -Depth 4),[Text.UTF8Encoding]::new($false))
        }
        Write-Warning "GENERATION_CHECKPOINT_RECOVERY: continuing from saved source checkpoint; bounded stage-specific technical repairs are available."
        break
    }

    $transientPattern='(?i)(litellm\.exceptions\.(InternalServerError|RateLimitError|ServiceUnavailableError|Timeout|APIConnectionError)|status_code\s*=\s*(408|425|429|500|502|503|504)|HTTP\s*(408|425|429|500|502|503|504)|temporarily unavailable|connection reset|connection error|read timeout|timed out|TLS handshake)'
    $transient=($generationExit -eq 124) -or ($generationLogText -match $transientPattern)
    if (!$transient -or $generationAttempt -ge $MaxGenerationRetries) {
        throw "AI generation failed ($generationExit); no safe automatic retry remains. Any checkpoint and diagnostics are preserved: $out"
    }

    $generationAttempt++
    $delay=[int][Math]::Min(30,8*[Math]::Pow(2,$generationAttempt-1))
    Write-Warning "TRANSIENT_PROVIDER_RETRY: attempt $($generationAttempt+1)/2 after $delay seconds; previous output is preserved."
    Start-Sleep -Seconds $delay
    $out=(New-Item -ItemType Directory -Path (Join-Path $PWD ("studio-agent-output/" + [guid]::NewGuid().ToString())) -Force).FullName
    Write-Host "Retry output: $out"
    Write-RunPointer $out
}
$recoverableCheckpoint=($generationExit -in @(1,42,124)) -and
    (Test-Path -LiteralPath (Join-Path $out "source-checkpoint.zip") -PathType Leaf) -and
    (Test-Path -LiteralPath (Join-Path $out "source-failure.json") -PathType Leaf)
if ($generationExit -ne 0 -and !$recoverableCheckpoint) {
    throw "AI generation failed ($generationExit); checkpoint, if any, preserved: $out"
}
Write-Host ("STUDIO_TIMING: generation; seconds="+[Math]::Round($stageClock.Elapsed.TotalSeconds,1))
$stageClock.Restart()
$out = & (Join-Path $PSScriptRoot "studio-technical.ps1") -RunDirectory $out -Prompt $Prompt -Profile $Profile -AssetStyle $AssetStyle -MaxTechnicalRepairs $MaxTechnicalRepairs -ProgressFile $ProgressFile -ResultFile $ResultFile
$dist=Join-Path $out "dist"
$report=Join-Path $out "quality-report"
Write-Host ("STUDIO_TIMING: technical; seconds="+[Math]::Round($stageClock.Elapsed.TotalSeconds,1))
$stageClock.Restart()
Write-StudioProgress $ProgressFile "visual-review"
if ($AllowVisualWarnings) {
    # This branch is reachable only after studio-technical returned a passed run.
    # Keep the strict CLI behavior below; Studio can inspect a technically valid draft.
    $visual=@{status='skipped';score=$null;threshold=85}
    if (!$SkipVisualReview) {
        $visual=@{status='unavailable';score=$null;threshold=85}
        try {
            $result=& (Join-Path $PSScriptRoot "studio-visual-review.ps1") -RunDirectory $out -Prompt $Prompt -NoBuild -ReturnResult
            $review=$null
            if ($result.Report -and (Test-Path -LiteralPath $result.Report -PathType Leaf)) {
                $review=Get-Content -LiteralPath $result.Report -Raw -Encoding UTF8 | ConvertFrom-Json
            }
            $visual=Get-StudioVisualOutcome $result.Code $review
        } catch {
            # Do not expose provider bodies/credentials. The review script retains diagnostics.
            Write-Warning "Visual review unavailable; keeping technically passed local preview."
        }
    }
    $visual.technical_passed=$true
    $meta=Join-Path $out "studio-result.json"
    [IO.File]::WriteAllText($meta,($visual | ConvertTo-Json -Depth 4),[Text.UTF8Encoding]::new($false))
    Write-Host "STUDIO_PREVIEW_READY: $out; visual_status=$($visual.status); score=$($visual.score)"
    if ($visual.status -ne 'passed') { Write-Warning "Preview only: premium visual acceptance has not been achieved." }
} elseif ($SkipVisualReview) {
    Write-Host "Visual review skipped by request; artistic quality unverified."
} else {
    $result=& (Join-Path $PSScriptRoot "studio-visual-review.ps1") -RunDirectory $out -Prompt $Prompt -NoBuild -ReturnResult
    if ($result.Code -eq 2 -and $MaxRepairs -gt 0) {
        & (Join-Path $PSScriptRoot "studio-repair.ps1") -RunDirectory $out -ReviewFile $result.Report -Prompt $Prompt -Profile $Profile -AssetStyle $AssetStyle -MaxRepairs $MaxRepairs -NoBuild
    } elseif ($result.Code -ne 0) {
        throw "Visual review failed or requires revision. Outputs preserved: $out"
    } else {
        Write-Host "Technical and AI visual reviews passed; human acceptance remains separate."
    }
}
Write-Host ("STUDIO_TIMING: visual-review; seconds="+[Math]::Round($stageClock.Elapsed.TotalSeconds,1))
Write-Host ("STUDIO_TIMING: total; seconds="+[Math]::Round($jobClock.Elapsed.TotalSeconds,1))
Write-StudioProgress $ProgressFile "finalizing"
if ($ResultFile) {
    Write-RunPointer $out
}
