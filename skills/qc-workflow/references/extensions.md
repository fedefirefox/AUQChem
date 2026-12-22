# Extensions: other codes and methods, and where they plug in

Status tags:
- [validated] = used in our projects;
- [planned] = discussed, not yet run;
- [option] = a reasonable alternative to evaluate with the benchmark protocol (benchmarking_and_smoke_tests.md).

## Quantum dynamics beyond surface hopping
| Method / code | When | Plug-in point | Status |
|---|---|---|---|
| **MCTDH / ML-MCTDH** (Heidelberg MCTDH, Quantics) | few strongly coupled modes, coherence, core-hole lifetime (complex absorbing potentials for Auger loss), vibronic X-ray and RIXS spectra | Build an LVC/QVC Hamiltonian from OpenMolcas/RASSI: energies, gradients, couplings via overlaps or diabatization, SOC; core-excited states as a separate block. Validate against SHARC on the same model | [validated 18 Nov 2026, Example B, with free engines: exact grid + Renormalizer; Heidelberg package optional] → see the [mctdh](../../mctdh/SKILL.md) skill |
| **DD-vMCG** (Quantics) | on-the-fly Gaussian wavepackets with quantum nuclei | same electronic structure as SHARC | [option] |
| **AIMS / MCE** | on-the-fly with spawning; nuclear quantum effects | electronic-structure interface | [option] |
| **SHARC on LVC or ML potentials** (SchNarc, PyRAI²MD) | long times or large ensembles at low cost | train on the ab initio single points (stage 07) | [option] |

## Electronic structure
| Code / method | Use | Status |
|---|---|---|
| OpenMolcas CASSCF/XMS-CASPT2/RASSI-SO, RASSCF + HEXS | valence and core-excited states, SOC | [validated] |
| BAGEL (XMS-CASPT2 analytic gradients), Molpro (MRCI, CASPT2), COLUMBUS (MRCI gradients, NACs) | higher-level benchmarks; NAC vectors | [option] |
| Q-Chem / eT / Dalton: CVS-ADC, CVS-EOM-CCSD, TDDFT with restricted excitation windows | single-reference core spectra, benchmarks for the RASSCF core states | [option] |
| PySCF | prototyping, custom integrals/analysis, cross-checks | [validated with caveats] → [pyscf](../../pyscf/SKILL.md) |

## Continuum and strong-field
| Code | Use | Status |
|---|---|---|
| UKRmol+ | R-matrix photoionization/scattering, dipoles for TDSE | [validated] → [ukrmolplus](../../ukrmolplus/SKILL.md) |
| XCHEM (+ its OpenMolcas fork) | correlated close-coupling photoionization of small molecules in a Gaussian–B-spline box: resonances, ion-resolved cross sections, β, MFPADs, continuum–continuum dipoles, TDSE matrices | [installed, tutorial gates passed 20–21 Dec 2026; first molecular runs (water) 21 Dec 2026, not yet a benchmark] → [xchem](../../xchem/SKILL.md) |
| RMT | time-dependent R-matrix, attosecond/strong-field | [option] |
| ePolyScat | single-channel σ, β and dipoles per orbital; cross-check of UKRmol+ (licensed code, optional) | [validated 21 Dec 2026, E3.2 rebuild: test suite + gate B on tests 12, 15, 31] → [epolyscat](../../epolyscat/SKILL.md) |
| Dyson orbitals + Coulomb waves | fast photoelectrons, (TR-)XPS dipoles | [validated] → [ukrmolplus](../../ukrmolplus/SKILL.md) |

## Observables to add next
- **Normal Auger electron spectra** (KEs from (X)MS-RASPT2, one-centre intensities from AugerOca) [validated 11 Dec 2026, Example D] → [auger](../../auger/SKILL.md). Next: L-shell/spin–orbit Auger, resonant Auger, interatomic Coulombic decay (non-local, beyond the one-centre model).
- **Core-excited-state dynamics and lifetimes** (MCTDH with complex potentials) for resonant probes and Auger.
- **Core-hole coherence between sites** (sub-fs beats between site-specific core-excited states; decoherence by nuclear motion and Auger decay), with the published N₂O case as the first benchmark [validated 18 Nov 2026, Example B] → [mctdh](../../mctdh/SKILL.md) references §4.
- **RIXS/RXES and PFY** maps from the same RASSI data (coherent Kramers–Heisenberg with an analytic rotational average; PFY = RIXS integrated over the experiment's loss window) [validated Nov 2026 for static metal L-edge spectra, a hydrated transition-metal anion project] → [xray-spectroscopy ledge_rixs_pfy.md](../../xray-spectroscopy/references/ledge_rixs_pfy.md).
- **Solvated systems and embedding** (point-charge baths, Δ-corrections, the electron-binding gate for anions, QM/MM dynamics) → [environment_embedding_and_anions.md](environment_embedding_and_anions.md).
- **Ultrafast electron diffraction** from the same trajectories (IAM) [validated 18–21 Nov 2026, Example C]:
  - **Amplitudes:** ELSEPA complex amplitudes at each experiment's energy. ELSEPA is restricted (CPC non-profit licence, not redistributable): keep its sources and binaries out of git, and purge them from history before any push. Free routes: user-supplied amplitude tables, another free partial-wave code, or an Apache-2.0 repackaging of ELSEPA on GitHub (check its provenance first). I_mol with Re(f_i f_j*); a reference code used |f_i||f_j| at another energy. Reference = the S₀ ensemble at the experiment's temperature.
  - **ELSEPA settings at MeV energies** [validated 17 Nov 2026, Example C]: IHEF=0 (the default high-energy factorisation wrote zero amplitudes); drive the partial-wave (DPWA) amplitudes directly on a fine s-grid (e.g. 0.01 Å⁻¹ steps); the atomic density model (DF vs DHFS) changes f by up to ~7 % (DF is the recommended setting), so state it; validate the tables against the Mott–Bethe formula at moderate s and the shipped test case.
  - **The IAM has no inelastic or electronic-redistribution term:** the low-s window can come out with the wrong sign; say so in the caption rather than tuning it away [validated 21 Nov 2026, Example C; literature: the challenge perspective].
  - **Conventions:** take them from the community code, not the printed formula (factor r, s from 0, smoothing, padding).
  - **dI/I:** the published f_exc (itself a fit: scale only), passed through the experiment's own normalisation, background and filters, with the raw signal kept. Never sine-transform measured dI/I when they used a basis fit.
  - **Traps:** `np.convolve(mode='same')` returns the kernel length when the kernel is longer → use full convolution and slice; build the PDF as a matrix product (a 3-D array needed GB); a reference code using `np.trapz` needed numpy < 2.4 in its own venv.
- **X-ray diffraction** from the same trajectories (IAM plus electronic corrections) [option].
- **Photoelectron spectra** (Dyson norms along trajectories; UKRmol+ for the continuum) [option].

## How to add a new code to the tree
1. Create `skills/<code>/SKILL.md` with the standard sections (When to use, Golden rules, Standard procedure with gates, Pitfalls, References, Related skills).
2. Add its build check and keyword smoke tests to benchmarking_and_smoke_tests.md (section A) before any production use.
3. Run the physics benchmarks (section B) against the existing validated method on one system, and record the numbers in case-studies.
4. Tag every lesson [validated <date, case>] only after it held in a real run.
5. Add a row to the task → skill table in `skills/auqchem/SKILL.md` (the router), plus a chain if the code combines with others. Without that row, the router never sends tasks to the new skill.
