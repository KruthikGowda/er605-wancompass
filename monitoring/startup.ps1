$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$pythonConsole = (Get-Command python.exe -ErrorAction Stop).Source
$pythonBackground = Join-Path (Split-Path $pythonConsole -Parent) 'pythonw.exe'
if (-not (Test-Path -LiteralPath $pythonBackground)) { throw 'Python background executable missing.' }
foreach ($file in @('agent.py','supervisor.py','settings.json','.env','metric_format.py')) {
    if (-not (Test-Path -LiteralPath (Join-Path $PSScriptRoot $file))) { throw "Missing monitor file $file" }
}
$shortcutPath = Join-Path ([Environment]::GetFolderPath('Startup')) 'WANCompass wired monitor.lnk'
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = $pythonBackground
$shortcut.Arguments = 'supervisor.py'
$shortcut.WorkingDirectory = $PSScriptRoot
$shortcut.WindowStyle = 7
$shortcut.Description = 'WANCompass desktop speed monitor with automatic recovery'
$shortcut.Save()
Start-Process -FilePath $pythonBackground -ArgumentList 'supervisor.py' -WorkingDirectory $PSScriptRoot -WindowStyle Hidden
Write-Output 'WANCompass is configured to start after Windows sign-in.'
