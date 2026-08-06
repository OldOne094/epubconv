# PROJECT_REPORT — epubconv

> تقرير المراجعة الهندسية الشاملة (Engineering Audit & Architecture Analysis).
> المصدر الوحيد للحقيقة: الكود المصدري. المصدر الثانوي: سجل التشغيل `epubconv.log` و`out/run_stderr.txt` وحالة البيئة.
> تاريخ المراجعة: 2026-08-06 · المراجع: Principal Software Architect / Technical Auditor
> حالة المشروع أثناء المراجعة: **عملية تحويل رواية (files/2409.pdf) قيد التشغيل** في `out/` — لم تُكتمل بعد (لا يوجد `out/2409.epub`).

---

## 1) EXECUTIVE SUMMARY

`epubconv` هو أداة سطر أوامر (CLI) بطول مكون من 12 ملف مصدر (~851 سطراً) و6 ملفات اختبار (~275 سطراً) تحوّل
PDF/صور إلى EPUB3 عربي RTL عبر خط أنابيب صور→معالجة→OCR→إعادة بناء عربية→هيكلة→EPUB، مع سياسة صارمة
"بدون توليد/بدون هلوسة": كل كلمة `conf < min_conf` تُوسَم (`.low-conf`) وتُدرج في تقرير مراجعة ولا تُصحَّح.

**نقاط القوة (مثبتة بالدليل):**
- فصل صارم للمراحل عبر نماذج بيانات مشتركة فقط (`models.py`)؛ `ocr.py` لا يعرف EPUB و`epub_builder.py` لا يعرف OCR.
- الالتزام الحرفي بسياسة "عدم الهلوسة" في الكود (عتبة الثقة + وسم + تقرير، لا إكمال/توليد).
- قدرة حقيقية على الاستئناف عبر كاش لكل صفحة (`--cache-dir`, `ocr_page_*.json`) — مثبت بـ `test_ocr_cache.py` و`test_full_cli_parallel_with_resume`.
- هندسة موازاة OCR عبر `multiprocessing.spawn` + ملفات `.npy` مؤقتة مولّداً كسولاً (حد القرص ~8MB بدل 2.5GB) — قرارات وثّقها `PROJECT_MAP.md` #15 والدليل في `pipeline.py:61-67, 99-112`.
- توثيق قرارات هندسية استثنائي داخل `PROJECT_MAP.md` (15 قراراً مستنداً بالأدلة).
- الاختبارات: **15 passed** (من غير integration؛ `pytest -q -m 'not integration'`) + 3 integration (تُتخطى إن لم يوجد paddle).

**أهم نقاط الضعف / المخاطر (تفصيل بالأدلة داخل التقرير):**
1. كامل المسار في الذاكرة: `convert()` يبني `pages_pil` ثم `processed` بالكامل قبل OCR (كل الصفحات في RAM دفعة واحدة) — `pipeline.py:167-178`. لا يوجد batch/streaming. (أثر أداء/ذاكرة؛ لا يمنع العمل)
2. المعالجة `preprocess` تسلسلية أحادية الخيط حتى مع `--workers N` (الموازاة لمرحلة OCR فقط) — `pipeline.py:168-174`.
3. لا CI/CD، لا Docker، لا `README.md`، لا `.gitignore`، لا إدارة إصدارات (لا مجلد `.git`).
4. نقص تغطية الاختبار اللاعتماد على Paddle: `ingestion.py`, `preprocess.py`, `cli.py`, `logging_setup.py` بلا اختبارات مباشرة.
5. تبعية غير معلنة: `opencv-contrib-python` مثبّتة لكنها غير مذكورة في `pyproject.toml` (الطلبيات تزيد مساحة القرص — حرجة هنا والقرص محدود).
6. نقص السماحية/المرونة الخارجية: لا Retry/Timeout/بقاء أثر بعد فشل الصفحة (فشل صفحة واحدة يوقف العملية كلها بعد أن استُثمرت ساعات).
7. إعادة حساب/تكرار منطق `normalize_word` بين `arabic.py` (للبناء) و`epub_builder.py` (للتسلسل) — ولا تتم مزامنتهما باختبار مشترك مباشر.

**الخلاصة:** المشروع صغير مُصمَّم بعناية، سليم المعمارية لمدى CLI محلي، مع توثيق قرارات نادر الجودة. المخاطر الأعلى
هي النقص في البنية التحتية (CI/README/إدارة الإصدارات) والاختبار اللاعتماد على Paddle وذاكرة تسلسل كامل الكتاب.

---

## 2) OVERALL PROJECT SCORE: **75 / 100**

| المحور | الدرجة | الوزن | مساهمة |
|---|---|---|---|
| Architecture | 80 | 25% | 20.0 |
| Security | 82 | 15% | 12.3 |
| Performance | 58 | 20% | 11.6 |
| Maintainability | 78 | 15% | 11.7 |
| Code Quality | 82 | 15% | 12.3 |
| Test Quality | 66 | 10% | 6.6 |
| **الإجمالي** | | | **≈ 74.5 → 75** |

التسجيل تقديري مبني على الأدلة؛ لا يوجد مقياس آلي. الأوزان اصطلاحية. الفجوات الكبرى: Performance (تسلسل كامل بالذاكرة + preprocess أحادي الخيط) وTest Quality (نقص تغطية غير-Paddle).

---

## 3) ARCHITECTURE SCORE: **80**
## 4) SECURITY SCORE: **82**
## 5) PERFORMANCE SCORE: **58**
## 6) MAINTAINABILITY SCORE: **78**
## 7) CODE QUALITY SCORE: **82**
## 8) TEST QUALITY SCORE: **66**

(مبرر كل درجة موسّع في الأقسام 17-24 أدناه.)

---

## 9) ARCHITECTURE REVIEW

**النمط (Pattern):** Pipeline / Stage-by-Stage خطي مع طبقة نماذج مشتركة كمحور. — *Evidence:* `pipeline.py:1` "Stage orchestration"; `models.py` dataclasses مشتركة.

**الطبقات (Layers):**
| الطبقة | الملف | الدور |
|---|---|---|
| الواجهة (Entry) | `cli.py` + `__main__.py` | argparse؛ الواجهة الوحيدة |
| التنسيق (Orchestration) | `pipeline.py` | مراحل 1→8، سياق واحد، بلا حالة عامة |
| النماذج المشتركة | `models.py` | OCRWord/TextLine/Paragraph/Chapter/Document/Flagged |
| المراحل | `ingestion.py` `preprocess.py` `ocr.py` `arabic.py` `structure.py` `epub_builder.py` | 1→8 |
| البنية التحتية | `logging_setup.py` | QueueHandler/QueueListener |

**حدود المجالات (Domain Boundaries):** الالتزام بـ "يبقى `ocr.py`/`epub_builder.py` منفصلين عبر `models.py`" — **مطبق بشكل صحيح**: لا استيراد متبادل بينهما؛ `pipeline.py` وحده يربطهما. — *Evidence:* استيرادات `pipeline.py:18-22`.

**اتجاه التبعية (Dependency Direction):** `cli → pipeline → {ingestion, preprocess, ocr, arabic, structure, epub_builder}`؛ الكل → `models`. لا دوائر.

**Cross-Cutting Concerns:**
- Logging: `logging_setup.py` (غير حظري، Thread خلفي واحد).
- Gating/سماحية الثقة: يمر عبر `min_conf` مُمرَّرة من `cli`→`pipeline`→`convert`→`structure._layout_page`→`epub_builder._para_html`. — *Evidence:* `pipeline.py:173-182`.
- لا Middleware/DI/أحداث/Queue خارجية (لا يوجد دليل على أي منها في الكود).

**تقييم الالتزام:** ممتاز على المستوى المعماري للمدى (CLI محلي بلا خادم). لا حاجة لـ interface مجردة لاستخدام واحد وفق مبدأ YAGNI المعلن (`PROJECT_MAP.md` "لا AbstractBase لكل شيء").

---

## 10) PROJECT DISCOVERY

```
epubconv/  (لا .git، لا README، لا CI، لا Docker، لا .gitignore)
├── pyproject.toml          # setuptools, src-layout, deps, [project.scripts] epubconv
├── PROJECT_MAP.md          # وثيقة الذاكرة الخارجية (محدثة)
├── epubconv.log            # سجل تشغيل (2415 سطراً، يتضمن عملية 675 صفحة)
├── files/2409.pdf          # مدخل الرواية (~8.5MB, 675 صفحة)
├── examples/
│   ├── make_demo.py        # مولّد ملمس اصطناعي (PNG+PDF)
│   └── out_demo/           # مخرجات demo: book_sample.epub + review.html/.json + debug/*
├── out/                    # (دليل أعمال) run_stderr.txt / run_stdout.txt / 2409_cache/{ocr_page_*.json} (269 ملف كاش)
├── src/epubconv/           # 12 ملف مصدر (~851 سطر)
└── tests/                  # 6 ملفات (~275 سطر) + fixtures.py
```

**كيف يبدأ التطبيق:** `python -m epubconv ...` → `__main__.py` → `cli.main()` (`__main__.py:4`, `cli.py:30`) أو عبر script مثبّت `epubconv = epubconv.cli:main` (`pyproject.toml:23`).

**كيف تتدفق البيانات:** `cli` → `convert(input→output)` → `ingest→[PIL]→preprocess→[BGR ndarray]→_ocr_all→[OCRWord]→build_document→[Document]→build_epub→[.epub] + write_report→[.html/.json]`.

**أين Business Logic:** `arabic.py` (إعادة بناء/تطبيع) + `structure.py` (تقسيم فقرات/فصول/عناوين) — وهي الدوال النقية.

**أين طبقة الوصول للبيانات:** لا قاعدة بيانات؛ "الوصول للبيانات" = `ingestion.py` (قراءة ملفات) + كاش على قرص (`pipeline.py:84-121`).

**نقاط الاختناق المحتملة (بالدليل):**
- الذاكرة: `pages_pil` + `processed` محمّلان بالكامل قبل OCR (`pipeline.py:167-178`).
- CPU: `preprocess` تسلسلي (`pipeline.py:168-174` حلقة for) — وهو نفسه يمثل جزءاً كبيراً من زمن 675 صفحة في السجل (دقائق عدة).
- القرص: تثبيت `opencv-contrib-python` + `.paddlex` نماذج + مخرجات؛ الجهاز يعاني ضيق قرص (دليل: "4062609 requested and 0 written" خطأ امتلاء قرص في `epubconv.log:1658`).

---

## 11) SYSTEM FLOW (دورة حياة الصفحة)

```
User
 ↓
CLI (cli.py argparse) ──→ setup_logging → convert()
 ↓
convert()
  ├─ ingest()            PDF→pixmap@dpi (pymupdf) | image→PIL RGB        [ingestion.py]
  ├─ preprocess()        gray→CLAHE→denoise→deskew→MAX_SIDE=2000→BGR    [preprocess.py] (تسلسلي)
  ├─ _ocr_all()          OcrEngine(PaddleOCR ar) | workers>1: Pool(spawn)+.npy | cache-dir   [pipeline.py/ocr.py]
  ├─ build_document()    build_lines→_line_kind→_layout_page→_group_chapters→flagged         [structure.py+arabic.py]
  ├─ build_epub()        ebooklib: xhtml dir=rtl lang=ar + CSS + cover + TOC/NAV + NCX       [epub_builder.py]
  ├─ validate_epub()     zip فحص بنيوي (mimetype, container, opf, nav, rtl)                  [epub_builder.py]
  └─ write_report()      HTML+JSON (flagged words + crops اختياري)                            [pipeline.py]
 ↓
Response: exit 0 + طباعة summary | exit 1 + stderr عند فشل
```

**ملاحظات على التدفق:**
- Validation: إدخال صورة/PDF (قائمة امتدادات `ingestion.py:12`)، تحقق `output .epub` (`pipeline.py:153-154`)، Validate EPUB بنيوي (`epub_builder.py:138-163`). لا validate خاصة بـ `--min-conf` نطاق (0..1).
- Authorization/Authentication/Cache-Backend/Queue خارجية/Storage سحابي: **لا وجود** (CLI محلي، لا دليل).
- Logging: في كل مرحلة بـ `log.info`/`warning`؛ لا تسجيل لنص المستند (خصوصية معلنة `PROJECT_MAP.md`).
- Cache: كاش OCR per-page (JSON)، يُكتشف تلقياً ويُتخطاها (`pipeline.py:84-97`).

---

## 12) ARCHITECTURE DECISIONS

مستخرجة من الكود + `PROJECT_MAP.md` (وثيقة الإنترنت المتطابقة مع الكود — تم التحقق من اتفاقها):

| # | القرار | الدليل | السبب | Trade-offs |
|---|---|---|---|---|
| 1 | Language=`ar` (وليس `arabic`) | `_LANG_CODES=("ar","fa","ur")` `ocr.py:17`؛ منطق fallback `ocr.py:61-80` | تسمية نموذج PaddleOCR | fallback تلقائي قد يغيّر اللغة بصمت |
| 2 | `enable_mkldnn=False` إلزامي | `ocr.py:70-72` + تعليق `ocr.py:67` | oneDNN/PIR يكسر على Windows CPU (NotImplementedError) | أداء CPU أقل |
| 3 | `use_doc_unwarping=False` + `use_textline_orientation=False` | `ocr.py:73-74` | UVDoc ينهار native على صفحات كبيرة (ACCESS_VIOLATION) | لا تصحيح التفاف/انحناء |
| 4 | سقف ضلع OCR=2000px | `preprocess.py:16` MAX_SIDE | فوقه paddle native ينهار | تفصيل ضائع على الصفحات الكبيرة |
| 5 | خارطة زاوية deskew إلى [-45,45] | `preprocess.py:57-60` | منع دوران 90° للصفحات العمودية (خطأ حقيقي E2E) | deskew أقل دقة للحالات الملتوية |
| 6 | موازاة عبر spawn + .npy مؤقت كسول | `pipeline.py:99-112` + `PROJECT_MAP.md:50,55` | تجنّب pickle كبير + حد القرص (~8MB) | نافذة ملفات مؤقتة + نضج spawn |
| 7 | كاش لكل صفحة JSON | `pipeline.py:84-121` | استئناف بعد انقطاع (عملية 675 صفحة) | الكاش مفتاحه index فقط (بدون hash محتوى) — راجع Unknowns |
| 8 | numpy<2.5, paddleocr<3.8 | `pyproject.toml:11-16` | توافق 3.11/تجنّب كسر | ربط بالإصدارات القديمة |
| 9 | سلسلة RTL عبر هندسة bbox فقط (لا انقسام مدمج) | `arabic.py:61-66` (`_order_line`) + `arabic.py:36-40` | حل مشكلة دمج الكلمات دون تخمين (سياسة صارمة) | لا إصلاح للكلمات المدمجة فعلاً |
| 10 | لا `AbstractBase` لاستخدام واحد | `PROJECT_MAP.md:116` | YAGNI | مرونة أقل للتوسع المتعدد |

---

## 13) DEPENDENCY ANALYSIS

**معلنة في `pyproject.toml:10-20`:**
| الحزمة | مثبّتة | سبب الاستخدام | ضرورية؟ | استبدال؟ |
|---|---|---|---|---|
| numpy>=1.24,<2.5 | 2.3.5 | عمليات بكسلات | نعم | لا (القيود موثقة) |
| opencv-python>=4.6 | 4.13.0.92 | CLAHE/denoise/deskew | نعم | لا |
| pillow>=12.0 | 12.3.0 | فتح/تحويل الصور | نعم | لا |
| pymupdf>=1.26 | 1.28.0 | ترميز PDF | نعم | لا |
| ebooklib>=0.20 | 0.20 | بناء EPUB3 | نعم | لا (إعادة تنفيذ === لا فائدة) |
| paddleocr>=3.0,<3.8 | 3.7.0 | OCR | نعم | لا/سهل نظرياً (غلاف) |
| pytest, arabic-reshaper, python-bidi (dev) | ✓ | اختبارات | نعم (اختبار فقط) | لا |

**مثبّتة لكن غير معلنة (فجوة إعادة الإنتاج):**
- `opencv-contrib-python==4.10.0.84` — **غير مذكورة في `pyproject.toml`**؛ تزيد حجم التثبيت كثيراً (حرج مع قرص ضيق). لا دليل استخدام مباشر. *(High — `pip list` مقابل المعلن/SOURCES)*
- `paddlex==3.7.2`, `paddlepaddle==3.3.1` — انتقالية لـ paddleocr (ضرورية للتشغيل).
- `setuptools==65.5.0` — في env؛ قديمة (2022) لكنها تعمل للبناء المحدد.

**عبء تبعي انتقالي (Observation):** `paddlex` يجلب إعدادات عشرات القدرات غير المستخدمة (doc_vlm/table_rec/object_det/... في `.venv/site-packages/paddlex/configs/**`) — عبء قرص تثبيتي كبير لا يخدم وظيفة OCR فقط. *(Medium-High)*

**دورات/تعارضات:** لا دوائر ضمن `src`. numpy `<2.5` إلزامي لـ 3.11 (موثّق). لا تحقق أمان آلي (لا `pip-audit`) — → UNKNOWNS.

---

## 14) BUSINESS DOMAINS

| المجال | المسؤولية | الحدود | التبعيات |
|---|---|---|---|
| Ingestion | تحويل الإدخال إلى صفحات | ملف → PIL | pymupdf, Pillow |
| Preprocessing | تحسين الصورة | PIL → BGR | OpenCV, numpy |
| OCR | كلمات+bounds+conf | ndarray → OCRWord[] | paddleocr |
| Arabic Reconstruction | ترتيب/تطبيع عربي | OCRWord[] → TextLine[] | numpy |
| Structure | فقرات/عناوين/فصول/وسم | TextLine[] → Document | arabic, models, cv2 |
| EPUB | تسلسل RTL | Document → .epub | ebooklib, arabic |
| Reporting | تقرير مراجعة | → html/json | html stdlib |

*Evidence:* تقسيم الملفات في `src/epubconv/` واستيرادات `pipeline.py:18-22`.

---

## 15) ENTRY POINTS

- **Main Entry:** `cli.py:30 main()` عبر `__main__.py:4` أو script `epubconv` (`pyproject.toml:23`).
- **Routes/APIs:** لا شيء (CLI فقط — قرار مستخدم صريح).
- **Events/Jobs/Scheduler/Background:** لا أحد؛ سوى Thread سجل (`logging_setup.py:40-43`) و`multiprocessing.Pool` عند `--workers>1`.
- **خيارات CLI (كلها في الكود):** `--input/-i, --output/-o, --dpi, --min-conf, --use-gpu, --lang, --debug-dir, --workers, --cache-dir, --keep-diacritics, --log-level, --version` (`cli.py:15-26`).

---

## 16) CONFIGURATION MAP

- **Config**: لا ملفات إعداد خارج `pyproject.toml`.
- **Env vars**: `OMP_NUM_THREADS`, `MKL_NUM_THREADS`, `OPENBLAS_NUM_THREADS` (ضبط threads — `pipeline.py:34-35`). لا غيرها.
- **Secrets**: لا أسرار/مفاتيح/توكنات (CLI محلي، لا شبكة). *(High — لا دليل)*
- **Feature Flags**: لا flags صريحة؛ قيم افتراضي للـ CLI فقط.
- **ثوابت**: `MAX_SIDE=2000` (`preprocess.py:16`), `_LANG_CODES` (`ocr.py:17`), `min_conf=0.6` (`cli.py:18`), `threads=2` (`pipeline.py:29,49`).

---

## 17) OBSERVABILITY REVIEW

- **Logging**: قوي ومعماري (QueueHandler/QueueListener). المستويات DEBUG..ERROR فقط (`logging_setup.py:14`). لا تسجيل لنص الوثيقة (خصوصية). — *Evidence: `logging_setup.py:1-44`, `PROJECT_MAP.md:119-124`*
- **Metrics/Monitoring/Tracing/Alerting**: **لا وجود** (لا نظام جمع/ثغرات). غير مطلوب للمدى المحلي، لكن لا ترقيم خارج السجل/الطباعة.
- **Health checks**: `validate_epub` (بنية خفيفة) (`epub_builder.py:138-163`). لا مفهوم Running-health.
- **منبهات/تتبع**: لا شيء (لا دليل).

---

## 18) SECURITY FINDINGS

**الملف التعريفي:** CLI محلي بلا شبكة/خادم/قاعدة/مستخدمين. لذا معظم عناصر القائمة العامة غير قابلة للتطبيق (لا JWT/Sessions/RBAC/CSRF/SSRF/XXE/RCE...). — *دليل: لا استيراد شبكة/HTTP، لا خادم، CLI فقط.*

| البند | النتيجة | الدليل | الثقة |
|---|---|---|---|
| Injection | لا إدخالات SQL/شل؛ لا `eval`/`exec`؛ لا `subprocess` | بحث الكود (لا نتائج) | High |
| XSS | HTML report يهرب عبر `html.escape`/`h()` | `pipeline.py:220-235` | High |
| Path Traversal | CLI محلي، لا مدخل خارجي | — | Medium |
| File Upload | لا رفع | — | High |
| Rate Limiting | N/A | — | — |
| Sensitive Logs | لا تُسجَّل نصوص الوثيقة (قرار صريح) | `PROJECT_MAP.md:124` | High |
| **Export crops** | `_save_crop` يكتب مناطق من الصفحة إلى `--debug-dir` بلا تشفير (محتوى قد يكون حساساً) | `structure.py:130-140` | High (سلوك مقصود—اعتبار) |
| تبعيات مستغلة/مهجورة | **غير محققة آلياً** (لا أداة) | — | Low → UNKNOWNS |
| GPU flag | لا أثر على بناء CPU المثبّت | `ocr.py:37-43` | High |

**خلاصة:** سليم للمدى المحلي المغلق. الاعتبارات الفعلية: (أ) crops قد تحوي محتوى حساساً، (ب) نقص فحص أمان التبعيات آلياً، (ج) نطاقات `>=` فضفاضة تحد من إعادة الإنتاج القابلة للتكرار.

---

## 19) PERFORMANCE FINDINGS

- **قِبلة الذاكرة (أهم أثر):** كل الصفحات في `pages_pil` ثم `processed` قبل OCR — `pipeline.py:167-178`. لا streaming/batch. *(High confidence)*
- **preprocess تسلسلي:** حلقة `for` (`pipeline.py:168-174`)؛ الموازاة لاحقاً في OCR فقط. السجل يظهر زمن preprocess ممتداً (دقائق لـ675 صفحة — `epubconv.log:2280-2415`). *(High)*
- **ocr متوازي عند الحاجة** + كاش يتجاوز إعادة OCR + توليد npy كسول يحد القرص (نقاط إيجابية).
- **دوال pure سريعة** في `arabic.py` (regex).
- **لا مؤشرات أداء آلية**؛ يقاس يدوياً عبر السجل (مثال: demo 359s، رواية ~40s/صفحة server_det — `PROJECT_MAP.md:36,54`).

**نقاط الاختناق العملية:** الذاكرة (تسلسل كامل)، نضج worker/spawn على صفحات بطيئة، وقرص ممتلئ.

---

## 20) SCALABILITY FINDINGS

- عمودي: موازاة OCR بحد مرصود workers=2 موثوق على هذه الآلة؛ workers=4 غير مستقر (`PROJECT_MAP.md:50`). لا موازاة عبر آلات.
- أفقي/خارجي: غير موجّه (CLI محلي).
- عديم الحالة: نعم على مستوى تشغيل؛ استثناء `_worker_engine` حالة per-process في العمال (`pipeline.py:26`) — مقصودة.
- Concurrency: عبر عمليات (spawn) لا خيوط؛ كاتب السجل thread واحد آمن. لا قاسم مشترك خيطي.
- Queue: لا queue خارجية؛ فقط queue سجل (maxsize=1000، drop+WARNING عند الامتلاء — `logging_setup.py:28`).

---

## 21) RESILIENCE FINDINGS

- **Retry/Timeout/Circuit-breaker**: **لا وجود**؛ فشل `engine.run` يرفع ويعطّل العملية (`ocr.py:85`, `cli.py:55-62`).
- **Graceful shutdown**: `mp.Pool` context manager + `finally` (`pipeline.py:102-112`)؛ `finally: listener.stop()` (`cli.py:63-64`).
- **Idempotency/استئناف**: قوي عبر `--cache-dir` (مثبت باختبار). لكن الكاش مفتاحه index فقط (→ UNKNOWNS).
- **Backup/Restore/DR**: لا وجود (غير منطقي للمدى CLI).
- **فشل صفحة واحدة:** لا عزل؛ يوقف الكل (مخاطرة عملية مع تشغيل 675 صفحة بساعات).

---

## 22) MAINTAINABILITY METRICS (تقديرية)

- حجم الملفات: الكل < 210 سطراً؛ أكبر `pipeline.py` (204). لا فئات/دوال عملاقة نسبياً.
- Duplication: `normalize_word` مكرر في `arabic.py:33` و`epub_builder.py:54` (أثر DRY).
- Coupling: منخفض (مراحل مستقلة عبر models). Cohesion: عالٍ داخل كل ملف.
- Cyclomatic: منخفض عموماً؛ `_layout_page` أعقد (إغلاق `flush`).
- Fan-out: `pipeline.py` عالٍ (منسّق) — مقصود.

---

## 23) ARCHITECTURAL SMELLS

- **Anemic Domain Model (خفيف):** dataclasses بلا سلوك (`models.py`) — مقبول YAGNI لهذا المدى.
- **God Orchestrator (خفيف):** `pipeline.py` يجمع ingest+preprocess-loop+ocr-all+doc+epub+report — خطي وواضح.
- لا God Service/Blob/Feature Envy/Tight Coupling/دوائر محسوسة.
- **Primitive Obsession (طفيف):** مرور `min_conf`/`strip_diacritics` كقيم منفصلة عبر دوال متعددة.

---

## 24) TECHNICAL DEBT

- **لا `README.md`** رغم الإشارة إليه في `PROJECT_MAP.md:95` → فجوة/تعارض.
- **تبعية غير معلنة** `opencv-contrib-python` (§13).
- **اختبار غير-Paddle ناقص** لـ ingestion/preprocess/cli/logging.
- **تكرار منطق تحويل النص** (arabic vs epub_builder).
- **لا تحقق نطاق لـ `--min-conf` (0..1)** في CLI.
- **هيكلة معتمدة على عتبات** ملمّسة بملمس محدود؛ لم تُتحقق على ملمس حقيقي مرخّص (`PROJECT_MAP.md` PENDING).

---

## 25) DEAD CODE & DEAD FEATURES

- **`hash_id := _identifier(...)`**: walrus يُعيّن ولا يُستخدم — `epub_builder.py:79`. *(High)*
- **`_LEVELS`**: معرّف ولا يُستخدم — `logging_setup.py:14`. *(High)*
- **لا `# TODO`/`# FIXME`** في الكود (بحث: لا نتائج). لا ملامح ميتة.
- `--use-gpu` بلا أثر على بناء CPU (سلوك موثق، لا ميت).

---

## 26) CONTRADICTIONS

| # | التعارض | الدليل | الوضع |
|---|---|---|---|
| 1 | توثيق `PROJECT_MAP.md:95` يسرد `README.md` في الشجرة، لكن الملف **غير موجود** | `Test-Path README.md → False` | توثيق لا يطابق الحقيقة → الكود/الشجرة هي المرجع، والتوثيق ناقص |
| 2 | `pyproject.toml` لا يذكر `opencv-contrib-python` لكنه مثبّت | `pip list` | تبعية فعلية غير معلنة |
| 3 | عدد الاختبارات "18 passed" في `PROJECT_MAP.md:37` يشمل integration التي تُتخطى عند غياب paddle؛ الـ non-integration = 15 | تشغيل فعلي `15 passed, 3 deselected` | الرقم غير مستقر للجميع |
| 4 | `paddle.set_num_threads` وصف في `PROJECT_MAP.md:50` بأنه "غير موجود في 3.3" بينما `pipeline.py:39` يستدعيه داخل try/except | `pipeline.py:36-41` | الكود آمن (try/except)؛ تعارض سطحي غير ضار |

---

## 27) ROOT CAUSE ANALYSIS

**مشكلة أ: فشل التشغيلان السابقان للرواية (امتلاء قرص).**
- Problem: `conversion failed` ثم إعادة محاولة.
- Evidence: `epubconv.log:900` و`epubconv.log:1658` (`4062609 requested and 0 written`).
- Root Cause: القرص `C:` ممتلئ تقريباً (`PROJECT_MAP.md:55`); التصميم القديم كان يكتب 2.5GB npy دفعة واحدة.
- Impact: ضياع ساعات من المعالجة قبل تصميم الكاش الكسول.
- Probability: كانت مرتفعة؛ انخفضت بعد التصميم الكسول لكن القرص ما زال محدوداً.
- Severity: عالٍ (يمنع الإنجاز).
- Recommended Solution (استنتاجي لا تنفيذ): الالتزام بالملفات الكسولة + مراقبة المساحة الحرة قبل تشغيل طويل.
- Reason: يقلل احتمال إعادة الفشل دون تغيير معمارية.

**مشكلة ب: عدم استقرار موازاة workers=4.**
- Root cause: native paddle متذبذب مع 4 عمليات متزامنة (`PROJECT_MAP.md:50`).
- Recommended: الالتزام بـ workers=2 (موثوق) — حالة موثقة لا رمز.

**مشكلة ج: ذاكرة تسلسل كامل الكتاب.**
- Root Cause: `pipeline.py:167-178` يبني `processed` كاملاً في RAM قبل OCR.
- Impact: ذاكرة ترتفع مع حجم الكتاب.
- Probability: متوسط-مرتفع مع كتب كبيرة.
- Severity: متوسط.
- Recommended (استنتاجي): اعتماد نافذة بث/تدفق صفحات (لا يُكتب الآن — تحسين مقترح).

---

## 28) RISK MATRIX

| الخطر | Probability | Impact | Priority | Mitigation |
|---|---|---|---|---|
| فشل في منتصف تشغيل طويل (صفحة واحدة توقف الكل) | مرتفع | مرتفع | **Critical** | عزل فشل الصفحة + إعادة محاولة + `--cache-dir` |
| امتلاء القرص أثناء تشغيل طويل | مرتفع عملياً | مرتفع | **High** | مراقبة المساحة؛ ملفات كسولة؛ لا debug-dir للتشغيل الكبير |
| نقص البنية التحتية (لا CI/لا git/لا README) | مرتفع (صيانة) | متوسط | **High** | git + gitignore + README + CI بسيط |
| أمان التبعيات غير المفحوص | متوسط | متوسط | **Medium** | pin صريحة + فحص تبعيات دوري |
| انخفاض دقة OCR/هيكلة عربي حقيقي | متوسط | متوسط | **Medium** | ملمس ذهبية مرخّصة |
| استقرار workers>2 | متوسط | متوسط | **Low-Med** | workers=2 الافتراضي |
| تسرب محتوى عبر crops | منخفض-متوسط | متوسط | **Low** | توثيق/تحكم في `--debug-dir` |

---

## 29) PRIORITIZED IMPROVEMENT ROADMAP

> تحسينات مقترحة قابلة للقياس — **لا يُنفَّذ أي منها قبل اعتماد التقرير** (GOLDEN RULE).

**Critical**
1. عزل فشل الصفحة + إعادة محاولة داخلية + بقاء العملية (مع ملف `ocr_page_X.json`) — يقلل ضياع ساعات.
2. (عملية) مراقبة المساحة الحرة قبل التشغيل الطويل وإعلام صريح.

**High**
3. تهيئة git + `.gitignore` + إنشاء `README.md` (إزالة تعارض §26 #1).
4. اختبارات غير-Paddle لـ `ingestion`/`preprocess`/`cli`/`logging_setup`.
5. مسح/تصريح التبعيات (`opencv-contrib-python`) وتضييق نطاقات الإصدار (إعادة إنتاج).

**Medium**
6. Batch/streaming فوق الصفحات (تسريح ذاكرة `processed` كاملة) — يقلل ذروة RAM.
7. مزامنة منطق تحويل النص (DRY بين `arabic.py` و`epub_builder.py`).
8. إزالة الكود الميت (`hash_id` walrus، `_LEVELS`).
9. تحقق نطاق `--min-conf` (0..1) في CLI.
10. فحص أمان التبعيات آلياً (pin + audit).

**Low**
11. توثيق `--use-gpu` كسلوك CPU-فقط حالياً في help.
12. ملخص أداء بسيط في التقرير (صفحات/ثانية) دون نظام معقد.

---

## 30) UNKNOWNS

| المعلومة | لماذا لا يمكن استنتاجها | المطلوب للتحقق |
|---|---|---|
| ثغرات في تبعيات الطرف الثالث | لا أداة فحص/شبكة | تشغيل `pip-audit`/مشابه في env |
| استقرار workers=4 على أجهزة أخرى | تجربة على هذه الآلة فقط | تجربة على أجهزة/أحجام مختلفة |
| تفصّل `use_doc_orientation_classify` في هذا البناء | لم ينجح فحص signature أثناء المراجعة | فحص signature الفعلي لبناء paddle مثبّت |
| دقة الهيكلة على نصوص حقيقية مرخّصة | لا ملمس ذهبية مرخّصة بعد | جمع 10+ مستندات ذهبية عربية |
| أثر الكاش index-only عند تغيير dpi/المصدر بين التشغيلات | التصميم لا يخزن hash المضمون | مراجعة إعادة استخدام الكاش عبر التشغيلات |
| اكتمال تشغيل الرواية الحالية (لا `out/2409.epub`) | العملية قيد التشغيل وقت المراجعة | انتظار اكتمالها وفحص المخرجات |
| استخدام `opencv-contrib-python` (مباشر/غير مباشر) | لا دليل استخدام في الكود | تتبع استيراد/إزالة تجريبية آمنة |

---

## 31) ASSUMPTIONS

| الافتراض | السبب | الثقة | التحقق |
|---|---|---|---|
| `cv2` في preprocess = حزمة `opencv-python` المعلنة | الاسم التقليدي | High | `cv2.__version__` |
| الأوزان/عتبة التسجيل تقديرية فقط | لا مقياس آلي | Medium | إعادة تسجيل بعد أي تحديث |
| لا أسرار/شبكة محتملة | CLI محلي، لا استيراد شبكة/تكوين | High | فحص الاستيراد |
| الكاش `ocr_page_*.json` مخصص للاستمرار بين التشغيلات | يوجد اختبار إعادة تشغيل صريح | High | `test_full_cli_parallel_with_resume` |
| الرقم "18 passed" في PROJECT_MAP يشمل integration أحياناً | non-integration الفعلي = 15 | Medium | مع paddle فكلها 18 |

---

## 32) MILESTONES (أهداف قابلة للتحقق — للاعتماد لاحقاً)

> لا تُنفَّذ الآن؛ تُعتمَد بعد مراجعة التقرير. كل هدف قابل للقياس.

- **M-A (بنية تحتية):** git + `.gitignore` + `README.md`; `Test-Path README.md == True` و`git status` نظيف.
- **M-B (اختبار غير-Paddle):** +4 اختبارات لـ ingestion/preprocess/cli/logging; الهدف: `pytest -m 'not integration'` ≥ 19 passed.
- **M-C (عزل فشل الصفحة):** صفحة فاشلة لا تلغي التشغيل + ملف `ocr_page_X.json`/وسم; الهدف: اختبار صفحة فاشلة يؤكد اكتمال الباقي وخرج 0.
- **M-D (ذاكرة/Stream):** تقليل ذروة RAM لـ675 صفحة (مقايسة memory قبل/بعد) — حدّ لكل دفعة قابل للقياس.
- **M-E (تبعيات):** إزالة/توثيق `opencv-contrib-python` + تحديث `pyproject.toml`; الهدف: `pip check` نظيف واتساق `pip list` مع المعلن.

---

## 33) FINAL NOTE (STOP)

**تم الانتهاء من المراجعة وإنشاء/تحديث الوثائق فقط (PROJECT_REPORT.md + PROJECT_MAP.md).**
لم يُكتب أي كود، ولم يُجرَ أي تعديل على المصدر، ولم تُنفَّذ أي بنود التحسين.
**التوقف التام بانتظار مراجعة المستخدم واعتماد التقرير صراحةً قبل أي خطوة تنفيذ.**

— نهاية المراجعة (PASS 1→8) —
