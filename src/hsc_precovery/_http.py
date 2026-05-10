"""HSC PDR3 catalog-jobs REST client. Submit SQL, poll, download CSV.

Mirrors the wire protocol of the official hscReleaseQuery.py:
JSON body, credential nested, clientVersion required.
"""

from __future__ import annotations

import json
import os
import time
from io import BytesIO

import pandas as pd
import requests

API_URL = "https://hsc-release.mtk.nao.ac.jp/datasearch/api/catalog_jobs"
CLIENT_VERSION = 20190514.1  # match the official tool's wire version


def _credential() -> dict[str, str]:
    user = os.environ.get("HSC_USER")
    pw = os.environ.get("HSC_PASSWORD")
    if not user or not pw:
        raise RuntimeError(
            "set HSC_USER and HSC_PASSWORD env vars (use the @local credentials)"
        )
    return {"account_name": user, "password": pw}


def _post(endpoint: str, payload: dict, *, timeout: int = 30) -> requests.Response:
    payload = dict(payload)
    payload["clientVersion"] = CLIENT_VERSION
    r = requests.post(
        f"{API_URL}/{endpoint}",
        data=json.dumps(payload),
        headers={"Content-type": "application/json"},
        timeout=timeout,
    )
    r.raise_for_status()
    return r


class HSCQuery:
    """submit -> poll -> download. All sync."""

    def __init__(
        self,
        release: str = "pdr3-citus-columnar",
        out_format: str = "csv.gz",
        nomail: bool = True,
    ) -> None:
        self.release = release
        self.out_format = out_format
        self.nomail = nomail
        self.credential = _credential()

    def submit(self, sql: str, *, skip_syntax_check: bool = False) -> dict:
        payload = {
            "credential": self.credential,
            "catalog_job": {
                "sql": sql,
                "out_format": self.out_format,
                "include_metainfo_to_body": True,
                "release_version": self.release,
            },
            "nomail": self.nomail,
            "skip_syntax_check": skip_syntax_check,
        }
        return _post("submit", payload).json()

    def status(self, job_id: str) -> dict:
        return _post("status", {"credential": self.credential, "id": job_id}).json()

    def wait(
        self, job_id: str, *, poll: float = 5.0, timeout: float = 1800
    ) -> dict:
        deadline = time.time() + timeout
        while time.time() < deadline:
            s = self.status(job_id)
            state = s.get("status")
            if state in ("done", "succeeded", "success"):
                return s
            if state in ("error", "failed", "cancelled"):
                raise RuntimeError(f"job {job_id} failed: {s}")
            time.sleep(poll)
        raise TimeoutError(f"job {job_id} not finished after {timeout}s")

    def download(self, job_id: str) -> pd.DataFrame:
        """HSC CSV has '# ...' metadata lines, last of which is the column header."""
        from io import StringIO
        import gzip

        r = _post("download", {"credential": self.credential, "id": job_id},
                  timeout=120)
        raw = (gzip.decompress(r.content) if self.out_format.endswith(".gz")
               else r.content)
        text = raw.decode("utf-8")
        lines = text.splitlines()

        # find the last line that starts with '#' — its content (after stripping)
        # is the comma-separated column header
        header_idx = max(
            (i for i, ln in enumerate(lines) if ln.lstrip().startswith("#")),
            default=-1,
        )
        if header_idx < 0:
            return pd.read_csv(StringIO(text))
        header = lines[header_idx].lstrip("#").strip()
        columns = [c.strip() for c in header.split(",")]
        body = "\n".join(lines[header_idx + 1:])
        if not body.strip():
            return pd.DataFrame(columns=columns)
        return pd.read_csv(StringIO(body), names=columns)

    def delete(self, job_id: str) -> None:
        try:
            _post("delete", {"credential": self.credential, "id": job_id}, timeout=15)
        except requests.RequestException:
            pass

    def query(self, sql: str, *, poll: float = 5.0, timeout: float = 1800,
              skip_syntax_check: bool = False) -> pd.DataFrame:
        """One-shot submit + wait + download. Cleans up the job at the end."""
        job = self.submit(sql, skip_syntax_check=skip_syntax_check)
        jid = job["id"]
        try:
            self.wait(jid, poll=poll, timeout=timeout)
            return self.download(jid)
        finally:
            self.delete(jid)
