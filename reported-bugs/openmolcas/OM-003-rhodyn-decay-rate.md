# OM-003: RHODYN phenomenological Auger decay, rate looks 2π too small and is applied from one side
- **Program / version:** OpenMolcas v26.06 (git `b65003763`), `src/rhodyn/prepare_decay.F90` and `equation.F90`.
  The keywords `AUGEr`, `NVAL` and `DECAy` are read in `read_input.F90` but not documented in the manual.
- **Found:** 2026-12-10, by reading the code while checking whether RHODYN can model Auger decay.
- **Status:** **suspected** (no run). Upstream: not reported. Confirm before reporting.
- **Cause (from the source):**
  - `prepare_decay.F90` sets `decay(i,i) = -tau/2/pi` for the core-hole states, with τ read in eV and converted to Eh.
  - `equation.F90` adds `decay·ρ` from the left only.
  - So dρ_ii/dt = −Γ/(2π) ρ_ii: populations decay at Γ/h rather than Γ/ħ.
  - A coherence between states with different Γ also loses Hermiticity.
  - The precursor paper (Wang et al., Mol. Phys. 115, 1898 (2017)) relates 0.4 eV to 10.3 fs, whereas ħ/Γ = 1.6 fs.
- **Effect if confirmed:** core-hole lifetimes 2π (≈ 6.3×) too long in RHODYN density-matrix dynamics.
- **Check (to do):** two states, one with Γ = 0.4 eV, no field. The population should decay as exp(−Γt/ħ) (1.65 fs);
  compare with the RHODYN output. Also propagate a coherence and check ρ = ρ†.
- **Note:** RHODYN models Auger decay only as a population loss. It produces no Auger electron, final ionic state or
  spectrum. For Auger spectra use [skills/auger](../../skills/auger/SKILL.md).
