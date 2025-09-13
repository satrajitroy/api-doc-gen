# storage_csv.py
from __future__ import annotations
import pandas as pd, threading, uuid, tempfile, os
from typing import Dict, Tuple, Optional, List

class CsvStorage:
    def __init__(self, *, path:str, resource:str, id_col:str):
        self._path, self._resource, self._id = path, resource.lower(), id_col
        self._lock = threading.Lock()
        try:
            df = pd.read_csv(self._path)
        except FileNotFoundError:
            df = pd.DataFrame(columns=[self._id])
        if self._id not in df.columns:
            df[self._id] = [str(uuid.uuid4()) for _ in range(len(df))]
        df[self._id] = df[self._id].astype(str)
        self._df = df

    def resource(self): return self._resource
    def id_col(self): return self._id
    def dataframe(self): return self._df

    def _apply_filters(self, df, filters):
        out = df
        for k, v in filters.items():
            if k not in out.columns: continue
            s = out[k]
            if pd.api.types.is_string_dtype(s.dtype) or pd.api.types.is_object_dtype(s.dtype):
                out = out[s.astype(str).str.contains(str(v), case=False, na=False)]
            else:
                out = out[s.astype(str) == str(v)]
        return out

    def list(self, *, page:int, size:int, filters:Dict[str,str]) -> Tuple[List[dict], int]:
        with self._lock:
            filt = self._apply_filters(self._df, filters)
            start = page * size
            items = filt.iloc[start:start+size] if start < len(filt) else filt.iloc[0:0]
            return items.fillna(value=None).to_dict("records"), int(len(filt))

    def get(self, id:str) -> Optional[dict]:
        with self._lock:
            sub = self._df[self._df[self._id] == str(id)]
            if sub.empty: return None
            return sub.iloc[0].fillna(value=None).to_dict()

    def create(self, body:dict) -> str:
        with self._lock:
            new_id = str(body.get(self._id) or uuid.uuid4())
            row = {col: body.get(col) for col in self._df.columns if col != self._id}
            row[self._id] = new_id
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
        # atomic-ish write
        with self._lock:
            tmp = self._path + ".tmp"
            self._df.to_csv(tmp, index=False)
            os.replace(tmp, self._path)
