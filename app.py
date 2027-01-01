from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from hedge import Experiment, simulate, stress_test

app = FastAPI(title="Hedge Replay")


@app.post("/api/experiment")
def experiment(settings: Experiment):
    return simulate(settings)


@app.post("/api/stress")
def stress(settings: Experiment):
    return stress_test(settings)


app.mount("/", StaticFiles(directory=Path(__file__).parent / "web", html=True))
