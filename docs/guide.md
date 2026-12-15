# دليل MakeMyExe

## ما المشكلة التي يحلّها

كل برنامج Python يُغلَّف بـ PyInstaller يبدأ بملف صغير اسمه **المحمّل** (bootloader): `runw.exe` للبرامج ذات النوافذ، و`run.exe` لبرامج الطرفية، ومعهما نسختا تشخيص `run_d.exe` و`runw_d.exe`. هذا المحمّل يأتي جاهزًا داخل حزمة PyInstaller من PyPI، فيشترك فيه كل من يستعمل PyInstaller في العالم، ومنهم برامج خبيثة. لذلك تشتبه برامج الحماية التي تتعلّم آليًّا في المحمّل الجاهز أحيانًا.

ويوصي توثيق PyInstaller الرسمي ببناء المحمّل من المصدر لتجنّب هذا السبب. وهذا ما تفعله الأداة: تبنيه على هذا الجهاز بمترجم Visual Studio، فتختلف بصمته عن المحمّل المنتشر.

> لا تضمن الأداة أن ديفندر لن يكشف البرنامج. هي تزيل سببًا واحدًا محتملًا، والنتيجة تُقاس بعد كل بناء بسكربت الفحص. ما قيس فعلًا مكتوب في [`results.md`](results.md).

## المتطلبات

<details>
<summary>ما يلزم على الجهاز</summary>

| ما يلزم | الإصدار الذي جُرّب | كيف يُعثر عليه |
|---|---|---|
| Visual Studio 2022 مع «Desktop development with C++» (أدوات `VC.Tools.x86.x64`) | Community، المترجم MSVC 14.44 | `vswhere.exe` |
| Python | 3.12.8 | `py -3.12` |
| اتصال بالإنترنت | — | لتنزيل المصدر والعجلة الرسمية من PyPI |
| Microsoft Defender | المنصّة 4.18.26110.10 | `MpCmdRun.exe` من أحدث مجلد في `C:\ProgramData\Microsoft\Windows Defender\Platform\` |

</details>

## الاستعمال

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
