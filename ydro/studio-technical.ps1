param(
    [Parameter(Mandatory=$true)][string]$RunDirectory,
    [Parameter(Mandatory=$true)][string]$Prompt,
    [ValidateSet("standard","premium","cinema")][string]$Profile="cinema",
    [ValidateSet("realistic","stylized")][string]$AssetStyle="realistic",
    [ValidateRange(0,10)][int]$MaxTechnicalRepairs=0,
    [string]$ProgressFile="",
    [string]$ResultFile=""
)
# This helper expects prebuilt trusted agent/builder/audit images.
# Automated Studio jobs get one paid technical repair; explicit offline recovery stays free.
# Only stdout return value is the technically passed run directory.
$ErrorActionPreference="Stop"
Set-Location $PSScriptRoot
. (Join-Path $PSScriptRoot "studio-progress.ps1")
function Write-RunPointer([string]$Directory) {
    if (!$ResultFile) { return }
    $target=[IO.Path]::GetFullPath($ResultFile)
    $parent=Split-Path -Parent $target
    if (!(Test-Path -LiteralPath $parent -PathType Container)) { throw "ResultFile parent does not exist: $parent" }
    $temp=$target+".tmp"
    [IO.File]::WriteAllText($temp,[IO.Path]::GetFullPath($Directory),[Text.UTF8Encoding]::new($false))
    Move-Item -LiteralPath $temp -Destination $target -Force
}
$run=(Resolve-Path -LiteralPath $RunDirectory).Path
Write-RunPointer $run
$compose=@("compose","--env-file",".env.studio.local","-p","tracknode20-agent","-f","docker-compose.openhands.yml")
$prompt64=[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($Prompt))
$checksPath=Join-Path $PSScriptRoot "docker/studio-agent/technical-checks.json"
if (!(Test-Path -LiteralPath $checksPath -PathType Leaf)) { throw "Shared technical-repair allowlist is missing: $checksPath" }
$checksJson=Get-Content -LiteralPath $checksPath -Raw -Encoding UTF8
$parsedChecks=ConvertFrom-Json -InputObject $checksJson
$repairableChecks=@()
foreach($check in $parsedChecks){
    if($check -isnot [string] -or [string]::IsNullOrWhiteSpace($check)){
        throw "Shared technical-repair allowlist contains a non-string or empty entry: $checksPath"
    }
    $repairableChecks+= $check
}
if ($repairableChecks.Count -lt 10 -or $repairableChecks -notcontains "rendered" -or $repairableChecks -notcontains "heroFilm") {
    throw "Shared technical-repair allowlist is invalid: $checksPath"
}
$localHeroUsed=$false
$repairProbeRequired=$false
$focusHero=$false
$heroChecks=@('heroCTA','heroLayout','heroCaptions','heroFraming')
for ($attempt=0; $attempt -le $MaxTechnicalRepairs; $attempt++) {
    $attemptClock=[Diagnostics.Stopwatch]::StartNew()
    $archive=Join-Path $run "tracknode-agent-site.zip"
    $failure=Join-Path $run "technical-failure.json"
    $sourceFailure=Join-Path $run "source-failure.json"
    $diagnostic=$null
    if (!(Test-Path -LiteralPath $archive -PathType Leaf)) {
        $archive=Join-Path $run "source-checkpoint.zip"
        if (!(Test-Path -LiteralPath $archive -PathType Leaf) -or !(Test-Path -LiteralPath $sourceFailure -PathType Leaf)) {
            throw "No recoverable source-gate checkpoint: $run"
        }
        $diagnostic=Get-Content -LiteralPath $sourceFailure -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($diagnostic.kind -ne "tracknode-technical-failure" -or $diagnostic.stage -ne "source") { throw "Invalid source failure report" }
    } else {
        # Fresh attempt directories only. Never overwrite a prior build or audit.
        $source=Join-Path $run "site"
        $dist=Join-Path $run "dist"
        $report=Join-Path $run "quality-report"
        if ((Test-Path -LiteralPath $source) -or (Test-Path -LiteralPath $dist) -or (Test-Path -LiteralPath $report)) {
            throw "Technical pipeline requires a fresh attempt directory; existing results preserved: $run"
        }
        Write-StudioProgress $ProgressFile "building"
        Expand-Archive -LiteralPath $archive -DestinationPath $source
        # Apply the trusted, offline mobile-navigation runtime before every build.
        # This also upgrades older source archives without another paid model call.
        docker run --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges --memory 256m --cpus 1 --pids-limit 64 --user 10001:10001 --tmpfs "/tmp:rw,size=32m" -v "$($source):/source:rw" --entrypoint python tracknode20-agent-openhands /opt/studio-agent/navigation_runtime.py /source | Out-Host
        if ($LASTEXITCODE -ne 0) { throw "Trusted mobile-navigation normalization failed; original source and prior outputs preserved: $run" }
        $null=New-Item -ItemType Directory -Path $dist
        $buildLog=Join-Path $run "build.log"
        $previousPreference=$ErrorActionPreference
        try {
            $ErrorActionPreference="Continue"
            docker run --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges --memory 1g --cpus 2 --pids-limit 128 --tmpfs "/work:rw,exec,size=256m,uid=1000,gid=1000" --tmpfs "/tmp:rw,size=64m" -v "$($source):/source:ro" -v "$($dist):/output" tracknode-studio-build 2>&1 | ForEach-Object { "$_" } | Tee-Object -FilePath $buildLog | Out-Host
            $buildExit=$LASTEXITCODE
        } finally { $ErrorActionPreference=$previousPreference }
        if ($buildExit -ne 0) {
            $log=Get-Content -LiteralPath $buildLog -Raw
            # Conservative classification: only known compiler failures are sent to AI.
            if ($buildExit -ne 1 -or $log -notmatch '(?i)error during build|build failed with [0-9]+ error|VueCompilerError' -or $log -match '(?i)ENOSPC|ENOMEM|EACCES|EPERM|EIO|out of memory|heap limit|context canceled|snapshot|docker daemon|OCI runtime|no space left|permission denied|read-only file system|cannot find module.*(/opt/studio|node_modules)|failed to (mount|copy|extract)') {
                throw "Build infrastructure or unclassified error ($buildExit); no paid repair. See $buildLog"
            }
            $tail=($log -split "\r?\n" | Select-Object -Last 90) -join "\n"
            if ($tail.Length -gt 12000) { $tail=$tail.Substring($tail.Length-12000) }
            $diagnostic=@{kind="tracknode-technical-failure";stage="build";diagnostic=$tail}
        } else {
            if (!(Test-Path -LiteralPath (Join-Path $dist "index.html") -PathType Leaf)) { throw "No built index.html; no paid repair: $run" }
            $pagePlanPath=Join-Path $source 'PAGES.json'
            $expectedPages=@()
            if(Test-Path -LiteralPath $pagePlanPath -PathType Leaf){
                $parsedPages=Get-Content -LiteralPath $pagePlanPath -Raw -Encoding UTF8 | ConvertFrom-Json
                if($parsedPages.slug -is [array]){
                    $expectedPages=@(for($pageIndex=0;$pageIndex -lt $parsedPages.slug.Count;$pageIndex++){
                        [pscustomobject]@{slug=[string]$parsedPages.slug[$pageIndex];title=[string]$parsedPages.title[$pageIndex]}
                    })
                } else {$expectedPages=@($parsedPages)}
                if($expectedPages.Count -lt 1 -or $expectedPages.Count -gt 5){throw "Invalid multipage source manifest: $run"}
                if(!(Test-Path -LiteralPath (Join-Path $dist 'tn-pages-contract.json') -PathType Leaf)){throw "Built multipage manifest missing: $run"}
                foreach($p in @($expectedPages)){
                    $slug=[string]$p.slug
                    if($slug -notmatch '^[a-z][a-z0-9-]{0,31}$' -or !(Test-Path -LiteralPath (Join-Path -Path $dist -ChildPath ($slug+'.html')) -PathType Leaf)){throw "Built page missing: $slug; $run"}
                }
            }
            Write-Host "SOURCE_AND_BUILD_READY: $run"
            Write-Host "Preview folder: $dist"
            Write-StudioProgress $ProgressFile "auditing"
            # Retry a transient browser/screenshot failure once on the same
            # immutable build, before considering any paid source repair.
            # Keep both complete reports; never retry a normal functional rejection.
            for($auditAttempt=0;$auditAttempt -lt 2;$auditAttempt++){
                $null=New-Item -ItemType Directory -Path $report
                if($auditAttempt -eq 0){
                    for($preflightAttempt=0;$preflightAttempt -lt 2;$preflightAttempt++){
                        docker run --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges --memory 1g --cpus 2 --pids-limit 128 --tmpfs "/tmp:rw,exec,size=256m,mode=1777" -v "$($dist):/site:ro" -v "$($report):/report" --entrypoint node tracknode-studio-audit /opt/audit/preflight.mjs | Out-Host
                        $preflightExit=$LASTEXITCODE
                        $preflightPath=Join-Path $report 'preflight.json'
                        $preflight=$null
                        if(Test-Path -LiteralPath $preflightPath -PathType Leaf){
                            try{$preflight=Get-Content -LiteralPath $preflightPath -Raw -Encoding UTF8 | ConvertFrom-Json}
                            catch{Write-Warning "Browser preflight report unreadable: $preflightPath"}
                        }
                        if($preflightExit -ne 0 -or !$preflight -or $preflight.passed -ne $true){
                            # A report with device checks is a functional candidate failure and
                            # must enter the bounded technical-repair loop. Only a missing or
                            # explicitly browser/infrastructure-failed report is terminal after
                            # the existing transient retry budget is exhausted.
                            $preflightRows=@($preflight.checks)
                            $preflightFailureNames=@(foreach($row in $preflightRows){
                                foreach($check in $row.checks.PSObject.Properties){
                                    if($check.Value -ne $true){[string]$check.Name}
                                }
                            })
                            $preflightFailures=@($preflightFailureNames | Sort-Object -Unique)
                            $preflightInfrastructure=(!$preflight -or @($preflight.errors | Where-Object {$_}).Count -gt 0 -or $preflightRows.Count -ne 2 -or !$preflightFailures)
                            if($preflightInfrastructure){
                                if($preflightAttempt -eq 0){
                                    $preflightRetry=Join-Path $run 'quality-report-preflight-attempt-1'
                                    if(Test-Path -LiteralPath $preflightRetry){throw "Browser preflight infrastructure retry directory already exists: $preflightRetry"}
                                    Move-Item -LiteralPath $report -Destination $preflightRetry
                                    $null=New-Item -ItemType Directory -Path $report
                                    Write-Warning "OFFLINE_PREFLIGHT_RETRY: transient/browser infrastructure failure; first report preserved: $preflightRetry"
                                    continue
                                }
                                $detail=if($preflight -and $preflight.errors){(@($preflight.errors) -join '; ')}else{"exit=$preflightExit; report unavailable"}
                                throw "Browser preflight infrastructure failure after bounded retry: $detail. Report: $preflightPath"
                            }
                            $unsupportedPreflight=@($preflightFailures | Where-Object {$_ -notin $repairableChecks})
                            if($unsupportedPreflight.Count -gt 0){
                                throw "Browser preflight failure requires separate diagnosis: $($unsupportedPreflight -join ', '). Report: $preflightPath"
                            }
                            $diagnostic=@{kind="tracknode-technical-failure";stage="preflight";preflight=$preflight}
                            Write-Warning "BROWSER_PREFLIGHT_FAILED: repairable checks=$($preflightFailures -join ', '); full audit deferred. Report: $preflightPath"
                        }
                        break
                    }
                }
                if($diagnostic -and $diagnostic.stage -eq 'preflight'){ break }
                # Diagnose the repair candidate before expensive screenshots.
                # First generation retains its existing single full audit.
                # A focused Hero pass is only a repair probe, never acceptance.
                if($auditAttempt -eq 0 -and $repairProbeRequired){
                    $diagnosticMode=if($focusHero){'--repair-hero'}else{'--diagnostic-only'}
                    docker run --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges --memory 2g --cpus 3 --pids-limit 256 --shm-size 256m --tmpfs "/tmp:rw,exec,size=512m,mode=1777" -v "$($dist):/site:ro" -v "$($report):/report" tracknode-studio-audit $Profile $diagnosticMode | Out-Host
                    $probeExit=$LASTEXITCODE
                    $probePath=Join-Path $report 'diagnostic-report.json'
                    $probe=$null
                    if(Test-Path -LiteralPath $probePath -PathType Leaf){
                        try{$probe=Get-Content -LiteralPath $probePath -Raw -Encoding UTF8 | ConvertFrom-Json}
                        catch{Write-Warning 'Diagnostic report unreadable; full audit required.'}
                    }
                    $probeFailed=@(foreach($row in @($probe.checks)){if($row -and $row.checks){foreach($c in $row.checks.PSObject.Properties){if($c.Value -ne $true){[string]$c.Name}}}})
                    $probeDevices=@($probe.checks | ForEach-Object {$_.name} | Sort-Object -Unique)
                    $probeValid=$probe -and $probe.diagnosticOnly -eq $true -and $probe.passed -eq $false -and !$probe.error -and @($probe.checks).Count -eq 2 -and $probeDevices.Count -eq 2 -and $probeDevices -contains 'desktop' -and $probeDevices -contains 'mobile'
                    if($probeValid -and $probeExit -eq 1 -and $probe.functionalPassed -eq $false -and $probeFailed.Count -gt 0){
                        # Preserve the actual diagnostics, but never manufacture a
                        # passing full report or screenshot manifest.
                        $audit=$probe
                        $auditExit=1
                        $reportPath=Join-Path $report 'quality-report.json'
                        Copy-Item -LiteralPath $probePath -Destination $reportPath
                        Write-Host "FAST_DIAGNOSIS_FAILED: $($probeFailed -join ', '); screenshots deferred"
                        break
                    }
                    Write-Host "FAST_DIAGNOSIS_COMPLETE: full acceptance audit required"
                }
                docker run --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges --memory 2g --cpus 3 --pids-limit 256 --shm-size 256m --tmpfs "/tmp:rw,exec,size=512m,mode=1777" -v "$($dist):/site:ro" -v "$($report):/report" tracknode-studio-audit $Profile | Out-Host
                $auditExit=$LASTEXITCODE
                $reportPath=Join-Path $report "quality-report.json"
                $audit=$null
                if(Test-Path -LiteralPath $reportPath -PathType Leaf){
                    try{$audit=Get-Content -LiteralPath $reportPath -Raw -Encoding UTF8 | ConvertFrom-Json}
                    catch{Write-Warning 'Browser audit report unreadable; retaining diagnostic files.'}
                }
                $transient=(!$audit) -or ($audit.passed -ne $true -and (
                    @($audit.screenshotFailures | Where-Object {$_}).Count -gt 0 -or
                    ($audit.error -and $audit.error -match '(?i)timeout|target closed|browser.*closed|page.*crash|context.*closed|connection.*closed')
                ))
                if(!$transient -or $auditAttempt -eq 1){break}
                $previousReport=Join-Path $run 'quality-report-attempt-1'
                if(Test-Path -LiteralPath $previousReport){throw "Audit retry directory already exists; original report preserved: $previousReport"}
                Move-Item -LiteralPath $report -Destination $previousReport
                Write-Warning "OFFLINE_AUDIT_RETRY: same build; first report preserved: $previousReport"
            }
            if($diagnostic -and $diagnostic.stage -eq 'preflight'){
                # The preflight report is already the complete diagnostic for the
                # repair agent. Do not start screenshots against a known-bad build.
                $auditExit=1
                # Normalize the fast report to the small audit shape consumed by
                # the bounded repair classifier below.
                $audit=[pscustomobject]@{
                    passed=$false
                    functionalPassed=$false
                    screenshotsComplete=$true
                    screenshotFailures=@()
                    error=$null
                    checks=@($diagnostic.preflight.checks)
                }
            }
            if(!$audit){throw "Browser audit infrastructure failure ($auditExit); no paid repair: $run"}
            if($expectedPages.Count -and $diagnostic.stage -ne 'preflight' -and !($audit.diagnosticOnly -eq $true -and $audit.targetedHero -eq $true)){
                $expectedFiles=@('index.html')+@($expectedPages|ForEach-Object{$_.slug+'.html'})
                if($audit.multipageVersion -ne 1 -or @($audit.pagePlan).Count -ne $expectedFiles.Count -or @($audit.checks).Count -ne 2){
                    throw "Multipage audit missing or outdated; refresh runtime. No paid repair: $reportPath"
                }
                foreach($device in $audit.checks){
                    $files=@($device.pages|ForEach-Object{$_.file})
                    if($files.Count -ne $expectedFiles.Count -or @(Compare-Object $expectedFiles $files).Count){throw "Multipage audit incomplete: $($device.name); $reportPath"}
                    if($audit.passed -eq $true -and @($device.pages|Where-Object{$_.passed -ne $true}).Count){throw "Multipage audit inconsistent: $reportPath"}
                }
            }
            if ($auditExit -eq 0 -and $audit.passed -eq $true -and $audit.diagnosticOnly -ne $true -and $audit.screenshotsComplete -eq $true) {
                Write-Host ("STUDIO_TIMING: technical-pass; attempt="+$attempt+"; seconds="+[Math]::Round($attemptClock.Elapsed.TotalSeconds,1))
                Write-Host "QUALITY_CHECKS_PASSED: $report"
                if ($attempt -gt 0) { Write-Host "TECHNICAL_REPAIR_ACCEPTED: $run" }
                return $run
            }
            if ($audit.screenshotFailures -and @($audit.screenshotFailures).Count -gt 0) { throw "Screenshot capture incomplete; functional checks are recorded. No paid repair: $reportPath" }
            if ($audit.functionalPassed -eq $true -and $audit.screenshotsComplete -ne $true) {
                $detail=@()
                if ($audit.missingScreenshots) { $detail+="missing: "+($audit.missingScreenshots -join ', ') }
                if ($audit.unexpectedScreenshots) { $detail+="unexpected: "+($audit.unexpectedScreenshots -join ', ') }
                if ($audit.duplicateScreenshots) { $detail+="duplicate: "+($audit.duplicateScreenshots -join ', ') }
                if (!$detail.Count) { $detail+="screenshot manifest mismatch" }
                throw "Screenshot manifest incomplete ($($detail -join '; ')); functional checks passed. No paid repair: $reportPath"
            }
            if ($auditExit -ne 1 -or $audit.passed -ne $false -or $audit.error -or @($audit.checks).Count -ne 2) { throw "Browser audit infrastructure or invalid report; no paid repair: $run" }
            if($expectedPages.Count){
                $pageFailures=@(foreach($device in $audit.checks){
                    foreach($page in $device.pages){
                        if($page.passed -ne $true){
                            $checks=@($page.checks.PSObject.Properties | Where-Object {$_.Value -ne $true} | ForEach-Object {$_.Name})
                            "$($device.name)/$($page.file): $($checks -join ', ')"
                        }
                    }
                })
                if($pageFailures.Count){
                    $message=($pageFailures -join '; ')
                    if($message.Length -gt 1000){$message=$message.Substring(0,1000)}
                    Write-Warning "MULTIPAGE_AUDIT_FAILED [$message]. Report: $reportPath"
                }
            }
            $failed=@(foreach ($device in $audit.checks) {
                foreach ($check in $device.checks.PSObject.Properties) {
                    if ($check.Value -ne $true) { $check.Name }
                }
            })
            $unsupported=@($failed | Where-Object { $_ -notin $repairableChecks })
            if ($failed.Count -eq 0) { throw "Audit rejected without failed functional checks; inspect report metadata. No paid repair: $reportPath" }
            if ($unsupported.Count -gt 0) { throw "Audit failure requires separate diagnosis (possibly model/WebGL): $($unsupported -join ', '); no paid repair: $reportPath" }
            if(!$diagnostic -or $diagnostic.stage -ne 'preflight'){
                $diagnostic=@{kind="tracknode-technical-failure";stage="audit";audit=$audit}
            }
        }
    }
    Write-Host ("STUDIO_TIMING: technical-failed; attempt="+$attempt+"; seconds="+[Math]::Round($attemptClock.Elapsed.TotalSeconds,1))
    [IO.File]::WriteAllText($failure,($diagnostic | ConvertTo-Json -Depth 40 -Compress),[Text.UTF8Encoding]::new($false))
    $repairProbeRequired=$true
    $focusHero=$false
    if($diagnostic.stage -eq 'audit' -and $Profile -eq 'cinema'){
        $failedNames=@(foreach($device in $diagnostic.audit.checks){foreach($c in $device.checks.PSObject.Properties){if($c.Value -ne $true){[string]$c.Name}}})
        # Restrict the focused probe to the known five-beat pinned film contract.
        # All other defects continue through the screenshot-free full diagnostic.
        $focusHero=$failedNames.Count -gt 0 -and @($failedNames | Where-Object {$_ -notin $heroChecks}).Count -eq 0 -and @($diagnostic.audit.checks | Where-Object {$_.film.pinned -ne $true}).Count -eq 0 -and ($failedNames -contains 'heroCaptions')
        if(!$localHeroUsed -and @($failedNames | Where-Object {$_ -in $heroChecks}).Count -gt 0){
            $localHeroUsed=$true
            $local=(New-Item -ItemType Directory -Path (Join-Path (Split-Path -Parent $run) ("fast-repair-"+[guid]::NewGuid().ToString("N")))).FullName
            Write-Host "FAST_REPAIR_TRUSTED_HERO: $local"
            docker run --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges --memory 1g --pids-limit 128 --tmpfs '/tmp:rw,size=64m' -v "$($archive):/recovery-source.zip:ro" -v "$($local):/output" --entrypoint python tracknode20-agent-openhands /opt/studio-agent/offline_recovery.py fast-hero cinema | Out-Host
            $localExit=$LASTEXITCODE
            if($localExit -eq 0 -and (Test-Path -LiteralPath (Join-Path $local 'tracknode-agent-site.zip') -PathType Leaf)){
                $run=$local
                Write-RunPointer $run
                # One free local attempt, independent of the three paid attempts.
                $attempt--
                continue
            }
            Write-Host "FAST_REPAIR_NOT_APPLIED: exit=$localExit; original preserved"
        }
    }
    if ($attempt -ge $MaxTechnicalRepairs) {
        $summary=$diagnostic.stage
        if ($diagnostic.stage -eq "audit") {
            $summary=(@(foreach ($device in $diagnostic.audit.checks) {
                foreach ($check in $device.checks.PSObject.Properties) {
                    if ($check.Value -ne $true) { "$($device.name):$($check.Name)" }
                }
            }) -join ", ")
        }
        $detail=''
        if($diagnostic.stage -eq 'source' -and $diagnostic.diagnostic){
            $detail=([string]$diagnostic.diagnostic -replace '[\r\n]+',' ')
            if($detail.Length -gt 1000){$detail=$detail.Substring(0,1000)}
            Write-Host "STUDIO_SOURCE_FAILURE: $detail"
        }
        throw "TECHNICAL_REPAIR_LIMIT_REACHED [$summary]: $detail $run; previous versions preserved. No paid retry."
    }
    # Repairs are bounded by the explicit total budget. A stage may recur
    # when the previous repair made progress but exposed another failure.
    $next=(New-Item -ItemType Directory -Path (Join-Path (Split-Path -Parent $run) ("technical-repair-"+[guid]::NewGuid().ToString("N")))).FullName
    Write-StudioProgress $ProgressFile "generating"
    Write-Host "STUDIO_REPAIR_POLICY: targeted source correction; no full regeneration"
    Write-Host "TECHNICAL_REPAIR_ATTEMPT: $($attempt+1)/$MaxTechnicalRepairs; stage=$($diagnostic.stage)"
    Write-Host "TECHNICAL_REPAIR_OUTPUT: $next"
    $repairClock=[Diagnostics.Stopwatch]::StartNew()
    & docker @compose run --rm --no-deps -v "$($archive):/repair-source.zip:ro" -v "$($failure):/repair-review.json:ro" -v "$($next):/output" openhands --technical-repair --profile $Profile --asset-style $AssetStyle --prompt-b64 $prompt64 | Out-Host
    $repairExit=$LASTEXITCODE
    Write-Host ("STUDIO_TIMING: paid-repair; attempt="+($attempt+1)+"; seconds="+[Math]::Round($repairClock.Elapsed.TotalSeconds,1))
    if ($repairExit -ne 0) {
        if ($repairExit -ne 42 -or !(Test-Path -LiteralPath (Join-Path $next 'source-checkpoint.zip')) -or !(Test-Path -LiteralPath (Join-Path $next 'source-failure.json'))) {
            throw "Technical repair failed ($repairExit); all previous attempts and new checkpoint preserved: $next"
        }
        Write-Warning "TECHNICAL_REPAIR_CHECKPOINT: source gate still failing; continue within existing repair budget"
    }
    $run=$next
    Write-RunPointer $run
}
throw "Technical pipeline ended without acceptance."
