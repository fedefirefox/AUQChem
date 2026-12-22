# XC-001: pyxchem `&dta` passes `-scatlabel`, which `ComputeProjections` ignores, so only window 1 is projected
- **Program / version:** XCHEM 2.0.0 (`bb0846c1`); `pyxchem/xchem_input_generators.py`
  (`ComputePhotoelectronSpectrumDTA_input`), `pyxchem/steps/dta.py`, `srcScat/ComputeProjections/src/main.f90`.
- **Found:** 2026-12-21, a water run with three scattering windows (X–A, A–B, above B; xchem skill).
- **Status:** confirmed. Upstream: not reported.
- **Symptom:** with several `&scatteringstates` windows (`scatLabel` 1, 2, 3), `&dta` with `scatLabel = 2` ends
  normally but writes no amplitudes for window 2. It writes window 1's `DipoleTransAmp*_FromBoxState_<i>_1` again,
  with no error or warning.
- **Cause:** with `cm = spec`, `&dta` runs `ComputeProjections` for every `trans` except `cc` (`dta.py`), including
  pyxchem's default `trans = cb` (`xchem_keywords.py`), which the water runs used. The command line comes from
  `ComputePhotoelectronSpectrumDTA_input`, which appends `-scatlabel <scatLabel>`. `ComputeProjections` declares only
  `-scatlabellist` (`main.f90:242`, a colon-separated list, default `1`), so the label falls back to `1`.
- **Effect:** every window except the first silently has no bound–continuum amplitudes. Partial cross sections above
  the second threshold are then missing, or are window 1's if the files are read by label without checking energies.
- **Workaround:** after the scattering states of all windows exist, call the program directly, once per gauge and
  axis, from `xchem_data/ccm/`:
  `$XCHEM/bin/ComputeProjections -pif Xchem -mult <m> -scatlabellist 1:2:3 -ccfile .ccf -axis <x|y|z> -gau <l|v> -sym <s> -boxi <i> -od ./DipoleTransitions/`.
  - Take `-mult` and `-sym` from what pyxchem prints for `&scatteringstates` in its output (water: `-mult 1 -sym A`,
    since `&rdm forceC1` defaults to T).
  - The program loads the windows in order and, for each label, writes every window loaded so far. The last label's
    file (`..._3`) therefore holds all three, and `xchem_xs.py --merged 3` reads it window by window.
- **Upstream fix:** in `ComputePhotoelectronSpectrumDTA_input`, write `-scatlabellist` with the labels joined by `:`.
  `scatLabel` is an array keyword, so the generator's `.format(input_dict['scatLabel'])` would print the Python list
  (`['3']`). The continuum–continuum generator of the same file (`ComputeConConDipoleTransitions_input`) already does
  the join.
- **Check [validated 21 Dec 2026, water l ≤ 2]:**
  - On the three-window test run (60 energies per window), `ComputeProjections ... -scatlabel 2 -od <scratch>` exits 0
    after 1 s and writes only `..._1`, byte-identical to window 1's file from `-scatlabellist 1:2:3`.
  - With the workaround, the `_1`, `_2` and `_3` files grow as 1, 2 and 3 windows (39, 113 and 224 kB per axis at 80
    energies), and each window's open-channel count matches its `scat<label>.info`.
