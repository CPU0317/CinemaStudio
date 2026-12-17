@echo off
setlocal
pushd "%~dp0" || exit /b 1
powershell.exe -NoProfile -Command "$ErrorActionPreference='Stop'; $d=[ordered]@{}; try{$d.cpu=(Get-CimInstance Win32_Processor | Select-Object -First 1).Name; $d.ram=[math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory/1GB,1); $d.disk=[math]::Round((Get-PSDrive -Name C).Free/1GB)}catch{Write-Warning 'Windows hardware query incomplete'}; $n=Join-Path $env:SystemRoot 'System32\nvidia-smi.exe'; if(Test-Path $n){$d.gpu=@( & $n --query-gpu=name,memory.total,memory.free,driver_version --format=csv,noheader,nounits )}; $h=Get-Content -LiteralPath 'Studio.html' -Encoding UTF8 -Raw; $payload=[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes(($d | ConvertTo-Json -Compress))); $h.Replace('PC_DATA_HERE',$payload) | Set-Content -Encoding UTF8 -LiteralPath 'MyStudio.html'; Start-Process '.\MyStudio.html'"
if errorlevel 1 pause
popd
