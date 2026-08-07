# install.ps1 — تثبيت epubconv GUI + النماذج للمستخدم العادي (Windows)
# يثبّت في %LOCALAPPDATA%\epubconv، يخلق اختصاراً على سطح المكتب وقائمة ابدأ،
# وينسخ نماذج OCR (det + rec) إلى مجلد بيانات التطبيق.
#
# الاستخدام:  powershell -ExecutionPolicy Bypass -File install.ps1
# أو بالنقر المزدوج على install.cmd (يستدعي هذا السكربت).

$ErrorActionPreference = "Stop"

# ---------- المسارات ----------
$AppRoot = Join-Path $env:LOCALAPPDATA "epubconv"
$BinDir  = Join-Path $AppRoot "bin"
$Models  = Join-Path $AppRoot "models"
$ExeSrc  = Join-Path $PSScriptRoot "dist\epubconv-gui.exe"

Write-Host "epubconv installer" -ForegroundColor Cyan
Write-Host "--------------------"

if (-not (Test-Path $ExeSrc)) {
    Write-Host "[خطأ] لم يُعثر على dist\epubconv-gui.exe — ابنِ الحزمة أولاً:" -ForegroundColor Red
    Write-Host '  .\.venv\Scripts\python.exe -m PyInstaller --clean --noconfirm build/epubconv-gui.spec'
    Write-Host "  (must use the PROJECT VENV python so numpy is bundled at the venv version,"
    Write-Host "   NOT any global python - a mismatched numpy breaks the exe at startup)"
    exit 1
}

# ---------- 1) تثبيت الملف التنفيذي ----------
Write-Host "إنشاء المجلدات..." -ForegroundColor Yellow
New-Item -ItemType Directory -Force -Path $BinDir | Out-Null
New-Item -ItemType Directory -Force -Path $Models | Out-Null

Write-Host "نسخ epubconv-gui.exe..." -ForegroundColor Yellow
Copy-Item -Path $ExeSrc -Destination (Join-Path $BinDir "epubconv-gui.exe") -Force

# ---------- 2) نسخ النماذج من الكاش المحلي ----------
$PaddlexHome = Join-Path $env:USERPROFILE ".paddlex\official_models"
$Need = @("PP-OCRv5_mobile_det", "arabic_PP-OCRv5_mobile_rec")
$Missing = @()
foreach ($m in $Need) {
    if (-not (Test-Path (Join-Path $PaddlexHome $m))) { $Missing += $m }
}
if ($Missing.Count -gt 0) {
    Write-Host "[ملاحظة] النماذج غير موجودة في الكاش المحلي: $($Missing -join ', ')" -ForegroundColor Yellow
    Write-Host "سيحاول التطبيق تنزيلها عند أول تشغيل (إن توفر إنترنت) أو نسخها من ~/.paddlex."
} else {
    Write-Host "نسخ نماذج OCR..." -ForegroundColor Yellow
    foreach ($m in $Need) {
        $dst = Join-Path $Models $m
        if (Test-Path $dst) { Remove-Item $dst -Recurse -Force }
        Copy-Item -Path (Join-Path $PaddlexHome $m) -Destination $dst -Recurse -Force
    }
    Write-Host "النماذج جاهزة في $Models" -ForegroundColor Green
}

# ---------- 3) اختصارات ----------
$Desktop = [Environment]::GetFolderPath("Desktop")
$StartMenu = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs"
$ExePath = Join-Path $BinDir "epubconv-gui.exe"
$Icon = $ExePath

$Shell = New-Object -ComObject WScript.Shell
foreach ($folder in @($Desktop, $StartMenu)) {
    $lnk = $Shell.CreateShortcut((Join-Path $folder "epubconv.lnk"))
    $lnk.TargetPath = $ExePath
    $lnk.WorkingDirectory = $BinDir
    $lnk.IconLocation = "$Icon,0"
    $lnk.Description = "epubconv — تحويل PDF إلى EPUB عربي"
    $lnk.Save()
}
Write-Host "تم إنشاء الاختصارات (سطح المكتب + قائمة ابدأ)." -ForegroundColor Green

# ---------- 4) تشغيل فوري + فتح EPUB افتراضياً ----------
Write-Host "تم التثبيت بنجاح في $AppRoot" -ForegroundColor Green
Write-Host "شغّل epubconv-gui من سطح المكتب، أو:"
Write-Host "  & '$ExePath'"
