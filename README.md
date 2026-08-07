<div dir="auto" align="center">

# epubconv

**Arabic OCR → EPUB3 converter** · محوّل الصور والـ PDF إلى EPUB3 بالعربية

Deterministic. No hallucination. Holds every low-confidence word for human review.

</div>

---

## Table of Contents / فهرس المحتويات

- [English](#english)
  - [About](#about)
  - [Features](#features)
  - [Requirements](#requirements)
  - [Installation](#installation)
  - [Command-line usage](#command-line-usage)
  - [GUI](#gui)
  - [Human review (R4)](#human-review-r4)
  - [Evaluation (WER)](#evaluation-wer)
  - [How it works](#how-it-works)
  - [Limitations](#limitations)
  - [Project status](#project-status)
- [العربية](#العربية)
  - [نبذة](#نبذة)
  - [الميزات](#الميزات)
  - [المتطلبات](#المتطلبات)
  - [التثبيت](#التثبيت)
  - [الاستخدام عبر سطر الأوامر](#الاستخدام-عبر-سطر-الأوامر)
  - [الواجهة الرسومية](#الواجهة-الرسومية)
  - [المراجعة البشرية](#المراجعة-البشرية)
  - [التقييم](#التقييم)
  - [كيف يعمل](#كيف-يعمل)
  - [قيود معروفة](#قيود-معروفة)
  - [حالة المشروع](#حالة-المشروع)

---

# English

`epubconv` turns scanned Arabic books (PDFs or images) into properly-structured,
right-to-left **EPUB 3** files using OCR, with a hard rule against hallucination:

> If the engine is not sure about a word, it is **never invented** — it is kept
> verbatim, flagged, and left for a human to review.

## Features

- **PDF / image input** — PDFs are rasterized at configurable DPI (default 300);
  JPG/PNG/BMP/TIFF images are read directly.
- **Arabic-aware OCR** via PaddleOCR (`lang="ar"`), with Arabic-oriented cleanup:
  CLAHE contrast, denoise, deskew, column detection, RTL reading order, word
  spacing from bounding-box geometry, and light normalization.
- **RTL EPUB 3 output** — `dir="rtl" lang="ar"`, CSS, cover page, TOC/NAV + NCX,
  and correct `title`/`author` metadata.
- **No-hallucination by design** — every low-confidence word becomes a
  `low-conf` span and a flagged item in a review report. Nothing is guessed.
- **Human-in-the-loop review (R4)** — edit a JSON review, rebuild the EPUB, and
  every applied correction is tracked in a changes report.
- **Resumable & parallel** — per-page OCR cache for instant resume after an
  interruption, plus optional multi-worker parallelism.
- **Cover & page exclusion** — pass a cover image and exclude duplicate/blank
  pages (e.g. a repeated cover) from OCR and output.
- **Offline bundling** — the packaged app ships without needing internet: OCR
  models are copied into the app data folder at install time.
- **QUR-style evaluation** — an `epubconv-eval` command measures Word Error Rate
  against a golden transcription corpus.
- **GUI** — a user-friendly Tkinter window (Arabic), installable as an `.exe`
  with desktop/Start-menu shortcuts.

---

## Requirements

- **Python 3.11+** (tested on 3.11)
- On Windows, `paddlepaddle` CPU works out of the box. GPU support is optional
  and currently not bundled.
- Internet access is only needed **once** if the OCR models are not present
  locally (they are cached to `~/.paddlex/official_models`).

Tested stable stack (2026-08):

| Component | Version | Notes |
|---|---|---|
| Python | 3.11 | all deps support it |
| `paddleocr` | 3.7.x | Arabic = `ar` (not `arabic`) |
| `paddlepaddle` | 3.3.x | CPU build bundled |
| `pymupdf` | 1.28 | PDF → 300 dpi rasters |
| `pillow`, `opencv-python` | 12.x / 4.x | image handling & preprocess |
| `ebooklib` | 0.20 | EPUB 3 writer |
| `numpy` | <2.5 | **required below 2.5** |

---

## Installation

### From source (developer)

```bash
# create & activate a virtualenv (Python 3.11+)
python -m venv .venv
.\.venv\Scripts\activate        # Windows
source .venv/bin/activate       # macOS/Linux

# install the package WITHOUT its deps first, then add deps manually
# (second step avoids a numpy >=2.4/2.5 conflict with the OCR stack)
pip install -e . --no-deps
pip install "numpy<2.5" "opencv-python" "pymupdf" "ebooklib" "paddleocr<3.8"
```

The four console commands become available:

```
epubconv          # main converter (CLI)
epubconv-eval     # WER evaluation against golden corpus
epubconv-review   # human review -> regenerate
epubconv-gui      # graphical interface
```

### Packaged GUI (Windows, end users)

Build the single-file executable with PyInstaller **using the project venv's
Python** (a mismatched numpy version is the #1 cause of a broken exe):

```powershell
Remove-Item build,dist -Recurse
.\.venv\Scripts\python.exe -m PyInstaller --clean --noconfirm build\epubconv-gui.spec
```

Then install for a normal user (copies the exe + OCR models to
`%LOCALAPPDATA%\epubconv` and creates desktop / Start-menu shortcuts):

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

or double-click `install.cmd`.

---

## Command-line usage

```bash
epubconv --input <input> --output <out.epub> [options]
```

`<input>` is a PDF or an image (JPG/PNG/BMP/TIFF). The output is a `.epub` file.

All options:

| Option | Default | Description |
|---|---|---|
| `--input, -i` | – | input PDF or image |
| `--output, -o` | – | output `.epub` |
| `--dpi` | `300` | rasterization DPI for PDFs |
| `--lang` | `ar` | PaddleOCR language code |
| `--min-conf` | `0.6` | below this confidence -> flagged for review |
| `--use-gpu` | off | use GPU for OCR if available |
| `--workers` | `1` | parallel OCR worker processes (resolve resume friendly) |
| `--cache-dir` | – | per-page OCR cache (enables resume) |
| `--keep-diacritics` | off | don't strip Arabic diacritics |
| `--split-glued` | off | split glued tokens at known particles (`باليوم`→`ب اليوم`); conservative, opt-in |
| `--doc-json` | – | also export the built document as editable review JSON |
| `--title` / `--author` | – | EPUB metadata (overrides auto-detected) |
| `--exclude-pages` | – | comma-separated 1-based pages to drop (e.g. duplicate cover) |
| `--debug-dir` | – | write debug images + low-confidence crops |
| `--log-level` | `INFO` | `DEBUG|INFO|WARNING|ERROR` |
| `--version` | – | print version |

### Example

```bash
epubconv --input book.pdf --output out\book.epub ^
         --dpi 300 --workers 2 --cache-dir out\cache ^
         --title "رجال في الشمس" --author "غسان كنفاني"
```

---

## GUI

`epubconv-gui` opens an Arabic Tk window that lets you:

- pick an input PDF/image,
- set the main options (DPI, confidence, cache, keep diacritics, split glued, meta data),
- watch live progress, view a log, and open the results.

End users can install the packaged `.exe` via `install.ps1` / `install.cmd`
(see above) — a shortcut is created on the desktop and Start menu.

---

## Human review (R4)

The pipeline never fabricates text. Words the OCR is unsure about are kept
verbatim and flagged. To correct them, use the review flow — a report is edit
→ Regenerate → Region-4 rebuild loop:

```bash
# 1) export the document as an editable review JSON
epubconv --input book.pdf --output book.epub --doc-json book_doc.json

# 2) open book_doc.json and set the text_corrected field of each word you want
#    to fix (set "" to delete the word). Human-verified words then exit the
#    low-confidence set automatically.

# 3) prepare and rebuild the EPUB from your corrections
epubconv-review edit book_doc.json review.json
epubconv-review build review.json book.epub --min-conf 0.6
```

Every applied change is written to `review.json.review.changes.json` so you can
audit exactly what was corrected. Nothing is ever replaced automatically — the
human is the final authority for the review.

---

## Evaluation (WER)

Measure extraction quality against a golden (transcription) corpus:

```bash
epubconv-eval --golden golden.json --epub book.epub --report report.html
```

Golden format — a JSON map of page → reference text:

```json
{ "0": "نص الصفحة الأولى المرجعي", "1": "...", ... }
```

Both the reference and the OCR output are normalized the same way, so merged
tokens (e.g. `مرحبابك` vs `مرحبا بك`) appear as real WER cost. See
`examples/` for an example corpus, `golden_demo.json`.

---

## How it works

```
CLI: epubconv --input <f> --output <out.epub> [options]

1 ingest        PDF -> rasters (pymupdf @ dpi) | image -> page (Pillow)
2 preprocess    grayscale -> CLAHE -> denoise -> deskew -> 2000px side cap
3 ocr           PaddleOCR (lang="ar", cpu, no mkldnn, no unwarping/textline_orientation)
4 reconstruct   Arabic rebuild: bbox-based spacing, RTL read order,
                light normalization; conf < min-conf -> flag (never invented, never fixed)
5 structure     chapters/headings (2 channels: font-size ratio OR centered short
                top line with a large gap), paragraphs, page breaks, TOC tree
6 gating        every rejected element -> report (page, bbox, crop, conf)
7 epub_builder  ebooklib EPUB3: xhtml dir=rtl lang=ar + CSS + cover + TOC/NAV + NCX
8 validation    structural check + optional epubcheck + review report (HTML/JSON)
```

Full flow details, design decisions, and status live in **[PROJECT_MAP.md](PROJECT_MAP.md)**.

---

## Limitations

- OCR quality depends on the source. Flop-scan quality honestly; the strict
  no-hallucination policy bounds flagged words with `low-conf` — recovery needs
  real scans / photos.
- A page heavy batch is processed one page per process; very large pages are
  downscaled to `MAX_SIDE=2000`.
- No text-layer extraction: PDFs are always treated as images (as specified).
- GPU is not bundled; CPU is the default (a 300 dpi page takes roughly
  ~40-150 s depending on density and worker count).

---

## Project status

See **[PROJECT_MAP.md](PROJECT_MAP.md)** for the current snapshot. In short:
CLI, GUI, packaged `.exe`, offline models, human-in-the-loop review, WER eval,
and parallel/cacheable OCR are all implemented and tested (62 non-integration
tests green); a full scanned novel (`رجال في الشمس`) converts to a valid RTL
EPUB 3 with correct cover and metadata.

---

# العربية

---

## نبذة

**epubconv** أداة تحويل الكتب العربية الممسوحة (PDF أو صور) إلى **EPUB3** قابلة
للإعادة التدفق، بتخطيط **من اليمين إلى اليسار**، مع قاعدة صارمة ضد **الهلوسة**:

> إن لم يكن المحرّك واثقاً من كلمة ما، **لا يختلقها أبداً** — بل يُبقيها كما هي،
> ويوسمها، ويتركها للمراجعة البشرية.

---

## الواجهة

- **إدخال PDF / صور** — PDF يُنقَّط بدقة قابلة للضبط (افتراضي 300)؛ والصور
  (JPG/PNG/BMP/TIFF) تُقرأ مباشرة.
- **OCR عربي** عبر PaddleOCR (`lang="ar"`) مع تنظيف مخصّص للعربية: تحسين تباين
  CLAHE، تقليل ضجيج، تصحيح ميل، كشف أعمدة، ترتيب قراءة RTL، مسافات من هندسة
  bbox، وتطبيع خفيف.
- **مخرج EPUB3 باليمين-إلى-اليسار** — `dir="rtl" lang="ar"` + CSS + غلاف +
  فهرس TOC/NAV + NCX وميتاداتا `title`/`author` صحيحة.
- **بلا هلوسة** — كل كلمة منخفضة الثقة تصبح وسماً `low-conf` وبنداً في تقرير
  المراجعة. لا شيء يُخمَّن.
- **مراجعة بشرية (R4)** — صدّر مستنداً JSON قابل للتعديل، ثم أعد بناء EPUB بعد
  التصحيح؛ كل تصحيح يُتتبَّع في ملف تغييرات.
- **استئناف وموازاة** — كاش لكل صفحة لاستئناف فوري بعد الانقطاع، وخيار تشغيل
  متعدد العمليات.
- **غلاف واستبعاد صفحات** — تمرير صورة غلاف واستبعاد الصفحات المكررة/الفارغة.
- **بلا إنترنت** — النماذج تُنسخ في زمن التثبيت إلى مجلد بيانات التطبيق.
- **تقييم WER** — أمر `epubconv-eval` لقياس معدل خطأ الكلمات مقابل ملمس ذهبي.
- **واجهة رسومية** — نافذة Tkinter عربية قابلة للتثبيت كملف `.exe` مع اختصارات
  سطح المكتب وقائمة ابدأ.

---

## المتطلبات

- **Python 3.11+** (مختبَر على 3.11)
- **Windows**: `paddlepaddle` (CPU) يعمل مباشرة؛ وحدة GPU اختيارية غير مضمّنة.
- الوصول للإنترنت مطلوب **مرة واحدة فقط** إن لم تكن نماذج OCR محليّة (تُخزَّن
  في `~/.paddlex/official_models`).

المكدس المستقر (2026-06):

| المكوّن | الإصدار | ملاحظات |
|---|---|---|
| Python | 3.11 | كل التبعيات تدعمه |
| `paddleocr` | 3.7.x | لغة عربي = `ar` |
| `paddlepaddle` | 3.3.x | بناء CPU مضمّن |
| `pymupdf` | 1.28 | PDF → صور @300dpi |
| `pillow`/`opencv` | 12.x / 4.x | فكّ/معالجة |
| `ebooklib` | 0.20 | كاتب EPUB3 |
| `numpy` | <2.5 | **إلزامي <2.5** |

---

## التثبيت

### من المصدر (مطوّر)

```bash
python -m venv .venv
.\.venv\Scripts\activate        # ويندوز
source .venv/bin/activate       # macOS/Linux

# ثبّت الحزمة بلا تبعيات أولاً، ثم التبعيات يدوياً لتجنّب تعارض numpy
pip install -e . --no-deps
pip install "numpy<2.5" "opencv-python" "pymupdf" "ebooklib" "paddleocr<3.8"
```

أوامر الأربعة المتاحة:

| الأمر | الوظيفة |
|---|---|
| `epubconv` | المحوّل الرئيسي (سطر الأوامر) |
| `epubconv-eval` | تقييم WER مقابل ملمس ذهبي |
| `epubconv-review` | مراجعة → إعادة توليد |
| `epubconv-gui` | الواجهة الرسومية |

### حزمة الـ GUI (ويندوز، مستخدم عادي)

ابنِ الملف التنفيذي الواحد **بعبر Python الخاص بالـ venv**
(السبب رقم 1 لفشل الـ exe هو اختلاف numpy):

```powershell
Remove-Item build,dist -Recurse
.\.venv\Scripts\python.exe -m PyInstaller --clean --noconfirm build\epubconv-gui.spec
```

ثم ثبّت للمستخدم العادي (ينسخ الـ exe + نماذج OCR إلى `%LOCALAPPDATA%\epubconv`
وينشئ اختصارات سطح المكتب وقائمة ابدأ):

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

أو بالنقر المزدوج على `install.cmd`.

---

## الاستخدام عبر سطر الأوامر

```bash
epubconv --input <input> --output <out.epub> [خيارات]
```

| الخيار | الافتراضي | الوصف |
|---|---|---|
| `--input, -i` | – | الإدخال: PDF أو صورة |
| `--output, -o` | – | ملف `.epub` المخرَج |
| `--dpi` | `300` | DPI النقطية للـ PDF |
| `--min-conf` | `0.6` | تحته → يُوسم للمراجعة |
| `--use-gpu` | معطّل | استخدام GPU إن توفّر |
| `--workers` | `1` | عمليات OCR متوازية |
| `--cache-dir` | – | كاشي لكل صفحة (استئناف) |
| `--keep-diacritics` | معطل | لا تُحذف الشكلات |
| `--split-glued` | معطّل | فصل الكلمات المدمجة ببادئة معروفة |
| `--doc-json` | – | صدّر المستند كمراجعة JSON |
| `--title` / `--author` | – | مبيانات EPUB |
| `--exclude-pages` | – | صفحات مستبعدة (1-قائمة فاصلة) |
| `--debug-dir` | – | صور التصحيح + مقصات منخفضة الثقة |
| `--log-level` | `INFO` | مستوى التسجيل |
| `--version` | – | عرض الإصدار |

### مثال

```bash
epubconv --input book.pdf --output out/rijal.epub ^
         --dpi 300 --workers 2 --cache-dir out/rijal_cache ^
         --title "رجال في الشمس" --author "غسان كنفاني"
```

---

## الواجهة الرسومية

`epubconv-gui` تفتح نافذة Tkinter بالعربية تتيح:

- اختيار ملف PDF/صورة،
- ضبط الخيارات (DPI، كاشي، احتفاظ بالشكلات، فصل الكلمات، المبيانات...)،
- متابعة التقدّم مباشرة، عرض السجل، وفتح النتائج.

لتثبيت الـ exe المعبّأ للمستخدم العادي استخدم `install.ps1`/`install.cmd` —
ينشئ اختصاراً على سطح المكتب وقائمة ابدأ.

---

## المراجعة البشرية (R4)

خط الأنبوب **لا يخفي النص** أبداً. الكلمات المشكوك فيها تبقى كما هي وتُوسم.
للمراجعة استخدم تدفّق المراجعة:

```bash
# 1) صدّر المستند كملف مراجعة JSON
epubconv --input book.pdf --output book.epub --doc-json book_doc.json

# 2) عدّل text_corrected لكل كلمة تريد تصحيحها في book_doc.json
#    (ضع "" لحذف الكلمة). الكلمات المصحّحة يدوياً تخرج من مجموعة low-conf.

# 3) جهّز وأعد بناء الـ EPUB من تصحيحاتك
epubconv-review edit review_doc.json review.json
epubconv-review build review.json book.epub --min-conf 0.6
```

كل تصحيح يُسجَّل في `review.changes.json` لتتمكن من مراجعته بدقة. لا استبدال
تلقائي أبداً — المراجع هو السلطة النهائية.

---

## التقييم

```bash
epubconv-eval --golden golden.json --epub book.epub --report report.html
```

صيغة الملمس الذهبي (JSON — صفحة → نص مرجعي):

```json
{ "0": "نص الصفحة المرجعي", "1": "..." }
```

يُطبَّق التطبيع نفسه على المرجع وخرج OCR معاً، فالشفرة المدمجة (مثل `مرحبابك`
مقابل `مرحبا بك`) تظهر كتكلفة WER حقيقية. انظر `examples/`.

---

## كيف يعمل

```
CLI: epubconv --input <f> --output <out.epub> [خيارات]

1 الإدخال     PDF -> نقطي (pymupdf @ 300dpi) | صورة -> صفحة (Pillow)
2 المعالجة    رمادي -> CLAHE -> تقليل ضجيج -> تصحيح ميل -> سقف ضلع 2000px
3 OCR         PaddleOCR (ar, cpu, بلا mkldnn, بلا unwarping/textline_orientation)
4 إعادة بناء  عربية: مسافات هندسية، ترتيب RTL، تطبيع خفيف، conf < min-conf → وسم
5 البنية      فصول/عناوين (قناتان)، فقرات، الفهرس
6 الحصص      كل عنصر مرفوض → تقرير (page, bbox, conf)
7 البناء      ebooklib EPUB3: xhtml dir=rtl lang=ar + CSS + غلاف + TOC/NAV + NCX
8 التحقق      فحص بنيوي + تقرير مراجعة HTML/JSON
```

التفاصيل الكاملة والقرارات الهندسية وحالة المشروع في **[PROJECT_MAP.md](PROJECT_MAP.md)**.

---

## قيود معروفة

- جودة OCR تعتمد على الملمس. المسوح الرديئة تُنتج كلمات موسومة `low-conf`
  بلا تخمين — الجودة الحقيقية تحتاج مسوح/صور حقيقية.
- تُعالج الكتب صفحة-بصفحة؛ الصفحات الكبيرة تُقلَّص إلى `MAX_SIDE=2000`.
- لا استخراج طبقة نصية من PDF — نعمل دائماً على الصور كما هو محدد.
- GPU غير مضمّنة؛ CPU هو الافتراضي (~40-150 ثانية/صفحة @300dpi).

---

## حالة المشروع

انظر **[PROJECT_MAP.md](PROJECT_MAP.md)** للتفاصيل المحدثة. باختصار: سطر
الأوامر، الواجهة الرسومية، الحزمة المعبّأة، النماذج دون إنترنت، مراجعة بشرية،
تقييم WER، والتوازي مع الكاش — كلها تعمل وتُختبَر (اختبارات غير تكاملية خضراء). كتاب ممسوح كامل (`رجال في الشمس`) يُحوَّل إلى EPUB3 RTL صحيح
مع ميتاداتا سليمة.