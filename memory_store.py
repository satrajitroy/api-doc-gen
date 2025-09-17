# storage_builtin.py
from __future__ import annotations

import json
import uuid, threading
import pandas as pd
from typing import Dict, Tuple, Optional, List

class MemoryStorage:
    def __init__(self, *, resource:str, id_col:str, df:pd.DataFrame|None=None):
        self._resource = resource.lower()
        self._id = id_col
        self._lock = threading.Lock()
        self._df = (df.copy() if df is not None else pd.DataFrame(columns=[id_col]))
        if self._id not in self._df.columns:
            self._df[self._id] = []
        self._df[self._id] = self._df[self._id].astype(str)

    # schema
    def resource(self) -> str: return self._resource
    def id_col(self) -> str: return self._id
    def dataframe(self) -> pd.DataFrame: return self._df

    # helpers
    def _apply_filters(self, df: pd.DataFrame, filters: Dict[str,str]) -> pd.DataFrame:
        out = df
        for k, v in filters.items():
            if k not in out.columns: continue
            s = out[k]
            if pd.api.types.is_string_dtype(s.dtype) or pd.api.types.is_object_dtype(s.dtype):
                out = out[s.astype(str).str.contains(str(v), case=False, na=False)]
            else:
                out = out[s.astype(str) == str(v)]
        return out

    # CRUD
    def list(self, *, page:int, size:int, filters:Dict[str,str]) -> Tuple[List[dict], int]:
        with self._lock:
            filt = self._apply_filters(self._df, filters)
            start = page * size
            items = filt.iloc[start:start+size] if start < len(filt) else filt.iloc[0:0]
            records = json.loads(items.to_json(orient="records", date_format="iso"))
            return records, int(len(filt))

    def get(self, id:str) -> Optional[dict]:
        with self._lock:
            sub = self._df[self._df[self._id] == str(id)]
            if sub.empty: return None
            return json.loads(sub.iloc[0].to_json(orient="records", date_format="iso"))

    def create(self, body:dict) -> str:
        with self._lock:
            new_id = str(body.get(self._id) or uuid.uuid4())
            row = {col: body.get(col) for col in self._df.columns if col != self._id}
            row[self._id] = new_id
            # add new columns on the fly
            for k, v in body.items():
                if k not in self._df.columns:
                    self._df[k] = None
                    row[k] = v
            self._df = pd.concat([self._df, pd.DataFrame([row])], ignore_index=True)
            return new_id

    def update(self, id:str, patch:dict) -> str:
        with self._lock:
            idx = self._df.index[self._df[self._id] == str(id)]
            if len(idx) == 0: raise KeyError(id)
            i = int(idx[0])
            for k in patch.keys():
                if k not in self._df.columns:
                    self._df[k] = None
            for k, v in patch.items():
                if k == self._id: continue
                self._df.at[i, k] = v
            return str(id)

    def delete(self, id:str) -> bool:
        with self._lock:
            before = len(self._df)
            self._df = self._df[self._df[self._id] != str(id)].reset_index(drop=True)
            return len(self._df) < before

    def persist(self) -> None:
        pass  # ephemeral
