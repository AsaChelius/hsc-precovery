"""End-to-end demo: predict an asteroid's track, find HSC frames, fetch warps.

Picks a numbered main-belt asteroid and scans a 6-year window for any
HSC SSP exposures whose CCD covered the predicted position. Reports matches.
"""

from __future__ import annotations

import sys

from hsc_precovery.precovery import find_matches


def main() -> None:
    designation = sys.argv[1] if len(sys.argv) > 1 else "433"  # Eros default
    start_mjd = 56700.0  # 2014-02-13
    stop_mjd = 58900.0   # 2020-02-22

    print(f"Searching HSC for {designation} between MJD {start_mjd:.0f} and {stop_mjd:.0f} ...")
    eph, matches = find_matches(
        designation,
        start_mjd=start_mjd,
        stop_mjd=stop_mjd,
        step_days=1.0,
        rerun="pdr3_dud",
        frame_radius_arcsec=600.0,
        max_visits=20,
    )

    print(f"\nEphemeris: {len(eph)} predicted positions")
    print(f"  RA range:  {eph['ra_deg'].min():.2f} - {eph['ra_deg'].max():.2f} deg")
    print(f"  Dec range: {eph['dec_deg'].min():.2f} - {eph['dec_deg'].max():.2f} deg")
    print(f"  mag range: {eph['mag'].min():.1f} - {eph['mag'].max():.1f}")

    print(f"\nFound {len(matches)} HSC frame matches")
    for m in matches[:20]:
        print(
            f"  visit={m.visit:>6d}  ccd={m.ccd:>3d}  mjd={m.mjd:.2f}  "
            f"date={m.date_obs}  band={m.band}  "
            f"pred=({m.pred_ra_deg:.3f},{m.pred_dec_deg:.3f})  "
            f"pred_mag={m.pred_mag:.1f}  sep={m.sep_arcsec/60:.1f}'"
        )

    if not matches:
        print("\nNo matches found in HSC. Try a different object or longer window.")


if __name__ == "__main__":
    main()
