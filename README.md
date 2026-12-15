# بوصلة العمران

> **In English:** بوصلة العمران (Omran Compass) is an advisory tool for Riyadh building regulations. You draw a land parcel on a 3D map and enter a building project. The tool finds which urban guides apply to that location, checks every numeric requirement (height, floors, setbacks, coverage, parking, ground-floor level), and labels each result *compliant*, *conflict* or *uncertain*. Every verdict cites its guide, version, article and page. Verdicts come from a deterministic rule engine. An optional LLM (Claude, Gemini or a local Ollama model) only writes plain-language explanations, and it is checked so it cannot change a verdict. Conflicting or unclear rules are referred to the competent authority, and no user data is stored. Stack: React + TypeScript + MapLibre, FastAPI, GeoPandas, LangGraph, ChromaDB with local CPU embeddings (multilingual-e5-small) plus BM25.

أداة استرشادية لقراءة الأدلة والاشتراطات العمرانية في مدينة الرياض. ترسم قطعة أرضك على خريطة ثلاثية الأبعاد وتدخل بيانات مشروعك، فتعرف:

- الأدلة السارية على الموقع.
- هل مشروعك يحقق اشتراطاتها.
- من أين جاء كل حكم: اسم الدليل ونسخته ورقم المادة والصفحة.

> **التقرير استرشادي وليس قرارًا رسميًا.** الأداة لا تحسم التعارض بين الأدلة بل تحيله للجهة المختصة، ولا تحفظ أي بيانات للمستخدم.

![الفحص على قطعة تجريبية](docs/screenshots/v2-demo-2-results.jpg)

## الميزات الرئيسية

| الميزة | ماذا تفعل |
|---|---|
| رسم القطعة على الخريطة | خريطة MapLibre بصور جوية، وبحث بالحي، ورسم أركان القطعة بالنقر |
| تحليل الموقع | المساحة والمحيط والحي، والنطاقات التي تتقاطع معها القطعة مع نسبة التداخل ودرجة موثوقية كل نطاق |
| الغلاف ثلاثي الأبعاد | الحجم المسموح لكل دليل والغلاف المجمّع، ومقارنتها على الخريطة |
| فحص المشروع | كل اشتراط رقمي: متوافق ✓ أو متعارض ✕ أو غير مؤكد ؟، مع الهامش وسجل «لماذا؟» |
| نص المادة | نص الدليل نفسه لكل حكم، مع رابط الصفحة في الملف الرسمي |
| البحث في الأدلة | بحث نصي ودلالي في 27 دليلًا مفهرسًا |
| الشرح | شرح قصير لكل نتيجة، من قالب ثابت أو من نموذج لغوي بعد فحص يمنعه من تغيير الحكم |
| ماذا لو؟ | تغيير القيم بمنزلقات ورؤية أثرها على النتائج والمبنى فورًا |
| التقرير القابل للطباعة | تقرير A4 بالعربية مع المصادر وسجل التدقيق ولقطة الخريطة، يُصدَّر PDF |
| مثال جاهز | زر «جرّب مثالًا جاهزًا» يعرض الحالات الثلاث في ثوانٍ ([docs/demo.md](docs/demo.md)) |

<table>
<tr>
<td><img src="docs/screenshots/v2-maplibre-envelope-3d.jpg" alt="الغلاف ثلاثي الأبعاد" /></td>
<td><img src="docs/screenshots/v2-parcel-info-card.jpg" alt="معلومات القطعة" /></td>
</tr>
<tr>
<td><img src="docs/screenshots/v2-demo-3-whatif.jpg" alt="ماذا لو" /></td>
<td><img src="docs/screenshots/v2-rag-clause-text.jpg" alt="نص المادة" /></td>
</tr>
<tr>
<td><img src="docs/screenshots/v2-report-print-p1.jpg" alt="التقرير المطبوع" /></td>
<td><img src="docs/screenshots/v2-rag-search.jpg" alt="البحث في نصوص الأدلة" /></td>
</tr>
</table>

## المعمارية

```mermaid
flowchart LR
  subgraph FE["الواجهة: React + TypeScript + MapLibre"]
    MAP["الخريطة ثلاثية الأبعاد ورسم القطعة"]
    FORM["بيانات المشروع وماذا لو؟"]
    REP["البطاقات والتقرير القابل للطباعة"]
  end
  FE -->|"/api"| API["FastAPI"]
  API --> GIS["التحليل المكاني<br/>GeoPandas · EPSG:32638"]
  API --> GRAPH["مسار التحليل<br/>LangGraph"]
  GRAPH --> GIS
  GRAPH --> RULES["محرك القواعد الثابتة<br/>جداول اشتراطات متحقق منها"]
  GRAPH --> RAG["نصوص المواد<br/>ChromaDB + e5 + BM25"]
  GRAPH --> EXPL["الشرح: قوالب ثابتة<br/>أو نموذج لغوي مع فحص"]
  EXPL -.->|"اختياري"| LLM["مزوّد النموذج<br/>Claude · Gemini · Ollama"]
  API --> WHATIF["ماذا لو؟<br/>قواعد فقط، بلا نموذج لغوي"]
  WHATIF --> RULES
```

خطوات مسار التحليل بالترتيب:

1. **تحديد موقع القطعة**: تقاطع مكاني مع النطاقات.
2. **الأدلة والاشتراطات السارية**: آخر نسخة معتمدة لكل دليل حسب الموقع ونوع المشروع.
3. **الفحص بالقواعد الثابتة**: هنا فقط يُصدر الحكم.
4. **نصوص المواد**: النص من الصفحة المستشهد بها نفسها.
5. **الشرح**.
6. **تجميع التقرير**: يرفض أي نتيجة تغيّر حكمها بعد الخطوة 3.

تفاصيل أكثر في [docs/architecture.md](docs/architecture.md).

## مبادئ الحوكمة

- **النموذج اللغوي لا يحكم أبدًا.** الحالات الثلاث تصدر من قواعد ثابتة. النموذج يكتب الشرح فقط، ويُرفض شرحه ويحل القالب مكانه في هذه الحالات:
  - إذا ناقض الحكم.
  - إذا ذكر رقمًا غير موجود في مدخلاته.
  - إذا تأخر أو فشل.
- **التعارض يُحال ولا يُحسم.** عندما تختلف الأدلة أو يكون انطباق دليل على القطعة غير مؤكد (مثلًا لأن حدود النطاق تقريبية)، تكون النتيجة «غير مؤكد — يُحال للجهة المختصة».
- **كل حكم موثق** باسم الدليل ونسخته ورقم المادة والصفحة ورابط الملف الرسمي، مع سجل تدقيق.
- **لا تُحفظ بيانات المستخدم.**
  - القطعة والمشروع والتقرير تبقى في ذاكرة المتصفح فقط.
  - لا يُرسل للنموذج اللغوي موقع القطعة ولا شكلها ولا الحي. يُرسل فقط أسماء البنود والأرقام والحكم ونص المادة العام.

التفاصيل في [docs/governance.md](docs/governance.md).

## البيانات: الحقيقي والتقريبي والتوضيحي

| البيانات | الحالة | المصدر والرخصة |
|---|---|---|
| حدود أحياء الرياض (137 حيًا) | حقيقية | OpenStreetMap، © OpenStreetMap contributors، رخصة [ODbL 1.0](https://www.openstreetmap.org/copyright) |
| الصور الجوية | حقيقية (عرض فقط) | Esri World Imagery (Esri, Maxar, Earthstar Geographics) |
| الخريطة الشارعية | حقيقية (عرض فقط) | OpenFreeMap و OpenMapTiles، بيانات © OpenStreetMap contributors |
| ملفات الأدلة (27 دليلًا) | حقيقية | ملفات PDF رسمية من وزارة البلديات والإسكان والهيئة الملكية لمدينة الرياض. تُنزَّل من روابطها الرسمية ولا تُرفع للمستودع |
| جداول الاشتراطات | حقيقية، متحقق منها يدويًا | `data/guides/requirements/`: دليل الوزارة للمباني السكنية 2024 والكود العمراني لوادي حنيفة T5.2 (2.0)، كل قيمة برقم صفحتها |
| حدود نطاقات وادي حنيفة | **تقريبية** | مرسومة يدويًا لعدم وجود طبقة رسمية منشورة. تظهر بعلامة «حدود تقريبية»، وانطباقها لا يُعد مؤكدًا |
| نطاق مدينة الرياض | **توضيحي** | مستطيل يحدد منطقة عمل الأداة |
| القطع P-001 و P-002 و P-003 | **توضيحية** | مرسومة يدويًا للاختبار والعرض |
| القطعة التي يرسمها المستخدم | من المستخدم | تُرسل للتحليل فقط ولا تُحفظ |

## التشغيل محليًا

تحتاج نافذتي طرفية: واحدة للخادم وواحدة للواجهة.

**1. الإعدادات (مرة واحدة):** انسخ `.env.example` إلى `.env` في مجلد المشروع الرئيسي (لا داخل `backend`).

```powershell
Copy-Item .env.example .env
```

النموذج اللغوي اختياري: بدونه يعمل كل شيء، وتظهر الشروحات من قوالب ثابتة. لاستعمال Gemini المجاني ضع في `.env`:

```
LLM_PROVIDER=gemini
GEMINI_API_KEY=مفتاحك من Google AI Studio
```

الخيارات الأخرى: `claude` مع `ANTHROPIC_API_KEY`، أو `ollama` لنموذج محلي.

**2. الخادم (Backend):**

```powershell
cd backend
python -m venv .venv          # أول مرة فقط
.venv\Scripts\activate
pip install -r requirements.txt   # أول مرة فقط
uvicorn app.main:app --reload --port 8000    # http://localhost:8000/docs
```

**3. فهرس نصوص الأدلة (مرة واحدة، لنص المادة والبحث):**

```powershell
cd backend
python -m scripts.collect_guides      # ينزّل الأدلة من روابطها الرسمية إلى data/guides/raw
python -m scripts.build_index         # يبني الفهرس في data/index (حوالي 12 دقيقة على حاسوب محمول، وحوالي 400 م.ب ذاكرة)
```

**4. الواجهة (Frontend):**

```powershell
cd frontend
npm install                   # أول مرة فقط
npm run dev                   # http://localhost:5173
```

إذا كان الخادم على منفذ آخر غير 8000، اضبط `API_PROXY_TARGET` قبل `npm run dev`، مثلًا: `$env:API_PROXY_TARGET="http://127.0.0.1:8010"`.

**للتأكد أن كل شيء يعمل:** افتح http://localhost:5173/api/health، ويجب أن يظهر `"status":"ok"`. الحقل `llm_available` يوضح إن كان النموذج اللغوي متاحًا.

## الاختبارات والتقييم

```powershell
cd backend; .venv\Scripts\python -m pytest          # 179 اختبارًا
cd frontend; npm run typecheck; npm run build
cd backend; .venv\Scripts\python ..\eval\run_eval.py   # دقة الاسترجاع hit@5
```

**الاختبارات (179 اختبارًا) تغطي:**

- التحليل المكاني ومحرك القواعد وحالات التعارض المعروفة.
- الفحص و«ماذا لو؟».
- الاسترجاع (بتضمينات وهمية، بلا تنزيل نموذج).
- مزوّدي النماذج (بلا اتصال بالشبكة).
- رفض الشرح الذي يغيّر الحكم.
- عدم إرسال بيانات القطعة للنموذج.
- اختبار شامل للمثال الجاهز.

**التقييم:**

- 10 أسئلة ذهبية مبنية من الجداول المتحقق منها (`eval/golden_set.jsonl`).
- الصفحة الصحيحة تظهر ضمن أول 5 نتائج بنسبة **80%** عند البحث داخل الدليل المعني، وهي الطريقة التي يستعملها «نص المادة».
- النسبة **20%** عند البحث في كل الأدلة معًا، لأن أدلة وادي حنيفة ونسخها شديدة التشابه.

## القيود والعمل المستقبلي

القيود الحالية:

- **حدود النطاقات تقريبية:** نطاقات وادي حنيفة مرسومة يدويًا، فالأداة لا تعد انطباقها مؤكدًا وتحيل ما يتعلق بها.
- **الأدلة المتحقق منها:** دليلان فقط لهما جداول اشتراطات. الأدلة الأخرى مفهرسة للبحث فقط ولا تدخل في الفحص.
- **ملفات PDF بخطوط تالفة:** نص بعض الصفحات مشوّه، مثل 27 صفحة من 42 في دليل الوزارة 2024. الأداة تنبه لذلك وتحيل للصفحة الرسمية.
- **حالات غير ممثلة:** قطع الزوايا والاستثناءات.

العمل المستقبلي:

- طبقة النطاقات الرسمية عند توفرها.
- جداول متحقق منها لأدلة أكثر.
- قراءة الصفحات التالفة بالتعرف الضوئي (OCR).
- قواعد قطع الزوايا.
- PostGIS بدل الملفات.
- إعادة الترتيب (reranker) على جهاز أقوى.

التفاصيل في [docs/limitations.md](docs/limitations.md).

## هيكل المستودع

```
backend/    FastAPI: agent (LangGraph) · gis · ingest · retrieval · rules · report · llm
frontend/   React + TypeScript (Vite) + MapLibre
data/       سجل الأدلة، جداول الاشتراطات، طبقات GIS، الفهرس (لا يُرفع)
eval/       الأسئلة الذهبية وحالات التعارض وسكربتات التقييم
docs/       المعمارية والحوكمة والقيود وسيناريو العرض والصور
```

## أدوات إضافية للمطورين

```bash
cd backend
python -m scripts.register_collected            # يسجل الأدلة المجموعة بحالة «مجموع، بانتظار الاستخراج»
python -m app.ingest.extract --method rules     # مستخرج أساسي بالقواعد، بلا نموذج لغوي
python -m app.ingest.extract --method llm       # النموذج يقرأ صورة كل صفحة ونصها
python ../eval/eval_extraction.py rules         # الاستدعاء والدقة مقابل الجداول المتحقق منها
```

الدليل المجموع لا يدخل في الفحص حتى تُستخرج اشتراطاته ويُتحقق منها يدويًا. وإذا وُجد إصدار أحدث من الإصدار المستعمل، يذكر التقرير ذلك صراحة.
