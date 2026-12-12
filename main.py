"""Run: uvicorn main:app --reload"""
from datetime import date
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

import matcher

app = FastAPI(title="Lost & found demo")


class SearchRequest(BaseModel):
    description: str = Field(min_length=3, max_length=500)
    lost_date: date
    station: str


@app.get("/")
def index():
    return FileResponse(Path(__file__).parent / "static" / "index.html")


@app.get("/api/stations")
def stations():
    return sorted(matcher.STATIONS)


@app.get("/api/items")
def items():
    return [{k: v for k, v in i.items() if k != "words"} for i in matcher.ITEMS]


@app.post("/api/search")
def search(req: SearchRequest):
    if req.station not in matcher.STATIONS:
        raise HTTPException(422, "Выберите станцию из списка")
    if req.lost_date > date.today():
        raise HTTPException(422, "Дата не может быть в будущем")
    message, matches = matcher.search(req.description, req.lost_date, req.station)
    return {"message": message, "matches": matches}