"""Brute-force scan a list of candidate asteroid/TNO designations.

For each, compute ephemeris over the HSC SSP window and check if its track
ever entered a DUD field. Report the first hit so we have a demo target.
"""

from __future__ import annotations

from hsc_precovery.ephemeris import ephemeris, time_grid
from hsc_precovery.precovery import HSC_DUD_FIELDS, _crossings

# Wide net: a few hundred MBAs. We need ones whose ecliptic-following orbit
# happens to put them on top of an HSC SSP DUD field during 2014-2020.
CANDIDATES = [str(n) for n in
               list(range(15000, 16000, 50))   # ~20 MBAs in the 15000s
             + list(range(20000, 25000, 100))  # ~50 in the 20000s
             + list(range(30000, 35000, 100))  # ~50 in the 30000s
             + list(range(50000, 55000, 100))  # ~50 in the 50000s
             + list(range(100000, 110000, 250))] # ~40 in 100000s

START, STOP, STEP = 56700.0, 58900.0, 1.0  # daily — catches brief crossings


def main() -> None:
    grid = time_grid(START, STOP, STEP)

    for d in CANDIDATES:
        try:
            eph = ephemeris(d, grid)
        except Exception as e:
            print(f"  {d}: ephemeris error: {type(e).__name__}")
            continue

        crossings = _crossings(eph)
        mag = float(eph["mag"].min()) if eph["mag"].notna().any() else float("nan")
        if crossings:
            fields = ", ".join(f"{n}({len(s)})" for n, s in crossings.items())
            print(f"HIT  {d:>8s}  mag_min={mag:.1f}  fields={fields}")
        else:
            print(f"     {d:>8s}  mag_min={mag:.1f}  no crossings")


if __name__ == "__main__":
    main()
