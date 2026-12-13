# بوصلة العمران (Omran Compass)

وكيل ذكاء اصطناعي يحلل الأدلة والاشتراطات العمرانية في الرياض: يحدد الأدلة السارية على قطعة الأرض، ويستخرج الاشتراطات الرقمية، ويصنفها (متكامل / متعارض / يحتاج تفسير من الجهة المختصة)، ويصدر تقريراً عربياً موثقاً بالمصدر مع سجل تدقيق ونموذج ثلاثي الأبعاد للغلاف المسموح.

> التقرير استرشادي. الوكيل لا يحسم التعارض بل يحيله للجهة المختصة. لا يتم حفظ بيانات المستخدم. انظر [docs/governance.md](docs/governance.md).

## البيانات: ما الحقيقي وما التجريبي

| البيانات | الحالة | المصدر والرخصة |
|---|---|---|
| حدود أحياء الرياض (137 حياً) | حقيقية | OpenStreetMap، © OpenStreetMap contributors، رخصة [ODbL 1.0](https://www.openstreetmap.org/copyright). سكربت الجلب: `backend/scripts/fetch_osm_districts.py` |
| الصور الجوية والخريطة | حقيقية (عرض فقط) | Esri World Imagery، وبلاطات OpenStreetMap |
| القطعة التي يرسمها المستخدم | حقيقية من المستخدم | تُرسل للتحليل فقط ولا تُحفظ |
| نصوص الأدلة وجداول اشتراطاتها | حقيقية | ملفات رسمية من وزارة البلديات والإسكان والهيئة الملكية لمدينة الرياض، والجداول متحقق منها يدوياً بأرقام الصفحات |
| حدود نطاقات وادي حنيفة (T2.1، T4.1، T5.2) | **تقريبية** | مرسومة يدوياً للتوضيح، لأنه لا توجد طبقة رسمية منشورة. التقرير يعرض تحذيراً عند وقوع القطعة فيها |
| القطع P-001 وP-002 وP-003 | **تجريبية** | مرسومة يدوياً للاختبار |

لماذا لا توجد قطع الأمانة بأرقام المخططات؟ بوابة أمانة الرياض الجغرافية تعرض كل القطع، لكن بياناتها محفوظة الحقوق وغير متاحة للتحميل، ولا تتضمن بيانات الأمانة المفتوحة طبقة للقطع أو استخدامات الأراضي. لذلك يرسم المستخدم قطعته على الخريطة، وتوفر الواجهة رابطاً للبوابة الرسمية للتحقق.

## جمع الأدلة من مصادرها الرسمية

```bash
cd backend
python -m scripts.collect_guides      # ينزّل الملفات من روابطها الرسمية إلى data/guides/raw (لا تُرفع للمستودع)
python -m scripts.register_collected  # يسجلها في السجل بحالة "مجموع، بانتظار الاستخراج"
```

القائمة وروابطها في `data/guides/collect_manifest.json`. الإصدار والسنة مأخوذان من غلاف كل ملف. الدليل المجموع لا يدخل في التحليل حتى تُستخرج اشتراطاته ويُتحقق منها، وإذا كان له إصدار أحدث من المستخدم في التحليل يذكر التقرير ذلك صراحة.

## هيكل المستودع

```
backend/    FastAPI + LangGraph (gis, ingest, retrieval, rules, report, agent)
frontend/   React (Vite) + deck.gl
data/       سجل الأدلة، طبقات GIS، الفهرس (عينات تجريبية حالياً)
eval/       الأسئلة الذهبية وحالات التعارض وسكربت التقييم
docs/       المعمارية والحوكمة
```

## التشغيل

```bash
# Backend
cd backend
python -m venv .venv && .venv\Scripts\activate   # Windows
pip install -r requirements.txt
uvicorn app.main:app --reload            # http://localhost:8000/docs
pytest

# Frontend
cd frontend
npm install
npm run dev                              # http://localhost:5173
```

## الحزمة التقنية
Python, FastAPI, LangGraph, GeoPandas (EPSG:32638), ChromaDB, BM25, bge-m3, bge-reranker-v2-m3, PyMuPDF/pdfplumber, React, deck.gl.

## التقييم
10 أسئلة ذهبية، دقة الاستشهاد (الدليل + المادة + الصفحة)، و3 إلى 4 حالات تعارض معروفة. انظر `eval/`.

## استخراج الاشتراطات وقياس دقته

```bash
cd backend
python -m app.ingest.extract --method rules     # مستخرج أساسي بالقواعد، بدون نموذج لغوي
python -m app.ingest.extract --method llm       # Claude يقرأ صورة كل صفحة ونصها (ant auth login أو ANTHROPIC_API_KEY)
python ../eval/eval_extraction.py rules         # الاستدعاء والدقة مقابل data/guides/requirements
```
