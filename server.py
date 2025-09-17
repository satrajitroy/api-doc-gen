# server_pluggable.py
from __future__ import annotations
import os
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from storage import Storage
from plugin_loader import load_storage_from_env
from gen_api_doc import openapi_from_dataframe
import settings as cfg

store: Storage = load_storage_from_env()
app = FastAPI(title=f"{store.resource().capitalize()} API (plug)", version="1")

# CORS for dev
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"], allow_headers=["*"], allow_credentials=True,
)

# Serve spec generated from the current dataframe (includes new columns after edits)
@app.get("/api.json")
def openapi_json():
    spec = openapi_from_dataframe(
        df=store.dataframe(), resource=store.resource(), id_col=store.id_col(),
        base_prefix="/api", page_default=0, size_default=20
    )
    return spec

BASE = f"/api/{store.resource()}"

@app.get(BASE)
def list_items(request: Request, page:int=Query(0, ge=0), size:int=Query(20, ge=1)):
    filters = dict(request.query_params)
    filters.pop("page", None); filters.pop("size", None)
    items, total = store.list(page=page, size=size, filters=filters)
    return {"items": items, "page": page, "size": size, "total": total}

@app.get(f"{BASE}/{{id}}")
def get_item(id:str):
    row = store.get(id)
    if row is None: raise HTTPException(status_code=404)
    return row

@app.post(BASE)
def create_item(body:dict):
    id_ = store.create(body)
    store.persist()
    return id_

@app.put(f"{BASE}/{{id}}")
def update_item(id:str, body:dict):
    try:
        id_ = store.update(id, body)
    except KeyError:
        raise HTTPException(status_code=404)
    store.persist()
    return id_

@app.delete(f"{BASE}/{{id}}", status_code=204)
def delete_item(id:str):
    ok = store.delete(id)
    if not ok: raise HTTPException(status_code=404)
    store.persist()
    return

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("server:app", host=cfg.HOST, port=cfg.PORT, reload=True)