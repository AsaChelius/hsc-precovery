"""HSC PDR3 image cutout client. Returns per-visit warp FITS for moving-object work."""

from __future__ import annotations

import io
import os
import tarfile
from dataclasses import dataclass

import requests

CUTOUT_URL = "https://hsc-release.mtk.nao.ac.jp/das_cutout/pdr3/cgi-bin/cutout"

LIST_HEADER = "#? rerun ra dec sw sh filter image mask variance type"


@dataclass
class CutoutResult:
    name: str         # filename inside the returned tar
    fits_bytes: bytes # raw FITS bytes


def _auth() -> tuple[str, str]:
    user = os.environ.get("HSC_USER")
    pw = os.environ.get("HSC_PASSWORD")
    if not user or not pw:
        raise RuntimeError("set HSC_USER and HSC_PASSWORD env vars")
    return user, pw


def _build_list(
    rects: list[tuple[float, float]],
    *,
    rerun: str,
    sw: str,
    sh: str,
    filter: str,
    file_type: str,
) -> str:
    lines = [LIST_HEADER]
    for ra, dec in rects:
        lines.append(
            f"{rerun} {ra} {dec} {sw} {sh} {filter} true false false {file_type}"
        )
    return "\n".join(lines) + "\n"


def fetch_warps(
    ra: float,
    dec: float,
    *,
    rerun: str = "pdr3_wide",
    filter: str = "HSC-I",
    sw: str = "20asec",
    sh: str = "20asec",
    timeout: int = 600,
) -> list[CutoutResult]:
    """Return per-visit warp FITS cutouts at (ra, dec) in the chosen filter.

    Each returned CutoutResult has the visit ID encoded in its filename
    (warp-HSC-I-{tract}-{patch}-{visit}.fits).
    """
    body = _build_list(
        [(ra, dec)], rerun=rerun, sw=sw, sh=sh, filter=filter, file_type="warp"
    )
    files = {"list": ("rects.txt", body, "text/plain")}
    r = requests.post(CUTOUT_URL, files=files, auth=_auth(), timeout=timeout)
    r.raise_for_status()
    if not r.content.startswith(b"\x1f\x8b") and len(r.content) < 4096:
        # not a tar; probably an HTML error page
        raise RuntimeError(f"unexpected response: {r.content[:300]!r}")

    results: list[CutoutResult] = []
    bio = io.BytesIO(r.content)
    with tarfile.open(fileobj=bio, mode="r|*") as tar:
        for info in tar:
            if not info.isreg():
                continue
            f = tar.extractfile(info)
            if f is None:
                continue
            results.append(CutoutResult(name=info.name, fits_bytes=f.read()))
    return results


def fetch_coadd(
    ra: float,
    dec: float,
    *,
    rerun: str = "pdr3_wide",
    filter: str = "HSC-I",
    sw: str = "20asec",
    sh: str = "20asec",
    timeout: int = 300,
) -> CutoutResult | None:
    """Coadd cutout at (ra, dec). One FITS file per call (per filter)."""
    body = _build_list(
        [(ra, dec)], rerun=rerun, sw=sw, sh=sh, filter=filter, file_type="coadd"
    )
    files = {"list": ("rects.txt", body, "text/plain")}
    r = requests.post(CUTOUT_URL, files=files, auth=_auth(), timeout=timeout)
    r.raise_for_status()

    bio = io.BytesIO(r.content)
    with tarfile.open(fileobj=bio, mode="r|*") as tar:
        for info in tar:
            if info.isreg():
                f = tar.extractfile(info)
                if f is not None:
                    return CutoutResult(name=info.name, fits_bytes=f.read())
    return None
