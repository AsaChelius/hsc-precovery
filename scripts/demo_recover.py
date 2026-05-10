"""End-to-end recovery demo: predict track, find frames, fetch warps, plot the cutouts.

For asteroid (23400), find HSC frames covering its predicted track in COSMOS,
fetch per-visit warp cutouts at the predicted positions, and render a panel
showing what's at the predicted spot in each exposure.
"""

from __future__ import annotations

import io
import re
import sys
from typing import cast

import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np
from astropy.io import fits
from astropy.visualization import ZScaleInterval, ImageNormalize

from hsc_precovery.cutout import fetch_warps
from hsc_precovery.precovery import find_matches

DESIGNATION = sys.argv[1] if len(sys.argv) > 1 else "23400"
OUT_PNG = f"hsc_precovery_{DESIGNATION}.png"
N_PANELS = 6  # how many cutouts to render
CUTOUT_HALF_ARCSEC = 15.0


def _open_fits(blob: bytes) -> tuple[np.ndarray, fits.Header]:
    with fits.open(io.BytesIO(blob)) as hdul:
        # Warp files have IMAGE in ext 1
        for hdu in hdul:
            if hdu.is_image and hdu.data is not None and hdu.data.ndim == 2:
                return hdu.data.astype(np.float32), hdu.header
    raise RuntimeError("no 2D image hdu in warp")


def main() -> None:
    print(f"Searching HSC for asteroid ({DESIGNATION}) ...")
    eph, matches = find_matches(
        DESIGNATION,
        start_mjd=56700.0, stop_mjd=58900.0, step_days=1.0,
        rerun="pdr3_dud", max_visits=N_PANELS, verbose=True,
    )
    if not matches:
        sys.exit("no matches")

    print(f"\nGot {len(matches)} frame matches; fetching warp cutouts ...")
    panels = []
    for i, m in enumerate(matches[:N_PANELS]):
        print(f"  [{i+1}/{N_PANELS}] visit={m.visit} band={m.band} mjd={m.mjd:.2f}")
        sw = sh = f"{int(2 * CUTOUT_HALF_ARCSEC)}asec"
        try:
            warps = fetch_warps(m.pred_ra_deg, m.pred_dec_deg,
                                 rerun="pdr3_dud", filter=m.band, sw=sw, sh=sh)
        except Exception as e:
            print(f"    fetch failed: {e}")
            continue
        # find warp matching this visit
        match_warp = None
        for w in warps:
            mres = re.search(r"warp-(\d+)\.fits", w.name)
            if mres and int(mres.group(1)) == m.visit:
                match_warp = w
                break
        if match_warp is None:
            print(f"    no warp-{m.visit}.fits in returned tar")
            continue
        try:
            data, _hdr = _open_fits(match_warp.fits_bytes)
        except Exception as e:
            print(f"    fits parse failed: {e}")
            continue
        panels.append((m, data))

    if not panels:
        sys.exit("no warp cutouts retrieved")

    n = len(panels)
    cols = min(3, n)
    rows = (n + cols - 1) // cols
    fig, axes = plt.subplots(rows, cols, figsize=(4 * cols, 4 * rows + 0.5))
    axes_flat = np.atleast_1d(axes).ravel()

    for ax, (m, data) in zip(axes_flat, panels):
        norm = ImageNormalize(data, interval=ZScaleInterval())
        ax.imshow(data, cmap="gray", norm=norm, origin="lower")
        # mark center (predicted asteroid position)
        cy, cx = data.shape[0] / 2, data.shape[1] / 2
        circ = mpatches.Circle((cx, cy), 8, fill=False,
                                color="red", lw=1.2, alpha=0.85)
        ax.add_patch(circ)
        ax.set_title(f"visit {m.visit}  {m.band}\n{m.date_obs}  pred V={m.pred_mag:.1f}",
                     fontsize=9)
        ax.set_xticks([]); ax.set_yticks([])

    for ax in axes_flat[n:]:
        ax.axis("off")

    fig.suptitle(
        f"HSC precovery of asteroid ({DESIGNATION}) in COSMOS, Jan 2016\n"
        f"Red circle = JPL-predicted position; cutouts are 30\" wide",
        fontsize=11,
    )
    fig.tight_layout()
    fig.savefig(OUT_PNG, dpi=140)
    print(f"\nSaved {OUT_PNG}")


if __name__ == "__main__":
    main()
