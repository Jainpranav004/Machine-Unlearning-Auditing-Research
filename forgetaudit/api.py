"""Optional HTTP backend. Run: uvicorn forgetaudit.api:app --reload"""
from fastapi import FastAPI
from pydantic import BaseModel, Field
from .report import write_reports
from .runner import Config, run_experiment

app = FastAPI(title="ForgetAudit", version="0.1.0")


class RunRequest(BaseModel):
    n_profiles: int = Field(10, ge=1, le=200)
    budget: int = Field(5, ge=1, le=20)
    seeds: list[int] = [0]
    llm: str = "mock"
    guess_rate: float = 0.15


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/audit/run")
def run(req: RunRequest):
    cfg = Config(n_profiles=req.n_profiles, budget=req.budget, seeds=req.seeds, llm=req.llm,
                 guess_rate=req.guess_rate, out_dir="results/api")
    records, rows, curve = run_experiment(cfg)
    report = write_reports(rows, curve, cfg)
    return {"summary": rows, "report_path": report, "runs": len(records)}
