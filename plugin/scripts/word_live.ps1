param(
    [Parameter(Mandatory = $true)][string]$Plan,
    [string]$Out = "",
    [int]$DelayMs = 180,
    [ValidateSet("auto", "office", "wps")][string]$Engine = "auto",
    [switch]$Hidden,
    [switch]$QuitAfter
)

$ErrorActionPreference = "Stop"

function Get-PlanText {
    param([string]$Path)
    return [System.IO.File]::ReadAllText($Path, [System.Text.Encoding]::UTF8)
}

$json = Get-PlanText -Path $Plan | ConvertFrom-Json
if (-not $json.blocks -or $json.blocks.Count -eq 0) {
    throw "计划文件里没有 blocks。"
}

$word = $null
$doc = $null
try {
    $engineUsed = "office"
    if ($Engine -eq "wps") {
        $word = New-Object -ComObject KWPS.Application
        $engineUsed = "wps"
    }
    elseif ($Engine -eq "office") {
        $word = New-Object -ComObject Word.Application
    }
    else {
        try {
            $word = New-Object -ComObject Word.Application
            $engineUsed = "office"
        }
        catch {
            $word = New-Object -ComObject KWPS.Application
            $engineUsed = "wps"
        }
    }
    $word.Visible = (-not $Hidden)
    $word.DisplayAlerts = 0
    $doc = $word.Documents.Add()

    # 页面设置：A4，GB/T 9704 版心
    $page = $doc.PageSetup
    $page.PaperSize = 7          # wdPaperA4
    $page.TopMargin = 104.9      # 3.7cm
    $page.BottomMargin = 99.2    # 3.5cm
    $page.LeftMargin = 79.4      # 2.8cm
    $page.RightMargin = 73.7     # 2.6cm

    # Normal 样式：三号仿宋，固定 28 磅，首行缩进 2 字符
    $normal = $doc.Styles.Item(-1)
    $normal.Font.Name = "Times New Roman"
    $normal.Font.NameFarEast = "仿宋_GB2312"
    $normal.Font.Size = 16
    $normal.ParagraphFormat.LineSpacingRule = 4
    $normal.ParagraphFormat.LineSpacing = 28
    $normal.ParagraphFormat.SpaceBefore = 0
    $normal.ParagraphFormat.SpaceAfter = 0
    $normal.ParagraphFormat.CharacterUnitFirstLineIndent = 2
    $normal.ParagraphFormat.Alignment = 3

    function Set-ParaFormat {
        param(
            [object]$Paragraph,
            [string]$FontName,
            [double]$Size,
            [int]$Alignment,
            [double]$FirstLineChars,
            [bool]$Bold = $false,
            [bool]$Italic = $false
        )
        $range = $Paragraph.Range
        $range.Font.Name = "Times New Roman"
        $range.Font.NameFarEast = $FontName
        $range.Font.Size = $Size
        $range.Font.Bold = if ($Bold) { 1 } else { 0 }
        $range.Font.Italic = if ($Italic) { 1 } else { 0 }
        $range.ParagraphFormat.Alignment = $Alignment
        $range.ParagraphFormat.CharacterUnitFirstLineIndent = $FirstLineChars
        $range.ParagraphFormat.FirstLineIndent = ($Size * $FirstLineChars)
        $range.ParagraphFormat.LineSpacingRule = 4
        $range.ParagraphFormat.LineSpacing = 28
        $range.ParagraphFormat.SpaceBefore = 0
        $range.ParagraphFormat.SpaceAfter = 0
    }

    $count = 0
    foreach ($block in $json.blocks) {
        $count++
        $type = [string]$block.type
        $text = [string]$block.text
        if ([string]::IsNullOrEmpty($text)) { continue }

        $doc.Content.InsertAfter($text)
        $paragraph = $doc.Paragraphs.Item($doc.Paragraphs.Count)
        switch ($type) {
            "title" {
                Set-ParaFormat -Paragraph $paragraph -FontName "方正小标宋简体" -Size 22 -Alignment 1 -FirstLineChars 0
            }
            "recipient" {
                Set-ParaFormat -Paragraph $paragraph -FontName "仿宋_GB2312" -Size 16 -Alignment 0 -FirstLineChars 0
            }
            "h1" {
                Set-ParaFormat -Paragraph $paragraph -FontName "黑体" -Size 16 -Alignment 0 -FirstLineChars 2
            }
            "h2" {
                Set-ParaFormat -Paragraph $paragraph -FontName "楷体_GB2312" -Size 16 -Alignment 0 -FirstLineChars 2
            }
            "h3" {
                Set-ParaFormat -Paragraph $paragraph -FontName "仿宋_GB2312" -Size 16 -Alignment 0 -FirstLineChars 2 -Bold $true
            }
            "signature" {
                Set-ParaFormat -Paragraph $paragraph -FontName "仿宋_GB2312" -Size 16 -Alignment 2 -FirstLineChars 0
            }
            "date" {
                Set-ParaFormat -Paragraph $paragraph -FontName "仿宋_GB2312" -Size 16 -Alignment 2 -FirstLineChars 0
            }
            default {
                Set-ParaFormat -Paragraph $paragraph -FontName "仿宋_GB2312" -Size 16 -Alignment 3 -FirstLineChars 2
            }
        }

        if ($count -lt $json.blocks.Count) {
            $doc.Content.InsertAfter("`r")
        }
        if ($DelayMs -gt 0) { Start-Sleep -Milliseconds $DelayMs }
    }

    # 页脚页码：— n —
    $footer = $doc.Sections.Item(1).Footers.Item(1).Range
    $footer.ParagraphFormat.Alignment = 1
    $footer.Font.Name = "宋体"
    $footer.Font.NameFarEast = "宋体"
    $footer.Font.Size = 14
    $footer.Text = "— "
    $footer.Collapse(0)
    $footer.Fields.Add($footer, 33) | Out-Null
    $footer.Collapse(0)
    $footer.InsertAfter(" —")

    if ($Out -and $Out.Trim().Length -gt 0) {
        $dir = Split-Path -Parent $Out
        if ($dir -and -not (Test-Path -LiteralPath $dir)) {
            New-Item -ItemType Directory -Force -Path $dir | Out-Null
        }
        $doc.SaveAs([ref]$Out)
    }

    if ($Hidden) {
        $doc.Close($false)
        $word.Quit()
        $doc = $null
        $word = $null
    }
    elseif ($QuitAfter) {
        $word.Quit()
        $doc = $null
        $word = $null
    }

    Write-Output ("OK engine=" + $engineUsed + " out=" + $Out + " blocks=" + $json.blocks.Count)
}
catch {
    if ($doc) { try { $doc.Close($false) | Out-Null } catch {} }
    if ($word) { try { $word.Quit() | Out-Null } catch {} }
    Write-Output ("ERR " + $_.Exception.Message)
    exit 1
}
