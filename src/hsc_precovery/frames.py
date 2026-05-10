"""SQL queries against pdr3 `frame` tables — find HSC visits at (RA, Dec, MJD)."""

from __future__ import annotations

import pandas as pd

from hsc_precovery._http import HSCQuery


def visits_covering(
    ra_deg: float,
    dec_deg: float,
    *,
    mjd_min: float | None = None,
    mjd_max: float | None = None,
    rerun: str = "pdr3_wide",
    band: str | None = None,
    radius_arcsec: float = 600.0,
    client: HSCQuery | None = None,
) -> pd.DataFrame:
    """Return frame rows whose CCD footprint covers (ra, dec) within the time window.

    Uses a fast cone search around (ra, dec); the frame footprint is approximated
    as a disk of radius_arcsec around the CCD center. HSC CCDs are ~12 arcmin
    on a side, so 600 arcsec (= 10 arcmin) is a reasonable default.
    """
    client = client or HSCQuery(out_format="csv")
    radius_deg = radius_arcsec / 3600.0
    cos_dec = max(0.001, abs(__import__("math").cos(__import__("math").radians(dec_deg))))
    where = [
        f"ra2000 BETWEEN {ra_deg - radius_deg / cos_dec} AND {ra_deg + radius_deg / cos_dec}",
        f"dec2000 BETWEEN {dec_deg - radius_deg} AND {dec_deg + radius_deg}",
    ]
    if mjd_min is not None:
        where.append(f"mjd >= {mjd_min}")
    if mjd_max is not None:
        where.append(f"mjd <= {mjd_max}")
    if band is not None:
        where.append(f"band = '{band}'")

    sql = f"""
        SELECT visit, ccd, mjd, date_obs, ra2000, dec2000, band, exptime, maglimit
        FROM {rerun}.frame
        WHERE {' AND '.join(where)}
        ORDER BY mjd
        LIMIT 5000
    """
    return client.query(sql, skip_syntax_check=True)
