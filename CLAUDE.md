# MakeMyExe

## الغرض
بناء محمّل PyInstaller (bootloader) من مصدره الرسمي على هذا الجهاز وإخراجه عجلة `.whl`، وفحص الملفات بديفندر بعد البناء.
أوّل مستعمل: تك نقلة (`D:\ai projects\TikNagla`)، ولا يُعدَّل مستودعها من هنا.

## البنية
- `scripts/build-bootloader.ps1`: ينزّل مصدر PyInstaller بالإصدار المطلوب، ويبني المحمّل بـ waf وMSVC، ويخرج العجلة في `dist\<الإصدار>\` مع `bootloader-hashes.json`، ويفشل إن طابقت بصمة المحمّل المبنيّ بصمة العجلة الرسمية.
- `scripts/defender-scan.ps1`: يفحص ملفًّا أو مجلدًا بـ `MpCmdRun.exe` ويُرجع 0 إن كان نظيفًا و2 إن وُجد تهديد. لا يغيّر إعدادات ديفندر ولا يضيف استثناءات.
- `scripts/install-into.ps1`: يثبّت العجلة في بيئة Python أخرى ويتحقّق من بصمات المحمّل المثبَّت.
- `proof/`: برنامج تجريبي وسكربت الإثبات (بناؤه بالمحمّلين وفحصهما).
- `tests/`: اختبارات pytest (`-n auto`).

## الأوامر
- البناء: `powershell -File scripts\build-bootloader.ps1 -PyInstallerVersion 6.22.3`
- الاختبارات: `.venv\Scripts\python -m pytest -n auto`

## قواعد خاصة
- الأمر `python` وحده يفتح اختصار المتجر على هذا الجهاز؛ السكربتات تستعمل `py -3.12` أو مسار بيئة صريح.
- إصدار MakeMyExe في `version.json` (ثلاثة مقاطع). وإصدار العجلة الناتجة هو إصدار PyInstaller نفسه لا إصدارنا.
- لا وعد بأن المحمّل المبنيّ يلغي كشف ديفندر: النتائج تُقاس وتُكتب كما هي في `docs/results.md`.
