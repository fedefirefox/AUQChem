# ePolyScat scripts shipped with the skill (`skills/epolyscat/scripts/`)

Apache-2.0, Python 3.9+ with numpy (h5py for HDF5 output). No ePolyScat binary or cluster is needed for the
self-tests. Conventions behind every number: [conventions_and_outputs.md](conventions_and_outputs.md); gates:
[validation_and_pitfalls.md](validation_and_pitfalls.md).

| Script | Purpose | Usage | Self-test (registry name) |
|---|---|---|---|
| `eps_parse.py` | Completion gate; DumpIdy + GetCro → HDF5/JSON; gate B (σ and β rebuilt from the dumped elements with ePolyScat's own formula, coherent over symmetry blocks) | `status OUT... [--json]` (exit 0 only if all DONE); `parse OUT [--h5 F] [--json F]`; `check OUT [--rtol 1e-4]` (exit 1 mismatch, 2 nothing comparable) | `selftest`: CG coefficients, β = 2 for an s-like state, round trip and gate B on a synthetic output in the exact Fortran formats, status classes; < 1 s (`epolyscat_parse_selftest`) |
| `build_epolyscat.sh` | Archive → versioned tree; patches in name order (`PATCHES`); machine file `AuqGFortran.mk` (bash, `-fallow-argument-mismatch`, rpath OpenBLAS); wrapper generator (`bin/ePolyScat` + `ePolyScat_custom` link, only `$pe` expanded); `make all`, `make -k` error list on failure, `make testall`, `gate_a.txt` | `EPS_SRC=… EPS_PREFIX=… [EPS_PATCHES=…] [BLAS_DIR=…] [CPUFLAGS=…] [EPS_TESTS=0] bash build_epolyscat.sh build` inside a job | `selftest`: machine file, wrapper (no `$(...)`/backquote execution), patch logic, refusal outside a job; < 1 s (`epolyscat_build_selftest`) |
| `eps_inputs.py` | Molden + JSON spec → one input per ionized orbital group (all symmetry pairs, combined GetCro, DumpIdy) + `manifest.json`; occupation, IPot, symmetry and EMax checks | `orbitals MOLDEN`; `make SPEC.json [--out DIR] [--dry-run]` (never overwrites) | `selftest`: C1 and degenerate cases, command chain, refusals (`epolyscat_inputs_selftest`) |

## HDF5 layout (`eps_parse.py parse --h5`)
```
/records                     attrs: every "+ Data Record" echoed by the run
/dumpNNN                     attrs: ke_eV, photon_eV, scale (s_L, s_V), corrected
  /<k>_<cont>_<targ>_<total> attrs: cont, targ, total, ngroup, energy, lmax, nrdimtarg
     D [2L+1, L+1, 3, 2, nt] complex: (m+L, l, μ = +1,−1,0, form = length,velocity, target component)
/crossNNN                    attrs: ipot_eV, types (JSON list of summed symmetry entries)
  sigma_L|M|V, beta_L|M|V    [n_energy, 2]: photon energy (eV), value
root attrs: status (DONE, INCOMPLETE, ...)
```

## Tested
- 21 Dec 2026: the three self-tests PASS; `eps_parse.py check` on tests 12, 15 and 31 of the rebuilt E3.2 with DumpIdy added:
  gate B PASS, 105 rows (σ and β each, L/M/V), including coherent sums over symmetry blocks and the three components
  of a degenerate target.
- `eps_inputs.py` has not yet driven a production run; check its group table against ePolyScat's echo in the first
  Molden run.

## Provenance
Written for AUQChem from the ePolyScat E3.2 sources and test suite; replaces a csplit-based DumpIdy splitter and
per-project input-renaming scripts.
