# دليل MakeMyExe

## ما المشكلة التي يحلّها

كل برنامج Python يُغلَّف بـ PyInstaller يبدأ بملف صغير اسمه **المحمّل** (bootloader): `runw.exe` للبرامج ذات النوافذ، و`run.exe` لبرامج الطرفية، ومعهما نسختا تشخيص `run_d.exe` و`runw_d.exe`. هذا المحمّل يأتي جاهزًا داخل حزمة PyInstaller من PyPI، فيشترك فيه كل من يستعمل PyInstaller في العالم، ومنهم برامج خبيثة. لذلك تشتبه برامج الحماية التي تتعلّم آليًّا في المحمّل الجاهز أحيانًا.

ويوصي توثيق PyInstaller الرسمي ببناء المحمّل من المصدر لتجنّب هذا السبب. وهذا ما تفعله الأداة: تبنيه على هذا الجهاز بمترجم Visual Studio، فتختلف بصمته عن المحمّل المنتشر.

> لا تضمن الأداة أن ديفندر لن يكشف البرنامج. هي تزيل سببًا واحدًا محتملًا، والنتيجة تُقاس بعد كل بناء بسكربت الفحص. ما قيس فعلًا مكتوب في [`results.md`](results.md).

## البرنامج: MakeMyExe.exe

برنامج له واجهة وسطر أوامر، يجمع الخطوات كلها، فلا يحتاج المشروع أن يضيف أوامر إلى سكربت بنائه. ويصنع أيضًا مثبّتًا Setup للبرنامج الذي يبنيه.

### التثبيت

شغّل `MakeMyExe-Setup-<الإصدار>.exe` من `release\` أو من صفحة الإصدارات في المستودع. يثبّت البرنامج لمستخدمك وحده بلا صلاحية مدير في `%LOCALAPPDATA%\Programs\MakeMyExe`، ويضيف اختصارًا في قائمة ابدأ، ويضيف مجلده إلى PATH فيعمل الأمر `MakeMyExe` في أيّ طرفية جديدة. ويُزال من «التطبيقات المثبّتة»، والإزالة تحذف مجلده من PATH. والإصدار الأحدث يُثبَّت فوق الأقدم.

### بالواجهة

افتحه بنقرتين، ثم:

1. اختر ملف البرنامج الرئيسي (`.py`) أو ملف `.spec` إن كان للمشروع ملف بناء جاهز.
2. يكتشف البرنامج بنفسه بيئة المشروع (مجلد `.venv` أو `venv` بجانب الملف أو فوقه بثلاثة مستويات)، وإصدار PyInstaller المثبّت فيها.
3. اضغط «ابنِ».

ويمرّ البناء بست مراحل تظهر علاماتها في النافذة، ويظهر سجلّها حيًّا، ثم النتيجة ومعها حكم ديفندر.

<details>
<summary>المراحل الست</summary>

1. **تجهيز البيئة:** يستعمل بيئة المشروع. وإن لم توجد أنشأ بيئة خاصة في `%LOCALAPPDATA%\MakeMyExe\venvs\`، وثبّت فيها `requirements.txt` إن وُجد بجانب الملف.
2. **بناء المحمّل** بالإصدار المطلوب، مرة واحدة لكل إصدار، في `%LOCALAPPDATA%\MakeMyExe\dist\`.
3. **تثبيت المحمّل** في البيئة، والتحقّق من بصماته.
4. **PyInstaller** بالخيارات المختارة. والناتج في `dist` بجانب البرنامج، أو في المجلد المختار.
5. **صنع المثبّت** إن اخترت «أنشئ مثبّتًا Setup» (انظر القسم التالي).
6. **فحص ديفندر** للبرنامج وللمثبّت، للتبليغ فقط.

</details>

### المثبّت Setup للبرنامج الذي تبنيه

اختر «أنشئ مثبّتًا Setup» واكتب «إصدار البرنامج» بثلاثة مقاطع، فيخرج بجانب البرنامج `<الاسم>-Setup-<الإصدار>.exe`. ويُصنع بـ Inno Setup 6، فيلزم أن يكون مثبّتًا.

<details>
<summary>ما يفعله المثبّت الناتج</summary>

- يثبّت لمستخدم واحد بلا صلاحية مدير في `%LOCALAPPDATA%\Programs\<الاسم>`.
- اختصار في قائمة ابدأ، واختصار على سطح المكتب باختيار من يثبّت.
- إزالة من «التطبيقات المثبّتة» بأيقونة البرنامج.
- معالج بالعربية أو الإنجليزية بحسب لغة النظام.
- معرّف ثابت لكل اسم برنامج، فالإصدار الأحدث يُثبَّت فوق الأقدم ولا يتكرّر في القائمة.
- «أضف مجلد البرنامج إلى PATH» لبرامج سطر الأوامر، والإزالة تحذفه.
- يقبل البرنامج ملفًّا واحدًا أو مجلدًا (حين تُطفأ «ملف واحد»).
- غير موقَّع رقميًّا، فقد يعرض SmartScreen تحذيرًا أوّل مرة.

</details>

الإعدادات (زرّ «الإعدادات») تُحفظ في `%APPDATA%\MakeMyExe\settings.json` وتعمل فورًا: الإصدار الافتراضي، وPython الأساسي، ومجلد الإخراج، واسم الناشر في المثبّت، ومسار ISCC.exe، والخيارات، والمظهر. وزرّ «انسخ تقرير المشكلة» ينسخ الإصدار والنظام وآخر السجلّ، بلا مسارات شخصية. والسجلّ نفسه في `%LOCALAPPDATA%\MakeMyExe\logs\`.

### بسطر الأوامر

```powershell
MakeMyExe build "<المشروع>\main.py" --name MyApp --setup --app-version 1.0.0 | Out-Host; $LASTEXITCODE
```

بعد التثبيت يكفي `MakeMyExe`؛ وقبله المسار الكامل `& "D:\ai projects\MakeMyExe\release\MakeMyExe.exe"`.

<details>
<summary>الأوامر والمعاملات</summary>

| الأمر | ما يفعله |
|---|---|
| `build <ملف> [--python P] [--name N] [--icon I] [--out D] [--pyinstaller-version V] [--[no-]windowed] [--[no-]onefile] [--[no-]scan] [--[no-]setup] [--app-version X.Y.Z] [--publisher P] [--[no-]add-to-path] [-- <معاملات PyInstaller>]` | يبني، ويصنع المثبّت إن طُلب، ويفحص |
| `setup <exe أو مجلد> --app-version X.Y.Z [--name N] [--icon I] [--out D] [--publisher P] [--[no-]add-to-path] [--[no-]scan]` | يصنع مثبّتًا لبرنامج مبنيّ من قبل، ويفحصه |
| `bootloader [--pyinstaller-version V]` | يبني المحمّل فقط |
| `scan <مسار>` | يفحص بديفندر |
| `info` | الإصدار والمجلدات والإعدادات الفعلية |
| `--version` | رقم الإصدار |

رموز الخروج: `0` نجاح ونظيف، و`2` نجح البناء لكن ديفندر وجد تهديدًا في البرنامج أو المثبّت، و`1` فشل. والسطور الأخيرة `EXE:` و`SETUP:` و`SCAN:` تقرؤها السكربتات.

ما بعد `--` يُمرَّر إلى PyInstaller كما هو، مثل `-- --add-data "assets;assets"`.

</details>

> لماذا `| Out-Host`؟ البرنامج برنامج نوافذ، حتى لا تظهر طرفية حين يُفتح بنقرتين. وPowerShell لا ينتظر برنامج النوافذ إلا إن مُرّرت مخرجاته إلى أمر آخر، ومع التمرير يصل رمز الخروج في `$LASTEXITCODE`.

### بناء MakeMyExe.exe نفسه

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\ai projects\MakeMyExe\scripts\build-exe.ps1"
```

يُبنى البرنامج نفسه بمحمّلنا المبنيّ من المصدر، ثم يُفحص بديفندر، ثم يُختبر تشغيله بالأمرين `--version` و`info`، ثم يصنع البرنامج الجديد مثبّته بأمره `setup` في `release\MakeMyExe-Setup-<الإصدار>.exe` ويفحصه. وكل بناء يرفع المقطع الثالث من الإصدار، و`-KeepVersion` يعيد البناء بالرقم نفسه، و`-Bump minor|major` يرفع المقطعين الأعلى. وإعداداتك المحفوظة تصير افتراضيات النسخة المبنيّة، عدا Python الأساسي ومجلد الإخراج لأنهما يخصّان هذا الجهاز.

## المتطلبات

<details>
<summary>ما يلزم على الجهاز</summary>

| ما يلزم | الإصدار الذي جُرّب | كيف يُعثر عليه |
|---|---|---|
| Visual Studio 2022 مع «Desktop development with C++» (أدوات `VC.Tools.x86.x64`) | Community، المترجم MSVC 14.44 | `vswhere.exe` |
| Python | 3.12.8 | `py -3.12` |
| Inno Setup 6، للمثبّتات فقط | 6.x | `%LOCALAPPDATA%\Programs\Inno Setup 6` أو `Program Files`، أو مسار في الإعدادات |
| اتصال بالإنترنت | — | لتنزيل المصدر والعجلة الرسمية من PyPI |
| Microsoft Defender | المنصّة 4.18.26110.10 | `MpCmdRun.exe` من أحدث مجلد في `C:\ProgramData\Microsoft\Windows Defender\Platform\` |

</details>

## الاستعمال بالسكربتات

### 1. بناء المحمّل

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\ai projects\MakeMyExe\scripts\build-bootloader.ps1" -PyInstallerVersion 6.22.3
```

<details>
<summary>ماذا يفعل السكربت خطوةً خطوة</summary>

1. ينزّل من PyPI مصدر PyInstaller بالإصدار المطلوب، والعجلة الرسمية للمقارنة.
2. يفكّ المصدر ويحذف المحمّلات الجاهزة الموجودة فيه، فلا يدخل العجلة إلا ما يُبنى الآن.
3. يبني المحمّل بالأمر `python waf all --target-arch=64bit` في مجلد `bootloader`. وملف البناء `wscript` يجد MSVC بنفسه، فلا حاجة إلى طرفية المطوّر.
4. يبني العجلة من المصدر.
5. يقارن بصمة SHA-256 لكل محمّل من الأربعة ببصمته في العجلة الرسمية، ويفشل إن تطابقت واحدة أو غابت.

تفتح الأداة نافذة تقدّم بمراحل البناء الخمس، وتمنعها `-NoWindow`. والمعامل `-NoCfg` يمرّر `--no-cfg` إلى waf لإطفاء Control Flow Guard، ولا يُستعمل إلا إن انهارت مكتبة بسببه كما يذكر التوثيق الرسمي.

</details>

الناتج في `dist\<الإصدار>\`:
- `pyinstaller-<الإصدار>-py3-none-any.whl`: العجلة.
- `bootloader-hashes.json`: بصمات المحمّلات المبنيّة والرسمية.

وسجلّ البناء في `work\<الإصدار>\build.log`.

### 2. تثبيته في بيئة مشروع

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\ai projects\MakeMyExe\scripts\install-into.ps1" -Python "<مجلد المشروع>\.venv\Scripts\python.exe" -PyInstallerVersion 6.22.3
```

يثبّت السكربت العجلة بدل PyInstaller الموجود في البيئة (`--force-reinstall --no-deps`)، ثم يتحقّق أن بصمات المحمّلات المثبَّتة تطابق المبنيّة هنا. وينجح بالرمز 0 فقط حين تتطابق كلها.

> تنبيه: إن أعاد المشروع تثبيت متطلّباته من PyPI (مثل `pip install -r requirements.txt --force-reinstall`) فقد يرجع المحمّل الرسمي. لذلك يُستدعى هذا السكربت في سكربت بناء المشروع قبل PyInstaller في كل مرة، وهو سريع.

### 3. فحص الناتج بديفندر

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\ai projects\MakeMyExe\scripts\defender-scan.ps1" -Path "<الملف أو المجلد>"
```

| رمز الخروج | المعنى | السطر الأخير |
|---|---|---|
| `0` | نظيف | `DEFENDER: CLEAN <المسار>` |
| `2` | وُجد تهديد | `DEFENDER: THREAT <المسار> :: <الكشف>` |
| `1` | تعذّر الفحص | `DEFENDER: ERROR …` |

يضيف السكربت افتراضيًّا `-DisableRemediation`: يبلّغ ديفندر بما وجد ولا يحجر الملف، فيبقى للقياس. والمعامل `-Remediate` يترك ديفندر يتصرّف كعادته. لا يغيّر السكربت أيّ إعداد في ديفندر ولا يضيف استثناءات.

ملاحظة: الحماية الفورية في ديفندر تعمل مستقلة عن هذا السكربت، فقد تحجر الملف لحظة كتابته أو تشغيله قبل أن يُفحص.

### 4. الإثبات (اختياري)

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\ai projects\MakeMyExe\proof\prove.ps1"
```

يبني `proof\hello.py` بالخيارين `--windowed --onefile` مرتين، مرة بالمحمّل الرسمي ومرة بالمبنيّ، في بيئتين منفصلتين. ثم يشغّل الاثنين ويفحصهما، ويكتب `proof\out\results.json`.

## ربطه بمشروع آخر (مثل تك نقلة)

في سكربت بناء المشروع، قبل استدعاء PyInstaller:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\ai projects\MakeMyExe\scripts\install-into.ps1" -Python "$venvPython" -PyInstallerVersion 6.22.3; if ($LASTEXITCODE -ne 0) { throw 'MakeMyExe bootloader not installed' }
```

وبعد البناء:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\ai projects\MakeMyExe\scripts\defender-scan.ps1" -Path "<مسار exe الناتج>"; if ($LASTEXITCODE -eq 2) { throw 'Defender flagged the build' }
```

وإن تغيّر إصدار PyInstaller في المشروع فيُبنى أوّلًا بالإصدار نفسه هنا (`-PyInstallerVersion <الجديد>`).

## الاختبارات

```powershell
.venv\Scripts\python -m pytest
```

تجري الاختبارات على كل الأنوية (`-n auto` في `pytest.ini`). وفي الفحص الآلي على GitHub يُبنى المحمّل من المصدر وتُقارن بصماته في كل طلب دمج، ويُتخطّى فيه اختبار ديفندر.
