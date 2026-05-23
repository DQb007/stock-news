Add-Type -AssemblyName System.Drawing

$width = 1440
$height = 960
$out = Join-Path (Get-Location) "docs\superpowers\mockups\admin-console-operations.png"

$bmp = New-Object System.Drawing.Bitmap $width, $height
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
$g.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::ClearTypeGridFit

function Brush($hex) {
    return New-Object System.Drawing.SolidBrush ([System.Drawing.ColorTranslator]::FromHtml($hex))
}

function PenC($hex, $w = 1) {
    return New-Object System.Drawing.Pen ([System.Drawing.ColorTranslator]::FromHtml($hex)), $w
}

function FillRect($x, $y, $w, $h, $hex) {
    $g.FillRectangle((Brush $hex), $x, $y, $w, $h)
}

function DrawRect($x, $y, $w, $h, $hex) {
    $p = New-Object System.Drawing.Pen ([System.Drawing.ColorTranslator]::FromHtml($hex)), 1
    $g.DrawRectangle($p, $x, $y, $w, $h)
}

function Text($s, $x, $y, $size, $hex, $style = "Regular", $family = "Segoe UI") {
    $fontStyle = [System.Drawing.FontStyle]::$style
    $font = New-Object System.Drawing.Font($family, $size, $fontStyle)
    $g.DrawString($s, $font, (Brush $hex), $x, $y)
}

function Badge($s, $x, $y, $w, $hex, $bg) {
    FillRect $x $y $w 24 $bg
    DrawRect $x $y $w 24 $hex
    Text $s ($x + 9) ($y + 4) 8 $hex "Bold" "Segoe UI"
}

FillRect 0 0 $width $height "#090c0d"

# Sidebar
FillRect 0 0 244 $height "#0e1414"
DrawRect 243 0 1 $height "#26312f"
FillRect 18 18 36 36 "#0b1615"
DrawRect 18 18 36 36 "#36d6bd"
Text "SN" 27 27 10 "#36d6bd" "Bold"
Text "股票新闻运维" 66 19 11 "#e8edf1" "Bold"
Text "事件推送控制台" 66 38 8 "#8d9aa5"
DrawRect 14 68 210 1 "#1e2826"

$navY = 92
$sections = @(
    @("总览", @("控制台", "最近失败")),
    @("事件链路", @("候选事件", "AI 评分", "推送决策", "邮件记录")),
    @("失败恢复", @("流水线追踪", "死信任务")),
    @("配置管理", @("自选股", "新闻源", "收件人")),
    @("安全审计", @("后台用户", "审计日志"))
)
$idx = 1
foreach ($section in $sections) {
    Text $section[0] 22 $navY 8 "#5c6973" "Bold"
    $navY += 22
    foreach ($item in $section[1]) {
        if ($idx -eq 1) {
            FillRect 14 $navY 214 34 "#153b36"
            DrawRect 14 $navY 214 34 "#36d6bd"
            Text ("{0:D2}" -f $idx) 24 ($navY + 9) 8 "#8d9aa5" "Bold" "Consolas"
            Text $item 54 ($navY + 8) 10 "#ffffff" "Bold"
            Badge "在线" 178 ($navY + 6) 42 "#6ad489" "#14251a"
        } else {
            Text ("{0:D2}" -f $idx) 24 ($navY + 9) 8 "#5c6973" "Bold" "Consolas"
            Text $item 54 ($navY + 8) 10 "#c4ced5"
        }
        $navY += 38
        $idx += 1
    }
    $navY += 10
}

# Topbar
FillRect 260 16 1164 54 "#121918"
DrawRect 260 16 1164 54 "#26312f"
FillRect 276 26 520 34 "#090f0e"
DrawRect 276 26 520 34 "#26312f"
Text "股票: NVS 状态: 推送 评分 > 90" 288 34 10 "#e8edf1"
Text "ops@internal.example" 1128 34 9 "#ccd5db"
Badge "operator" 1260 30 70 "#b99cff" "#241d33"
FillRect 1340 26 64 34 "#121b1a"
DrawRect 1340 26 64 34 "#26312f"
Text "退出" 1358 34 9 "#e8edf1" "Bold"

# Heading
Text "运维控制台" 260 98 20 "#e8edf1" "Bold"
Text "高分候选、推送决策、邮件失败和死信任务的统一排查入口。" 260 131 10 "#8d9aa5"
FillRect 1192 104 82 34 "#121b1a"
DrawRect 1192 104 82 34 "#26312f"
Text "刷新" 1220 113 9 "#e8edf1" "Bold"
FillRect 1282 104 142 34 "#153b36"
DrawRect 1282 104 142 34 "#36d6bd"
Text "手动运行调度" 1310 113 9 "#9ff4e7" "Bold"

# Metrics
$metrics = @(
    @("待处理死信", "3", "2 个来自邮件发送", "#ee6d62"),
    @("失败邮件", "2", "可重试", "#e8b85f"),
    @("批准推送", "18", "近 24 小时", "#6ad489"),
    @("候选事件", "64", "12 个高分", "#36d6bd"),
    @("启用来源", "11", "SEC + IR + RSS", "#7fb4ff"),
    @("队列延迟", "42s", "正常", "#b99cff")
)
$mx = 260
foreach ($m in $metrics) {
    FillRect $mx 156 184 80 "#151d1b"
    DrawRect $mx 156 184 80 "#26312f"
    Text $m[0] ($mx + 12) 168 8 "#8d9aa5" "Bold"
    Text $m[1] ($mx + 12) 189 22 "#e8edf1" "Bold"
    Text $m[2] ($mx + 12) 219 8 "#5c6973"
    FillRect ($mx + 12) 233 160 3 $m[3]
    $mx += 196
}

# Table panel
FillRect 260 252 792 636 "#121918"
DrawRect 260 252 792 636 "#26312f"
FillRect 260 252 792 48 "#111817"
DrawRect 260 300 792 1 "#1e2826"
Text "高价值事件链路" 274 268 11 "#e8edf1" "Bold"
FillRect 702 261 104 30 "#09100f"; DrawRect 702 261 104 30 "#26312f"; Text "全部股票" 716 269 9 "#e8edf1"
FillRect 814 261 104 30 "#09100f"; DrawRect 814 261 104 30 "#26312f"; Text "近 24 小时" 830 269 9 "#e8edf1"
FillRect 926 261 112 30 "#09100f"; DrawRect 926 261 112 30 "#26312f"; Text "评分降序" 940 269 9 "#e8edf1"

# Header
FillRect 260 300 792 34 "#0d1312"
$cols = @(274, 382, 646, 754, 862, 946, 1010)
$heads = @("股票", "事件", "规则", "AI 评分", "决策", "邮件", "更新")
for ($i=0; $i -lt $heads.Count; $i++) { Text $heads[$i] $cols[$i] 311 8 "#8d9aa5" "Bold" }

$rows = @(
    @("NVS", "Novartis", "心血管项目 III 期临床成功", "临床成功", "94 / 91", "推送", "失败", "09:42", $true),
    @("NVDA", "NVIDIA", "重大企业合同扩展", "重大合同", "92 / 88", "推送", "已发送", "09:18", $false),
    @("AAPL", "Apple", "供应链传闻被来源质量规则阻断", "传闻拦截", "72 / 63", "阻断", "无", "08:57", $false),
    @("MSFT", "Microsoft", "业绩超预期后上调指引", "业绩上调", "90 / 86", "推送", "已发送", "08:11", $false),
    @("MRNA", "Moderna", "监管文件需要人工证据复核", "监管进展", "87 / 79", "复核", "无", "07:44", $false)
)
$y = 334
foreach ($r in $rows) {
    if ($r[8]) { FillRect 260 $y 792 72 "#142320" } else { FillRect 260 $y 792 72 "#121918" }
    DrawRect 260 ($y + 71) 792 1 "#1e2826"
    Text $r[0] 274 ($y + 10) 11 "#f5f8fa" "Bold" "Consolas"
    Text $r[1] 274 ($y + 32) 8 "#8d9aa5"
    Text $r[2] 382 ($y + 18) 10 "#e8edf1"
    Badge $r[3] 646 ($y + 20) 72 "#7fb4ff" "#152233"
    Text $r[4] 754 ($y + 15) 11 "#6ad489" "Bold"
    FillRect 754 ($y + 42) 64 4 "#26312f"
    FillRect 754 ($y + 42) 58 4 "#6ad489"
    $decisionColor = if ($r[5] -eq "阻断") { "#ee6d62" } elseif ($r[5] -eq "复核") { "#e8b85f" } else { "#6ad489" }
    $decisionBg = if ($r[5] -eq "阻断") { "#321a18" } elseif ($r[5] -eq "复核") { "#312512" } else { "#14251a" }
    Badge $r[5] 862 ($y + 20) 66 $decisionColor $decisionBg
    $deliveryColor = if ($r[6] -eq "失败") { "#ee6d62" } elseif ($r[6] -eq "已发送") { "#6ad489" } else { "#8d9aa5" }
    $deliveryBg = if ($r[6] -eq "失败") { "#321a18" } elseif ($r[6] -eq "已发送") { "#14251a" } else { "#171f1d" }
    Badge $r[6] 946 ($y + 20) 58 $deliveryColor $deliveryBg
    Text $r[7] 1010 ($y + 22) 9 "#b9c7d2" "Regular" "Consolas"
    $y += 72
}

# Drawer
FillRect 1064 252 360 636 "#111817"
DrawRect 1064 252 360 636 "#26312f"
FillRect 1064 252 360 74 "#151d1b"
DrawRect 1064 326 360 1 "#1e2826"
Text "已选事件" 1078 266 8 "#36d6bd" "Bold"
Text "NVS III 期临床成功" 1078 287 14 "#e8edf1" "Bold"

$dy = 344
Text "决策快照" 1078 $dy 8 "#f0f4f6" "Bold"; $dy += 25
$pairs = @(
    @("股票", "NVS"),
    @("规则分", "96"),
    @("利好分", "94"),
    @("置信分", "91"),
    @("决策", "应推送")
)
foreach ($p in $pairs) {
    Text $p[0] 1078 $dy 9 "#8d9aa5"
    Text $p[1] 1190 $dy 9 "#e8edf1" "Bold"
    $dy += 21
}
DrawRect 1078 ($dy + 10) 332 1 "#1e2826"; $dy += 28

Text "AI 判断理由" 1078 $dy 8 "#f0f4f6" "Bold"; $dy += 22
FillRect 1078 $dy 332 76 "#0b1110"
DrawRect 1078 $dy 332 76 "#26312f"
Text "临床终点达到且来源为公司官方投资者关系渠道，未命中传闻或付费推广阻断条件。" 1088 ($dy + 10) 9 "#cfd9df"
$dy += 96
DrawRect 1078 $dy 332 1 "#1e2826"; $dy += 18

Text "流水线追踪" 1078 $dy 8 "#f0f4f6" "Bold"; $dy += 26
$trace = @(
    @("09:38:10", "事件标准化", "成功", "#6ad489", "#14251a"),
    @("09:38:24", "规则筛选", "成功", "#6ad489", "#14251a"),
    @("09:39:02", "AI 评分", "成功", "#6ad489", "#14251a"),
    @("09:42:31", "邮件发送", "失败", "#ee6d62", "#321a18")
)
foreach ($t in $trace) {
    Text $t[0] 1078 $dy 9 "#b9c7d2" "Regular" "Consolas"
    Text $t[1] 1162 $dy 9 "#cfd9df"
    Badge $t[2] 1350 ($dy - 3) 54 $t[3] $t[4]
    $dy += 31
}
DrawRect 1078 ($dy + 8) 332 1 "#1e2826"; $dy += 26

Text "运维操作" 1078 $dy 8 "#f0f4f6" "Bold"; $dy += 24
FillRect 1078 $dy 158 34 "#153b36"; DrawRect 1078 $dy 158 34 "#36d6bd"; Text "重试邮件" 1122 ($dy + 9) 9 "#9ff4e7" "Bold"
FillRect 1252 $dy 158 34 "#331818"; DrawRect 1252 $dy 158 34 "#ee6d62"; Text "查看死信" 1298 ($dy + 9) 9 "#ffb3ad" "Bold"

$bmp.Save($out, [System.Drawing.Imaging.ImageFormat]::Png)
$g.Dispose()
$bmp.Dispose()
Write-Output $out

