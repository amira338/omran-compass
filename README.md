# بوصلة العمران (Omran Compass)

وكيل ذكاء اصطناعي يحلل الأدلة والاشتراطات العمرانية في الرياض: يحدد الأدلة السارية على قطعة الأرض، ويستخرج الاشتراطات الرقمية، ويصنفها (متكامل / متعارض / يحتاج تفسير من الجهة المختصة)، ويصدر تقريراً عربياً موثقاً بالمصدر مع سجل تدقيق ونموذج ثلاثي الأبعاد للغلاف المسموح.

> التقرير استرشادي. الوكيل لا يحسم التعارض بل يحيله للجهة المختصة. لا يتم حفظ بيانات المستخدم. انظر [docs/governance.md](docs/governance.md).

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
