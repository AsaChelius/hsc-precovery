"""Glue: predict an asteroid track, find HSC frames that cover it, fetch the warps."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

import numpy as np
import pandas as pd

from hsc_precovery._http import HSCQuery
from hsc_precovery.cutout import CutoutResult, fetch_warps
from hsc_precovery.ephemeris import ephemeris, time_grid
from hsc_precovery.frames import visits_covering


# HSC SSP DUD field bounding boxes (ra_min, ra_max, dec_min, dec_max), deg.
HSC_DUD_FIELDS: dict[str, tuple[float, float, float, float]] = {
    "COSMOS":  (149.4, 151.0,  1.5,  3.0),
    "DEEP2-3": (213.5, 215.5, 52.0, 54.0),
    "ELAIS-N1": (240.5, 243.5, 53.5, 56.5),
    "SXDS":    ( 33.0,  36.0, -5.5, -3.5),
}


def _angular_sep_arcsec(ra1: float, dec1: float, ra2: float, dec2: float) -> float:
    cos_dec = math.cos(math.radians(0.5 * (dec1 + dec2)))
    dra = (ra1 - ra2) * cos_dec
    ddec = dec1 - dec2
    return 3600.0 * math.hypot(dra, ddec)


@dataclass
class Match:
    field: str
    visit: int
    ccd: int
    mjd: float
    date_obs: str
    band: str
    pred_ra_deg: float
    pred_dec_deg: float
    pred_mag: float
    sep_arcsec: float


def _crossings(eph: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """For each DUD field, return the ephemeris rows where the asteroid was in it."""
    out: dict[str, pd.DataFrame] = {}
    for name, (ra_lo, ra_hi, dec_lo, dec_hi) in HSC_DUD_FIELDS.items():
        mask = (
            (eph["ra_deg"] >= ra_lo) & (eph["ra_deg"] <= ra_hi) &
            (eph["dec_deg"] >= dec_lo) & (eph["dec_deg"] <= dec_hi)
        )
        if mask.any():
            out[name] = eph.loc[mask].copy()
    return out


def find_matches(
    designation: str,
    *,
    start_mjd: float,
    stop_mjd: float,
    step_days: float = 1.0,
    rerun: str = "pdr3_dud",
    band: str | None = None,
    frame_radius_arcsec: float = 600.0,
    max_visits: int = 50,
    verbose: bool = True,
) -> tuple[pd.DataFrame, list[Match]]:
    """Find HSC frames that should contain the asteroid.

    Pipeline:
      1. Compute full ephemeris on [start_mjd, stop_mjd] grid (one JPL query).
      2. Find which HSC DUD fields the track crosses, and during what time
         windows.
      3. For each crossing, ONE SQL query against pdr3_*.frame restricted to
         that field box and time window.
      4. Match each frame to the predicted position at that frame's MJD.
    """
    grid = time_grid(start_mjd, stop_mjd, step_days)
    eph = ephemeris(designation, grid)
    if verbose:
        print(f"Ephemeris: {len(eph)} predicted positions for {designation}")
        print(f"  RA  range: {eph['ra_deg'].min():.2f} -> {eph['ra_deg'].max():.2f}")
        print(f"  Dec range: {eph['dec_deg'].min():.2f} -> {eph['dec_deg'].max():.2f}")

    crossings = _crossings(eph)
    if not crossings:
        if verbose:
            print("\nNo HSC DUD field crossings in this window.")
        return eph, []

    if verbose:
        print(f"\n{designation} entered {len(crossings)} DUD field(s):")
        for name, sub in crossings.items():
            print(f"  {name}: {len(sub)} ephemeris points,"
                  f" MJD {sub['mjd'].min():.0f} - {sub['mjd'].max():.0f}")

    client = HSCQuery(out_format="csv")
    matches: list[Match] = []

    for field_name, sub in crossings.items():
        ra_lo, ra_hi, dec_lo, dec_hi = HSC_DUD_FIELDS[field_name]
        m_lo, m_hi = float(sub["mjd"].min()) - 1, float(sub["mjd"].max()) + 1

        where = [
            f"ra2000  BETWEEN {ra_lo - 0.5} AND {ra_hi + 0.5}",
            f"dec2000 BETWEEN {dec_lo - 0.5} AND {dec_hi + 0.5}",
            f"mjd BETWEEN {m_lo} AND {m_hi}",
        ]
        if band:
            where.append(f"band = '{band}'")

        sql = f"""
            SELECT visit, ccd, mjd, date_obs, ra2000, dec2000, band, exptime, maglimit
            FROM {rerun}.frame
            WHERE {' AND '.join(where)}
            ORDER BY mjd
        """
        if verbose:
            print(f"\nQuerying {rerun}.frame for {field_name} ...")
        frames = client.query(sql, skip_syntax_check=True)
        if verbose:
            print(f"  got {len(frames)} frames in window")
        if frames.empty:
            continue

        # Index ephemeris for interpolation
        eph_mjd = eph["mjd"].to_numpy()
        eph_ra = eph["ra_deg"].to_numpy()
        eph_dec = eph["dec_deg"].to_numpy()
        eph_mag = eph["mag"].to_numpy()
        order = np.argsort(eph_mjd)
        eph_mjd, eph_ra, eph_dec, eph_mag = (
            eph_mjd[order], eph_ra[order], eph_dec[order], eph_mag[order]
        )

        seen_visits: set[int] = set()
        for _, fr in frames.iterrows():
            v = int(fr["visit"])
            if v in seen_visits:
                continue
            t = float(fr["mjd"])
            ra_pred = float(np.interp(t, eph_mjd, eph_ra))
            dec_pred = float(np.interp(t, eph_mjd, eph_dec))
            mag_pred = float(np.interp(t, eph_mjd, eph_mag))
            sep = _angular_sep_arcsec(
                ra_pred, dec_pred, float(fr["ra2000"]), float(fr["dec2000"])
            )
            if sep > frame_radius_arcsec:
                continue
            seen_visits.add(v)
            matches.append(Match(
                field=field_name,
                visit=v, ccd=int(fr["ccd"]),
                mjd=t, date_obs=str(fr["date_obs"]), band=str(fr["band"]),
                pred_ra_deg=ra_pred, pred_dec_deg=dec_pred,
                pred_mag=mag_pred, sep_arcsec=sep,
            ))
            if len(matches) >= max_visits:
                break

    return eph, matches


def fetch_warps_for_matches(
    matches: list[Match],
    *,
    rerun: str = "pdr3_dud",
    sw: str = "30asec",
    sh: str = "30asec",
) -> dict[int, CutoutResult]:
    """For each match, pull the per-visit warp at its predicted (ra, dec)."""
    out: dict[int, CutoutResult] = {}
    for m in matches:
        warps = fetch_warps(
            m.pred_ra_deg, m.pred_dec_deg,
            rerun=rerun, filter=m.band, sw=sw, sh=sh,
        )
        for w in warps:
            mres = re.search(r"warp-(\d+)\.fits", w.name)
            if mres and int(mres.group(1)) == m.visit:
                out[m.visit] = w
                break
    return out
