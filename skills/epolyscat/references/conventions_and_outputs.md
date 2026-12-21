# ePolyScat outputs and conventions (DumpIdy, GetCro)

Tags as in [SKILL.md](../SKILL.md). Formulas read from the E3.2 sources (`RotateIdy.f90` DumpIdy, `CrossSection.f90`
EVCRO2/GetThisCro/CrossSection, `ModuleSubs.f90` RawPhse) [literature: E3.2 source] and checked by gate B on tests 12, 15 and 31
(105 rows of σ and β, degenerate target included) [validated 2026-12-21].

## 1. DumpIdy (matrix elements)
Printed per call `DumpIdy '<file.idy>' <KE>`:
```
DumpIdy - dump out phase corrected and properly normalized dynamical coefs
Use photoelectron kinetic energy =  <KE> eV
Corresponding photon energy =  <KE + IPot> eV
Scale Factor to square root of Mbarn = <s_L> <s_V>
Sym Cont =<cont>  Targ =<targ>  Total =<total>        (one block per symmetry entry)
Sym Cont = <i>  Targ = <i>  Total = <i>
NGroup = <n>  Energy = <KE>
LMax = <L>  nrdimTarg = <nt>  NDipoleMatrixTypes = <n>
   m   l mu ip it Value
FORMAT (2I4, 3I3, 2E16.8): m, l, mu, ip, it, Re D, Im D    (only |D| > 1e-8 printed)
```
- `mu` = +1, −1, 0: spherical component of the dipole operator; `ip` = 1 length, 2 velocity form; `it` = component of a
  degenerate target state; complex spherical harmonics Y_lm.
- D = phase_l · I_raw · s_ip, with phase_l = √(2/π) · exp(i(lπ/2 − σ_l)), σ_l the Coulomb phase for Z = 1 **always** (RawPhse sets η = −1/k),
  while GetCro's `Phse` uses the target charge from the `.idy` file: for a target charge ≠ 1 the dumped phases differ
  from those GetCro uses (`eps_parse.py check` warns from the printed `Charge on the molecule (zz)`), and
  s = √(E_f · a₀²[Mb] · 4π²/c), E_f = photon energy (au) for length, 1/photon energy for velocity. Units √Mb.
- Without an `IPot` record DumpIdy prints raw, unscaled, uncorrected elements ("Do not scale or phase correct");
  `eps_parse.py check` skips those. The energy argument selects entries by |E − E_k| < tolerance, so an energy that
  is not in the `.idy` file (or a negative one) prints the header and no elements: compare the block count with the
  plan.
- With `FileName`, a second copy in a fixed format is written to the named unit (the old csplit-based splitters read
  that copy); `eps_parse.py` reads the standard output, which carries the same numbers.

## 2. σ and β from D [literature: E3.2 source; validated 2026-12-21, gate B]
For one form pair (LL, LV, VV) and one target component:
- A0 = Σ Re(D_L D_R*) over (l, m, μ);  **σ (Mb) = A0 / 3**.
- A2 = Σ_{i,j: m_i + μ_i = m_j + μ_j} Re(D_i D_j*) · c · (−1)^(μ_i + m_j) · ⟨1 −μ_j 1 μ_i|2⟩ · ⟨l_j −m_j l_i m_i|2⟩ ·
  ⟨l_j 0 l_i 0|2 0⟩ · √((2l_i+1)(2l_j+1)), with c = √(2/3)/(20π);  **β = A2 / (A0/(12π))**.
- Target components: σ = Σ_it σ_it, β = Σ σ_it β_it / σ.
- Several `.idy` files in one GetCro: the D arrays are **summed coherently** (same l, m, μ, it) before σ and β, so the
  combined β is not the σ-weighted mean of the per-symmetry β.
- Mixed form: A0 can be ≤ 0; ePolyScat then divides by `MAX(A0, TINY)` and β MIX is meaningless (±Infinity).
- Check of the convention: an s-like initial state, where the l = 1 wave and the photon index couple to J = 0
  (D ∝ ⟨1 m 1 μ|0 0⟩), gives β = 2 with this formula (`eps_parse.py selftest`).

## 3. GetCro output
```
CrossSection - compute photoionization cross section
Ionization potential (IPot) =  <IP> eV
     Sigma LENGTH   at all energies      (then MIXED, VELOCITY; then Beta LENGTH, MIXED, VELOCITY)
      Eng
   <photon energy>  <value>              (E16.8: use these, not the rounded summary)
          COMPOSITE CROSS SECTIONS AT ALL ENERGIES
         Energy  SIGMA LEN  SIGMA MIX  SIGMA VEL   BETA LEN   BETA MIX   BETA VEL
EPhi   ...                                (f11.4)
```
The block is preceded by `List of matrix element types found` (which symmetry entries were summed). Energies in
GetCro are **photon** energies (KE + IPot); in DumpIdy and ScatEng they are kinetic energies.

## 4. Mapping to UKRmol+ and other readers
- The ukrmolplus skill exports an "ePolyScat form" with exactly these conventions and found the best phase match to
  ePolyScat as ket · i^{+l} · e^{−iσ_l} (ukrmolplus `conventions_and_outputs.md` §3) [validated there on N₂].
- Any other reader (e.g. published Python tools for ePolyScat matrix elements) must reproduce GetCro σ and β from the
  same dump before its frame or phase conventions are trusted: that is gate B.

## 5. Status lines
`Time Now = <t>  Delta time = <dt> End <Stage>` after every stage; the last line of a complete run ends in `Finalize`.
Warnings and failures: `######## Warning ############ Iterations did not converge ###############`, `ABSTOP message
is ...` (internal check failed), MPI abort messages from mpirun. `eps_parse.py status` classifies them.
