param([switch]$Stop, [switch]$Classic)

$root  = Split-Path -Parent $MyInvocation.MyCommand.Path
$proxy = Join-Path $root 'zhipu_proxy.py'
$port  = 8787

# 默认打开 Agent 版（任务单 v2 产物）；不存在时回退到接线版。
# -Classic 强制打开原接线版（求职助手-Demo-接线版.html）。
$htmlAgent   = Join-Path $root '求职助手-Demo-Agent版.html'
$htmlClassic = Join-Path $root '求职助手-Demo-接线版.html'
if ($Classic) {
  $html = $htmlClassic
} elseif (Test-Path -LiteralPath $htmlAgent) {
  $html = $htmlAgent
} else {
  $html = $htmlClassic
  Write-Host "没找到 求职助手-Demo-Agent版.html，已回退打开接线版。"
}

function Test-Proxy {
  try {
    $r = Invoke-WebRequest -Uri "http://127.0.0.1:$port/health" -TimeoutSec 2 -UseBasicParsing
    return ($r.StatusCode -eq 200)
  } catch { return $false }
}

if ($Stop) {
  $procs = @(Get-CimInstance Win32_Process | Where-Object { $_.Name -match 'python' -and $_.CommandLine -and $_.CommandLine -match 'zhipu_proxy\.py' })
  if ($procs) {
    $procs | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    Write-Host "已停止智谱本地代理（$($procs.Count) 个进程）"
  } else {
    Write-Host "没有发现正在运行的智谱本地代理"
  }
  exit 0
}

if (-not (Test-Path -LiteralPath $html)) {
  Write-Host "找不到页面文件：$html"
  exit 1
}

if (-not (Test-Proxy)) {
  $exe = $null
  $argPrefix = @()
  $pyw = Get-Command pyw.exe -ErrorAction SilentlyContinue
  if ($pyw) { $exe = $pyw.Source; $argPrefix = @('-3') }
  if (-not $exe) {
    $cands = @(
      (Join-Path $env:LOCALAPPDATA 'Microsoft\WindowsApps\pythonw.exe'),
      'C:\Windows\pyw.exe',
      'D:\新建文件夹 (2)\pythonw.exe'
    )
    foreach ($c in $cands) { if (Test-Path -LiteralPath $c) { $exe = $c; break } }
  }
  if (-not $exe) {
    $pw = Get-Command pythonw.exe -ErrorAction SilentlyContinue
    if ($pw -and $pw.Source -notmatch 'Doubao') { $exe = $pw.Source }
  }
  if (-not $exe) {
    Write-Host "找不到 pythonw.exe：请确认本机 Python 可用（命令行运行 python --version 能看到版本号）。"
    exit 1
  }

  Start-Process -FilePath $exe -ArgumentList ($argPrefix + @($proxy, "$port")) -WorkingDirectory $root -WindowStyle Hidden

  $ok = $false
  for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep -Milliseconds 200
    if (Test-Proxy) { $ok = $true; break }
  }
  if (-not $ok) {
    Write-Host "代理没起来：请在本目录打开终端运行  python zhipu_proxy.py  看报错信息。"
    exit 1
  }
}

Start-Process -FilePath $html
Write-Host "本地智谱代理已就绪：http://127.0.0.1:$port/v1 ，已打开页面：$(Split-Path -Leaf $html)"
exit 0