"""Arabic user-facing strings for the GUI (i18n separation point)."""

APP_TITLE = "epubconv — تحويل PDF إلى EPUB عربي"
WINDOW_SIZE = "780x560"

L_INPUT = "الملف المصدر (PDF / صورة):"
L_INPUT_BROWSE = "استعراض…"
L_OUTPUT = "ملف الناتج (EPUB):"
L_OUTPUT_BROWSE = "استعراض…"
L_TITLE = "عنوان الكتاب:"
L_AUTHOR = "اسم المؤلف:"
L_MIN_CONF = "حدّ الثقة (اقل — كلمات أُعرَّب/أُعلَّم):"
L_WORKERS = "عمليات المعالجة:"
L_KEEP_DIACRITICS = "إبقاء الحركات (تشكيل)"
L_USE_CACHE = "حفظ كاش OCR (استئناف عند إعادة التحويل)"
L_PROGRESS_LABEL = "التقدم:"
L_RUN = "تحويل"
L_CANCEL = "إيقاف"
L_OPEN_EPUB = "فتح EPUB"
L_OPEN_REPORT = "فتح تقرير المراجعة"
L_LOG = "سجل التشغيل:"
L_PROGRESS = "التقدم:"

MSG_SELECT_INPUT = "يرجى اختيار ملف مصدر."
MSG_SELECT_OUTPUT = "يرجى تحديد مسار ملف الناتج (.epub)."
MSG_STARTING = "جارٍ التحويل — قد يستغرق وقتاً حسب عدد الصفحات."
MSG_DONE = "اكتمل التحويل بنجاح:"
MSG_ERROR = "حدث خطأ: {error}"
MSG_BUSY = "عملية قيد التشغيل — انتظر أو أوقف."
MSG_CACHE_DIR = "كاش OCR: {path}"

FILTER_FILES = [
    ("PDF أو صور", "*.pdf *.jpg *.jpeg *.png *.bmp *.tif *.tiff"),
    ("PDF", "*.pdf"),
    ("الصور", "*.jpg *.jpeg *.png *.bmp *.tiff"),
    ("كل الملفات", "*.*"),
]