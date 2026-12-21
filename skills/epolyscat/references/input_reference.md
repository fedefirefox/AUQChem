# ePolyScat input: records, commands and the standard chains

Tags as in [SKILL.md](../SKILL.md). Record meanings are quoted from the program's own definitions
(`src/GetDataRecordDef.f90`, E3.2) [literature: E3.2 source]; the full manual ships with the program (`manual/`).

## 1. The model
An input is a list of **data records** (`Name value(s)`, any order, last one wins) and **commands** (a name alone or
with quoted arguments), executed top to bottom; `#` starts a comment. Records are read when a command needs them, so a
record may be changed between commands (e.g. `ScatSym` before each `PhIon`). ePolyScat echoes every record it uses
(`+ Data Record Name - value`) and every command (`+ Command Name`); the echo is what ran, not the input file.
The wrapper copies the input to `inp.dat` in a scratch folder; relative file names refer to that folder.

## 2. Records used in photoionization
| Record | Meaning [literature: E3.2 source] | AUQChem practice |
|---|---|---|
| `LMax` | maximum l for the wave functions | converge (§5); 22–60 in the test suite |
| `LMaxI` | effective maximum l of the angular integration grids; default 2 × LMax | ≥ 2 LMax; check it like LMax |
| `LMaxK` | maximum l in the asymptotic expansion of the homogeneous solution; default LMaxA | leave default unless a test needs it |
| `EMax` | maximum electron kinetic energy (eV); sets the step of the asymptotic radial grid | ≥ the highest ScatEng (the generator refuses less) |
| `FegeEng` | energy parameter (eV) of the fege potential; "usually taken to be the ionization potential of the molecule" | the first IP; required explicitly by `eps_inputs.py` |
| `ScatEng` | photoelectron (or electron) kinetic energies, eV | the scan; fine steps across resonances. Every input line ≤ 256 characters: continue a long list on lines that start with a digit |
| `ECenter` | single-centre expansion centre, Å; default (0, 0, 0) | the centre of charge or the ionized site; a convergence parameter for C1 (rule 6) [general guidance] |
| `InitSym`, `InitSpinDeg` | irreducible representation and spin degeneracy of the initial state | closed shell: totally symmetric, 1 |
| `OrbOccInit` | occupations of the orbital groups in the initial state | from the Molden file (generator) |
| `OrbOcc` | occupations of the orbital groups in the target (ion) | OrbOccInit minus one electron in the hole group |
| `TargSym`, `TargSpinDeg` | IR and spin degeneracy of the target (ion) state | symmetry of the hole orbital; 2 |
| `SpinDeg` | spin degeneracy of the total scattering state | 1 (singlet coupling) |
| `IPot` | ionization potential (eV); photon energy = KE + IPot in GetCro and DumpIdy | Koopmans or measured; state which |
| `ScatSym` | IR of the total scattering state (target × continuum) | every dipole-allowed one |
| `ScatContSym` | IR of the continuum orbital | the partner of each ScatSym |
| `VCorr` | correlation potential: 'None', 'PZ', 'PN', ... (SECP) | state it; static exchange if absent |
| `EpsAsym` | where the asymptotic potential is truncated | default unless a test needs it |
| `GrnType` | 0 principal-value Green function (K matrix), 1 outgoing (T matrix) | scattering runs |
| `EngForm` | interaction potential in J and K operators; written by `GenFormPhIon` | let GenFormPhIon make it |
"Orbital groups" are ePolyScat's sets of degenerate orbitals: a doubly degenerate π set is one group with occupation 4.

## 3. Command chains
**Photoionization** (one block per symmetry pair, then the combined cross section):
```
Convert '<file>' 'molden'      # or 'molden2006', 'molden2012', 'g03'; orbitals + geometry
GetBlms                        # point group, symmetry-adapted angular functions
ExpOrb                         # orbitals expanded about ECenter
  ScatSym 'X'  ScatContSym 'Y'
FileName 'MatrixElements' 'xy.idy' 'REWIND'
GenFormPhIon                   # writes EngForm for this initial/target pair
DipoleOp                       # dipole operator
GetPot                         # static (+ exchange, + correlation) potential
PhIon                          # solve, matrix elements at every ScatEng
GetCro                         # σ, β for this symmetry
...                            # next pair
GetCro 'xy.idy' 'xz.idy' ...   # coherent sum over all pairs: the observable
DumpIdy 'xy.idy' <KE>          # complex matrix elements, per file and energy (conventions_and_outputs.md)
```
`PhIonPlaneWv` instead of `PhIon` gives the plane-wave (no potential) reference; its mixed-form β is ill-defined
(SKILL.md "Pitfalls").
**Elastic scattering:** `Convert`, `GetBlms`, `ExpOrb`, `GetPot`, `GrnType`, `ScatContSym` per symmetry, `Scat`, then
`TotalCrossSection`, `EDCS` (with `EngForm` `0 0` for a neutral target and no orthogonality constraints).
**Resonance search:** `ResSearch` (with `ResSearchEng`, `GetDPot`/`DPotEng`); not reproducible across builds
[validated 2026-12-21, test30]: confirm every pole by a σ scan.
**Orbital pictures:** `ViewOrbGrid`, `ViewOrb 'ExpOrb' i j` (test09).

## 4. Inputs per study
- One input per ionized orbital group (folder per orbital), all symmetry pairs inside it, one combined GetCro, DumpIdy
  of every file at every energy: `eps_inputs.py make` writes exactly this and a manifest.
- C1 (clusters, low-symmetry molecules): all symmetries 'A', one pair; cost is high (no symmetry blocking).
- Symmetric molecules: the allowed pairs follow from Γ(ion) × Γ(continuum) ⊇ Γ(dipole component) for each initial
  symmetry; ePolyScat's labels (e.g. SG, PU, A1G, T1U) are listed in the `SymGen` block of the output. Give the pairs
  per orbital in the spec; the first smoke run shows whether each pair produced matrix elements.

## 5. Convergence parameters [general guidance]
One at a time, on the smoke system: LMax (+ 10 to 20), LMaxI (≥ 2 LMax), EMax (grid step), ECenter (for C1), and the
energy grid near structure. Report σ and β changes; a feature that moves with LMax is numerical.
