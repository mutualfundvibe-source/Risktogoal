from __future__ import annotations
from typing import Literal, Optional
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, confloat

# ----- Fixed assumptions (transparent, not advice) -----
INFLATION = 0.07  # 7% p.a.

RISK_SETTINGS = {
    "low":       {"horizon_years": 15, "planning_cagr": 0.10},   # Conservative
    "moderate":  {"horizon_years": 12, "planning_cagr": 0.125},  # Balanced
    "high":      {"horizon_years": 10, "planning_cagr": 0.145},  # Aggressive
}

# ----- Models -----
RiskLevel = Literal["low", "moderate,","moderate","high"]  # tolerate a comma-typo too

class Request(BaseModel):
    target_today: confloat(gt=0) = Field(..., description="Target corpus in today's ₹")
    existing_corpus: confloat(ge=0) = 0.0
    risk: RiskLevel

class Response(BaseModel):
    risk: str
    horizon_years: int
    planning_cagr: float
    inflation: float
    adjusted_target_future: float
    fv_existing: float
    sip_required: float
    verdict: Literal["no_sip_needed","sip_required"]
    notes: str

# ----- App -----
app = FastAPI(title="Risk to Goal Calculator API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tighten later to your domains
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/health")
def health():
    return {"status": "ok"}

def monthly_rate(annual: float) -> float:
    return (1.0 + annual) ** (1.0 / 12.0) - 1.0

@app.post("/risk-to-goal/sip-required", response_model=Response)
def sip_required(req: Request):
    # normalize typo "moderate," to "moderate"
    risk = "moderate" if req.risk.rstrip(",") == "moderate" else req.risk
    cfg = RISK_SETTINGS[risk]
    Y = int(cfg["horizon_years"])
    n = 12 * Y
    r = float(cfg["planning_cagr"])
    rm = monthly_rate(r)

    # 1) Inflation-adjusted target (future ₹)
    target_future = float(req.target_today) * ((1.0 + INFLATION) ** Y)

    # 2) FV of existing corpus (compounded monthly)
    fv_existing = float(req.existing_corpus) * ((1.0 + rm) ** n)

    # 3) Denominator for SIP FV: ((1+rm)^n - 1) / rm
    if rm == 0:
        denom = float(n)  # degenerate fallback (no growth)
    else:
        denom = (((1.0 + rm) ** n) - 1.0) / rm

    gap = max(0.0, target_future - fv_existing)
    sip_req = 0.0 if gap <= 0 else (gap / denom)

    verdict = "no_sip_needed" if sip_req <= 0 else "sip_required"
    notes = (
        f"Assumes inflation 7% p.a. for {Y} years and a planning return of {r*100:.1f}% p.a. "
        f"for the selected risk level. This is an educational estimate, not investment advice."
    )

    return Response(
        risk=risk,
        horizon_years=Y,
        planning_cagr=r,
        inflation=INFLATION,
        adjusted_target_future=target_future,
        fv_existing=fv_existing,
        sip_required=sip_req,
        verdict=verdict,
        notes=notes,
    )
