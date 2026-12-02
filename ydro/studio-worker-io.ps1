# Shared atomic JSON writer, UTF-8 without BOM. Retry transient Windows file sharing.
function Write-StudioJson([string]$Path,[hashtable]$Payload){
    $temp=$Path+'.'+[guid]::NewGuid().ToString('N')+'.tmp'
    try {
        [IO.File]::WriteAllText($temp,($Payload|ConvertTo-Json -Depth 8),[Text.UTF8Encoding]::new($false))
        for($attempt=0;$attempt -lt 8;$attempt++){
            try{
                if([IO.File]::Exists($Path)){
                    [IO.File]::Replace($temp,$Path,[NullString]::Value)
                }else{
                    [IO.File]::Move($temp,$Path)
                }
                return
            }catch{
                if($attempt -eq 7){throw}
                Start-Sleep -Milliseconds 100
            }
        }
    }finally{
        if([IO.File]::Exists($temp)){[IO.File]::Delete($temp)}
    }
}

function Get-StudioPipelineProcess([int]$ProcessId=0){
    if(!$IsLinux){
        if($ProcessId){Get-CimInstance Win32_Process -Filter "ProcessId=$ProcessId" -ErrorAction Stop}
        else{Get-CimInstance Win32_Process -ErrorAction Stop}
        return
    }
    $entries=if($ProcessId){Get-Item -LiteralPath "/proc/$ProcessId" -ErrorAction SilentlyContinue}
             else{Get-ChildItem -LiteralPath /proc -Directory | Where-Object Name -Match '^\d+$'}
    foreach($entry in $entries){
        try{
            $cmd=[IO.File]::ReadAllText("$($entry.FullName)/cmdline").Replace([char]0,' ')
            if(!$cmd){continue}
            $stat=[IO.File]::ReadAllText("$($entry.FullName)/stat")
            # After the parenthesized comm, index 19 is the process start tick (field 22).
            $start=$stat.Substring($stat.LastIndexOf(')')+2).Split(' ')[19]
            [pscustomobject]@{ProcessId=[int]$entry.Name;CommandLine=$cmd;CreationDate=$start}
        }catch [IO.FileNotFoundException]{continue}catch [IO.DirectoryNotFoundException]{continue}
    }
}
