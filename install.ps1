# 安装 dsh-gongwen-skill 到本机 DSH
# 用法：
#   powershell.exe -NoProfile -ExecutionPolicy Bypass -File install.ps1 [-Workspace "D:\GongwenWorkspace"] [-ProfileName desktop]
param(
    [string]$Workspace = "$HOME\Documents\公文写作",
    [string]$ProfileName = "",
    [string]$DSHHome = ""
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$pluginSrc = Join-Path $repoRoot "plugin"

# ---------- 1. 定位 DSH ----------
$dshHome = $DSHHome
if (-not $dshHome) { $dshHome = $env:DSH_HOME }
if (-not $dshHome) { $dshHome = Join-Path $HOME ".dsh" }
if (-not (Test-Path $dshHome)) {
    Write-Output "ERR 未找到 DSH 目录：$dshHome（可用 -DSHHome 或环境变量 DSH_HOME 指定）"
    exit 1
}
$profilesDir = Join-Path $dshHome "profiles"

# ---------- 2. 选 profile ----------
if (-not $ProfileName) {
    $profiles = Get-ChildItem $profilesDir -Directory | Where-Object { Test-Path (Join-Path $_.FullName "package.json") }
    if ($profiles.Count -eq 1) {
        $ProfileName = $profiles[0].Name
    } elseif ($profiles.Count -eq 0) {
        Write-Output "ERR $profilesDir 下没有可用的 DSH profile。"
        exit 1
    } else {
        Write-Output "检测到多个 profile："
        $i = 0
        foreach ($p in $profiles) { $i++; Write-Output "  [$i] $($p.Name)" }
        $sel = Read-Host "选择要安装到的 profile 序号"
        $ProfileName = $profiles[[int]$sel - 1].Name
    }
}
$profileDir = Join-Path $profilesDir $ProfileName
$pkgPath = Join-Path $profileDir "package.json"
if (-not (Test-Path $pkgPath)) {
    Write-Output "ERR profile 包清单不存在：$pkgPath"
    exit 1
}
Write-Output "[1/6] DSH profile：$ProfileName（$profileDir）"

# ---------- 3. 复制插件包 ----------
$pluginDst = Join-Path $profileDir "local-plugins\dsh-gongwen-skill"
if (Test-Path $pluginDst) { Remove-Item $pluginDst -Recurse -Force }
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $pluginDst) | Out-Null
Copy-Item $pluginSrc $pluginDst -Recurse -Force
Write-Output "[2/6] 插件包已复制：$pluginDst"

# ---------- 4. 写 config.json（占位符替换的唯一数据源） ----------
$realDshHome = $dshHome -replace '\\$', ''
$config = @{ workspace = $Workspace; dshHome = $realDshHome } | ConvertTo-Json
[System.IO.File]::WriteAllText((Join-Path $pluginDst "config.json"), $config, (New-Object System.Text.UTF8Encoding($false)))
# skills 里的 SKILL.md 会被模型按路径直接读取，必须落盘替换成真实路径；
# agent.cordis.yml 保留 {{WORKSPACE}}/{{DSH_HOME}} 占位符，由 lib\index.js 运行时按 config.json 替换
# （以后只改工作区时，改 config.json 即可，不用重装）。
# 注意：不要替换 lib\index.js 和 presets\，否则 config.json 这条运行时链路会被打断。
$replaceMap = @{ "{{PLUGIN_DIR}}" = $pluginDst; "{{DSH_HOME}}" = $realDshHome; "{{WORKSPACE}}" = $Workspace }
$targets = @(Get-ChildItem (Join-Path $pluginDst "skills") -Recurse -File)
foreach ($f in $targets) {
    $t = [System.IO.File]::ReadAllText($f.FullName, [System.Text.Encoding]::UTF8)
    foreach ($k in $replaceMap.Keys) { $t = $t.Replace($k, $replaceMap[$k]) }
    [System.IO.File]::WriteAllText($f.FullName, $t, (New-Object System.Text.UTF8Encoding($true)))
}
# 环境变量兜底（Python 脚本默认路径）
[Environment]::SetEnvironmentVariable("GONGWEN_WORKSPACE", $Workspace, "User")
Write-Output "[3/6] 占位符已替换：DSH_HOME=$realDshHome WORKSPACE=$Workspace"

# ---------- 5. 注册到 profile package.json 并安装 ----------
$pkg = Get-Content $pkgPath -Raw | ConvertFrom-Json
if (-not $pkg.dependencies) { $pkg | Add-Member -NotePropertyName dependencies -NotePropertyValue ([pscustomobject]@{}) }
$pkg.dependencies | Add-Member -NotePropertyName "dsh-gongwen-skill" -NotePropertyValue "file:local-plugins/dsh-gongwen-skill" -Force
$relSpec = Join-Path $profileDir ".dshprofile.json"
$origPkg = Get-Content $pkgPath -Raw
[System.IO.File]::WriteAllText($pkgPath, ($pkg | ConvertTo-Json -Depth 10), (New-Object System.Text.UTF8Encoding($false)))
if ($pkg.dsh -and $pkg.dsh.profile -and $pkg.dsh.profile.bundles) {
    $bundles = $pkg.dsh.profile.bundles
    if ($bundles -notcontains "dsh-gongwen-skill") { $bundles += "dsh-gongwen-skill" }
    [System.IO.File]::WriteAllText($pkgPath, ($pkg | ConvertTo-Json -Depth 10), (New-Object System.Text.UTF8Encoding($false)))
}
# 找 pnpm（DSH 自带优先）
$nodeDir = Join-Path $dshHome "dsh-runtimes\dsh-primary-runtime\dependencies"
$nodeExe = Join-Path $nodeDir "node\bin\node.exe"
$pnpmMjs = Join-Path $nodeDir "pnpm\bin\pnpm.mjs"
Push-Location $profileDir
if ((Test-Path $nodeExe) -and (Test-Path $pnpmMjs)) {
    & $nodeExe $pnpmMjs install --prefer-offline --ignore-scripts 2>&1 | Select-Object -Last 3 | Write-Output
} else {
    pnpm install --prefer-offline --ignore-scripts 2>&1 | Select-Object -Last 3 | Write-Output
}
Pop-Location
Write-Output "[4/6] 依赖已安装（profile：$ProfileName）"

# ---------- 6. 生成工作区 ----------
if (-not (Test-Path $Workspace)) { New-Item -ItemType Directory -Force -Path $Workspace | Out-Null }
$tpl = Join-Path $repoRoot "workspace-template"
Copy-Item (Join-Path $tpl "*") $Workspace -Recurse -Force
# 模式档案
$gwDir = Join-Path $dshHome ".agent-presets\gongwen"
New-Item -ItemType Directory -Force -Path $gwDir | Out-Null
Copy-Item (Join-Path $tpl "模式档案.md") (Join-Path $gwDir "profile.md") -Force
Write-Output "[5/6] 工作区已生成：$Workspace"

Write-Output "[6/6] 完成。请完全退出 DSH 并重新启动，然后在新建会话的模式下拉里选择「公文写作」。"
