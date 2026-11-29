# Verify one bounded route repair is dispatched only after a complete audit.
# Docker is mocked; no real network/AI calls.
[CmdletBinding()]
param()
$ErrorActionPreference='Stop'
$tmp=Join-Path ([IO.Path]::GetTempPath()) ('tn-multipage-repair-'+[guid]::NewGuid().ToString('N'))
$oldLocation=Get-Location
try{
    $null=New-Item -ItemType Directory -Path $tmp
    foreach($name in @('studio-technical.ps1','studio-progress.ps1')){
        Copy-Item -LiteralPath (Join-Path $PSScriptRoot $name) -Destination $tmp
    }
    $allowlistDir=Join-Path $tmp 'docker/studio-agent'
    $null=New-Item -ItemType Directory -Force -Path $allowlistDir
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'docker/studio-agent/technical-checks.json') -Destination $allowlistDir
    $fixture=Join-Path $tmp 'fixture'
    $original=Join-Path $tmp 'run'
    $null=New-Item -ItemType Directory -Path $fixture,$original
    $plan=@(@{slug='teachers';title='Teachers'})
    $manifest=@(@{slug='home';title='Главная';file='index.html'},@{slug='teachers';title='Teachers';file='teachers.html'})
    [IO.File]::WriteAllText((Join-Path $fixture 'PAGES.json'),(ConvertTo-Json -InputObject $plan -Compress))
    [IO.File]::WriteAllText((Join-Path $fixture 'index.html'),'<h1>Original</h1>')
    $archive=Join-Path $original 'tracknode-agent-site.zip'
    Compress-Archive -Path (Join-Path $fixture '*') -DestinationPath $archive
    $before=(Get-FileHash -LiteralPath $archive).Hash
    $countPath=Join-Path $tmp 'audit-count.txt'
    [IO.File]::WriteAllText($countPath,'0')
    $repairCount=Join-Path $tmp 'repair-count.txt'
    [IO.File]::WriteAllText($repairCount,'0')
    function docker {
        $global:LASTEXITCODE=0
        $mount=@($args | Where-Object {$_ -is [string] -and $_.EndsWith(':/output')})
        if($args -contains 'tracknode20-agent-openhands' -and $args -contains '/opt/studio-agent/navigation_runtime.py'){
            if($args -notcontains 'none'){throw 'Navigation runtime must remain offline'}
            # The trusted navigation normalizer is an offline no-op in this fixture.
        }elseif($args -contains '--technical-repair'){
            if($mount.Count -ne 1 -or [IO.File]::ReadAllText($repairCount) -ne '0'){throw 'Unexpected paid repair attempt'}
            [IO.File]::WriteAllText($repairCount,'1')
            $output=$mount[0].Substring(0,$mount[0].Length-8)
            $report=Get-Content -LiteralPath (Join-Path $original 'technical-failure.json') -Raw | ConvertFrom-Json
            if($report.stage -ne 'audit' -or $report.audit.checks[0].pages[1].file -ne 'teachers.html'){throw 'Missing route diagnostics'}
            Copy-Item -LiteralPath $archive -Destination (Join-Path $output 'tracknode-agent-site.zip')
        }elseif($args -contains 'tracknode-studio-build'){
            if($mount.Count -ne 1 -or $args -notcontains 'none'){throw 'Unexpected build'}
            $output=$mount[0].Substring(0,$mount[0].Length-8)
            foreach($file in @('index.html','teachers.html')){[IO.File]::WriteAllText((Join-Path $output $file),'<h1>Fixture</h1>')}
            [IO.File]::WriteAllText((Join-Path $output 'tn-pages-contract.json'),(ConvertTo-Json -InputObject @{version=1;pages=$manifest} -Depth 5))
        }elseif($args -contains 'tracknode-studio-audit'){
            $reportMount=@($args | Where-Object {$_ -is [string] -and $_.EndsWith(':/report')})
            if($reportMount.Count -ne 1 -or $args -notcontains 'none'){throw 'Unexpected audit'}
            $output=$reportMount[0].Substring(0,$reportMount[0].Length-8)
            $count=1+[int][IO.File]::ReadAllText($countPath)
            [IO.File]::WriteAllText($countPath,[string]$count)
            if($count -gt 2){throw 'Unexpected third audit'}
            $passed=$count -eq 2
            $rows=@(@{file='index.html';passed=$true;checks=@{http=$true}},@{file='teachers.html';passed=$passed;checks=@{navigationClick=$passed}})
            $devices=@(@{name='desktop';checks=@{multipage=$passed};pages=$rows},@{name='mobile';checks=@{multipage=$passed};pages=$rows})
            $result=@{passed=$passed;functionalPassed=$passed;screenshotsComplete=$true;multipageVersion=1;pagePlan=$manifest;checks=$devices}
            [IO.File]::WriteAllText((Join-Path $output 'quality-report.json'),(ConvertTo-Json -InputObject $result -Depth 10))
            if(!$passed){$global:LASTEXITCODE=1}
        }else{throw 'Unexpected fixture container'}
    }
    $passedRun=& (Join-Path $tmp 'studio-technical.ps1') -RunDirectory $original -Prompt 'School fixture' -Profile standard -MaxTechnicalRepairs 1
    if([IO.File]::ReadAllText($repairCount) -ne '1' -or [IO.File]::ReadAllText($countPath) -ne '2'){throw 'Expected one route repair and two audits'}
    if($passedRun -eq $original -or !(Test-Path -LiteralPath (Join-Path $passedRun 'dist/teachers.html'))){throw 'Repaired candidate missing'}
    if((Get-FileHash -LiteralPath $archive).Hash -ne $before){throw 'Original archive changed'}
    Write-Host 'STUDIO_MULTIPAGE_REPAIR_OK'
}finally{
    Set-Location $oldLocation
    if(Test-Path -LiteralPath $tmp){Remove-Item -LiteralPath $tmp -Recurse -Force}
}
