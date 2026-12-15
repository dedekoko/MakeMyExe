# MakeMyExe

## الغرض
بناء محمّل PyInstaller (bootloader) من مصدره الرسمي على هذا الجهاز وإخراجه عجلة `.whl`، وفحص الملفات بديفندر بعد البناء.
أوّل مستعمل: تك نقلة (`D:\ai projects\TikNagla`)، ولا يُعدَّل مستودعها من هنا.

## البنية
- `makemyexe/`: برنامج `MakeMyExe.exe` (واجهة tkinter وsv-ttk بمظهر Fluent، وسطر أوامر). والمثبّتات بـ Inno Setup في `installer.py` (مثبّت لكل مستخدم، ومعرّف ثابت لكل اسم). النواة المشتركة `core.py`، والنصوص في `locales/ar.json` بالدالّة `t()`، والأيقونات في `icons/icons.json` بالدالّة `icon()`، والافتراضيات في `defaults.json`.
- `scripts/build-exe.ps1`: يبني `release\MakeMyExe.exe` بمحمّلنا، ويفحصه، ويختبر تشغيله، ثم يصنع `MakeMyExe-Setup-<الإصدار>.exe` بأمر البرنامج الجديد `setup`، ويرفع PATCH مع كل بناء.
- `scripts/build-bootloader.ps1`: ينزّل مصدر PyInstaller بالإصدار المطلوب، ويبني المحمّل بـ waf وMSVC، ويخرج العجلة في `dist\<الإصدار>\` مع `bootloader-hashes.json`، ويفشل إن طابقت بصمة المحمّل المبنيّ بصمة العجلة الرسمية.
- `scripts/defender-scan.ps1`: يفحص ملفًّا أو مجلدًا بـ `MpCmdRun.exe` ويُرجع 0 إن كان نظيفًا و2 إن وُجد تهديد. لا يغيّر إعدادات ديفندر ولا يضيف استثناءات.
- `scripts/install-into.ps1`: يثبّت العجلة في بيئة Python أخرى ويتحقّق من بصمات المحمّل المثبَّت.
- `proof/`: برنامج تجريبي وسكربت الإثبات (بناؤه بالمحمّلين وفحصهما).
- `tests/`: اختبارات pytest (`-n auto`).

## الأوامر
- بناء المحمّل: `powershell -File scripts\build-bootloader.ps1 -PyInstallerVersion 6.22.3`
- بناء البرنامج: `powershell -File scripts\build-exe.ps1` (`-KeepVersion` أو `-Bump minor|major`)
- الاختبارات: `.venv\Scripts\python -m pytest -n auto`

## قواعد خاصة
- `MakeMyExe.exe` برنامج نوافذ (`--windowed`)، وسطر أوامره يتّصل بطرفية من استدعاه. ولا يُجعل برنامج طرفية: Windows Terminal يُبقي نافذة فارغة بجانب الواجهة، ولا تُخفى.
- Tk لا يعكس اتجاه النص: النصوص العربية تبدأ بكلمة عربية، والمصطلح اللاتيني بعدها، بلا أقواس حوله.
- الأمر `python` وحده يفتح اختصار المتجر على هذا الجهاز؛ السكربتات تستعمل `py -3.12` أو مسار بيئة صريح.
- إصدار MakeMyExe في `version.json` (ثلاثة مقاطع). وإصدار العجلة الناتجة هو إصدار PyInstaller نفسه لا إصدارنا.
- لا وعد بأن المحمّل المبنيّ يلغي كشف ديفندر: النتائج تُقاس وتُكتب كما هي في `docs/results.md`.
