from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.routers import (
    alerts, audit, auth, cases, detection, entities, evidence, graph, ingestion, lab, ml, narrative, overview, rules, screening, transactions,
)

app = FastAPI(title="Financial Crime Intelligence Platform API")
app.include_router(auth.router, prefix="/auth", tags=["auth"])
app.include_router(audit.router, prefix="/audit", tags=["audit"])
app.include_router(overview.router, prefix="/overview", tags=["overview"])
app.include_router(ingestion.router, prefix="/ingestion", tags=["ingestion"])
app.include_router(transactions.router, prefix="/transactions", tags=["transactions"])
app.include_router(detection.router, prefix="/detection", tags=["detection"])
app.include_router(ml.router, prefix="/ml", tags=["ml"])
app.include_router(lab.router, prefix="/lab", tags=["lab"])
app.include_router(alerts.router, prefix="/alerts", tags=["alerts"])
app.include_router(cases.router, prefix="/cases", tags=["cases"])
app.include_router(evidence.router, prefix="/cases", tags=["evidence"])
app.include_router(entities.router, prefix="/entities", tags=["entities"])
app.include_router(narrative.case_router, prefix="/cases", tags=["narrative"])
app.include_router(narrative.router, prefix="/narratives", tags=["narrative"])
app.include_router(narrative.log_router, prefix="/ai-usage-log", tags=["narrative"])
app.include_router(graph.router, prefix="/graph", tags=["graph"])
app.include_router(graph.entity_router, prefix="/entities", tags=["graph"])
app.include_router(screening.router, prefix="/screening", tags=["screening"])
app.include_router(rules.router, prefix="/rules", tags=["rules"])

# The Vite dev server runs on a different origin than the API, so the browser
# needs an explicit CORS allow (CORS_ORIGINS in .env).
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
