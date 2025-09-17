# df2openapi.py
from __future__ import annotations
from typing import Dict, Any, Iterable, Optional, List, Tuple
import pandas as pd

# ---------- core mapping ----------

def _json_schema_for_series(
    s: pd.Series,
    enum_threshold: int = 16,
    object_enum_from_values: bool = False,   # NEW: opt-in
) -> Dict[str, Any]:
    """Map a pandas Series dtype/values to a JSON Schema snippet."""

    # Categories -> enum immediately
    if pd.api.types.is_categorical_dtype(s.dtype):
        cats = [str(v) for v in s.cat.categories.tolist()]
        return {"type": "string", "enum": cats}

    # Booleans
    if pd.api.types.is_bool_dtype(s.dtype):
        return {"type": "boolean"}

    # Integers
    if pd.api.types.is_integer_dtype(s.dtype):
        return {"type": "integer"}

    # Floats / decimals
    if pd.api.types.is_float_dtype(s.dtype):
        return {"type": "number"}

    # Datetime (ns)
    if pd.api.types.is_datetime64_any_dtype(s.dtype):
        return {"type": "string", "format": "date-time"}

    # Date-like periods
    if pd.api.types.is_period_dtype(s.dtype):
        return {"type": "string", "format": "date"}

    # Objects/strings
    if pd.api.types.is_object_dtype(s.dtype) or pd.api.types.is_string_dtype(s.dtype):
        if object_enum_from_values:
            uniques = s.dropna().unique()
            if 0 < len(uniques) <= enum_threshold:
                return {"type": "string", "enum": [str(v) for v in uniques.tolist()]}
        # default: plain string (no enum)
        return {"type": "string"}

    # Fallback
    return {"type": "string"}


def _nullable(js: Dict[str, Any]) -> Dict[str, Any]:
    """Return a copy with OpenAPI-style nullable (avoids anyOf UI unions)."""
    out = dict(js)
    out["nullable"] = True
    return out


def _build_schemas(
    df: pd.DataFrame,
    resource: str,
    id_col: str,
    required_policy: str = "none",
    enum_threshold: int = 16,
    object_enum_from_values: bool = False,         # NEW: pass-through
) -> Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any]]:

    assert id_col in df.columns, f"id_col '{id_col}' not in dataframe columns"

    view_props: Dict[str, Any] = {}
    create_props: Dict[str, Any] = {}
    patch_props: Dict[str, Any] = {}
    required_view = [id_col]
    required_create: List[str] = []

    for col in df.columns:
        js = _json_schema_for_series(
            df[col],
            enum_threshold=enum_threshold,
            object_enum_from_values=object_enum_from_values,
        )
        view_props[col] = js

        if col == id_col:
            continue

        create_props[col] = js
        if required_policy == "non_null" and not df[col].isna().any():
            required_create.append(col)

        # Patch: same type but nullable (NO anyOf)
        patch_props[col] = _nullable(js)

    ViewName = f"{resource.capitalize()}View"
    CreateName = f"{resource.capitalize()}Create"
    PatchName = f"{resource.capitalize()}Patch"

    view_schema = {"type": "object", "properties": view_props, "required": required_view, "title": ViewName}
    create_schema = {"type": "object", "properties": create_props, "required": required_create, "title": CreateName}
    patch_schema = {"type": "object", "properties": patch_props, "title": PatchName}

    return view_schema, create_schema, patch_schema

# ---------- public API ----------
def openapi_from_dataframe(
    df: pd.DataFrame, resource: str, id_col: str = "id", base_prefix: str = "/api", page_default: int = 0, size_default: int = 20, required_policy: str = "none", enum_threshold: int = 16,
    object_enum_from_values: bool = False,
) -> Dict[str, Any]:
    """
    Build an OpenAPI 3.1 spec for CRUD over a single resource backed by a dataframe.
    - resource: singular or plural is fine; path uses '/api/{resource}'
    - id_col: primary key column present in df
    """
    resource = resource.strip("/").lower()
    base = f"{base_prefix.rstrip('/')}/{resource}"

    view_schema, create_schema, patch_schema = _build_schemas(
        df, resource, id_col,
        required_policy=required_policy,
        enum_threshold=enum_threshold,
        object_enum_from_values=object_enum_from_values,   # NEW
    )

    ViewName = view_schema["title"]
    CreateName = create_schema["title"]
    PatchName = patch_schema["title"]
    PageName = f"Page_{ViewName}"

    # Query params for list: page/size + all non-id columns as optional filters
    q_params: List[Dict[str, Any]] = [
        {"name": "page", "in": "query", "required": False, "schema": {"type": "integer", "minimum": 0, "default": page_default}},
        {"name": "size", "in": "query", "required": False, "schema": {"type": "integer", "minimum": 1, "default": size_default}},
    ]
    for col in df.columns:
        if col == id_col: continue
        q_params.append({"name": col, "in": "query", "required": False, "schema": _json_schema_for_series(df[col], enum_threshold)})

    # Components
    components = {
        "schemas": {
            ViewName: view_schema,
            CreateName: create_schema,
            PatchName: patch_schema,
            PageName: {
                "type": "object",
                "required": ["items", "page", "size", "total"],
                "properties": {
                    "items": {"type": "array", "items": {"$ref": f"#/components/schemas/{ViewName}"}},
                    "page": {"type": "integer"},
                    "size": {"type": "integer"},
                    "total": {"type": "integer"},
                },
                "title": PageName,
            },
        }
    }

    # Paths
    paths = {
        base: {
            "get": {
                "summary": f"List {resource} (paged)",
                "parameters": q_params,
                "responses": {
                    "200": {"content": {"application/json": {"schema": {"$ref": f"#/components/schemas/{PageName}"}}}}
                },
            },
            "post": {
                "summary": f"Create {resource}",
                "requestBody": {
                    "required": True,
                    "content": {"application/json": {"schema": {"$ref": f"#/components/schemas/{CreateName}"}}},
                },
                "responses": {"200": {"content": {"application/json": {"schema": {"type": "string"}}}}},
            },
        },
        f"{base}/{{id}}": {
            "parameters": [
                {"name": "id", "in": "path", "required": True, "schema": {"oneOf": [{"type": "string"}, {"type": "integer"}]}}
            ],
            "get": {
                "summary": f"Get {resource} by id",
                "responses": {
                    "200": {"content": {"application/json": {"schema": {"$ref": f"#/components/schemas/{ViewName}"}}}},
                    "404": {},
                },
            },
            "put": {
                "summary": f"Update {resource}",
                "requestBody": {
                    "required": True,
                    "content": {"application/json": {"schema": {"$ref": f"#/components/schemas/{PatchName}"}}},
                },
                "responses": {"200": {"content": {"application/json": {"schema": {"type": "string"}}}}},
            },
            "delete": {"summary": f"Delete {resource}", "responses": {"204": {}}},
        },
    }

    spec: Dict[str, Any] = {
        "openapi": "3.1.0",
        "info": {"title": f"{resource.capitalize()} API (df)", "version": "1"},
        "servers": [],
        "paths": paths,
        "components": components,
    }
    return spec

def openapi_from_many(
    tables: Iterable[Tuple[str, pd.DataFrame, str]], base_prefix: str = "/api", page_default: int = 0, size_default: int = 20, required_policy: str = "none", enum_threshold: int = 16,
    object_enum_from_values: bool = False,  # NEW
) -> Dict[str, Any]:
    """
    Merge multiple (resource, df, id_col) into a single OpenAPI spec.
    """
    merged: Dict[str, Any] = {
        "openapi": "3.1.0",
        "info": {"title": "DataFrame APIs", "version": "1"},
        "servers": [],
        "paths": {},
        "components": {"schemas": {}},
    }

    for (resource, df, id_col) in tables:
        sub = openapi_from_dataframe(
            df, resource, id_col,
            base_prefix=base_prefix,
            page_default=page_default,
            size_default=size_default,
            required_policy=required_policy,
            enum_threshold=enum_threshold,
            object_enum_from_values=object_enum_from_values,  # NEW
        )

    # merge paths
    merged["paths"].update(sub["paths"])
    # merge schemas
    merged["components"]["schemas"].update(sub["components"]["schemas"])

    return merged

def write_openapi(spec: Dict[str, Any], out_path: str) -> None:
    """Write as JSON or YAML based on file extension."""
    if out_path.lower().endswith((".yml", ".yaml")):
        try:
            import yaml  # type: ignore
        except Exception as e:
            raise RuntimeError("pip install pyyaml to write YAML") from e
        with open(out_path, "w", encoding="utf-8") as f:
            yaml.safe_dump(spec, f, sort_keys=False, allow_unicode=True)
    else:
        import json
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(spec, f, indent=2, ensure_ascii=False)
