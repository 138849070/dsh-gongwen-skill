# 卸载 dsh-gongwen-skill
param(
    [string]$ProfileName = ""
)

$ErrorActionPreference = "Stop"
$dshHome = $env:DSH_HOME
if (-not $dshHome) { $dshHome = Join-Path $HOME ".dsh" }
$profilesDir = Join-Path $dshHome "profiles"

if (-not $ProfileName) {
    $profiles = Get-ChildItem $profilesDir -Directory | Where-Object { Test-Path (Join-Path $_.FullName "package.json") }
    if ($profiles.Count -eq 1) { $ProfileName = $profiles[0].Name } else { Write-Output "ERR 请用 -ProfileName 指定 profile。"; exit 1 }
}
$profileDir = Join-Path $profilesDir $ProfileName
$pkgPath = Join-Path $profileDir "package.json"

# 1. 从 package.json 移除依赖与 bundle 条目
$pkg = Get-Content $pkgPath -Raw | ConvertFrom-Json
if ($pkg.dependencies -and $pkg.dependencies.PSObject.Properties["dsh-gongwen-skill"]) {
    $pkg.dependencies.PSObject.Properties.Remove("dsh-gongwen-skill")
}
if ($pkg.dsh -and $pkg.dsh.profile -and $pkg.dsh.profile.bundles) {
    $pkg.dsh.profile.bundles = @($pkg.dsh.profile.bundles | Where-Object { $_ -ne "dsh-gongwen-skill" })
}
[System.IO.File]::WriteAllText($pkgPath, ($pkg | ConvertTo-Json -Depth 10), (New-Object System.Text.UTF8Encoding($false)))

# 2. 删除插件目录
$pluginDst = Join-Path $profileDir "local-plugins\dsh-gongwen-skill"
if (Test-Path $pluginDst) { Remove-Item $pluginDst -Recurse -Force }
$nm = Join-Path $profileDir "node_modules\dsh-gongwen-skill"
if (Test-Path $nm) { Remove-Item $nm -Recurse -Force }

# 3. pnpm install 刷新 lockfile
$nodeDir = Join-Path $dshHome "dsh-runtimes\dsh-primary-runtime\dependencies"
$nodeExe = Join-Path $nodeDir "node\bin\node.exe"
$pnpmMjs = Join-Path $nodeDir "pnpm\bin\pnpm.mjs"
Push-Location $profileDir
if ((Test-Path $nodeExe) -and (Test-Path $pnpmMjs)) {
    & $nodeExe $pnpmMjs install --prefer-offline --ignore-scripts 2>&1 | Select-Object -Last 2 | Write-Output
} else {
    pnpm install --prefer-offline --ignore-scripts 2>&1 | Select-Object -Last 2 | Write-Output
}
Pop-Location

# 4. 清环境变量（工作区与蒸馏数据保留，不删除用户文件）
[Environment]::SetEnvironmentVariable("GONGWEN_WORKSPACE", $null, "User")
Write-Output "OK 已卸载 dsh-gongwen-skill（profile：$ProfileName）。工作区与蒸馏数据未删除。重启 DSH 生效。"
