#!/usr/bin/env python3
"""Thin storage adapter for Signal Desk (Supabase Postgres REST or Airtable).

Controlled by STORAGE_BACKEND env var ("airtable" default, or "supabase").
Returns and accepts Airtable-shaped records: {"id": str, "fields": dict},
so downstream scripts (espn_sync, picks, close_grade, calibrate, snapshot,
splash_pricecheck) can switch backends without changing business logic.
"""
from __future__ import annotations

import copy
import gzip
import datetime as dt
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
import uuid
from typing import Callable

TABLE_MAP = {
    "tbl3tFHFhvyNMpksE": "signal_desk_ledger",
    "ledger": "signal_desk_ledger",
    "signal_desk_ledger": "signal_desk_ledger",
    "tblTqY4CnU08ce1s9": "model_parameters",
    "params": "model_parameters",
    "model_parameters": "model_parameters",
    "tblN7NyoPdOve792d": "calibration_log",
    "calibration": "calibration_log",
    "calibration_log": "calibration_log",
}

_CACHE: dict[tuple[str, tuple[tuple[str, str], ...]], list[dict]] = {}

_ALLOWED_SERVER_FILTER_KEYS = {
    "id",
    "league",
    "game_date",
    "record_type",
    "espn_event_id",
    "fields->>Date",
    "fields->>League",
    "fields->>Record Type",
    "fields->>ESPN Event ID",
    "fields->>Status",
}


def clear_cache(table: str | None = None) -> None:
    if table is None:
        _CACHE.clear()
        return
    pg = table_name(table)
    for k in [key for key in _CACHE if key[0] == pg]:
        _CACHE.pop(k, None)



def backend() -> str:
    return (os.environ.get("STORAGE_BACKEND") or "supabase").strip().lower()


def table_name(table: str) -> str:
    return TABLE_MAP.get(table, table)


def _http(url: str, headers: dict, method: str = "GET", payload=None) -> str:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw_bytes = resp.read()
            enc = (resp.headers.get("Content-Encoding") or "").lower()
            if "gzip" in enc:
                raw_bytes = gzip.decompress(raw_bytes)
            return raw_bytes.decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")[:500]
        raise RuntimeError(f"HTTP {exc.code} from {urllib.parse.urlparse(url).netloc}: {body}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Network error contacting {urllib.parse.urlparse(url).netloc}: {exc.reason}") from exc


def _sb_config() -> tuple[str, str]:
    url = (os.environ.get("SUPABASE_URL") or "").strip().rstrip("/")
    key = (os.environ.get("SUPABASE_SERVICE_KEY") or "").strip()
    if url and not url.startswith(("http://", "https://")):
        url = "https://" + url
    if not (url and key):
        raise RuntimeError("SUPABASE_URL and SUPABASE_SERVICE_KEY must be set when STORAGE_BACKEND=supabase")
    return url, key


def _sb_headers(key: str, extra: dict | None = None) -> dict:
    h = {
        "apikey": key,
        "Content-Type": "application/json",
    }
    # Legacy JWT service_role keys require Authorization: Bearer; modern sb_secret_ keys must use apikey only.
    if key.count(".") == 2:
        h["Authorization"] = f"Bearer {key}"
    if extra:
        h.update(extra)
    return h


def _to_sb_row(pg_table: str, rec: dict) -> dict:
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    fields = dict(rec.get("fields") or {})
    rid = str(rec.get("id") or f"rec_{uuid.uuid4().hex[:14]}")
    row: dict = {"id": rid, "updated_at": now, "fields": fields}
    if pg_table == "signal_desk_ledger":
        row["league"] = fields.get("League") or None
        raw_date = str(fields.get("Date") or "").strip()
        row["game_date"] = raw_date[:10] if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw_date[:10]) else None
        row["record_type"] = fields.get("Record Type") or "Game"
        ev_id = fields.get("ESPN Event ID")
        row["espn_event_id"] = str(ev_id) if ev_id is not None else None
    elif pg_table == "model_parameters":
        row["league"] = str(fields.get("League") or rid)
    return row


def list_records(
    table: str,
    *,
    base: str | None = None,
    token: str | None = None,
    airtable_formula: str | None = None,
    filter_fn: Callable[[dict], bool] | None = None,
    server_filters: dict[str, str] | None = None,
) -> list[dict]:
    if backend() == "supabase":
        url, key = _sb_config()
        pg = table_name(table)
        filter_items: list[tuple[str, str]] = []
        if server_filters is not None:
            for k, v in sorted(server_filters.items()):
                if k not in _ALLOWED_SERVER_FILTER_KEYS:
                    raise ValueError(f"Disallowed server_filters key: {k!r}")
                filter_items.append((k, str(v)))
        cache_key = (pg, tuple(filter_items))
        if cache_key in _CACHE:
            cached = copy.deepcopy(_CACHE[cache_key])
            return [r for r in cached if filter_fn(r)] if filter_fn else cached
        qs = ["select=id,fields", "order=id.asc"]
        for k, v in filter_items:
            qs.append(urllib.parse.quote(k, safe="->") + "=" + urllib.parse.quote(v, safe="(),.*:-_"))
        query_str = "&".join(qs)
        out: list[dict] = []
        page_size = 1000
        start = 0
        while True:
            hdrs = _sb_headers(key, {"Range": f"{start}-{start + page_size - 1}", "Accept-Encoding": "gzip"})
            raw = _http(f"{url}/rest/v1/{pg}?{query_str}", hdrs)
            batch = json.loads(raw) if raw.strip() else []
            for r in batch:
                out.append({"id": r["id"], "fields": r.get("fields") or {}})
            if len(batch) < page_size:
                break
            start += page_size
        _CACHE[cache_key] = copy.deepcopy(out)
        result = copy.deepcopy(out)
        return [r for r in result if filter_fn(r)] if filter_fn else result

    # Default: Airtable
    b = base or os.environ.get("AIRTABLE_BASE_ID", "").strip()
    t = token or os.environ.get("AIRTABLE_TOKEN", "").strip()
    hdrs = {"Authorization": f"Bearer {t}", "Content-Type": "application/json"}
    out, offset = [], None
    while True:
        qs = ["pageSize=100"]
        if airtable_formula:
            qs.append("filterByFormula=" + urllib.parse.quote(airtable_formula))
        if offset:
            qs.append("offset=" + urllib.parse.quote(offset, safe=""))
        page = json.loads(_http(f"https://api.airtable.com/v0/{b}/{table}?" + "&".join(qs), hdrs))
        out.extend(page.get("records", []))
        offset = page.get("offset")
        if not offset:
            break
    return [r for r in out if filter_fn(r)] if filter_fn else out


def upsert_records(table: str, records: list[dict], *, base: str | None = None, token: str | None = None) -> int:
    if not records:
        return 0
    if backend() == "supabase":
        url, key = _sb_config()
        pg = table_name(table)
        hdrs = _sb_headers(key, {"Prefer": "resolution=merge-duplicates,return=minimal"})
        rows = [_to_sb_row(pg, r) for r in records]
        for i in range(0, len(rows), 100):
            _http(f"{url}/rest/v1/{pg}", hdrs, "POST", rows[i : i + 100])
        clear_cache(pg)
        return len(rows)
    patch_records(table, records, base=base, token=token)
    return len(records)


def patch_records(table: str, updates: list[dict], *, base: str | None = None, token: str | None = None) -> None:
    if not updates:
        return
    if backend() == "supabase":
        url, key = _sb_config()
        pg = table_name(table)
        ids = [str(u["id"]) for u in updates if u.get("id")]
        existing: dict[str, dict] = {}
        for i in range(0, len(ids), 100):
            chunk = ",".join(urllib.parse.quote(x, safe="") for x in ids[i : i + 100])
            raw = _http(f"{url}/rest/v1/{pg}?select=id,fields&id=in.({chunk})", _sb_headers(key))
            for r in json.loads(raw) if raw.strip() else []:
                existing[r["id"]] = dict(r.get("fields") or {})
        merged = []
        for u in updates:
            rid = str(u["id"])
            cur = dict(existing.get(rid, {}))
            cur.update(u.get("fields") or {})
            merged.append({"id": rid, "fields": cur})
        upsert_records(table, merged)
        return

    b = base or os.environ.get("AIRTABLE_BASE_ID", "").strip()
    t = token or os.environ.get("AIRTABLE_TOKEN", "").strip()
    hdrs = {"Authorization": f"Bearer {t}", "Content-Type": "application/json"}
    for i in range(0, len(updates), 10):
        _http(f"https://api.airtable.com/v0/{b}/{table}", hdrs, "PATCH",
              {"records": updates[i : i + 10], "typecast": True})


def create_records(table: str, records: list[dict], *, base: str | None = None, token: str | None = None) -> None:
    if not records:
        return
    if backend() == "supabase":
        upsert_records(table, records)
        return
    b = base or os.environ.get("AIRTABLE_BASE_ID", "").strip()
    t = token or os.environ.get("AIRTABLE_TOKEN", "").strip()
    hdrs = {"Authorization": f"Bearer {t}", "Content-Type": "application/json"}
    for i in range(0, len(records), 10):
        _http(f"https://api.airtable.com/v0/{b}/{table}", hdrs, "POST",
              {"records": records[i : i + 10], "typecast": True})
