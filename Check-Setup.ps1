# Check-Setup.ps1 — 新电脑一键自检
# 只读检查：跑面板 / 桥接之前，先确认环境齐不齐，不改任何东西。
# 用法：双击 自检.bat，或在 pwsh 里跑：
#   pwsh -NoProfile -ExecutionPolicy Bypass -File .\Check-Setup.ps1
$ErrorActionPreference = 'SilentlyContinue'
$script:fail = 0
function Check($name, $ok, $fix) {
  if ($ok) { Write-Output "[OK] $name" }
  else {
    $script:fail++
    Write-Output "[缺] $name"
    Write-Output "     补法：$fix"
  }
}
Write-Output "自检目录：$PSScriptRoot"
Write-Output ""

# 1. PowerShell
$psv = $PSVersionTable.PSVersion
Check "PowerShell 7.6+（当前 $psv）" (($PSVersionTable.PSEdition -eq 'Core') -and ($psv -ge [version]'7.6')) '装 PowerShell 7：winget install Microsoft.PowerShell，或微软商店搜 PowerShell；装完关掉窗口重开'

# 2. Python（3.11+，64 位，PATH 里能找到）
$pyVer = '没找到'
$pyOk = $false
if (Get-Command python -ErrorAction SilentlyContinue) {
  $v = & python -c 'import sys; print(sys.version.split()[0]); print(sys.maxsize > 2**32)' 2>$null
  if ($v -and $v.Count -ge 2) {
    $pyVer = "$($v[0])，64位=$($v[1])"
    $pyOk = ([version]$v[0] -ge [version]'3.11') -and ($v[1] -eq 'True')
  }
}
Check "Python 3.11+ 64位（当前 $pyVer）" $pyOk '装 64 位 Python 3.12（python.org 官网），勾上 Add python.exe to PATH；没勾 PATH 也能指定：.\Install.ps1 -Python C:\Python312\python.exe'

# 3. .NET 10 Windows Desktop Runtime
$rt = ''
$dotnetOk = $false
$runtimes = & dotnet --list-runtimes 2>$null
if ($runtimes) {
  $rt = ($runtimes | Where-Object { $_ -match 'Microsoft.WindowsDesktop.App 10\.' } | Select-Object -First 1)
  $dotnetOk = [bool]$rt
}
Check ".NET 10 Windows Desktop Runtime（当前 $($rt.Trim())）" $dotnetOk '装 .NET 10 Windows Desktop Runtime（微软官网搜 .NET 10 Desktop Runtime）'

# 4. Git
Check "Git" ([bool](Get-Command git -ErrorAction SilentlyContinue)) '装 Git：winget install Git.Git，或 git-scm.com'

# 5. Capture One（锁版本）
$c1 = 'C:\Program Files\Capture One\Capture One\CaptureOne.exe'
$c1Ver = '没找到'
$c1Ok = $false
if (Test-Path -LiteralPath $c1) {
  $c1Ver = (Get-Item $c1).VersionInfo.FileVersion
  $c1Ok = $c1Ver -like '16.9.2*'
}
Check "Capture One 16.9.2.3976（当前 $c1Ver）" $c1Ok '装 Capture One 16.9.2.3976（已授权）；桥接锁版本，其他版本会拒绝'

# 6. 仓库文件（别只拷面板两个文件）
$need = @('smoke.py', 'Install.ps1', 'test-panel.ps1')
$missing = @($need | Where-Object { -not (Test-Path -LiteralPath (Join-Path $PSScriptRoot $_)) })
Check "仓库文件齐全（smoke.py / Install.ps1 / test-panel.ps1）" ($missing.Count -eq 0) "整个仓库拉下来，别只拷面板：git clone https://github.com/Runlian/capture-one-ai-windows.git E:\Github\capture-one-ai-windows；缺：$($missing -join ', ')"

# 7. .venv（Install.ps1 建好后才有）
$venvPy = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
Check ".venv 已建好（有就能直接跑面板）" (Test-Path -LiteralPath $venvPy) '跑 Install.ps1 建 .venv：pwsh -NoProfile -ExecutionPolicy Bypass -File .\Install.ps1'

Write-Output ""
if ($script:fail -eq 0) {
  Write-Output "全部通过：可以直接跑 Install.ps1，装完双击 启动测试面板.bat。"
} else {
  Write-Output "还有 $($script:fail) 项没齐：按上面 [缺] 的补法补完，再跑一次这个自检。"
}
