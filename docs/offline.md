# التشغيل بدون إنترنت (Air-gapped)

بوصلة العمران تعمل كلها على جهاز واحد بلا أي اتصال خارجي، عند ضبط `OFFLINE=true`. هذا مناسب لجهة لا تريد أن يخرج أي طلب أو بيان من شبكتها.

## ماذا يتغير عند `OFFLINE=true`

| الجزء | العادي | بدون إنترنت |
|---|---|---|
| نموذج التضمين (e5-small) | يُقرأ من ذاكرة Hugging Face المحلية، مع فحص تحديث عند التشغيل | يُقرأ من الذاكرة المحلية فقط (`local_files_only`، `HF_HUB_OFFLINE=1`)، بلا أي طلب |
| النموذج اللغوي | Claude أو Gemini أو Ollama | Ollama على الجهاز نفسه فقط (`localhost`)، أو القوالب الثابتة. Claude و Gemini مرفوضان حتى لو وُجد مفتاح |
| خريطة الأساس | Esri (صور جوية) و OpenFreeMap (شوارع) | لا خريطة أساس: خلفية محلية سادة تظهر عليها القطعة والنطاقات والأغلفة، مع رسالة «وضع بدون إنترنت: بدون خريطة أساس» |
| أسماء النطاقات على الخريطة | تظهر | لا تظهر (تحتاج خطوطًا من خادم خارجي)، والنطاقات نفسها تظهر |
| ChromaDB | إرسال الإحصاءات مطفأ دائمًا | كذلك |

الفحص والأحكام لا تتغير أبدًا، لأنها تصدر من القواعد الثابتة. والشرح يصير من القوالب أو من Ollama.

## التجهيز (على جهاز متصل، مرة واحدة)

```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m scripts.collect_guides     # ينزّل ملفات الأدلة الرسمية إلى data/guides/raw
python -m scripts.build_index        # ينزّل نموذج التضمين إلى ذاكرة Hugging Face ويبني الفهرس
cd ..\frontend
npm install
npm run build                        # الواجهة الجاهزة في frontend/dist
```

اختياري، لشرح بنموذج محلي:

```powershell
ollama pull qwen2.5:1.5b
```

ثم انقل إلى الجهاز غير المتصل:

- مجلد المشروع كاملًا، ومعه `backend/.venv` و `frontend/node_modules` و `data/index` و `data/guides/raw`.
- ذاكرة Hugging Face: المجلد `%USERPROFILE%\.cache\huggingface\hub` (أو ما يحدده `HF_HOME`).
- نماذج Ollama إن استُعملت: المجلد `%USERPROFILE%\.ollama\models`.

## التشغيل

في ملف `.env` في المجلد الرئيسي:

```
OFFLINE=true
LLM_PROVIDER=ollama
OLLAMA_BASE_URL=http://localhost:11434
```

(أو احذف `LLM_PROVIDER=ollama` لتكون الشروحات كلها من القوالب.)

ثم شغّل الخادم والواجهة كالمعتاد. للتأكد افتح `http://localhost:5173/api/health`، ويجب أن يظهر `"offline": true`.

## كيف تحققنا

- اختبارات `backend/tests/test_offline.py`:
  - المزوّدات السحابية مرفوضة.
  - Ollama مقبول على الجهاز فقط.
  - الشرح من القوالب.
  - نموذج التضمين يُطلب بـ `local_files_only`.
  - `/api/health` يعيد `offline`.
- تجربة مع حجب كل اتصال خارج الجهاز على مستوى المقابس (socket):
  - مع `OFFLINE=true`، البحث في الأدلة وتحميل نموذج التضمين والفحص الكامل نجحت كلها بـ **0** محاولة اتصال خارجي.
  - التجربة نفسها بدون `OFFLINE` حاولت **36** اتصالًا بـ Hugging Face.
- في المتصفح، مع `OFFLINE=true`، كل طلبات الصفحة كانت إلى `localhost` فقط.

## ما يبقى خارج هذا الوضع

- **روابط «افتح الصفحة في الملف الرسمي»:** تشير إلى مواقع الجهات الرسمية، ولا تعمل بدون إنترنت. نص المادة نفسه يظهر من الفهرس المحلي.
- **الصور الجوية:** لا توجد طبقة محلية لها في هذا الإصدار. يمكن لاحقًا تقديم ملفات بلاطات محلية (MBTiles/PMTiles) من خادم داخلي.
