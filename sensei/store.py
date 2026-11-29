"""Supabase tables over PostgREST, through the Sprites Supabase connector.

On a Sprite the gateway injects the secret key. Off-Sprite, set
SUPABASE_REST=https://<ref>.supabase.co/rest/v1 and SUPABASE_KEY=<sb_secret_...>.
"""
import json
import os
import urllib.error
import urllib.parse
import urllib.request

REST = os.environ.get(
    "SUPABASE_REST",
    f"https://api.sprites.dev/v1/gateway/supabase/{os.environ.get('SUPABASE_CONN', '')}/rest/v1",
)
KEY = os.environ.get("SUPABASE_KEY")


class StoreError(Exception):
    pass


def in_list(values):
    """PostgREST `in` filter; values are quoted because repo names contain '/'."""
    return "in.(" + ",".join('"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"' for v in values) + ")"


def request(method, table, params=None, body=None, prefer=None):
    url = f"{REST}/{table}" + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None)
    req.add_header("Content-Type", "application/json")
    if prefer:
        req.add_header("Prefer", prefer)
    if KEY:
        req.add_header("apikey", KEY)
        req.add_header("Authorization", "Bearer " + KEY)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read()
            return json.loads(raw) if raw else []
    except urllib.error.HTTPError as e:
        raise StoreError(f"{method} {table}: {e.code} {e.read().decode(errors='replace')[:300]}") from e


def select(table, **params):
    return request("GET", table, params)


def upsert(table, rows, on_conflict):
    if rows:
        request("POST", table, {"on_conflict": on_conflict}, rows, "resolution=merge-duplicates,return=minimal")


def delete(table, **filters):
    request("DELETE", table, filters, prefer="return=minimal")


def update(table, values, **filters):
    request("PATCH", table, filters, values, "return=minimal")


def insert(table, rows):
    if rows:
        request("POST", table, None, rows, "return=minimal")
