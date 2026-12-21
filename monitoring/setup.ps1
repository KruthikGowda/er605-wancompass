$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (Test-Path -LiteralPath ../netpulse/metrics.py) {
    Copy-Item -LiteralPath ../netpulse/metrics.py -Destination metric_format.py
}
function Invoke-MonitorDocker {
    & docker.exe @args
    if ($LASTEXITCODE -ne 0) { throw 'Docker operation failed.' }
}
python provision.py
if ($LASTEXITCODE -ne 0) { throw 'Dashboard generation failed.' }
Invoke-MonitorDocker compose create --pull never
Invoke-MonitorDocker cp prometheus.yml wancompass-history-1:/etc/prometheus/prometheus.yml
Invoke-MonitorDocker cp provisioning/. wancompass-charts-1:/etc/grafana/provisioning/
Invoke-MonitorDocker cp dashboards/home.json wancompass-charts-1:/dashboards/home.json
Invoke-MonitorDocker compose start
& (Join-Path $PSScriptRoot 'startup.ps1')
