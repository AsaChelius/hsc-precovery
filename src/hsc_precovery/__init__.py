"""Find solar-system objects in Subaru HSC public archives via ephemeris precovery."""

from __future__ import annotations

from hsc_precovery._http import HSCQuery
from hsc_precovery.cutout import CutoutResult, fetch_coadd, fetch_warps
from hsc_precovery.ephemeris import ephemeris, time_grid
from hsc_precovery.frames import visits_covering
from hsc_precovery.precovery import (
    HSC_DUD_FIELDS,
    Match,
    fetch_warps_for_matches,
    find_matches,
)

__version__ = "0.1.0"

__all__ = [
    "CutoutResult",
    "HSCQuery",
    "HSC_DUD_FIELDS",
    "Match",
    "__version__",
    "ephemeris",
    "fetch_coadd",
    "fetch_warps",
    "fetch_warps_for_matches",
    "find_matches",
    "main",
    "time_grid",
    "visits_covering",
]


def main() -> None:
    print(f"hsc-precovery {__version__}")
    print("Set HSC_USER and HSC_PASSWORD env vars (use the @local credentials).")
