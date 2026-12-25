$base = 'http://127.0.0.1:8000'
$results = New-Object System.Collections.ArrayList

function Check($name, [scriptblock]$block) {
    try {
        $r = & $block
        [void]$results.Add("OK  $name")
        return $r
    } catch {
        [void]$results.Add("ERR $name : $($_.Exception.Message)")
        return $null
    }
}

Check 'meta' { Invoke-RestMethod "$base/api/meta" } | Out-Null
Check 'prefs' { Invoke-RestMethod "$base/api/prefs" } | Out-Null
Check 'dashboard' { Invoke-RestMethod "$base/api/dashboard?team=Arsenal" } | Out-Null
Check 'scout' { Invoke-RestMethod "$base/api/scout/Liverpool" } | Out-Null
Check 'players' { Invoke-RestMethod "$base/api/players?team=Arsenal&limit=5" } | Out-Null
Check 'player' { Invoke-RestMethod "$base/api/players/1" } | Out-Null
Check 'potential' { Invoke-RestMethod "$base/api/potential?position=FWD" } | Out-Null
Check 'recruit' { Invoke-RestMethod "$base/api/recruit?team=Arsenal&position=FWD&style=balanced" } | Out-Null
Check 'lineup-auto' { Invoke-RestMethod "$base/api/lineup/auto" -Method Post -ContentType 'application/json' -Body '{"team":"Arsenal","formation":"4-3-3","style":"balanced"}' } | Out-Null
Check 'lineup-eval' { Invoke-RestMethod "$base/api/lineup/evaluate" -Method Post -ContentType 'application/json' -Body '{"team":"Arsenal","formation":"4-3-3","style":"balanced"}' } | Out-Null
Check 'simulate' { Invoke-RestMethod "$base/api/simulate" -Method Post -ContentType 'application/json' -Body '{"home":"Arsenal","away":"Liverpool","n_sims":3000}' } | Out-Null
Check 'tactical' { Invoke-RestMethod "$base/api/tactical" -Method Post -ContentType 'application/json' -Body '{"home":"Arsenal","away":"Liverpool","minute":60,"score_diff":0}' } | Out-Null
Check 'fixtures' { Invoke-RestMethod "$base/api/fixtures/predictions" } | Out-Null
Check 'reports' { Invoke-RestMethod "$base/api/reports" } | Out-Null
$rep = Check 'report' { Invoke-RestMethod "$base/api/report" -Method Post -ContentType 'application/json' -Body '{"team":"Arsenal","opponent":"Man City","formation":"4-3-3","style":"balanced"}' }
if ($rep) {
    Check 'report-dl' { Invoke-WebRequest "$base$($rep.url)" -UseBasicParsing } | Out-Null
}
Check 'frontend' { Invoke-WebRequest "$base/" -UseBasicParsing } | Out-Null

$results | ForEach-Object { Write-Output $_ }
