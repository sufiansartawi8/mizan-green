"""Arabic added by the 21 Dec 2026 audit. Kept apart from i18n_ar.py so parallel branches do not clash.
DeepL drafts aligned to the app's terms; a native Arabic reader still checks them."""
import re

from .i18n_ar import AR, PATTERNS

# 21 Dec 2026 audit: strings that showed in English on the Arabic report and pages. DeepL, needs a native reader.
AR.update({
    "Bakery rooftop solar": "ألواح شمسية على سطح مخبز",
    "Personal car loan, BEV (second request)": "قرض سيارة شخصية، سيارة كهربائية بالكامل (طلب ثانٍ)",
    "Solar panels or solar water heater": "الألواح الشمسية أو سخان المياه بالطاقة الشمسية",
    "Supplier, contractor or certifier": "المورد أو المقاول أو جهة إصدار الشهادات",
    "Category 4: conditions only, no application": "الفئة 4: الشروط فقط، دون تقديم طلب",
    "Solar PV below 1 MW is Category 4 in the 2020 tables (Table 4, item 19): the general environmental conditions apply and no application is made (Art.9). The 2024 tables list no Category 4 line for PV; if they apply, it is Category 3 (environmental approval). Ask the installer or the Ministry of Environment which one applies.":
        "تُصنف محطات الطاقة الشمسية الكهروضوئية التي تقل قدرتها عن 1 ميغاواط ضمن الفئة 4 في جداول عام 2020 (الجدول 4، البند 19): حيث تنطبق الشروط البيئية العامة ولا يلزم تقديم طلب (المادة 9). ولا تتضمن جداول عام 2024 بندًا للفئة 4 فيما يتعلق بمحطات الطاقة الشمسية الكهروضوئية؛ وفي حال انطباقها، فإنها تندرج ضمن الفئة 3 (الموافقة البيئية). يرجى الاستفسار من المُركِّب أو وزارة البيئة عن الفئة التي تنطبق في هذه الحالة.",
    "The borrower applies; the supplier usually prepares the file": "يقدم المقترض الطلب؛ وعادةً ما يقوم المورد بإعداد الملف",
    "On file from supplier: bank to check against the record": "المستندات الموجودة لدى المورد: على البنك مطابقتها مع السجلات",
    "A car, van or motorbike": "سيارة أو شاحنة صغيرة أو دراجة نارية",
    "Individual": "فردي",
    "No site project": "لا يوجد مشروع موقع",
    "The regulation classifies facilities and projects on a site. A vehicle purchase is not one. No category line was found for it.":
        "تصنف اللائحة المنشآت والمشاريع الموجودة في الموقع. ولا يُعد شراء مركبة من بينها. ولم يتم العثور على بند تصنيفي خاص بها.",
    "Trucks or a freight fleet": "الشاحنات أو أسطول الشحن",
    "Renovating an existing building": "تجديد مبنى قائم",
    "Used vehicle: JNGT speaks of new electric vehicles only (p.101). Requiring further evidence before an alignment conclusion can be made (FAQ 3.8, p.9).":
        "السيارات المستعملة: تتناول JNGT السيارات الكهربائية الجديدة فقط (ص 101). ويلزم تقديم أدلة إضافية قبل التوصل إلى استنتاج بشأن التوافق (السؤال الشائع 3.8، ص 9).",
    "Not a solar-only system. Fossil backup is not part of this activity: split the loan and report only the solar share (official JNGT FAQs 3.6, p.8).":
        "ليس نظامًا يعتمد على الطاقة الشمسية حصريًّا. لا يشمل هذا النشاط استخدام الطاقة الأحفورية كاحتياطي: يجب تقسيم القرض والإبلاغ عن حصة الطاقة الشمسية فقط (الأسئلة الشائعة الرسمية لـ JNGT، السؤال 3.6، ص. 8).",
    "Rule text": "نص القاعدة",
    "Based on the answers given.": "بناءً على الإجابات المقدمة.",
    "criteria still need evidence": "معايير لا تزال بحاجة إلى أدلة",
    "Fit a DC isolator that firefighters can reach. For a ground-mounted array, also clear the vegetation around it.":
        "ركّب قاطع تيار مستمر يسهل وصول رجال الإطفاء إليه. وفي الأنظمة المثبّتة على الأرض، أزل النباتات المحيطة بها أيضًا.",
    "SME": "الشركات الصغيرة والمتوسطة",
    "Environmental category": "الفئة البيئية",
})
PATTERNS.extend([
    (re.compile(r"^(.+) rated (High|Medium)$"), "{0}: {1}"),
    (re.compile(r"^(.+) \((High|Medium)\)$"), "{0} ({1})"),
    (re.compile(r"^(.+), product record of (\d{4}-\d\d-\d\d)$"), lambda m, lk: f"{lk(m.group(1)) or m.group(1)}، {lk('product record of')} {m.group(2)}"),
    (re.compile(r"^Declared by (.+), (\d{4}-\d\d-\d\d)$"), lambda m, lk: f"{lk('Declaration signed')} · {m.group(1)}، {m.group(2)}"),
    (re.compile(r"^(.+): (before disbursement|on completion|before approval)$"), lambda m, lk: (f"{lk(m.group(1))}: {lk(m.group(2))}" if lk(m.group(1)) else None)),
    (re.compile(r"^Environmental category: (.+)$"), lambda m, lk: f"{lk('Environmental category')}: {lk(m.group(1)) or m.group(1)}"),
])

# 21 Dec 2026 (2): impact box and EIA footnote. DeepL, aligned to the app's terms (عرض السعر، كيلوواط ذروة، إشارة); native check needed.
AR.update({
    "Estimated impact a year": "التأثير المقدر سنويًّا",
    "Energy generated or saved": "الطاقة المولدة أو الموفرة",
    "From the quotation": "من عرض السعر",
    "Baseline use x the reduction on the energy assessment": "الاستخدام الأساسي × نسبة التخفيض وفقًا لتقييم الطاقة",
    "kWh per kWp on the quotation; Jordan average": "كيلوواط ساعة لكل كيلوواط ذروة في عرض السعر؛ المتوسط في الأردن",
    "Grid emissions avoided": "انبعاثات الشبكة التي تم تجنبها",
    "Estimate, not measured. Template (3) asks for no impact figures; this is for the bank's own and lenders' reporting.":
        "تقدير، وليس قياسًا. لا يطلب النموذج (3) أرقامًا تتعلق بالتأثير؛ فهذه الأرقام مخصصة للتقارير الداخلية للبنك وللمقرضين.",
    "Grid factor": "معامل الشبكة",
    "Check": "تحقق",
    "Not estimated. It needs the distance driven a year and the car's electricity use per km; neither is asked, and a Jordan average distance was Not found.":
        "لم يتم تقديرها. يتطلب الأمر معرفة المسافة المقطوعة سنويًّا واستهلاك السيارة للكهرباء لكل كيلومتر؛ ولم يُطلب أي منهما، كما لم يتم العثور على متوسط المسافة في الأردن.",
    "Not estimated. It needs the distance and load a year; neither is asked.": "لم يتم تقديرها. يتطلب الأمر معرفة المسافة والحمولة السنوية؛ ولم يُطلب أي منهما.",
    "Solar PV below 1 MW is Category 4 (Table 4, item 19): the general environmental conditions apply and no application is made (Art.9).":
        "تندرج محطات الطاقة الشمسية الكهروضوئية التي تقل قدرتها عن 1 ميغاواط ضمن الفئة 4 (الجدول 4، البند 19): تنطبق عليها الشروط البيئية العامة ولا يلزم تقديم طلب (المادة 9).",
    "The 2024 consolidated tables list no Category 4 line for solar PV. Read that way, a system below 1 MW would be Category 3 (environmental approval). This report applies the 1 MW rule above; the Ministry of Environment has the final word.":
        "لا تتضمن الجداول الموحدة لعام 2024 أي بند من الفئة 4 خاص بالطاقة الشمسية الكهروضوئية. وبناءً على ذلك، فإن أي نظام تقل قدرته عن 1 ميغاواط سيُصنف ضمن الفئة 3 (الموافقة البيئية). ويطبق هذا التقرير القاعدة المذكورة أعلاه المتعلقة بـ 1 ميغاواط؛ وتكون الكلمة الفصل لوزارة البيئة.",
})
PATTERNS.append((re.compile(r"^Estimate: ([\d.,]+) kWp x ([\d,]+) kWh per kWp a year \(Jordan average\)$"),
                 "التقدير: {0} كيلوواط ذروة × {1} كيلوواط ساعة لكل كيلوواط ذروة سنويًا (المتوسط في الأردن)"))

# ---- 21 Dec: Verdit compliance summary report (DeepL draft, corrected for banking terms; native check needed)
AR.update({
    "All criteria used here were checked against the taxonomy PDF.": "رُوجعت جميع المعايير المستخدمة هنا مقابل نص التصنيف (PDF).",
    "CBJ Template (3), direct green credit facilities": "النموذج (3) للبنك المركزي الأردني، التسهيلات الائتمانية الخضراء المباشرة",
    "CBJ reporting": "الإفصاح للبنك المركزي الأردني",
    "CBJ sector · location": "قطاع البنك المركزي · الموقع",
    "Check each Ready item in Annex D against the original and mark it Confirmed.": "طابِق كل بند «جاهز» في الملحق D مع الأصل، ثم ضع عليه علامة «مؤكد».",
    "Collect the missing items listed above.": "استكمل المستندات الناقصة المذكورة أعلاه.",
    "Demo build. A screening record, not a credit decision.": "نسخة تجريبية. سجل فحص، وليس قرارًا ائتمانيًا.",
    "Do not report this facility as green. The condition not met is shown above.": "لا تُفصح عن هذا التسهيل على أنه أخضر. الشرط غير المستوفى مبيّن أعلاه.",
    "Eligible = the activity is listed in the JNGT. Aligned = all three conditions are met.": "«مؤهل» = النشاط مدرج في التصنيف الأخضر الوطني. «متوافق» = الشروط الثلاثة مستوفاة جميعها.",
    "Estimated impact": "الأثر المقدَّر",
    "Example supplier. In the live service the supplier's file is attached here.": "مورّد مثال. في الخدمة الفعلية يُرفق ملف المورّد هنا.",
    "Facility amount": "مبلغ التسهيل",
    "Governorate level, not the site": "على مستوى المحافظة، لا الموقع",
    "Green Loan Compliance Summary": "ملخص امتثال القرض الأخضر",
    "Hold the minimum safeguards evidence listed in Annex C.": "احتفظ بأدلة الحد الأدنى من الضمانات الاجتماعية الواردة في الملحق C.",
    "JNGT reference": "المرجع في التصنيف",
    "Jordan National Green Taxonomy (JNGT) · CBJ Regulations No.(1)/2026": "التصنيف الأخضر الوطني الأردني (JNGT) · تعليمات البنك المركزي الأردني رقم (1)/2026",
    "Jordan National Green Taxonomy, January 2026, and its official FAQs": "التصنيف الأخضر الوطني الأردني، كانون الثاني 2026، وأسئلته الشائعة الرسمية",
    "Key Biodiversity Areas, UNESCO World Heritage, groundwater vulnerability (MWI and BGR, 2018). Reserve, antiquities and marine boundaries are not held yet.":
        "المناطق الرئيسية للتنوع الحيوي، ومواقع التراث العالمي لليونسكو، وهشاشة المياه الجوفية (وزارة المياه وBGR، 2018). حدود المحميات والمواقع الأثرية والمحمية البحرية غير متوفرة بعد.",
    "Map layers": "طبقات الخريطة", "Method and sources": "المنهجية والمصادر", "Needed": "مطلوب",
    "Next steps for the bank": "الخطوات التالية للبنك",
    "No significant harm found": "لم يُرصد ضرر جسيم",
    "Not reportable": "غير قابل للإفصاح", "Not reportable yet": "غير قابل للإفصاح بعد", "Reportable now": "قابل للإفصاح الآن",
    "Not required for individual borrowers": "غير مطلوب للمقترضين الأفراد",
    "Nothing. Every document is on file.": "لا شيء. جميع المستندات موجودة في الملف.",
    "Once all three conditions are confirmed, report the facility in CBJ Template (3).": "بعد تأكيد الشروط الثلاثة، أفصِح عن التسهيل في النموذج (3) للبنك المركزي الأردني.",
    "Prepared by Verdit from the borrower's declaration and the supplier's records. The bank verifies the evidence and owns the classification. This is not a credit assessment.":
        "أعدّته فيرديت استنادًا إلى إقرار المقترض وسجلات المورّد. يتحقق البنك من الأدلة ويتحمّل مسؤولية التصنيف. هذا ليس تقييمًا ائتمانيًا.",
    "Protected and sensitive areas": "المناطق المحمية والحساسة", "Reason": "السبب", "Report language": "لغة التقرير",
    "Site": "الموقع", "Site screening": "فحص الموقع", "Taxonomy": "التصنيف", "Terms": "المصطلحات",
    "Tell the borrower which change would make it aligned, if any (Annex A).": "أبلغ المقترض بالتعديل الذي يجعله متوافقًا، إن وُجد (الملحق A).",
    "The three JNGT conditions": "شروط التصنيف الثلاثة", "What is missing": "المستندات الناقصة",
    "after the bank confirms the evidence": "بعد أن يؤكد البنك الأدلة",
    "estimate, see Annex E": "تقدير، انظر الملحق E", "grid factor": "معامل انبعاثات الشبكة", "kWh a year": "ك.و.س سنويًا",
    "no map pin, governorate only": "لا يوجد دبوس على الخريطة، المحافظة فقط",
    "tCO2e avoided a year": "طن مكافئ CO2 متجنَّب سنويًا",
    "the bank checks the labour law evidence in Annex C": "يتحقق البنك من أدلة قانون العمل في الملحق C",
    "labour law evidence listed in Annex C": "أدلة قانون العمل واردة في الملحق C",
    "Rule status": "حالة القواعد", "Climate hazards": "المخاطر المناخية",
    "Draft: some criteria have not yet been verified against the taxonomy PDF.": "مسودة: بعض المعايير لم تُراجع بعد مقابل نص التصنيف.",
    "No documents are needed for this result.": "لا حاجة لمستندات لهذه النتيجة.", "more in Annex D": "إضافية في الملحق D",
    "No DNSH criteria apply to this activity": "لا تنطبق معايير عدم الإضرار الجسيم (DNSH) على هذا النشاط",
    "The financed activity is not listed in the JNGT": "النشاط المموَّل غير مدرج في التصنيف الأخضر الوطني",
    "Report the aligned amount in CBJ Template (3) at the next half-yearly return.": "أفصِح عن المبلغ المتوافق في النموذج (3) للبنك المركزي الأردني في الإفصاح نصف السنوي القادم.",
    "Keep this report and Annex D on the credit file.": "احتفظ بهذا التقرير والملحق D في الملف الائتماني.",
    "Make the measures in Annex B conditions of the facility.": "اجعل التدابير الواردة في الملحق B شروطًا للتسهيل.",
    "Not in or near a Key Biodiversity Area or a World Heritage site; groundwater not mapped as highly vulnerable.":
        "ليس داخل أو قرب منطقة رئيسية للتنوع الحيوي أو موقع تراث عالمي؛ والمياه الجوفية غير مصنفة شديدة الهشاشة.",
})
PATTERNS[:0] = [
    (re.compile(r"^(.+); (\d+) awaiting documents$"), lambda m, lk: f"{lk(m.group(1)) or m.group(1)}؛ {m.group(2)} بانتظار المستندات"),
    (re.compile(r"^(\d+) of (\d+) technical screening criteria met$"), "استُوفي {0} من {1} من معايير الفحص الفني"),
    (re.compile(r"^(\d+) location findings?, (\d+) mitigation measures? to apply$"), "ملاحظات على الموقع: {0}، تدابير تخفيف مطلوبة: {1}"),
    (re.compile(r"^(\d+) location findings?$"), "ملاحظات على الموقع: {0}"),
    (re.compile(r"^(\d+) mitigation measures? to apply$"), "تدابير تخفيف مطلوبة: {0}"),
    (re.compile(r"^(\d+) employees, (.+)$"), lambda m, lk: f"{m.group(1)} {'موظفين' if 3 <= int(m.group(1)) <= 10 else 'موظفًا'}، {lk(m.group(2)) or m.group(2)}"),
]

# 22 Dec 2026: Verdit home and report page 1. Written as a translator would, in Jordanian banking register; a native reader still checks.
AR.update({
    "Verdit": "فيرديت",
    "The borrower, nothing to file": "المقترض، ولا يلزم تقديم أي طلب",
    "Air conditioning, lighting, motors": "تكييف وإنارة ومحركات",
    "For businesses": "للشركات",
    "Signed by you in the application": "وقّعتَه ضمن طلبك",
    "One check. Three answers. One report.": "فحص واحد. ثلاث إجابات. تقرير واحد.",
    "Borrowers": "المقترضون",
    "Built on": "يستند إلى",
    "Jordan National Green Taxonomy, January 2026": "التصنيف الأخضر الوطني الأردني، كانون الثاني 2026",
    "CBJ Regulations No.(1)/2026, Annex 2, Template (3)": "تعليمات البنك المركزي الأردني رقم (1)/2026، الملحق 2، النموذج (3)",
    "JNGT official FAQs": "الأسئلة الشائعة الرسمية للتصنيف",
    "What you can finance": "ما الذي يمكنك تمويله",
    "Four loan types today. More JNGT activities follow.": "أربعة أنواع من القروض حاليًا، وستُضاف أنشطة أخرى من التصنيف.",
    "One file, three sides": "ملف واحد وثلاثة أطراف",
    "Check your project and send one ready file to your bank.": "تحقّق من مشروعك وأرسل ملفًا جاهزًا إلى بنكك.",
    "Register your products once. Your customers' technical answers are filled in for them.": "سجّل منتجاتك مرة واحدة، فتُعبّأ الإجابات الفنية لعملائك تلقائيًا.",
    "Receive screened loans, verify the evidence and fill the CBJ green finance report.": "استلم القروض بعد فحصها، وتحقّق من المستندات، وعبّئ تقرير التمويل الأخضر للبنك المركزي.",
    "Open the bank desk": "افتح شاشة البنك",
    "Criteria met": "المعايير المستوفاة",
    "Documents on file": "المستندات في الملف",
    "Mitigation measures": "تدابير التخفيف",
    "of": "من",
    "tCO2e a year": "طن مكافئ CO2 سنويًا",
    "Not estimated": "غير مقدَّر",
    "Not aligned": "غير متوافق",
    "Transition": "انتقالي",
    "Aligned": "متوافق",
    "CBJ sector": "القطاع حسب البنك المركزي",
    "Location": "الموقع",
    "No document changes this result.": "لا يغيّر أي مستند هذه النتيجة.",
    "Prepared by": "إعداد",
    "Evidence verified by the loan officer": "تحقُّق موظف الائتمان من المستندات",
    "Second sign-off": "الاعتماد الثاني",
    "Done": "تم",
    "Not yet": "لم يتم بعد",
    "Basis": "الأساس",
    "January 2026": "كانون الثاني 2026",
    "Clause by clause references are in Annexes A to C and G.": "المراجع التفصيلية لكل بند واردة في الملاحق A إلى C والملحق G.",
})

# 22 Dec 2026: a map finding with a measure due before approval keeps DNSH pending. Claude draft, needs a native reader.
AR.update({
    "Site assessment due before approval (Annex B)": "تقييم الموقع مطلوب قبل الموافقة (الملحق B)",
    "Do not approve before the site assessment is received.": "لا توافق على التسهيل قبل استلام تقييم الموقع.",
    "Ecological assessment of the site (Annex B)": "تقييم بيئي للموقع (الملحق B)",
    "Heritage authority reply or permit (Annex B)": "رد أو تصريح الجهة المختصة بالتراث (الملحق B)",
    "Before approval": "قبل الموافقة",
    "Nothing, advice only": "لا شيء، للإرشاد فقط",
    "The operator": "المشغّل",
    "Store no fuel or oil on site. If a battery is added later, place it on a sealed base with spill containment.": "لا تخزّن وقوداً أو زيوتاً في الموقع. وإذا أُضيفت بطارية لاحقاً فتوضع على قاعدة محكمة مع احتواء للتسرب.",
})

# 22 Dec 2026: bank desk service tiles, Green Report button, suppliers filter. Claude draft, needs a native reader.
AR.update({
    "Green Report": "التقرير الأخضر",
    "Compliance summary for the credit file": "ملخص الامتثال لملف الائتمان",
    "Review applications and confirm documents": "مراجعة الطلبات وتأكيد المستندات",
    "Template 3, filled from confirmed loans": "النموذج (3) معبأ من القروض المؤكدة",
    "Sort an existing loan book into five groups": "تصنيف محفظة قروض قائمة في خمس مجموعات",
    "Walk-in application": "طلب من الفرع",
    "Enter a customer who applied at the branch": "إدخال عميل تقدّم بطلبه في الفرع",
    "At a glance": "نظرة سريعة",
    "Loan type": "نوع القرض",
})

# 22 Dec 2026: supplier names are shown without "(example)"; keep their Arabic reachable under the plain key.
for _k, _v in list(AR.items()):
    if _k.endswith(" (example)"):
        AR.setdefault(_k[:-10], _v.replace(" (مثال)", ""))

# 22 Dec 2026: How it works page, Demo control, ticket "What is missing". Claude draft, needs a native reader.
AR.update({
    "Demo": "تجريبي",
    "Nothing is missing. Every document is confirmed.": "لا يوجد نقص. جميع المستندات مؤكدة.",
    "Received and ready for your check": "مستلمة وجاهزة لتحققك",
    "One application, three parties. Each does its part once.": "طلب واحد وثلاثة أطراف. كل طرف يقوم بدوره مرة واحدة.",
    "A person or a business asking for a green loan": "فرد أو شركة يطلب قرضاً أخضر",
    "A dealer, installer or equipment seller": "وكيل أو شركة تركيب أو بائع معدات",
    "The green lending desk and credit risk": "مكتب الإقراض الأخضر ومخاطر الائتمان",
    "Choose what you want to finance": "اختر ما تريد تمويله",
    "A car, solar panels, energy-saving equipment or delivery vehicles.": "سيارة أو ألواح شمسية أو معدات موفرة للطاقة أو مركبات توصيل.",
    "Get a quotation from a registered supplier": "احصل على عرض سعر من مورّد مسجّل",
    "Their product documents are already on file, so most technical questions are answered for you.": "مستندات منتجاته محفوظة لدينا، فتُجاب معظم الأسئلة الفنية عنك.",
    "Answer a few questions and mark the site on the map": "أجب عن أسئلة قليلة وحدّد الموقع على الخريطة",
    "About five minutes, in English or Arabic. No account needed.": "نحو خمس دقائق، بالعربية أو الإنجليزية. دون حاجة إلى حساب.",
    "Confirm once": "أكّد مرة واحدة",
    "You sign one declaration for everything you stated.": "توقّع إقراراً واحداً عن كل ما صرّحت به.",
    "Choose a bank and follow your request": "اختر بنكاً وتابع طلبك",
    "Track it with your phone number or reference.": "تابعه برقم هاتفك أو بالرقم المرجعي.",
    "Tell us who you are": "عرّفنا بنفسك",
    "A short form. We contact you within two working days.": "نموذج قصير. نتواصل معك خلال يومي عمل.",
    "Give your product documents once": "قدّم مستندات منتجاتك مرة واحدة",
    "Datasheets, certificates, warranties and take-back commitments.": "نشرات البيانات والشهادات والكفالات وتعهدات الاسترجاع.",
    "We keep them on file against your products": "نحفظها في الملف مقابل منتجاتك",
    "Listed only with your agreement.": "لا تُدرج إلا بموافقتك.",
    "Quote your customer as usual": "قدّم عرض السعر لعميلك كالمعتاد",
    "The customer uploads your quotation when they apply.": "يرفع العميل عرض سعرك عند تقديم الطلب.",
    "Nothing to submit per loan": "لا شيء تقدّمه عن كل قرض",
    "The bank receives the application with your documents already attached.": "يستلم البنك الطلب ومستنداتك مرفقة به.",
    "Applications arrive as tickets": "تصل الطلبات على شكل تذاكر",
    "From your borrower link, a branch walk-in or your loan system.": "من رابط المقترضين الخاص بكم، أو من الفرع، أو من نظام القروض لديكم.",
    "Each ticket carries a Green Report": "كل تذكرة معها تقرير أخضر",
    "The three JNGT conditions, what is missing and the next steps, on one page.": "شروط التصنيف الثلاثة، والنواقص، والخطوات التالية، في صفحة واحدة.",
    "Your officer checks each document": "يتحقق الموظف من كل مستند",
    "Against the original, then marks it Confirmed.": "مقابل الأصل، ثم يضع عليه علامة مؤكد.",
    "Confirmed loans fill CBJ Template 3": "القروض المؤكدة تعبئ النموذج (3) للبنك المركزي",
    "Download the return as a spreadsheet.": "نزّل الكشف كجدول بيانات.",
    "Pre-screen the existing loan book": "فحص أولي لمحفظة القروض القائمة",
    "Sort it into five groups to see what could already count.": "صنّفها في خمس مجموعات لمعرفة ما يمكن احتسابه.",
    "Who is responsible for what": "من المسؤول عن ماذا",
    "Verdit prepares the screening package from the borrower's declaration and the supplier's records. The bank verifies the evidence and owns the classification. Verdit certifies no one and makes no credit decision.": "تُعدّ فيرديت ملف الفحص من إقرار المقترض وسجلات المورّد. البنك يتحقق من الأدلة وهو صاحب قرار التصنيف. فيرديت لا تمنح شهادات ولا تتخذ قراراً ائتمانياً.",
    "Follow one example request through every step": "تابع طلباً تجريبياً خطوة بخطوة",
})

AR.update({"Site assessment due before approval": "تقييم الموقع مطلوب قبل الموافقة"})

AR.update({"More figures: by CBJ sector and by district": "أرقام إضافية: حسب قطاعات البنك المركزي وحسب اللواء"})


# 22 Dec 2026 (Suf: "the arabic report has some english in it"). Claude draft, needs a native reader.
# Supplier and product names come from the register; the Arabic is already held there.
def _register_names():
    import json
    from pathlib import Path
    data = json.loads((Path(__file__).parent / "data" / "suppliers.json").read_text(encoding="utf-8"))
    for s in data.get("suppliers", []):
        if s.get("name_ar"):
            AR.setdefault(s["name"], s["name_ar"])
            AR.setdefault(s["name"].replace(" (example)", ""), s["name_ar"].replace(" (مثال)", ""))
        for p in s.get("products", []):
            if p.get("name_ar"):
                AR.setdefault(p["name"], p["name_ar"])
    gov = json.loads((Path(__file__).parent / "data" / "governorates.json").read_text(encoding="utf-8"))
    for names in gov.get("governorates", {}).values():
        for n in names:
            if n.startswith("Qasabah ") and n.endswith(" (Capital Department)"):
                city = _CITY.get(n[8:-21])
                if city:
                    AR.setdefault(n, "قصبة " + city)


_CITY = {"Amman": "عمّان", "Irbid": "إربد", "Salt": "السلط", "Karak": "الكرك", "Ma'an": "معان", "Zarqa": "الزرقاء",
         "Mafraq": "المفرق", "Tafilah": "الطفيلة", "Madaba": "مادبا", "Jerash": "جرش", "Ajloun": "عجلون", "Aqaba": "العقبة"}
_register_names()

AR.update({
    # sub-districts (CBJ Annex 2, Template 2 rows 8-58)
    "Marka": "ماركا", "Al-Qwesmeh": "القويسمة", "University": "الجامعة", "Wadi As-sir": "وادي السير", "Sahab": "سحاب",
    "Al-Jizah": "الجيزة", "Muwaqqar": "الموقر", "Naour": "ناعور", "Ar-Ramtha": "الرمثا", "Kourah": "الكورة",
    "Bani Kinanah": "بني كنانة", "Aghwar Al-Shamaliyyeh": "الأغوار الشمالية", "Bani Obaid": "بني عبيد",
    "Al-Mazar Al-Shamali": "المزار الشمالي", "Taybeh": "الطيبة", "Wasatieh": "الوسطية",
    "Ash-Shunah Al-Janubiyah": "الشونة الجنوبية", "Deir Alla": "دير علا", "Ain Al-Basha": "عين الباشا",
    "Mahis and Fuheis": "ماحص والفحيص", "Al-Mazar Al-Janubi": "المزار الجنوبي", "Al-Qasr": "القصر",
    "Aghwar Al-Janubiyah": "الأغوار الجنوبية", "Aii": "عي", "Faqou'": "فقوع", "Qatraneh": "القطرانة", "Patra": "البتراء",
    "Shoubak": "الشوبك", "Husseiniya": "الحسينية", "Ar-Rusayfah": "الرصيفة", "Al-Hashimiyah": "الهاشمية",
    "Badiah Shamaliyah": "البادية الشمالية", "Badiah Shamaliyah Gharbiyah": "البادية الشمالية الغربية", "Rwaished": "الرويشد",
    "Busaira": "بصيرا", "Al-Hasa": "الحسا", "Dhiban": "ذيبان", "Kofranjah": "كفرنجة", "Al-Quwairah": "القويرة",
    # demo borrowers
    "Hadeel Carpentry": "منجرة هديل", "Al-Shifa Clinic": "عيادة الشفاء", "Al-Shifa Clinic (building retrofit)": "عيادة الشفاء (تأهيل مبنى)",
    "Rana S.": "رنا س.", "Rana S. (used electric car)": "رنا س. (سيارة كهربائية مستعملة)", "Lina K.": "لينا ك.", "Sami T.": "سامي ط.",
    "Wadi Karak Farm": "مزرعة وادي الكرك", "Wadi Karak Farm (ground-mounted solar)": "مزرعة وادي الكرك (طاقة شمسية أرضية)",
    "Zaytoon Bakery": "مخبز زيتون", "Zaytoon Bakery (rooftop solar)": "مخبز زيتون (طاقة شمسية على السطح)",
    "Al-Bashir Plastics": "البشير للبلاستيك", "Nashmi Deliveries": "نشمي للتوصيل", "Rawabi Food Industries": "روابي للصناعات الغذائية",
    # references that are not JNGT pages
    "CBJ Regulations No.(1)/2026, Art.11(a), 12; Annex 2, Template (3)": "تعليمات البنك المركزي الأردني رقم (1)/2026، المادتان 11(أ) و12؛ الملحق 2، النموذج (3)",
    "JNGT (Jan 2026) Glossary p.ix; JNGT FAQs 1.4, 1.6 (p.2), 3.3 (p.7); CBJ Regulations No.(1)/2026, Annex 2, Template (3).":
        "التصنيف الأخضر الوطني (يناير 2026)، المصطلحات ص ix؛ الأسئلة الشائعة للتصنيف 1.4 و1.6 (ص 2) و3.3 (ص 7)؛ تعليمات البنك المركزي الأردني رقم (1)/2026، الملحق 2، النموذج (3).",
    "Regulation No. 69 of 2020, Art.3, Art.4, Art.9, Art.25(a); Tables 1-4 (2020 text and 2024 consolidation; Arabic; draft reading)":
        "نظام رقم 69 لسنة 2020، المواد 3 و4 و9 و25(أ)؛ الجداول 1-4 (نص 2020 والنص الموحّد 2024؛ قراءة أولية)",
    "Labour Law No. 8 of 1996, Art.44(b) (to verify against the Arabic text)": "قانون العمل رقم 8 لسنة 1996، المادة 44(ب) (يُتحقق منها مقابل النص العربي)",
    "Labour Law No. 8 of 1996, Art.55 (to verify against the Arabic text)": "قانون العمل رقم 8 لسنة 1996، المادة 55 (يُتحقق منها مقابل النص العربي)",
    "ThinkHazard! (GFDRR, World Bank), classified hazard levels, CC BY": "ThinkHazard (البنك الدولي، GFDRR)، مستويات المخاطر المصنّفة، رخصة CC BY",
    "Groundwater vulnerability mapped as High within 5 km": "حساسية المياه الجوفية مصنّفة «عالية» ضمن 5 كم",
    # plain-language lines, report v5
    "In short": "باختصار",
    "The bank has checked the evidence. This loan can be reported as green in CBJ Template (3).": "تحقق البنك من الأدلة. يمكن الإفصاح عن هذا القرض كقرض أخضر في النموذج (3) للبنك المركزي.",
    "The taxonomy does not cover this activity, so the loan is not reported as green.": "هذا النشاط غير مشمول في التصنيف، لذلك لا يُفصح عن القرض كقرض أخضر.",
    "The loan does not meet the taxonomy criteria, so it is not reported as green. The table below shows which condition failed.": "القرض لا يستوفي معايير التصنيف، لذلك لا يُفصح عنه كقرض أخضر. يبيّن الجدول أدناه الشرط غير المستوفى.",
    "Based on the borrower's and supplier's statements. Reportable to the CBJ only after the bank checks the documents.": "نتيجة مبنية على إفادات المقترض والمورّد. لا يُفصح عنها للبنك المركزي إلا بعد تحقق البنك من المستندات.",
    "Does the financed item meet the technical criteria of the taxonomy? One row per criterion.": "هل يستوفي الأصل المموَّل المعايير الفنية للتصنيف؟ سطر لكل معيار.",
    "Could the project harm the environment? The criteria come first, then the site check and the measures to take.": "هل يمكن أن يضرّ المشروع بالبيئة؟ المعايير أولاً، ثم فحص الموقع والإجراءات المطلوبة.",
    "Does the borrower respect basic labour and social rules?": "هل يلتزم المقترض بالقواعد الأساسية للعمل والحماية الاجتماعية؟",
    "Every document behind this result: who gives it and whether it is on file.": "كل مستند تستند إليه هذه النتيجة: من يقدّمه وهل هو محفوظ في الملف.",
    "A rough estimate of the yearly benefit. The CBJ return does not ask for it.": "تقدير تقريبي للأثر السنوي. لا يطلبه نموذج البنك المركزي.",
    "Where the rules and the data in this report come from.": "مصدر القواعد والبيانات الواردة في هذا التقرير.",
})

PATTERNS.extend([
    (re.compile(r"^Inside a Key Biodiversity Area: (.+)$"), lambda m, lk: f"داخل منطقة تنوّع حيوي رئيسية: {lk(m.group(1)) or m.group(1)}"),
    (re.compile(r"^(.+), (\d{4}-\d\d-\d\d)$"), lambda m, lk: f"{lk(m.group(1)) or m.group(1)}، {m.group(2)}"),
    (re.compile(r"^DRAFT: Jordan First Biennial Transparency Report, p\.13.*$"), lambda m, lk: "أولي: تقرير الشفافية الأول لفترة السنتين (الأردن)، ص 13، نقلاً عن البلاغ الوطني الرابع (2023). نوع المعامل وسنته: غير موجود"),
    (re.compile(r"^Jordan average practical PV potential \(PVOUT\) 5\.32.*$"), lambda m, lk: "متوسط الإنتاج العملي للخلايا الشمسية في الأردن 5.32 ك.و.س لكل ك.و ذروة يومياً × 365 = 1,942. المصدر: Al-Salaymeh وآخرون، AIMS Energy 14(3)، 2026، ص 530"),
])
AR["Wadi Ibn Hammad - Haditha"] = "وادي ابن حماد - الحديثة"
AR.update({"tCO2e": "طن CO2e", "kWh": "ك.و.س", "kgCO2e per kWh": "كغ CO2e لكل ك.و.س"})

# 22 Dec 2026: bank sign-in page and dashboard find. Claude draft, needs a native reader.
AR.update({
    "Bank sign-in": "دخول البنوك", "Choose your bank and your name to open the green lending desk.": "اختر البنك واسمك لفتح مكتب الإقراض الأخضر.",
    "User": "المستخدم", "Open the dashboard": "فتح لوحة المتابعة", "Example data, no password. A live bank uses its own sign-in.": "بيانات تجريبية بدون كلمة مرور. البنك الفعلي يستخدم نظام الدخول الخاص به.",
    "Signed in as": "تم الدخول باسم", "Switch bank or user": "تغيير البنك أو المستخدم",
    "Find a borrower or a ticket number": "ابحث عن مقترض أو رقم طلب", "Find": "بحث",
})

# 22 Dec 2026: climate table in Annex B. Claude draft, needs a native reader; rooftop reasons need Ibrahim's review.
AR.update({
    "Answer": "الإجابة", "Hazard": "الخطر", "Level": "المستوى", "What it means for this loan": "ما يعنيه لهذا القرض", "Other measures": "إجراءات أخرى",
    "Rated for the whole governorate, not for the site. High means the hazard exists somewhere in the governorate. A map pin does not change this rating.": "التصنيف على مستوى المحافظة كاملة وليس الموقع. «مرتفع» يعني أن الخطر موجود في مكان ما من المحافظة. تحديد الموقع على الخريطة لا يغيّر هذا التصنيف.",
    "Not relevant to a rooftop: the array sits on an existing building, not on a slope.": "لا ينطبق على أنظمة الأسطح: الألواح مثبّتة على مبنى قائم وليس على منحدر.",
    "Not relevant to a rooftop: the system uses water only for occasional panel cleaning.": "لا ينطبق على أنظمة الأسطح: النظام يستخدم الماء فقط لتنظيف الألواح بين حين وآخر.",
    "Information only for a vehicle loan. No measure is asked.": "للعلم فقط في قروض المركبات. لا يُطلب أي إجراء.",
    "No measure is written yet for this loan type.": "لم تُكتب إجراءات لهذا النوع من القروض بعد.",
    "No measure is written for this hazard.": "لا يوجد إجراء مكتوب لهذا الخطر.",
})
AR.update({
    "The loan meets the transition (Amber) threshold, not the Green one. It is not reported as green in CBJ Template (3).": "القرض يستوفي عتبة النشاط الانتقالي (كهرماني) وليس الأخضر. لا يُفصح عنه كقرض أخضر في النموذج (3) للبنك المركزي.",
    "The result is not decided yet. It depends on the missing documents listed below.": "النتيجة غير محسومة بعد. تعتمد على المستندات الناقصة المذكورة أدناه.",
    "The bank checks the labour law evidence in Annex C": "يتحقق البنك من أدلة قانون العمل في الملحق C",
    "Labour law evidence listed in Annex C": "أدلة قانون العمل مدرجة في الملحق C",
})

# 22 Dec 2026: measures on the borrower's page. Claude draft, needs a native reader.
AR.update({
    "Measures for your project": "إجراءات مطلوبة لمشروعك",
    "Your site screening asks for these. Show this list to your supplier or installer, or do them yourself. The bank will ask for the item in the last column.": "هذه الإجراءات ناتجة عن فحص موقعك. اعرض القائمة على المورّد أو المركِّب، أو نفّذها بنفسك. سيطلب البنك المستند المذكور في العمود الأخير.",
    "Why": "السبب", "Open the full report": "افتح التقرير الكامل", "Print this page": "اطبع هذه الصفحة",
})

# 22 Dec 2026: slope at the pin and the electric car impact estimate. Claude draft, needs a native reader.
AR.update({
    "Ground slope at the pin": "ميل الأرض عند الموقع المحدد", "elevation": "الارتفاع", "m": "م",
    "Measured at the pin from open elevation data on a 30 m grid. It shows how steep the ground is, not whether it is stable.": "محسوب عند الموقع المحدد من بيانات ارتفاع مفتوحة بدقة 30 م. يبيّن شدة انحدار الأرض وليس مدى ثباتها.",
    "Distance driven": "المسافة المقطوعة", "km a year": "كم سنوياً", "Stated by the borrower": "بحسب إفادة المقترض", "CO2 avoided": "انبعاثات CO2 المتجنَّبة",
    "Compared with the average new car sold worldwide in 2022, run on petrol, at": "مقارنة بمتوسط السيارات الجديدة المباعة عالمياً في 2022، على أساس البنزين، عند", "g CO2 per km, less the grid electricity for charging at": "غ CO2 لكل كم، مطروحاً منه كهرباء الشبكة اللازمة للشحن عند",
    "kWh per 100 km": "ك.و.س لكل 100 كم",
    "Estimate, not measured. World average figures, draft: a Jordan average was Not found.": "تقدير وليس قياساً. أرقام متوسطات عالمية أولية: لم يُعثر على متوسط أردني.",
    "Not estimated. Enter the distance driven a year to get an estimate. A Jordan average distance was Not found.": "غير مقدَّر. أدخل المسافة المقطوعة سنوياً للحصول على تقدير. لم يُعثر على متوسط أردني للمسافة.",
})

# 22 Dec 2026: impact round 2. Claude draft, needs a native reader.
AR.update({
    "Petrol not bought": "بنزين لن يُشترى", "about": "نحو", "litres a year": "لتر سنوياً", "Charging instead uses": "الشحن يستهلك بدلاً من ذلك",
    "Multiply each by today's price to see the money saved.": "اضرب كل رقم بسعر اليوم لمعرفة المبلغ الموفَّر.",
    "tCO₂e a year, estimate on confirmed loans": "طن CO₂e سنوياً، تقدير للقروض المؤكدة",
    "Do not report this facility as green: it is a transition (Amber) activity.": "لا تُفصح عن هذا التسهيل كأخضر: هو نشاط انتقالي (كهرماني).",
    "Collect the missing items listed above if the bank records transition lending.": "استكمل المستندات الناقصة المذكورة أعلاه إذا كان البنك يسجّل التمويل الانتقالي.",
    "Tell the borrower which change would make it Green (Annex A).": "أبلغ المقترض بالتغيير الذي يجعله أخضر (الملحق A).",
})
PATTERNS.append((re.compile(r"^Estimate: ([\d.]+) kW less power x ([\d,]+) hours a year, as stated by the borrower$"),
                 lambda m, lk: f"تقدير: انخفاض القدرة {m.group(1)} ك.و × {m.group(2)} ساعة سنوياً، بحسب إفادة المقترض"))
AR["A quotation with model numbers. The supplier's documents are on file."] = "عرض سعر يتضمن أرقام الموديلات. مستندات المورّد محفوظة في الملف."
AR.update({"Result so far": "النتيجة حتى الآن", "Your bank confirms it.": "البنك هو من يؤكدها.", "Not green": "غير أخضر", "Not covered": "غير مشمول"})
AR.update({"Get your result": "احصل على نتيجتك", "Three answers: is it green, does it avoid harm, are labour rules respected.": "ثلاث إجابات: هل هو أخضر، هل يتجنب الضرر، وهل تُحترم قواعد العمل."})
AR["Energy-Saving Equipment Loan"] = "قرض المعدات الموفّرة للطاقة"
AR["Sami T. (hybrid car)"] = "سامي ط. (سيارة هجينة)"
# Reserve names (Claude draft from common Arabic usage; native reader to check against RSCN's own names)
AR.update({"Ajloun Forest Biosphere Reserve": "محمية غابات عجلون للمحيط الحيوي", "Azraq Wetland Reserve": "محمية الأزرق المائية",
           "Burqu Nature Reserve": "محمية برقع الطبيعية", "Dahek Nature Reserve": "محمية الضاحك الطبيعية",
           "Dana Biosphere Reserve": "محمية ضانا للمحيط الحيوي", "Dibeen Forest Reserve": "محمية غابات دبين",
           "Fifa Nature Reserve": "محمية فيفا الطبيعية", "Mujib Biosphere Reserve": "محمية الموجب للمحيط الحيوي",
           "Shaumari Wildlife Reserve": "محمية الشومري للأحياء البرية", "Yarmouk Forest Reserve": "محمية غابات اليرموك"})
