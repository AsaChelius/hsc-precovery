"""JPL Horizons wrapper. Predicted RA/Dec for solar-system objects at any time."""

from __future__ import annotations

from typing import Iterable

import numpy as np
import pandas as pd
from astropy.time import Time
from astroquery.jplhorizons import Horizons


def ephemeris(
    designation: str,
    times: Iterable[float] | Time,
    *,
    location: str = "568",  # Mauna Kea (Subaru)
) -> pd.DataFrame:
    """RA/Dec/magnitude at given MJDs. Default observer is Mauna Kea (568)."""
    if not isinstance(times, Time):
        times = Time(times, format="mjd")

    mjds = np.atleast_1d(times.mjd)
    # JPL chokes on long explicit epoch lists. Use a range query when the grid
    # is regular and large; fall back to explicit epochs for small lists.
    if len(mjds) > 75 and np.allclose(np.diff(mjds), mjds[1] - mjds[0]):
        step_d = float(mjds[1] - mjds[0])
        step = f"{int(step_d)}d" if step_d == int(step_d) else f"{int(step_d * 24)}h"
        epochs = {
            "start": Time(float(mjds[0]), format="mjd").iso[:10],
            "stop": Time(float(mjds[-1]) + 1e-6, format="mjd").iso[:10],
            "step": step,
        }
    else:
        epochs = times.jd.tolist()

    obj = Horizons(id=designation, location=location, epochs=epochs)
    eph = obj.ephemerides()

    mag = None
    for col in ("V", "Tmag", "Nmag"):
        if col in eph.colnames:
            mag = np.asarray(eph[col])
            break

    return pd.DataFrame(
        {
            "mjd": Time(np.asarray(eph["datetime_jd"]), format="jd").mjd,
            "ra_deg": np.asarray(eph["RA"]),
            "dec_deg": np.asarray(eph["DEC"]),
            "mag": mag,
            "delta_au": np.asarray(eph["delta"]),
            "r_au": np.asarray(eph["r"]),
        }
    )


def time_grid(start_mjd: float, stop_mjd: float, step_days: float) -> Time:
    n = int(np.floor((stop_mjd - start_mjd) / step_days)) + 1
    return Time(start_mjd + np.arange(n) * step_days, format="mjd")
