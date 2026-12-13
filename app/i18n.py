"""UI strings, English -> Arabic. Machine-translated with DeepL on 13 Dec 2026.
NEEDS REVIEW by a native Arabic-speaking banker before any demo.
Taxonomy question options stay in English (they are matching values).
"""
AR = {
    "Screen a loan request": "تحقق من مطابقة القرض مع التصنيف",
    "Guided activities: step-by-step questions with impact estimate.": "الأنشطة الموجهة: أسئلة تفصيلية خطوة بخطوة مصحوبة بتقدير الأثر.",
    "All other JNGT activities": "جميع أنشطة JNGT الأخرى",
    "Catalogue tier: the officer checks the quoted taxonomy criteria and records the outcome. Draft until verified.": "مستوى الكتالوج: يقوم الموظف بالتحقق من معايير التصنيف المذكورة وتسجيل النتيجة. مسودة حتى يتم التحقق منها.",
    "Recent screenings": "التحققات الأخيرة المتعلقة بالقروض",
    "Demo build. Taxonomy rules are draft until verified against the JNGT PDF. Not for credit decisions.": "نسخة تجريبية. قواعد التصنيف ما زالت في صيغة مسودة إلى أن يتم التحقق من مطابقتها لملف PDF الخاص بـ JNGT. لا تستخدم في اتخاذ قرارات الائتمان.",
    "Template 3": "القالب 3",
    "Rules": "القواعد",
    "Loan": "قرض",
    "Loan reference": "مرجع القرض",
    "Borrower name": "اسم المقترض",
    "Borrower type": "نوع المقترض",
    "Amount (JD)": "المبلغ (دينار أردني)",
    "Date granted": "تاريخ المنح",
    "CBJ sector and section": "البنك المركزي الأردني: القطاعات والقطاعات الفرعية",
    "Select…": "اختر…",
    "Taxonomy questions": "أسئلة حول التصنيف",
    "optional": "اختياري",
    "Yes": "نعم",
    "No": "لا",
    "Screen": "تحقق من مطابقة القرض مع التصنيف",
    "Why": "لماذا",
    "Criterion": "المعيار",
    "Source": "المصدر",
    "Documents to collect": "المستندات المطلوب تقديمها",
    "Impact estimate": "تقدير الأثر",
    "Screen another": "التحقق من قرض آخر",
    "Green (aligned)": "أخضر (متوافق مع التصنيف)",
    "Amber (transitional)": "اللون الكهرماني (مرحلة انتقالية)",
    "Red (not aligned)": "أحمر (لا يتوافق مع التصنيف)",
    "Insufficient information": "معلومات غير كافية",
    "Result uses draft rules. Verify before relying on it.": "تستخدم النتيجة قواعد أولية. يرجى التحقق منها قبل الاعتماد عليها.",
    "Taxonomy criteria (JNGT text)": "معايير التصنيف (نص JNGT)",
    "CBJ Template 3: Green Finance Report": "البنك المركزي الأردني - النموذج 3: تقرير التمويل الأخضر",
    "Period end": "نهاية الفترة",
    "Bank name": "اسم البنك",
    "Total credit facilities (JD)": "إجمالي التسهيلات الائتمانية (دينار أردني)",
    "Update": "تحديث",
    "Download CBJ Annex 2": "تنزيل الملحق رقم 2 الصادر عن البنك المركزي الأردني",
    "Taxonomy-aligned green facilities: stock": "التسهيلات الائتمانية الخضراء المتوافقة مع التصنيف: الرصيد في نهاية الفترة",
    "Taxonomy-aligned green facilities: half-year flow": "التسهيلات الائتمانية الخضراء المتوافقة مع التصنيف: التغيرات خلال نصف السنة",
    "Thousand JD": "ألف دينار أردني",
    "% of facilities": "النسبة المئوية من إجمالي التسهيلات الائتمانية",
    "Rule library": "مكتبة القواعد",
    "sme": "الشركات الصغيرة والمتوسطة",
    "corporate": "شركة تجارية",
    "individual": "عميل فردي",
    "draft": "مسودة",
    "verified": "تم التحقق منه",
    "ECO interpretation": "تفسير ECO",
    "kWh/yr of grid electricity displaced (generated or saved).": "كيلوواط/ساعة سنويًا من كهرباء الشبكة التي تم استبدالها (سواء تم توليدها أو توفيرها).",
    "tCO2e/yr avoided": "كمية ثاني أكسيد الكربون المكافئ (tCO2e) التي تم تجنب انبعاثها سنويًّا",
    "No generation or saving estimate entered.": "لم يتم إدخال أي تقدير للإنتاج أو التوفير.",
    "Impact is a bank benefit, not a CBJ Template 3 field.": "يُعد «التأثير» ميزة للبنك، وليس حقلًا في نموذج البنك المركزي.",
    "Item": "العنصر",
}
VERDICT_EN = {"green": "Green (aligned)", "amber": "Amber (transitional)",
              "red": "Red (not aligned)", "insufficient_information": "Insufficient information"}


def make_t(lang: str):
    def t(s: str) -> str:
        return AR.get(s, s) if lang == "ar" else s
    return t
