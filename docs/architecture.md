# المعمارية

```
React (Vite) + deck.gl  ──HTTP──>  FastAPI  ──>  LangGraph agent
                                               │
   locate_parcel (GeoPandas sjoin, EPSG:32638) ┤
   select_guides (registry + versioning)       ┤
   retrieve (BM25 + bge-m3/ChromaDB + rerank)  ┤
   extract_requirements (structured table)     ┤
   compare (rules.yaml → متكامل/متعارض/يحتاج تفسير)┤
   report (Arabic, cited, audit trail)         ┘
```

| المسار | الوظيفة |
|---|---|
| `backend/app/gis` | التقاطع المكاني |
| `backend/app/ingest` | قراءة PDF وإدارة النسخ |
| `backend/app/retrieval` | البحث الهجين وإعادة الترتيب |
| `backend/app/rules` | القواعد الثابتة والتصنيف |
| `backend/app/report` | التقرير وسجل التدقيق |
| `backend/app/agent` | رسم LangGraph |
| `frontend/src/pages` | صفحات الواجهة |
| `eval/` | التقييم |
