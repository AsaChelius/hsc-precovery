"""Smoke test: find HSC visits covering one COSMOS position over time."""

from __future__ import annotations

from hsc_precovery.frames import visits_covering


def main() -> None:
    # COSMOS UltraDeep field center
    ra, dec = 150.10, 2.20
    print(f"Looking for HSC visits covering RA={ra}, Dec={dec} (any time, any band)")
    df = visits_covering(ra, dec, rerun="pdr3_dud", radius_arcsec=300)
    print(f"\nGot {len(df)} frames")
    if len(df):
        print(f"  bands: {sorted(df['band'].unique())}")
        print(f"  MJD range: {df['mjd'].min():.1f} - {df['mjd'].max():.1f}")
        print(f"  unique visits: {df['visit'].nunique()}")
        print()
        print("First 5:")
        print(df.head().to_string())


if __name__ == "__main__":
    main()
