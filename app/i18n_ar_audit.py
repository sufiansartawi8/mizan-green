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
        "تُصنف محطات الطاقة الشمسية الكهروضوئية التي تقل قدرتها عن 1 ميجاوات ضمن الفئة 4 في جداول عام 2020 (الجدول 4، البند 19): حيث تنطبق الشروط البيئية العامة ولا يلزم تقديم طلب (المادة 9). ولا تتضمن جداول عام 2024 بندًا للفئة 4 فيما يتعلق بمحطات الطاقة الشمسية الكهروضوئية؛ وفي حال انطباقها، فإنها تندرج ضمن الفئة 3 (الموافقة البيئية). يرجى الاستفسار من المُركِّب أو وزارة البيئة عن الفئة التي تنطبق في هذه الحالة.",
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
        "قم بتركيب قاطع تيار مستمر يمكن لرجال الإطفاء الوصول إليه. أما بالنسبة للمصفوفة المثبتة على الأرض، فقم أيضًا بإزالة النباتات المحيطة بها.",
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
    "The 2024 consolidated tables list no Category 4 line for solar PV. Read that way, a system below 1 MW would be Category 3 (environmental approval). Ishara applies the 1 MW rule above; the Ministry of Environment has the final word.":
        "لا تتضمن الجداول الموحدة لعام 2024 أي بند من الفئة 4 خاص بالطاقة الشمسية الكهروضوئية. وبناءً على ذلك، فإن أي نظام تقل قدرته عن 1 ميجاوات سيُصنف ضمن الفئة 3 (الموافقة البيئية). وتطبق «إشارة» القاعدة المذكورة أعلاه المتعلقة بـ 1 ميجاوات؛ وتكون الكلمة الفصل لوزارة البيئة.",
})
PATTERNS.append((re.compile(r"^Estimate: ([\d.,]+) kWp x ([\d,]+) kWh per kWp a year \(Jordan average\)$"),
                 "التقدير: {0} كيلوواط ذروة × {1} كيلوواط ساعة لكل كيلوواط ذروة سنويًا (المتوسط في الأردن)"))
