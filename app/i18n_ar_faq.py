"""Arabic for the public FAQ (/faq), 23 Dec 2026. DeepL draft corrected to the app's terms
(أخضر / كهرماني / غير أخضر, النموذج 3, التصنيف الأخضر الوطني الأردني). A native Arabic reader still checks it."""
from .i18n_ar import AR

AR.update({
    "Questions and answers": "أسئلة وأجوبة",
    "For banks": "للبنوك",
    "For borrowers": "للمقترضين",
    "Short answers on what Verdit does, what it does not do, and who decides.": "إجابات موجزة عمّا تفعله فيرديت، وما لا تفعله، ومن يتخذ القرار.",
    "See how it works": "اطّلع على طريقة العمل",
    "What does Verdit do?": "ماذا تفعل فيرديت؟",
    "It checks a green loan request against the Jordan National Green Taxonomy (JNGT) before the credit decision. One check gives three answers: the green technical criteria, do no significant harm (DNSH) and minimum safeguards. The bank receives one report, and at each half-year end Verdit fills CBJ Template 3 from the loans the bank has signed off.":
        "تفحص فيرديت طلب القرض الأخضر وفق التصنيف الأخضر الوطني الأردني (JNGT) قبل قرار الائتمان. فحص واحد يعطي ثلاث إجابات: المعايير الفنية الخضراء، وعدم الإضرار الجسيم (DNSH)، والحد الأدنى من الضمانات. يتسلّم البنك تقريرًا واحدًا، وفي نهاية كل نصف سنة تملأ فيرديت النموذج 3 للبنك المركزي الأردني من القروض التي اعتمدها البنك.",
    "Does Verdit decide whether a loan is green?": "هل تقرر فيرديت ما إذا كان القرض أخضر؟",
    "No. Verdit prepares the evidence and the classification; the bank verifies each document, decides and signs off. Verdit certifies no one.":
        "لا. تُعدّ فيرديت الأدلة والتصنيف، والبنك يتحقق من كل مستند ويقرر ويعتمد. فيرديت لا تمنح شهادة لأحد.",
    "How do you keep the rules accurate?": "كيف تحافظون على دقة القواعد؟",
    "Every rule carries the JNGT page it comes from and was checked against the official text by name and date. Where the JNGT sets no exact threshold, the rule is marked as Verdit's reading, separate from the JNGT text.":
        "تحمل كل قاعدة رقم الصفحة التي أُخذت منها في التصنيف، وقد رُوجعت مقابل النص الرسمي باسم المراجع وتاريخ المراجعة. وحيث لا يحدد التصنيف حدًّا دقيقًا، تُوسم القاعدة بأنها قراءة فيرديت، منفصلةً عن نص التصنيف.",
    "Is an Amber result counted as green?": "هل تُحتسب النتيجة الكهرمانية خضراء؟",
    "Never. Only Green counts in Template 3. Amber and loans still missing evidence are shown as such, in line with the JNGT FAQs.":
        "أبدًا. لا يُحتسب في النموذج 3 إلا الأخضر. وتظهر النتيجة الكهرمانية والقروض التي تنقصها أدلة كما هي، وفق الأسئلة الشائعة الرسمية للتصنيف.",
    "What happens when the taxonomy or the CBJ template changes?": "ماذا يحدث إذا تغيّر التصنيف أو نموذج البنك المركزي؟",
    "Rules are kept as versioned data. An update is applied without a software release, and past loans can be re-checked under the new version, with the old result kept on record.":
        "تُحفظ القواعد بيانات ذات إصدارات. يُطبَّق التحديث دون إصدار برمجي جديد، ويمكن إعادة فحص القروض السابقة وفق الإصدار الجديد مع حفظ النتيجة القديمة في السجل.",
    "Where is our data kept?": "أين تُحفظ بياناتنا؟",
    "For a pilot, on a hosted cloud in a region the bank approves, under a data processing agreement. In production, Verdit can run inside the bank's own network.":
        "في المرحلة التجريبية، على سحابة مستضافة في منطقة يوافق عليها البنك، بموجب اتفاقية لمعالجة البيانات. وفي التشغيل الفعلي، يمكن تشغيل فيرديت داخل شبكة البنك نفسه.",
    "Do we need to connect our core banking system?": "هل نحتاج إلى ربط النظام المصرفي الأساسي؟",
    "Not to start. A pilot runs on manual entry and file exports; an API and loan-system connection can follow in the bank's own IT schedule.":
        "ليس في البداية. تعمل المرحلة التجريبية بالإدخال اليدوي وتصدير الملفات، ويمكن أن يلي ذلك الربط عبر واجهة برمجية (API) ونظام القروض وفق جدول قسم تكنولوجيا المعلومات في البنك.",
    "What is the savings guide?": "ما هو دليل التوفير؟",
    "An estimate of what the financed project saves each year (energy, water, money) and how much of the monthly instalment it covers, shown as the borrower's figures. It is a guide for the bank, not a credit score, and it never changes the taxonomy result.":
        "تقدير لما يوفّره المشروع المموَّل سنويًّا (طاقة وماء ومال) ولنسبة القسط الشهري التي يغطيها، معروضًا كأرقام المقترض. هو دليل للبنك وليس تقييمًا ائتمانيًّا، ولا يغيّر نتيجة التصنيف أبدًا.",
    "How is Verdit different from the EIB Green Checker?": "ما الفرق بين فيرديت وأداة Green Checker من بنك الاستثمار الأوروبي؟",
    "The EIB Green Checker is a free self-check against EU and EIB criteria. Verdit checks against the Jordan taxonomy, holds the evidence for the bank and fills the CBJ return. The two can be used side by side.":
        "أداة Green Checker من بنك الاستثمار الأوروبي فحص ذاتي مجاني وفق معايير الاتحاد الأوروبي والبنك. أما فيرديت فتفحص وفق التصنيف الأردني، وتحفظ الأدلة للبنك، وتملأ تقرير البنك المركزي. ويمكن استخدام الأداتين معًا.",
    "Which loans can I check today?": "ما القروض التي يمكنني فحصها اليوم؟",
    "Rooftop solar for homes, businesses and factories, electric cars, and energy-saving equipment such as efficient motors and drives. More loan types will follow.":
        "الطاقة الشمسية على أسطح المنازل والشركات والمصانع، والسيارات الكهربائية، والمعدات الموفّرة للطاقة مثل المحركات ومنظمات السرعة عالية الكفاءة. وستُضاف أنواع أخرى من القروض لاحقًا.",
    "What do I need to provide?": "ماذا عليّ أن أقدّم؟",
    "Pick what the loan is for and your supplier, upload the quotation (and, for solar, the grid approval), pin your site on the map and confirm one declaration. If your supplier is registered with Verdit, its product documents are added for you.":
        "اختر الغرض من القرض والمورّد، وحمّل عرض السعر (وموافقة الربط على الشبكة في حالة الطاقة الشمسية)، وحدّد موقعك على الخريطة، وأكّد إقرارًا واحدًا. إذا كان المورّد مسجَّلًا لدى فيرديت، تُضاف مستندات منتجاته تلقائيًّا.",
    "Do I need an account?": "هل أحتاج إلى حساب؟",
    "No. You get a reference number and track your request with it and a one-time code.": "لا. تحصل على رقم مرجعي تتابع به طلبك مع رمز يُستخدم لمرة واحدة.",
    "What does my result mean?": "ماذا تعني نتيجتي؟",
    "Green means the project meets the taxonomy; Amber or \"needs evidence\" means something is still missing or the project falls short; Not green means it does not qualify. Your bank confirms the result.":
        "أخضر يعني أن المشروع يستوفي التصنيف؛ وكهرماني أو «يحتاج إلى دليل» يعني أن شيئًا ما زال ناقصًا أو أن المشروع لا يبلغ المعيار؛ وغير أخضر يعني أنه غير مؤهل. ويؤكد البنك النتيجة.",
    "Who decides on my loan?": "من يقرر بشأن قرضي؟",
    "Your bank. Verdit prepares the green check; the bank verifies your documents and makes the credit decision.":
        "البنك. تُعدّ فيرديت الفحص الأخضر، والبنك يتحقق من مستنداتك ويتخذ قرار الائتمان.",
    "Does it cost me anything?": "هل يكلّفني ذلك شيئًا؟",
    "No. The service is paid for by the bank.": "لا. البنك هو من يدفع كلفة الخدمة.",
    "Questions": "أسئلة",
})
