# Parse Studio scripts without running any pipeline or sending AI requests.
[CmdletBinding()]
param([switch]$Quiet)
$ErrorActionPreference='Stop'
$files=@(Get-ChildItem -LiteralPath $PSScriptRoot -Filter 'studio-*.ps1' -File)
$files+=Get-Item -LiteralPath (Join-Path $PSScriptRoot 'start-studio.ps1')
$failures=@()
foreach ($file in $files) {
    $tokens=$null
    $parseErrors=$null
    $null=[System.Management.Automation.Language.Parser]::ParseFile($file.FullName,[ref]$tokens,[ref]$parseErrors)
    foreach ($parseError in $parseErrors) {
        $failures+=('{0}:{1}:{2} {3}' -f $file.Name,$parseError.Extent.StartLineNumber,$parseError.Extent.StartColumnNumber,$parseError.ErrorId)
    }
}
if ($failures.Count -gt 0) {
    throw ("Studio PowerShell syntax check failed: "+($failures -join '; '))
}
if (!$Quiet) { Write-Host ("STUDIO_SCRIPTS_OK: "+$files.Count+" PowerShell files") }

# The agent intentionally uses a deny-all context with explicit file exceptions.
# Validate its flat literal COPY sources before invoking Docker.
$agentDir=Join-Path $PSScriptRoot 'docker/studio-agent'
$contextRules=@(Get-Content -LiteralPath (Join-Path $agentDir '.dockerignore') | ForEach-Object {$_.Trim()})
$copySources=@(foreach($line in Get-Content -LiteralPath (Join-Path $agentDir 'Dockerfile')){
    if($line -match '^COPY\s+(.+)\s+\.(?:/)?\s*$'){
        $Matches[1] -split '\s+'
    }
})
foreach($name in $copySources){
    if($name -notmatch '^[A-Za-z0-9_.-]+$' -or
       !(Test-Path -LiteralPath (Join-Path $agentDir $name) -PathType Leaf) -or
       $contextRules -cnotcontains ('!'+$name)){
        throw "Studio agent Docker COPY source missing or not explicitly allowed in .dockerignore: $name"
    }
}
if (!$Quiet) { Write-Host ("STUDIO_AGENT_CONTEXT_OK: "+$copySources.Count+" COPY sources") }
