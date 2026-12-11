<#
Capture One 测试面板
用法：在仓库根目录双击“启动测试面板.bat”，或在 PowerShell 里跑.\test-panel.ps1。
点按钮就跑一条 smoke.py 命令（或启动 Capture One、编译引擎），结果显示在下面的输出框里。
需要：Windows + PowerShell 7（或 5.1）+ Python（优先仓库.venv，没有就用系统 python/py）。
注意：按脸提交的每个机制都要用一个新克隆——先点，再点机制按钮。
#>

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

$script:RepoDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$script:SmokePy = Join-Path $script:RepoDir 'smoke.py'

function Find-PanelPython {
$venvPy = Join-Path $script:RepoDir '.venv\Scripts\python.exe'
if (Test-Path $venvPy) { return $venvPy}
foreach ($name in 'python', 'py') {
$cmd = Get-Command $name -ErrorAction SilentlyContinue
if ($cmd) { return $cmd.Source}
}
return $null
}

$script:Python = Find-PanelPython
if (-not $script:Python) {
[System.Windows.Forms.MessageBox]::Show('找不到 Python：请先装 Python，或在仓库里建.venv。', '测试面板', 'OK', 'Error') | Out-Null
exit 1
}
if (-not (Test-Path $script:SmokePy)) {
[System.Windows.Forms.MessageBox]::Show("找不到 smoke.py：请把 test-panel.ps1 放在仓库根目录再跑。`n仓库：$($script:RepoDir)", '测试面板', 'OK', 'Error') | Out-Null
exit 1
}

$form = New-Object System.Windows.Forms.Form
$form.Text = 'Capture One 测试面板'
$form.ClientSize = New-Object System.Drawing.Size(804, 954)
$form.StartPosition = 'CenterScreen'
$form.Font = New-Object System.Drawing.Font('Microsoft YaHei', 9)

$lblInfo = New-Object System.Windows.Forms.Label
$lblInfo.Location = New-Object System.Drawing.Point(12, 10)
$lblInfo.Size = New-Object System.Drawing.Size(780, 20)
$lblInfo.Text = "仓库：$($script:RepoDir) | Python：$($script:Python)"
$form.Controls.Add($lblInfo)

$txtOutput = New-Object System.Windows.Forms.TextBox
$txtOutput.Location = New-Object System.Drawing.Point(12, 704)
$txtOutput.Size = New-Object System.Drawing.Size(780, 210)
$txtOutput.Multiline = $true
$txtOutput.ScrollBars = 'Both'
$txtOutput.ReadOnly = $true
$txtOutput.WordWrap = $false
$txtOutput.Font = New-Object System.Drawing.Font('Consolas', 10)
$form.Controls.Add($txtOutput)

$lblStatus = New-Object System.Windows.Forms.Label
$lblStatus.Location = New-Object System.Drawing.Point(12, 922)
$lblStatus.Size = New-Object System.Drawing.Size(780, 20)
$lblStatus.Text = '就绪'
$form.Controls.Add($lblStatus)

function Set-Busy {
param([string]$Label)
$lblStatus.Text = "运行中：$Label..."
$form.Cursor = [System.Windows.Forms.Cursors]::WaitCursor
$form.Refresh()
}

function Clear-Busy {
param([string]$Label, [string]$Stamp)
$form.Cursor = [System.Windows.Forms.Cursors]::Default
$lblStatus.Text = "就绪 — 上次：$Label $Stamp"
$txtOutput.SelectionStart = $txtOutput.Text.Length
$txtOutput.ScrollToCaret()
}

function Invoke-Smoke {
param([string]$Label, [string[]]$SmokeArgs)
$stamp = Get-Date -Format 'HH:mm:ss'
$txtOutput.AppendText("`r`n===== [$stamp] $Label =====`r`n")
$txtOutput.AppendText("> python smoke.py $($SmokeArgs -join ' ')`r`n")
Set-Busy $Label
try {
$out = & $script:Python $script:SmokePy @SmokeArgs 2>&1 | Out-String
$txtOutput.AppendText($out)
$txtOutput.AppendText("`r`n[退出码：$LASTEXITCODE]`r`n")
} catch {
$txtOutput.AppendText("执行出错：$($_.Exception.Message)`r`n")
}
Clear-Busy $Label $stamp
}

function Invoke-PanelText {
param([string]$Label, [string]$CommandLine, [string]$ResultText)
$stamp = Get-Date -Format 'HH:mm:ss'
$txtOutput.AppendText("`r`n===== [$stamp] $Label =====`r`n")
$txtOutput.AppendText("> $CommandLine`r`n")
$txtOutput.AppendText($ResultText)
$lblStatus.Text = "就绪 — 上次：$Label $stamp"
$txtOutput.SelectionStart = $txtOutput.Text.Length
$txtOutput.ScrollToCaret()
}

function Get-NumberOrNull {
param([string]$Text)
$v = 0.0
if ([double]::TryParse($Text, [ref]$v)) { return $v}
return $null
}

function Add-PanelButton {
param($Parent, [string]$Text, [int]$X, [int]$Y, [int]$W, [scriptblock]$OnClick)
$b = New-Object System.Windows.Forms.Button
$b.Text = $Text
$b.Location = New-Object System.Drawing.Point($X, $Y)
$b.Size = New-Object System.Drawing.Size($W, 36)
$b.Add_Click($OnClick)
$Parent.Controls.Add($b) | Out-Null
return $b
}

function New-PanelGroup {
param([string]$Title, [int]$Y, [int]$H)
$g = New-Object System.Windows.Forms.GroupBox
$g.Text = $Title
$g.Location = New-Object System.Drawing.Point(12, $Y)
$g.Size = New-Object System.Drawing.Size(780, $H)
$form.Controls.Add($g)
return $g
}

# ---- 状态 ----
$grpStatus = New-PanelGroup '状态' 36 80
Add-PanelButton $grpStatus 'context 当前照片' 14 26 150 { Invoke-Smoke 'context' @('context')} | Out-Null
Add-PanelButton $grpStatus 'faces detect 找脸' 176 26 150 { Invoke-Smoke 'faces detect' @('faces', 'detect')} | Out-Null
Add-PanelButton $grpStatus 'faces layers 脸层' 338 26 150 { Invoke-Smoke 'faces layers' @('faces', 'layers')} | Out-Null
Add-PanelButton $grpStatus 'faces commit sig 签名' 500 26 170 { Invoke-Smoke 'faces commit sig' @('faces', 'commit', 'sig')} | Out-Null

# ---- 按脸提交 ----
$grpCommit = New-PanelGroup '按脸提交测试' 126 128
$lblCommitTip = New-Object System.Windows.Forms.Label
$lblCommitTip.Location = New-Object System.Drawing.Point(14, 22)
$lblCommitTip.Size = New-Object System.Drawing.Size(752, 18)
$lblCommitTip.Text = '每个机制先点换一个新克隆，再点机制按钮；跑完去 C1 看 Retouch Faces 面板值和画面。'
$grpCommit.Controls.Add($lblCommitTip)
$cmbCommitField = New-Object System.Windows.Forms.ComboBox
$cmbCommitField.DropDownStyle = 'DropDownList'
$cmbCommitField.Location = New-Object System.Drawing.Point(14, 46)
$cmbCommitField.Size = New-Object System.Drawing.Size(220, 24)
$cmbCommitField.Items.AddRange(@('skin_evening', 'skin_evening_texture', 'blemish_removal', 'stray_hair_inner', 'stray_hair_outer', 'face_skin_tone_lightness'))
$cmbCommitField.SelectedIndex = 0
$grpCommit.Controls.Add($cmbCommitField)
$txtCommitValue = New-Object System.Windows.Forms.TextBox
$txtCommitValue.Location = New-Object System.Drawing.Point(246, 46)
$txtCommitValue.Size = New-Object System.Drawing.Size(80, 24)
$txtCommitValue.Text = '80'
$grpCommit.Controls.Add($txtCommitValue)
$script:CommitFieldBox = $cmbCommitField
$script:CommitValueBox = $txtCommitValue
$lblCommitRowId = New-Object System.Windows.Forms.Label
$lblCommitRowId.Location = New-Object System.Drawing.Point(340, 50)
$lblCommitRowId.Size = New-Object System.Drawing.Size(140, 18)
$lblCommitRowId.Text = 'row_id（留空=第一张脸）'
$grpCommit.Controls.Add($lblCommitRowId)
$txtCommitRowId = New-Object System.Windows.Forms.TextBox
$txtCommitRowId.Location = New-Object System.Drawing.Point(486, 46)
$txtCommitRowId.Size = New-Object System.Drawing.Size(90, 24)
$grpCommit.Controls.Add($txtCommitRowId)
$script:CommitRowIdBox = $txtCommitRowId
function Invoke-CommitMechanism {
param([string]$Mech)
$field = $script:CommitFieldBox.SelectedItem.ToString()
$valueText = $script:CommitValueBox.Text.Trim()
if ($null -eq (Get-NumberOrNull $valueText)) {
[System.Windows.Forms.MessageBox]::Show("值必须是数字，现在是：$valueText", '测试面板', 'OK', 'Warning') | Out-Null
return
}
$rowIdText = $script:CommitRowIdBox.Text.Trim()
$smokeArgs = @('faces', 'commit', $Mech, $field, $valueText)
$label = "faces commit $Mech $field $valueText"
if ($rowIdText) {
$smokeArgs += $rowIdText
$label += " row_id=$rowIdText"
}
Invoke-Smoke $label $smokeArgs
}
Add-PanelButton $grpCommit 'setvalue' 14 82 110 { Invoke-CommitMechanism 'setvalue'} | Out-Null
Add-PanelButton $grpCommit 'grouped' 136 82 110 { Invoke-CommitMechanism 'grouped'} | Out-Null
Add-PanelButton $grpCommit 'both' 258 82 110 { Invoke-CommitMechanism 'both'} | Out-Null
Add-PanelButton $grpCommit 'notify' 380 82 110 { Invoke-CommitMechanism 'notify'} | Out-Null
Add-PanelButton $grpCommit 'plain（对照）' 502 82 130 { Invoke-CommitMechanism 'plain'} | Out-Null

# ---- 克隆与批量 ----
$grpBatch = New-PanelGroup '克隆与批量' 264 76
Add-PanelButton $grpBatch '克隆当前照片' 14 26 160 { Invoke-Smoke '克隆当前照片' @('clone')} | Out-Null
Add-PanelButton $grpBatch '批量修图 batch' 186 26 160 { Invoke-Smoke '批量修图 batch' @('batch')} | Out-Null

# ---- 调参（全局） ----
$grpRetouch = New-PanelGroup '调参（全局写当前选中照片，必须是克隆）' 350 86
$cmbRetouchField = New-Object System.Windows.Forms.ComboBox
$cmbRetouchField.DropDownStyle = 'DropDownList'
$cmbRetouchField.Location = New-Object System.Drawing.Point(14, 32)
$cmbRetouchField.Size = New-Object System.Drawing.Size(240, 24)
$cmbRetouchField.Items.AddRange(@('ai_denoise', 'skin_evening', 'blemish_removal', 'stray_hair_inner', 'stray_hair_outer', 'all_skin_tone_lightness', 'face_skin_tone_lightness', 'body_skin_evening', 'body_skin_tone_lightness', 'body_skin_evening_texture', 'clean_noise', 'color_noise_reduction'))
$cmbRetouchField.SelectedIndex = 1
$grpRetouch.Controls.Add($cmbRetouchField)
$txtRetouchValue = New-Object System.Windows.Forms.TextBox
$txtRetouchValue.Location = New-Object System.Drawing.Point(266, 32)
$txtRetouchValue.Size = New-Object System.Drawing.Size(80, 24)
$txtRetouchValue.Text = '80'
$grpRetouch.Controls.Add($txtRetouchValue)
$script:RetouchFieldBox = $cmbRetouchField
$script:RetouchValueBox = $txtRetouchValue
Add-PanelButton $grpRetouch '执行 retouch' 358 28 140 {
$field = $script:RetouchFieldBox.SelectedItem.ToString()
$valueText = $script:RetouchValueBox.Text.Trim()
if ($null -eq (Get-NumberOrNull $valueText)) {
[System.Windows.Forms.MessageBox]::Show("值必须是数字，现在是：$valueText", '测试面板', 'OK', 'Warning') | Out-Null
return
}
Invoke-Smoke "retouch $field $valueText" @('retouch', $field, $valueText)
} | Out-Null

# ---- 测算 ----
$grpMeasure = New-PanelGroup '测算（只读，不写照片）' 446 76
Add-PanelButton $grpMeasure 'measure 整图' 14 26 160 { Invoke-Smoke 'measure 整图' @('measure')} | Out-Null
Add-PanelButton $grpMeasure 'measure face 脸区' 186 26 160 { Invoke-Smoke 'measure face 脸区' @('measure', 'face')} | Out-Null
Add-PanelButton $grpMeasure 'smart scan 智能调整' 358 26 170 { Invoke-Smoke 'smart scan 智能调整' @('smart', 'scan')} | Out-Null

# ---- 工具 ----
# ---- 自动调色探针 ----
$grpAuto = New-PanelGroup '自动调色探针（先编译，再克隆，再跑）' 532 76
Add-PanelButton $grpAuto 'smart sig 签名' 14 26 160 { Invoke-Smoke 'smart sig 签名' @('smart', 'sig')} | Out-Null
Add-PanelButton $grpAuto 'smart probe 一起试' 186 26 180 { Invoke-Smoke 'smart probe 一起试' @('smart', 'probe')} | Out-Null
Add-PanelButton $grpAuto '编译引擎 build.ps1' 378 26 170 {
$buildScript = Join-Path $script:RepoDir 'internal\build.ps1'
if (-not (Test-Path $buildScript)) {
Invoke-PanelText '编译引擎' 'internal\build.ps1' "找不到 build.ps1：$buildScript`r`n"
return
}
$pwshCmd = Get-Command pwsh -ErrorAction SilentlyContinue
if (-not $pwshCmd) {
Invoke-PanelText '编译引擎' 'internal\build.ps1' "找不到 pwsh（编译要求 PowerShell 7.6+）。`r`n"
return
}
Set-Busy '编译引擎'
try {
$out = & $pwshCmd.Source -NoProfile -ExecutionPolicy Bypass -File $buildScript 2>&1 | Out-String
if ($LASTEXITCODE -eq 0) { $out += "`r`n编好了。重启 Capture One 后新引擎才生效：先关 C1，再点工具里的启动 Capture One。`r`n" } else { $out += "`r`n编译失败，看上面的报错。`r`n" }
Invoke-PanelText '编译引擎' 'pwsh internal\build.ps1' $out
} catch {
Invoke-PanelText '编译引擎' 'pwsh internal\build.ps1' "执行出错：$($_.Exception.Message)`r`n"
}
$form.Cursor = [System.Windows.Forms.Cursors]::Default
} | Out-Null
Add-PanelButton $grpAuto '一键自动调色' 560 26 150 { Invoke-Smoke '一键自动调色' @('autoadjust', 'default')} | Out-Null
$grpTools = New-PanelGroup '工具' 618 76
Add-PanelButton $grpTools 'git pull 拉代码' 14 26 140 {
Set-Busy 'git pull'
try {
$out = & git -C $script:RepoDir pull --ff-only 2>&1 | Out-String
Invoke-PanelText 'git pull' 'git pull --ff-only' $out
} catch {
Invoke-PanelText 'git pull' 'git pull --ff-only' "执行出错：$($_.Exception.Message)`r`n"
}
$form.Cursor = [System.Windows.Forms.Cursors]::Default
} | Out-Null
Add-PanelButton $grpTools '停止后台 owner' 166 26 150 {
Set-Busy '停止后台 owner'
try {
$procs = Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -match 'owner' -and $_.CommandLine -match '--serve'}
$count = 0
foreach ($p in $procs) { Stop-Process -Id $p.ProcessId -Force; $count++}
Invoke-PanelText '停止后台 owner' '停掉 python.exe -m c1ai owner --serve' "停掉后台 owner 进程：$count 个`r`n（改了 c1ai/ 或 profile 后，停掉再跑命令才会用新代码）`r`n"
} catch {
Invoke-PanelText '停止后台 owner' '停掉 python.exe -m c1ai owner --serve' "执行出错：$($_.Exception.Message)`r`n"
}
$form.Cursor = [System.Windows.Forms.Cursors]::Default
} | Out-Null
Add-PanelButton $grpTools '清空输出' 328 26 120 {
$txtOutput.Clear()
$lblStatus.Text = '就绪'
} | Out-Null
Add-PanelButton $grpTools '复制输出' 460 26 120 {
try {
[System.Windows.Forms.Clipboard]::SetText($txtOutput.Text)
$lblStatus.Text = '已复制输出到剪贴板'
} catch {
[System.Windows.Forms.MessageBox]::Show("复制失败：$($_.Exception.Message)", '测试面板', 'OK', 'Warning') | Out-Null
}
} | Out-Null
Add-PanelButton $grpTools '启动 Capture One' 592 26 150 {
$startScript = Join-Path $script:RepoDir 'Start-CaptureOne.ps1'
if (-not (Test-Path $startScript)) {
Invoke-PanelText '启动 Capture One' 'Start-CaptureOne.ps1' "找不到 Start-CaptureOne.ps1：$startScript`r`n"
return
}
$pwshCmd = Get-Command pwsh -ErrorAction SilentlyContinue
if (-not $pwshCmd) {
Invoke-PanelText '启动 Capture One' 'Start-CaptureOne.ps1' "找不到 pwsh（启动脚本要求 PowerShell 7.6+）。`r`n"
return
}
Start-Process -FilePath $pwshCmd.Source -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $startScript -WindowStyle Normal | Out-Null
Invoke-PanelText '启动 Capture One' 'pwsh Start-CaptureOne.ps1（独立窗口）' "已在独立窗口里启动 Capture One，等它打开、桥接好，再跑别的命令。`r`n如果 C1 已经在跑，它会直接告诉你不用重复启动。`r`n"
} | Out-Null

$txtOutput.AppendText("测试面板已就绪。先点确认当前选中的照片，再跑别的命令。`r`n")
[void]$form.ShowDialog()
