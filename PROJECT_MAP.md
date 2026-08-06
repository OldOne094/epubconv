# PROJECT_MAP — epubconv

> وثيقة الذاكرة الخارجية للمشروع. يُحدَّث عند كل تغيير بنيوي أو تبعية.
> آخر تحديث: 2026-08-06

> **📋 AUDIT SNAPSHOT (2026-08-06):** مراجعة هندسية شاملة أُنجزت → أنظر `PROJECT_REPORT.md`.
> النتيجة الإجمالية **75/100** (Arch 80 · Sec 82 · Perf 58 · Maint 78 · CodeQ 82 · TestQ 66).
> أبرز النتائج: سياسة عدم-الهلوسة ملتزمة حرفياً · فصل مراحل ممتاز عبر `models.py` · **بلا git/README/CI** ·
> تبعية غير معلنة `opencv-contrib-python` · تسلسل كامل الكتاب في RAM (`pipeline.py:167-178`) · preprocess أحادي الخيط ·
> لا عزل لفشل صفحة واحدة (معطّل للعملية) · كود ميت صغير (`hash_id`, `_LEVELS`).
> **الحالة: التوقف بانتظار اعتماد المستخدم للتقرير قبل أي تعديل.**

## [TECH_STACK]

**القرارات المعتمدة (من المستخدم):** CLI فقط | GPU محلي | مدخلات PDF+صور | سياسة صارمة ضد الهلوسة (لا توليد، عتبة ثقة + تقرير مراجعة).

| الطبقة | الحزمة | الإصدار المثبَّت (مستقر @2026-08-05) | ملاحظات التوافق / الرفض |
|---|---|---|---|
| اللغة | Python | **3.11.9** (مثبَّت) | كل التبعيات تدعم 3.11 |
| OCR | `paddleocr` | **3.7.0** (مثبَّت، pip) | لغة عربي = `ar` (ليست "arabic") |
| Backend | `paddlepaddle` | **3.3.1** (مثبَّت، CPU) | **لم يُثبَّت CUDA/GPU بعد**؛ MX350 2GB ضعيفة |
| رصد تصفحي | `pymupdf` | **1.28.0** (مثبَّت) | تحويل PDF→صور @300dpi |
| صور | `pillow` | **12.3.0** (مثبَّت) | فك الصور |
| معالجة صور | `opencv-python` | **4.13.0.92** (مثبَّت) | **5.0.0.93 Major جديد → مؤجَّل** |
| حساب | `numpy` | **2.3.5** (مثبَّت — خفّضته paddle من 2.4.6) | **إلزامي <2.5**: 2.5 أسقط دعم 3.11 |
| EPUB | `ebooklib` | **0.20** (مثبَّت) | يكتب `EPUB/content.opf` + `toc.ncx` + `nav.xhtml` (وليس OEBPS/) |
| عربية (تطبيع) | `camel-tools` | **لم يُثبَّت** | التطبيع يدوي خفيف في `arabic.py` (كافٍ) |
| عربية (إصلاح بصري) | `arabic-repair` | **لم يُثبَّت** | Alpha → مؤجَّل |
| Fixtures فقط | `arabic-reshaper` + `python-bidi` | مثبَّتان | توليد صور اختبار عربية فقط، ليست تبعية تشغيل |

**تثبيت مطوّر:** `pip install -e . --no-deps` ثم التبعيات يدوياً (تجنّب التعارض مع numpy 2.4/2.5).

**خرج النطاق (مرفوض صراحة — No Feature Creep):** GUI، Web، معالجة دفعات batch، أدوات SRT/شرح، Cloud API، توليد LLM، جداول/معادلات متقدمة.

## [STATUS] — حالت الفعليّة @2026-08-06

- **R1 قياس الذهبي/WER** ✅ وحدة `eval.py` + أمر `epubconv-eval` + `examples/golden_demo.json`؛ 10 اختبارات جديدة (25 non-integration خضراء). يحسب WER لكل صفحة (micro/macro) بحسب ملمس مرخّص، مع تجاهل صفحات إضافية بلا مرجع.
- **R2 إصلاح الاستخراج** ⏳ التالي: تجميع/تقسيم/ترتيب مطوَّر على ملمس حقيقي (انظر خارطة التحسين في `PROJECT_REPORT.md`).
- **R4 تقرير→تعديل→إعادة توليد** ✅ G-D1..D4: أُصلح `review.py` (كان `export_document` بلا إغلاق لـ dict فكسر الاستيراد) ووُصل مع `--doc-json`؛ CLI `epubconv-review edit/build` يعمل. تقرير المراجعة يعرض الآن عمود "النص المنسق" (`normalize_word`، بلا توليد). الكلمة المصحّحة يدوياً تتحول إلى conf=1.0 فتخرج من `.low-conf` في EPUB المعاد بناؤه (اختبار `test_corrected_word_no_longer_low_conf_in_rebuilt_epub`).

### حالة سابقة (قبل R1)

- **M0 CLI/بنية أساسية** ✅ `epubconv --help/--version` تعمل.
- **M1 ingestion+preprocess** ✅ PDF→نقطي @300dpi، صور؛ CLAHE+denoise+deskew+حد أقصى للضلع.
- **M2 OCR adapter** ✅ `PaddleOCR(lang="ar")` يعمل؛ تكامل E2E ناجح.
- **M3 إعادة بناء عربية** ✅ ترتيب RTL هندسي + مسافات + تطبيع خفيف؛ 13 اختبار وحدة.
- **M4 structure** ✅ فصول/عناوين/فقرات/flagging.
- **M5 EPUB3** ✅ xhtml `dir="rtl" lang="ar"` + CSS + NAV/NCX + `.low-conf`؛ `validate_epub` ينجح.
- **M6 pipeline+تقرير** ✅ تنسيق كامل + `write_report` (HTML/JSON UTF-8) + تصدير crops. Demo: `examples/out_demo/book_sample.pdf` → `book_sample.epub` (2 صفحات→1 فصل، 2 كلمات مرفوضة، 359s، خرج 0).
- **M7 موازاة+استئناف** ✅ `--workers` + `--cache-dir`؛ إصلاح تكرار العنوان. الاختبارات: **18 passed** (`pytest -q`؛ أُضيف `test_ocr_cache.py` + `test_full_cli_parallel_with_resume`).
- **تحويل الرواية (مكتمل)** ✅ 2026-08-06: `out/2409.epub` (EPUB3 RTL `dir="rtl" lang="ar"`، 675 صفحة، 6 فصول، 113 مفردة مرفوضة `low-conf`، `validate_epub` ناجح). OCR كامل من الكاش `out/2409_cache` (675 JSON).

**Decisions (هندسية موثقة):**
1. لغة PaddleOCR = `ar` (وليست `arabic`).
2. `enable_mkldnn=False` **إلزامي** — oneDNN/PIR في paddle 3.3.1 يكسر على Windows CPU: `NotImplementedError: ConvertPirAttribute2RuntimeAttribute not support`.
3. `use_gpu` لم يعد مدعوماً في PaddleOCR 3.x → `_prepare_device()` يستدعي `paddle.set_device("gpu:0")` فقط عند `is_compiled_with_cuda()` (المثبَّت حالياً CPU).
4. **النماذج المساعدة معطَّلة** افتراضياً: `use_doc_unwarping=False` (UVDoc يحطّم native code على الصفحات الكبيرة: exit -1073741819 / ACCESS_VIOLATION) + `use_textline_orientation=False`. يُبقى `use_doc_orientation_classify=True` (رخيص ومفيد للصور الملتفّة).
5. **سقف ضلع OCR = 2000px** (`MAX_SIDE`): فوق 2000 يتحطّم paddle native على هذا البناء؛ 2000 يعمل (148s/صفحة CPU).
6. `_deskew_angle` يُرْجِع الزاوية إلى `[-45, 45]` — بدون ذلك تظهر زوايا ±90 من `cv2.minAreaRect` للصفحات العمودية فتُدار الصفحة 90° (خطأ حقيقي اكتُشف في E2E).
7. ebooklib: `dir="rtl"` يُكتب فقط عبر `EpubHtml(..., direction="rtl")`؛ إعلان `<?xml?>` داخل المحتوى يكسر `parse_html_string` → حُذف.
8. `pyproject.toml`: numpy `<2.5`؛ paddleocr `<3.8`؛ تثبيت `--no-deps -e .`.
9. النماذج مخزَّنة في `C:\Users\malek\.paddlex\official_models\` (PP-OCRv5_server_det + arabic_PP-OCRv5_mobile_rec + UVDoc...) — لا إعادة تنزيل.
10. **موازاة OCR**: `--workers N` (افتراضي 1) عبر `multiprocessing.spawn` + ملفات `.npy` مؤقتة للصور (تجنب pickle كبير). **workers=2 فقط موثوق** على هذه الآلة؛ workers=4 يعلّق/يحطّم (native paddle متذبذب مع 4 عمليات متزامنة على صفحات حقيقية) — العامل يُقيَّد بـ OMP/MKL threads=2 (لا أثر سرعة: OCR فعلياً أحادي الخيط؛ `paddle.set_num_threads` غير موجود في 3.3).
11. **كاش لكل صفحة** `--cache-dir`: `ocr_page_*.json` → استئناف فوري بعد أي انقطاع (عملية 675 صفحة طويلة).
12. **جودة vs سرعة**: `server_det` أوضح من `mobile_det` على النص العربي الحقيقي (مثلاً "نقرت بأصابعها" مقابل "نت بأصاعاعل") → اختير `server_det` للرواية. `text_det_limit_side_len` يبقى 736 (الافتراضي): رفعه إلى 1280 يبطئ 7× دون مكسب ملموس.
13. **إصلاح تكرار العنوان**: فقرة العنوان (heading) كانت تُخزَّن داخل الفصل فتُصدَّر مرتين (`<h1>`×2)؛ الآن تُستبعد من `paragraphs` — العنوان مرة واحدة.
14. **إنتاجية واقعية**: 200dpi ← صفحة ~892×1400px؛ ~40s/صفحة CPU (server_det). تقدير 675 صفحة = ~4.2h بـ workers=2.
15. **قرص محدود (بيئة المستخدم)**: محرك C: ممتلئ تقريباً (~250MB-800MB حر فقط، يتذبذب بسبب عمليات خارجية). تصميم الـ npy المؤقت أصبح **مولّداً كسولاً** (يكتب صفحة-بصفحة ويلتهمها العامل بعد التحميل) → استخدام قرص ≈ 8MB بدل 2.5GB. التشغيل الكبير يُدار بدون `--debug-dir` (توفير ~250MB؛ التقرير بلا crops، مع bbox فقط).
16. **اكتشاف العناوين محافظ**: سطور الحوار في الروايات العربية متمركزة وقصيرة، فكانت `centered+short` تصنّفها عناوين → 1211/505 فصلاً وهمياً. القاعدة الآن: عنوان = خط أكبر من الجسم (1.4 ≤ نسبة الارتفاع ≤ 2.2، على مقياس الصفحة نفسه) **و** نصّ ≤30 حرفاً **و** توسيط ≤0.15×عرض الصفحة. النتيجة: 6 فصول حقيقية (خطوط 1.8× الجسم). `_body_height` = النسين 75 (لا الوسيط) حتى لا تسحبه الأسطر الصغيرة فتبدو أسطر الجسم كبيرة. `_should_skip` يزيل أرقام الصفحات والعلامات المائية/`t.me` من العناوين والنص.
17. **R4 = إصلاح بشري فقط (لا هلوسة)**: `review.py` يصدر/يستورد الـ Document كـ `text_corrected` لكل كلمة؛ المراجع يعدّل ثم `epubconv-review build` يعيد بناء EPUB + `.changes.json` (تتبّع كل تصحيح). لا استبدال تلقائي للكلمات الغريبة — يبقى `<span class="low-conf">` حتى يتصدّى له المراجع صراحةً. الكلمة المصحّحة يدوياً تصبح conf=1.0 فتخرج من `.low-conf` في إعادة البناء.
18. **كشف صفحات الغلاف/الصور (بكسل، لا طبقة نصية)**: `ingestion.is_photo_page` يصنّف صفحة فوتوغرافية = `near_white < 0.6` **و** `mean_saturation > 5` على صورة مصغّرة (¼). أُختير **البكسلي** لا "لا-نص-طبقي" لأن الكتب الممسوحة (مثل 2409) بلا طبقة نصية إطلاقاً فكان شرط `get_text()≈0` سيحذف كل الصفحات. الكشف معاير على ملمس حقيقي: يلتقط الغلافين الأمامي/الخلفي فقط (رجال في الشمس: 1,112 · 2409: 1,675) بصفر إيجابية خاطئة. صفحات الغلاف **لا تُرسل لـ OCR إطلاقاً** (منع تعليق المحرّك) وتُسجَّل في التقرير `photo_pages`.

## [SYSTEM_FLOW]

```
CLI: epubconv --input <f> --output <out.epub> [--dpi 300] [--min-conf 0.6] [--lang ar]
            [--use-gpu] [--debug-dir <dir>] [--workers N] [--cache-dir <dir>]
            [--keep-diacritics] [--log-level INFO]

1 ingest        PDF → صفحات نقطية (pymupdf@300dpi) | صورة → صفحة (Pillow)
2 preprocess    opencv: رمادي → CLAHE → تقليل ضجيج → تصحيح ميل (deskew) → سقف ضلع 2000px
3 ocr           PaddleOCR (lang="ar", cpu, بدون mkldnn، بدون unwarping/textline_orientation): لكل كلمة {text, bbox, conf}
4 reconstruct   إعادة بناء عربية (arabic.py):
                  • مسافات حسب هندسة bbox (حل مشكلة دمج الكلمات)
                  • ترتيب قراءة RTL (سطر→سطر من أعلى لأسفل)
                  • تطبيع خفيف (ألف/ياء/تطويل/شكلات/عرض-صفر)
                  • أي كلمة conf < min-conf → flag (لا تُتلفظ، لا تُصحَّح)
5 structure     عناوين/فصول (نسبة حجم الخط + توسيط + فراغ)، فقرات، فواصل صفحات، شجرة TOC
6 gating        كل عنصر مرفوض يدخل report (page, bbox, cropped_image, conf)
7 epub_builder  ebooklib EPUB3: xhtml dir=rtl lang=ar + CSS + cover + TOC/NAV + NCX
8 validation    فحص بنيوي + epubcheck (إن توفَّر) + تقرير مراجعة HTML/JSON
```

**أهداف قابلة للتحقق (مرتبطة بالتدفق):**
- G1 `python -m epubconv --help` → exit 0.
- G2 3 ملامس اختبار (2 PDF + 1 صورة فوتوغرافية رديئة) → عدد صفحات صحيح، بدون استثناء.
- G3 مجموع WER ≤ 10% للنص المطبوع الواضح على مجموعة مكتشفة يدوياً.
- G4 صفر كلمات مدمجة في اختبارات ذهبية بعد المرحلة 4 (تحقق دمج-الكلمات).
- G5 دقة استخراج العناوين ≥ 90% على الملامس.
- G6 كل رمز conf < عتبة → 100% في التقرير (recall 1.0)، ولا يُكتب نص مخلَّق في الـ EPUB.

## [ARCHITECTURE]

مبدأ: **Simplicity First** + تقسيم Domain-Driven لكل مرحلة، **بدون تفتيت ملفات**. طبقة Shared فقط لما يُعاد فعلاً (نماذج البيانات + الـ logging).

```
epubconv/
├── pyproject.toml
├── PROJECT_MAP.md
├── README.md
├── examples/make_demo.py   # مولد مَلَمِس اصطناعي (PDF+PNG) لـ E2E
└── src/epubconv/
    ├── __init__.py
    ├── cli.py          # argparse (واجهة النظام الوحيدة)
    ├── pipeline.py     # تنسيق المراحل 1→8، سياق واحد، بدون حالة عامة
    ├── models.py       # [Shared] dataclasses: OCRWord/TextLine/Paragraph/Page/Chapter/ReportItem
    ├── logging_setup.py# [Shared] سجل غير حظري (انظر أدناه)
    ├── ingestion.py    # المرحلة 1
    ├── preprocess.py   # المرحلة 2
    ├── ocr.py          # المرحلة 3 (مُغلف PaddleOCR — قابل للاستبدال بسهولة)
    ├── arabic.py       # المرحلة 4 (+ عتبة الثقة)
    ├── structure.py    # المرحلة 5
    └── epub_builder.py # المراحل 7-8
    eval.py             # R1: تقييم WER مقابل ملمس ذهبي (أمر epubconv-eval)
└── tests/
    ├── test_arabic.py / test_structure.py / test_epub_builder.py / test_eval.py
    ├── test_integration.py  # 2 E2E (paddle; marker integration)
    └── fixtures.py     # render_page (arabic_reshaper+bidi) + sample_book
```

قواعد الحدود:
- `ocr.py` لا يعرف EPUB؛ `epub_builder.py` لا يعرف OCR؛ الوسيط الوحيد = `models.py`.
- لا واجهات مُجرّدة لاستخدام واحد (لا AbstractBase لكل شيء).
- `cli.py` + `pipeline.py` فقط من يقرأ sys.argv؛ بقية الوحدات دوال نقية قابلة للاختبار.

## [LOGGING] — التتبع الآمن

- stdlib فقط: `QueueHandler` (غير حظري، `put_nowait`) + `QueueListener` (كاتب واحد في thread خلفي).
- Queue maxsize=1000؛ عند الامتلاء تُسقط الرسالة مع WARNING ولا تُعطَّل المرحلة.
- المستويات: `DEBUG | INFO | WARNING | ERROR` فقط — بلا مستويات مخصصة.
- مخرجات: ملف `epubconv.log` + Console. لا تسجيل للمحتوى النصي للمستند (خصوصية) — نُسجّل أرقام/مؤشرات فقط.

## [ORPHANS & PENDING]

- PENDING: بناء `paddlepaddle-gpu` مع CUDA (MX350 2GB ضعيف) أو الاعتماد على CPU نهائياً؛ حالياً CPU فقط (~2.5 دقيقة/صفحة @2000px).
- PENDING: تقييم `arabic-repair` (Alpha) على ملامس حقيقية؛ إن لم يُظهر تحسناً يُستبعد.
- PENDING: قرار تضمين خط عربي (Amiri/Noto Naskh) داخل الـ EPUB مقابل الاعتماد على خط القارئ (CSS حالياً بقوائم خطوط بديلة فقط).
- PENDING: توفر أداة `epubcheck` الخارجية في بيئة التطوير (التحقق الداخلي `validate_epub` يعمل).
- PENDING: جمع ملامس ذهبية عربية مرخّصة (10 مستندات على الأقل) لقياس WER/هيكلة — مخرَج OCR للملَمِس الاصطناعي ضعيف (font renderer يدمج الكلمات)، لا يعكس جودة المسح الحقيقي.
- PENDING: `use_textline_orientation` معطَّل افتراضياً — أعد تقييمه إن ظهرت صفحات بدوران سطر.
- PENDING: `README.md` (مذكور في شجرة البنية) — لم يُنشأ بعد (بانتظار طلب صريح).

## [KNOWN_LIMITS]

- جودة OCR على المَلَمِس الاصطناعي (arabtype.ttf) ضعيفة لأن المحرّك يدمج الكلمات بلا مسافات؛ السياسة الصارمة تُبقيها كما هي + وسم `.low-conf` — لا تخمين. الجودة الحقيقية تحتاج مسوح/صور حقيقية.
- تنفيذ batch واحد صفحة-بصفحة في نفس العملية؛ صفحة كبيرة تُسبق بتقليص إلى `MAX_SIDE=2000`.
- لا فحص للطبقة النصية في PDF (لا استخراج نص طبقي) — نعمل دائماً على الصور كما هو محدد.
