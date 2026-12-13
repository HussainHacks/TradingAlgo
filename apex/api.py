"""Single-worker local paper desk. Never accepts broker URLs or credentials."""

import csv
from functools import lru_cache
import json
import logging
import os
import secrets
from collections import defaultdict, deque
from dataclasses import asdict
from threading import Lock
from time import monotonic
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.staticfiles import StaticFiles
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, generate_latest
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from .engine import Bar, Limits, Paper
from .study import ROOT, SYMBOLS, execute

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
attempts = defaultdict(deque)
busy = Lock()
hits = Counter("apex_calls", "Calls", ["status"])
killed = Gauge("apex_killed", "Internal paper stop latch")
log = logging.getLogger("uvicorn.error")


@lru_cache(maxsize=4)
def connect(path, capital):
    return Paper(path, capital=capital)


def ledger():
    ROOT.mkdir(exist_ok=True)
    return connect(
        os.getenv("APEX_LEDGER", str(ROOT / "paper.db")),
        capital=float(os.getenv("APEX_CAPITAL", "100000")),
    )


@app.middleware("http")
async def audit(request: Request, call_next):
    if request.url.path in ("/health", "/metrics"):
        seen = attempts[(request.url.path, request.client.host)]
        now = monotonic()
        while seen and seen[0] < now - 60:
            seen.popleft()
        if len(seen) >= 60:
            return Response(status_code=429)
        seen.append(now)
    try:
        response = await call_next(request)
    except Exception as error:
        log.error(json.dumps(dict(failure=type(error).__name__)))
        response = Response(
            '{"detail":"Operation unavailable. Check ledger and inputs."}',
            503,
            media_type="application/json",
        )
    hits.labels(str(response.status_code)).inc()
    if request.method != "GET" or response.status_code >= 400:
        log.info(
            json.dumps(
                dict(
                    method=request.method,
                    route=getattr(request.scope.get("route"), "path", "unknown"),
                    status=response.status_code,
                )
            )
        )
    response.headers.update(
        {
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; object-src 'none'",
        }
    )
    return response


async def auth(request: Request):
    value = request.headers.get("authorization", "").encode()
    admin = os.getenv("APEX_ADMIN", "")
    viewer = os.getenv("APEX_VIEW", "")
    if (
        len(admin) >= 24
        and admin != viewer
        and secrets.compare_digest(value, ("Bearer " + admin).encode())
    ):
        return "admin"
    times = attempts[request.client.host]
    now = monotonic()
    while times and times[0] < now - 60:
        times.popleft()
    if len(times) >= 90:
        raise HTTPException(429, "Rate limit")
    times.append(now)
    if (
        len(viewer) >= 24
        and viewer != admin
        and secrets.compare_digest(value, ("Bearer " + viewer).encode())
    ):
        return "viewer"
    raise HTTPException(401, "Access denied")


def require_admin(role=Depends(auth)):
    if role != "admin":
        raise HTTPException(403, "Administrator required")


@app.get("/health")
def health():
    s = ledger().snapshot()
    killed.set(int(s["killed"]))
    return {"status": "ok"}


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), headers={"Content-Type": CONTENT_TYPE_LATEST})


@app.get("/api/state")
def state(role=Depends(auth)):
    s = ledger().snapshot()
    runs = []
    for path in sorted(
        (ROOT / "runs").glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True
    )[:100]:
        try:
            r = json.loads(path.read_text(encoding="utf8"))
        except json.JSONDecodeError:
            continue
        runs.append(
            {k: v for k, v in r.items() if k not in ("curve", "folds", "results")}
            | {"base": r.get("results", [{}])[0]}
        )
    models = []
    if (ROOT / "ml.csv").exists():
        with (ROOT / "ml.csv").open() as f:
            models = list(csv.DictReader(f))
    return dict(
        role=role,
        paper=s,
        limits=asdict(Limits()),
        runs=runs,
        models=models,
        datasets=[k for k in SYMBOLS if (ROOT / (k + ".parquet")).exists()],
    )


@app.get("/api/runs/{key}")
def detail(key: str, role=Depends(auth)):
    if len(key) != 32 or any(x not in "0123456789abcdef" for x in key):
        raise HTTPException(404)
    path = ROOT / "runs" / (key + ".json")
    if not path.exists():
        raise HTTPException(404)
    return json.loads(path.read_text(encoding="utf8"))


@app.post("/api/kill", dependencies=[Depends(require_admin)])
def stop():
    ledger().kill()
    killed.set(1)
    return {"killed": True}


@app.post("/api/study/{symbol}/{strategy}", dependencies=[Depends(require_admin)])
def study(
    symbol: Literal["BTCUSDT", "ETHUSDT"], strategy: Literal["trend", "reversion"]
):
    if not busy.acquire(False):
        raise HTTPException(409, "Study running")
    try:
        return {"id": execute(symbol, strategy)["id"]}
    finally:
        busy.release()


class Tick(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    timestamp: AwareDatetime
    symbol: Literal["BTC/USD", "ETH/USD"]
    open: float
    high: float
    low: float
    close: float
    volume: float
    target: float | None = Field(default=None, ge=0, le=0.1)


@app.post("/api/paper", dependencies=[Depends(require_admin)])
def step(tick: Tick):
    try:
        ledger().step(Bar(**tick.model_dump(exclude={"target"})), tick.target)
    except ValueError:
        raise HTTPException(422, "Rejected paper observation")
    return {"accepted": True}


app.mount("/", StaticFiles(directory="web/dist", html=True, check_dir=False))
