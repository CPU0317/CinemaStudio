# Cinema Studio 실행 도우미. Start.cmd가 이 파일을 실행한다.
# 이 PC의 사양을 읽어 Studio.html에 넣은 MyStudio.html을 같은 폴더에 만들고 기본 브라우저로 연다.
# 사양은 이 PC 안에서만 쓰며 외부로 보내지 않는다.
# 한국어 안내가 깨지지 않도록 이 파일은 BOM이 있는 UTF-8로 저장한다.
$ErrorActionPreference = 'Stop'

function Stop-Studio([string]$Message) {
  Write-Host ''
  Write-Host $Message -ForegroundColor Yellow
  Write-Host ''
  exit 1
}

trap { Stop-Studio ('예상하지 못한 오류로 멈췄습니다: ' + $_.Exception.Message) }

$root = $PSScriptRoot
$src = Join-Path $root 'Studio.html'
$out = Join-Path $root 'MyStudio.html'

if (-not (Test-Path -LiteralPath $src -PathType Leaf)) {
  # 탐색기에서 압축 파일을 열고 바로 실행하면 임시 폴더(...\Temp1_이름.zip)에서 실행된다.
  if ($root -match '\\Temp\d*_[^\\]*\.zip(\\|$)' -or ($env:TEMP -and $root -like ($env:TEMP + '*'))) {
    Stop-Studio "압축 파일 안에서 바로 실행한 것 같습니다.`n압축 파일을 마우스 오른쪽 버튼으로 눌러 '모두 압축 풀기'를 한 뒤, 풀린 폴더의 Start.cmd를 실행하세요."
  }
  Stop-Studio "Start.cmd와 같은 폴더에 Studio.html이 없습니다.`n압축을 다시 풀어 모든 파일을 한 폴더에 두고 실행하세요.`n폴더: $root"
}

$html = Get-Content -LiteralPath $src -Encoding UTF8 -Raw
if (-not $html.Contains('PC_DATA_HERE')) {
  Stop-Studio "Studio.html이 예상한 형식이 아닙니다.`n압축을 새로 풀어 원본 Studio.html로 다시 실행하세요."
}

# 사양 항목마다 따로 읽어, 하나가 실패해도 나머지는 화면에 표시한다.
$pc = [ordered]@{}
$missing = @()
try { $pc.cpu = (Get-CimInstance Win32_Processor | Select-Object -First 1).Name } catch { $missing += 'CPU' }
try { $pc.ram = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB, 1) } catch { $missing += '메모리' }
try { $pc.disk = [math]::Round((Get-PSDrive -Name C).Free / 1GB) } catch { $missing += 'C 드라이브 여유 공간' }

$smi = Join-Path $env:SystemRoot 'System32\nvidia-smi.exe'
if (-not (Test-Path -LiteralPath $smi)) {
  $found = Get-Command nvidia-smi.exe -ErrorAction SilentlyContinue
  $smi = if ($found) { $found.Source } else { $null }
}
if ($smi) {
  try {
    $rows = @(& $smi --query-gpu=name,memory.total,memory.free,driver_version --format=csv,noheader,nounits)
    if ($LASTEXITCODE -eq 0 -and $rows.Count -gt 0) { $pc.gpu = $rows } else { $missing += 'GPU' }
  } catch { $missing += 'GPU' }
} else {
  $missing += 'GPU(NVIDIA 도구 없음)'
}

$payload = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes(($pc | ConvertTo-Json -Compress)))
try {
  [IO.File]::WriteAllText($out, $html.Replace('PC_DATA_HERE', $payload), (New-Object Text.UTF8Encoding $true))
} catch {
  Stop-Studio "이 폴더에 MyStudio.html을 저장하지 못했습니다.`n문서나 바탕 화면처럼 쓰기 가능한 곳으로 Cinema Studio 폴더를 옮긴 뒤 다시 실행하세요.`n폴더: $root"
}

if ($missing.Count -gt 0) {
  Write-Host ('일부 사양을 읽지 못해 화면에 미확인으로 표시합니다: ' + ($missing -join ', '))
}

try {
  Start-Process -FilePath $out
} catch {
  Stop-Studio "브라우저를 열지 못했습니다. 아래 파일을 직접 여세요.`n$out"
}
exit 0
