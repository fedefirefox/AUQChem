# Verified reading list (by topic)

A curated list for planning, running and judging simulations of ultrafast experiments. Each entry gives the full citation, a DOI link and what to take from it.

**How the entries were verified (16–17 Nov 2026):**
- Title, authors, journal, volume, pages/article number and year were checked against the Crossref record of each DOI (api.crossref.org).
- Books were checked against Crossref/OpenAlex and the publisher page; software against the developers' own citation page; the preprint against arXiv.
- Long author lists are shortened to the first six authors, "et al." and the last author.
- An entry was left out if it could not be verified (see the end of the file).
- Later additions were checked the same way on the day they were added (I14–I21, the XCHEM papers: 20 Dec 2026; I22–I23, the ePolyScat papers, Q21–Q22, the ML-MCTDH papers, and I24–I25, the measured water cross sections: 21 Dec 2026).

**Codes:** S = start here, D = nonadiabatic dynamics, H = SHARC, E = electronic structure, X = core-excited states, P = X-ray/attosecond probes of dynamics, B = density and bonding analysis, I = photoionization and scattering, Y = PySCF, Q = quantum (wavepacket) dynamics, F = FAIR data and reproducibility.

More MCTDH/vibronic-model papers (core-hole lifetimes, RIXS, diabatization, convergence) are listed in the [mctdh](../../mctdh/SKILL.md) skill's references.

---

## Start here (S)

- **[S1]** A. Prlj, J. T. Taylor, J. Janoš, E. Lognon, D. Hollas, P. Slavíček, F. Agostini, B. F. E. Curchod, "Best practices for nonadiabatic molecular dynamics simulations [Article v1.0]," *Living J. Comput. Mol. Sci.* **7**, 4157 (2026). [doi:10.33011/livecoms.7.1.4157](https://doi.org/10.33011/livecoms.7.1.4157) · [arXiv:2508.05263](https://arxiv.org/abs/2508.05263)
  *Why:* the community guide. It covers the choice of electronic structure, the description of the photoexcitation, the choice of trajectory method and the analysis/observables, with an FAQ and a checklist. Use its checklist when you report.
- **[S2]** M. Barbatti, S. Bonella, B. F. E. Curchod, T. J. Martínez, P. Slavíček, T. J. A. Wolf, G. A. Worth, "Prediction challenge: Cyclobutanone photochemistry," *J. Chem. Phys.* **165**, 040401 (2026). [doi:10.1063/5.0344957](https://doi.org/10.1063/5.0344957)
  *Why:* the editorial of the blind-prediction challenge. Fifteen computational predictions of the 200 nm photochemistry were made before two independent ultrafast-electron-diffraction experiments. Take away the standard: predict first, then compare.

## 1. Nonadiabatic dynamics: best practice and validation (D)

**The cyclobutanone prediction challenge**
- **[D1]** J. Janoš, N. H. List, A. J. Orr-Ewing, J. Suchan, M. Barbatti, O. Bennett, et al., B. F. E. Curchod, "Perspective on a challenge: Predicting the photochemistry of cyclobutanone," *J. Chem. Phys.* **165**, 020902 (2026). [doi:10.1063/5.0338792](https://doi.org/10.1063/5.0338792)
  *Why:* the joint analysis of all predictions against the experiments: which choices (electronic structure, dynamics method, initial conditions, observable calculation) made the difference, and what current methods cannot yet do.
- **[D2]** A. E. Green, Y. Liu, F. Allum, M. Graßl, P. Lenzen, M. N. R. Ashfold, et al., T. J. A. Wolf, "Imaging the photochemistry of cyclobutanone using ultrafast electron diffraction: Experimental results," *J. Chem. Phys.* **162**, 184303 (2025). [doi:10.1063/5.0266559](https://doi.org/10.1063/5.0266559)
  *Why:* the MeV-UED measurement used to judge the predictions. Read how the experimental observable is processed before you compare with it.
- **[D3]** J. Janoš, J. P. Figueira Nunes, D. Hollas, P. Slavíček, B. F. E. Curchod, "Predicting the photodynamics of cyclobutanone triggered by a laser pulse at 200 nm and its MeV-UED signals—A trajectory surface hopping and XMS-CASPT2 perspective," *J. Chem. Phys.* **160**, 144305 (2024). [doi:10.1063/5.0203105](https://doi.org/10.1063/5.0203105)
  *Why:* a complete worked prediction: XMS-CASPT2 surface hopping, then ground-state MD after internal conversion, initial conditions from a quantum thermostat, product yields and the computed UED signal.

**Methods and reviews**
- **[D4]** J. C. Tully, "Molecular dynamics with electronic transitions," *J. Chem. Phys.* **93**, 1061–1071 (1990). [doi:10.1063/1.459170](https://doi.org/10.1063/1.459170)
  *Why:* the original fewest-switches surface hopping (FSSH) algorithm.
- **[D5]** M. Barbatti, "Nonadiabatic dynamics with trajectory surface hopping method," *WIREs Comput. Mol. Sci.* **1**, 620–633 (2011). [doi:10.1002/wcms.64](https://doi.org/10.1002/wcms.64)
  *Why:* a compact practical review of surface hopping: hopping probability, decoherence, velocity adjustment, initial conditions and their typical failure modes.
- **[D6]** R. Crespo-Otero, M. Barbatti, "Recent Advances and Perspectives on Nonadiabatic Mixed Quantum–Classical Dynamics," *Chem. Rev.* **118**, 7026–7068 (2018). [doi:10.1021/acs.chemrev.7b00577](https://doi.org/10.1021/acs.chemrev.7b00577)
  *Why:* the reference review of mixed quantum–classical methods, couplings, decoherence corrections and applications.
- **[D7]** B. F. E. Curchod, T. J. Martínez, "Ab Initio Nonadiabatic Quantum Molecular Dynamics," *Chem. Rev.* **118**, 3305–3336 (2018). [doi:10.1021/acs.chemrev.7b00423](https://doi.org/10.1021/acs.chemrev.7b00423)
  *Why:* the quantum-nuclear alternatives (multiple spawning, Gaussian-based methods) and how they relate to surface hopping. Read it when deciding whether trajectories are enough.

**Decoherence and local diabatization**
- **[D8]** G. Granucci, M. Persico, "Critical appraisal of the fewest switches algorithm for surface hopping," *J. Chem. Phys.* **126**, 134114 (2007). [doi:10.1063/1.2715585](https://doi.org/10.1063/1.2715585)
  *Why:* the internal-consistency and overcoherence problems of FSSH. Following Truhlar's decay-of-mixing idea, it proposes the simple energy-based decoherence correction (EDC, usually C = 0.1 hartree), the default in several codes.
- **[D9]** G. Granucci, M. Persico, A. Zoccante, "Including quantum decoherence in surface hopping," *J. Chem. Phys.* **133**, 134111 (2010). [doi:10.1063/1.3489004](https://doi.org/10.1063/1.3489004)
  *Why:* the overlap-based decoherence correction. Use it to test how sensitive your populations are to the decoherence model.
- **[D10]** J. E. Subotnik, A. Jain, B. Landry, A. Petit, W. Ouyang, N. Bellonzi, "Understanding the Surface Hopping View of Electronic Transitions and Decoherence," *Annu. Rev. Phys. Chem.* **67**, 387–417 (2016). [doi:10.1146/annurev-physchem-040215-112245](https://doi.org/10.1146/annurev-physchem-040215-112245)
  *Why:* why surface hopping works, where it fails, and what decoherence means in it.
- **[D11]** A. Jain, E. Alguire, J. E. Subotnik, "An Efficient, Augmented Surface Hopping Algorithm That Includes Decoherence for Use in Large-Scale Simulations," *J. Chem. Theory Comput.* **12**, 5256–5268 (2016). [doi:10.1021/acs.jctc.6b00673](https://doi.org/10.1021/acs.jctc.6b00673)
  *Why:* A-FSSH, a decoherence scheme derived from the moments of the nuclear wavepackets rather than an empirical energy rule.
- **[D12]** F. Plasser, G. Granucci, J. Pittner, M. Barbatti, M. Persico, H. Lischka, "Surface hopping dynamics using a locally diabatic formalism: Charge transfer in the ethylene dimer cation and excited state dynamics in the 2-pyridone dimer," *J. Chem. Phys.* **137**, 22A514 (2012). [doi:10.1063/1.4738960](https://doi.org/10.1063/1.4738960)
  *Why:* propagation with wavefunction overlaps (local diabatization), which handles trivial crossings robustly. It underlies the overlap-based couplings in SHARC.

**Energy conservation and velocity adjustment**
- **[D13]** J. M. Toldo, R. S. Mattos, M. Pinheiro Jr., S. Mukherjee, M. Barbatti, "Recommendations for Velocity Adjustment in Surface Hopping," *J. Chem. Theory Comput.* **20**, 614–624 (2024). [doi:10.1021/acs.jctc.3c01159](https://doi.org/10.1021/acs.jctc.3c01159)
  *Why:* compares rescaling along the NAC, the gradient difference and the momentum. Without NACs, the gradient difference is the best option, and the size of the kinetic-energy reservoir matters more than the exact direction. Quote it when you justify your rescaling settings.

**Initial conditions and excitation**
- **[D14]** M. Barbatti, K. Sen, "Effects of different initial condition samplings on photodynamics and spectrum of pyrrole," *Int. J. Quantum Chem.* **116**, 762–771 (2016). [doi:10.1002/qua.25049](https://doi.org/10.1002/qua.25049)
  *Why:* thermal vs quantum (Wigner) sampling of coordinates and momenta. They give significantly different spectra and dynamics, and Wigner sampling agrees better with experiment.
- **[D15]** J. Suchan, D. Hollas, B. F. E. Curchod, P. Slavíček, "On the importance of initial conditions for excited-state dynamics," *Faraday Discuss.* **212**, 307–330 (2018). [doi:10.1039/C8FD00088C](https://doi.org/10.1039/C8FD00088C)
  *Why:* which initial conditions suit continuous-wave vs ultrashort-pulse excitation. It introduces CW-sampling (importance sampling with a quantum thermostat) for excitation in the tail of a band and stresses non-Condon effects. Read it before you choose excitation windows.
- **[D16]** M. Barbatti, "Simulation of Excitation by Sunlight in Mixed Quantum-Classical Dynamics," *J. Chem. Theory Comput.* **16**, 4849–4856 (2020). [doi:10.1021/acs.jctc.0c00501](https://doi.org/10.1021/acs.jctc.0c00501)
  *Why:* thermal light treated as an ensemble of coherent pulses: initial conditions sampled from a blackbody spectrum, then an average over pulse realizations. Use it as a contrast when you model a coherent laser launch.
- **[D17]** L. Grünewald, L. van Dam, S. Mai, "An Excitation Strategy for the Initial Condition Generation for Surface Hopping Trajectories Using Electron-Only Dynamics Including Explicit Laser Pulses," *J. Chem. Theory Comput.* **21**, 12741–12754 (2025). [doi:10.1021/acs.jctc.5c01390](https://doi.org/10.1021/acs.jctc.5c01390)
  *Why:* the "electron-only explicit" scheme. The TDSE is solved with the real pulse at frozen nuclei, and the resulting excited-state populations select the initial states. A cheap way to put the pulse's spectral and temporal shape into the launch.

**Benchmarks: what controls quality**
- **[D18]** J. Janoš, P. Slavíček, "What Controls the Quality of Photodynamical Simulations? Electronic Structure Versus Nonadiabatic Algorithm," *J. Chem. Theory Comput.* **19**, 8273–8284 (2023). [doi:10.1021/acs.jctc.3c00908](https://doi.org/10.1021/acs.jctc.3c00908)
  *Why:* a sensitivity analysis on cyclopropanone (six electronic-structure methods × three algorithms). The electronic structure controlled the result even when the PES cuts looked similar, while the algorithms hardly differed. Do not pick the method from PES cuts alone.
- **[D19]** L. M. Ibele, B. F. E. Curchod, "A molecular perspective on Tully models for nonadiabatic dynamics," *Phys. Chem. Chem. Phys.* **22**, 15183–15196 (2020). [doi:10.1039/D0CP01353F](https://doi.org/10.1039/D0CP01353F)
  *Why:* the "molecular Tully models", small real molecules used as benchmarks to compare dynamics methods.
- **[D20]** W. Xie, M. Sapunar, N. Došlić, M. Sala, W. Domcke, "Assessing the performance of trajectory surface hopping methods: Ultrafast internal conversion in pyrazine," *J. Chem. Phys.* **150**, 154119 (2019). [doi:10.1063/1.5084961](https://doi.org/10.1063/1.5084961)
  *Why:* FSSH and Landau–Zener hopping against exact quantum dynamics on the same 3-state, 9-mode vibronic model. The diabatic populations agree, and coherent population oscillations are reproduced qualitatively. This is the template for an SH-vs-MCTDH check.

## 2. SHARC (H)

- **[H1]** M. Richter, P. Marquetand, J. González-Vázquez, I. Sola, L. González, "SHARC: ab Initio Molecular Dynamics with Surface Hopping in the Adiabatic Representation Including Arbitrary Couplings," *J. Chem. Theory Comput.* **7**, 1253–1258 (2011). [doi:10.1021/ct1007394](https://doi.org/10.1021/ct1007394)
  *Why:* the original SHARC method: hopping in the diagonalized basis, with spin–orbit couplings and laser fields included.
- **[H2]** S. Mai, P. Marquetand, L. González, "A general method to describe intersystem crossing dynamics in trajectory surface hopping," *Int. J. Quantum Chem.* **115**, 1215–1231 (2015). [doi:10.1002/qua.24891](https://doi.org/10.1002/qua.24891)
  *Why:* why to hop in the spin–orbit (diagonal) basis, and how gradients, couplings and phases are handled there.
- **[H3]** S. Mai, P. Marquetand, L. González, "Nonadiabatic dynamics: The SHARC approach," *WIREs Comput. Mol. Sci.* **8**, e1370 (2018). [doi:10.1002/wcms.1370](https://doi.org/10.1002/wcms.1370)
  *Why:* the overview of the SHARC approach. The developers ask users to cite it together with the program.
- **[H4]** S. Mai, B. Bachmair, L. Gagliardi, H. G. Gallmetzer, L. Grünewald, M. R. Hennefarth, et al., L. González, "SHARC4.1: Surface Hopping Including Arbitrary Couplings – Program Package for Non-Adiabatic Dynamics," https://sharc-md.org/ (2026). [doi:10.5281/zenodo.20927309](https://doi.org/10.5281/zenodo.20927309)
  *Why:* the software citation requested on sharc-md.org ("How to cite") for version 4.1. The Zenodo/DataCite record of this DOI is titled "SHARC Release 4.1" and has 22 authors. The manual and changelog are on the same site.
- **[H5]** S. Mausenberger, S. Polonius, S. Mai, L. González, "Efficient, Hierarchical, and Object-Oriented Electronic Structure Interfaces for Direct Nonadiabatic Dynamics Simulations," *J. Chem. Theory Comput.* **21**, 8994–9008 (2025). [doi:10.1021/acs.jctc.5c00878](https://doi.org/10.1021/acs.jctc.5c00878)
  *Why:* the object-oriented Python framework of the SHARC 4 electronic-structure interfaces (energies, gradients, SOC, NACs, dipoles), including nested "hybrid" interfaces such as QM/MM. Read it before you write or patch an interface wrapper.
- **[H6]** F. Plasser, M. Ruckenbauer, S. Mai, M. Oppel, P. Marquetand, L. González, "Efficient and Flexible Computation of Many-Electron Wave Function Overlaps," *J. Chem. Theory Comput.* **12**, 1207–1219 (2016). [doi:10.1021/acs.jctc.5b01148](https://doi.org/10.1021/acs.jctc.5b01148)
  *Why:* the WFoverlap algorithm behind `coupling overlap`, phase tracking and overlap-based LVC parameters.
- **[H7]** F. Plasser, S. Gómez, M. F. S. J. Menger, S. Mai, L. González, "Highly efficient surface hopping dynamics using a linear vibronic coupling model," *Phys. Chem. Chem. Phys.* **21**, 57–69 (2019). [doi:10.1039/C8CP05662E](https://doi.org/10.1039/C8CP05662E)
  *Why:* surface hopping on LVC models in SHARC, with their parametrization from ab initio data. The cheap test bed for settings, and the bridge to MCTDH on the same Hamiltonian.
- **[H8]** J. P. Zobel, M. Heindl, F. Plasser, S. Mai, L. González, "Surface Hopping Dynamics on Vibronic Coupling Models," *Acc. Chem. Res.* **54**, 3760–3771 (2021). [doi:10.1021/acs.accounts.1c00485](https://doi.org/10.1021/acs.accounts.1c00485)
  *Why:* applications of SH on LVC models and their limits. Using the same LVC potentials as MCTDH lets you benchmark SH corrections (decoherence, momentum rescaling) against a quantum reference, and pick the essential modes and states for MCTDH.
- **[H9]** M. Fumanal, F. Plasser, S. Mai, C. Daniel, E. Gindensperger, "Interstate vibronic coupling constants between electronic excited states for complex molecules," *J. Chem. Phys.* **148**, 124119 (2018). [doi:10.1063/1.5022760](https://doi.org/10.1063/1.5022760)
  *Why:* interstate coupling constants (λ) of a vibronic Hamiltonian from overlaps of excited-state wavefunctions (TDDFT level) instead of from energies alone. Applied to an LVC + SOC model of transition-metal complexes.

## 3. Electronic structure for excited states (E)

- **[E1]** I. Fdez. Galván, M. Vacher, A. Alavi, C. Angeli, F. Aquilante, J. Autschbach, et al., R. Lindh, "OpenMolcas: From Source Code to Insight," *J. Chem. Theory Comput.* **15**, 5925–5964 (2019). [doi:10.1021/acs.jctc.9b00532](https://doi.org/10.1021/acs.jctc.9b00532)
  *Why:* the main OpenMolcas reference: capabilities, including RASSCF/CASPT2/RASSI and the interfaces used for dynamics.
- **[E2]** G. Li Manni, I. Fdez. Galván, A. Alavi, F. Aleotti, F. Aquilante, J. Autschbach, et al., R. Lindh, "The OpenMolcas *Web*: A Community-Driven Approach to Advancing Computational Chemistry," *J. Chem. Theory Comput.* **19**, 6933–6991 (2023). [doi:10.1021/acs.jctc.3c00182](https://doi.org/10.1021/acs.jctc.3c00182)
  *Why:* the newer features (CASPT2 variants and gradients, X-ray related developments, interfaces). Check here what your OpenMolcas version can do.
- **[E3]** K. Andersson, P.-Å. Malmqvist, B. O. Roos, "Second-order perturbation theory with a complete active space self-consistent field reference function," *J. Chem. Phys.* **96**, 1218–1226 (1992). [doi:10.1063/1.462209](https://doi.org/10.1063/1.462209)
  *Why:* the CASPT2 method.
- **[E4]** J. Finley, P.-Å. Malmqvist, B. O. Roos, L. Serrano-Andrés, "The multi-state CASPT2 method," *Chem. Phys. Lett.* **288**, 299–306 (1998). [doi:10.1016/S0009-2614(98)00252-8](https://doi.org/10.1016/S0009-2614%2898%2900252-8)
  *Why:* MS-CASPT2: mixing of the perturbed states near degeneracies.
- **[E5]** T. Shiozaki, W. Győrffy, P. Celani, H.-J. Werner, "Communication: Extended multi-state complete active space second-order perturbation theory: Energy and nuclear gradients," *J. Chem. Phys.* **135**, 081106 (2011). [doi:10.1063/1.3633329](https://doi.org/10.1063/1.3633329)
  *Why:* XMS-CASPT2, the invariant multistate variant that behaves correctly near conical intersections, and its gradients. This is the usual choice for dynamics.
- **[E6]** A. A. Granovsky, "Extended multi-configuration quasi-degenerate perturbation theory: The new approach to multi-state multi-reference perturbation theory," *J. Chem. Phys.* **134**, 214113 (2011). [doi:10.1063/1.3596699](https://doi.org/10.1063/1.3596699)
  *Why:* XMCQDPT2, where the "extended" (rotated reference) idea behind XMS-CASPT2 was introduced.
- **[E7]** P. Å. Malmqvist, B. O. Roos, B. Schimmelpfennig, "The restricted active space (RAS) state interaction approach with spin–orbit coupling," *Chem. Phys. Lett.* **357**, 230–240 (2002). [doi:10.1016/S0009-2614(02)00498-0](https://doi.org/10.1016/S0009-2614%2802%2900498-0)
  *Why:* RASSI-SO: spin–orbit coupling between spin-free CAS/RAS states, and the basis of SOC in OpenMolcas-based dynamics and spectra.
- **[E8]** B. A. Hess, C. M. Marian, U. Wahlgren, O. Gropen, "A mean-field spin-orbit method applicable to correlated wavefunctions," *Chem. Phys. Lett.* **251**, 365–371 (1996). [doi:10.1016/0009-2614(96)00119-4](https://doi.org/10.1016/0009-2614%2896%2900119-4)
  *Why:* the atomic mean-field (AMFI) spin–orbit integrals used with RASSI.
- **[E9]** B. O. Roos, R. Lindh, P.-Å. Malmqvist, V. Veryazov, P.-O. Widmark, "Main Group Atoms and Dimers Studied with a New Relativistic ANO Basis Set," *J. Phys. Chem. A* **108**, 2851–2858 (2004). [doi:10.1021/jp031064+](https://doi.org/10.1021/jp031064%2B)
  *Why:* the ANO-RCC basis sets, contracted for scalar-relativistic (DKH) calculations. They are all-electron, which matters for heavy-atom SOC and for core holes.
- **[E10]** M. Reiher, "Douglas–Kroll–Hess Theory: a relativistic electrons-only theory for chemistry," *Theor. Chem. Acc.* **116**, 241–252 (2006). [doi:10.1007/s00214-005-0003-2](https://doi.org/10.1007/s00214-005-0003-2)
  *Why:* what the DKH Hamiltonian does and does not include. Read it before you combine a relativistic basis with a Hamiltonian.
- **[E11]** H. Lischka, D. Nachtigallová, A. J. A. Aquino, P. G. Szalay, F. Plasser, F. B. C. Machado, M. Barbatti, "Multireference Approaches for Excited States of Molecules," *Chem. Rev.* **118**, 7293–7361 (2018). [doi:10.1021/acs.chemrev.8b00244](https://doi.org/10.1021/acs.chemrev.8b00244)
  *Why:* the review of MCSCF/MRCI/MRPT for excited states: active-space choice, intruder states, accuracy.

## 4. Core-excited states and static X-ray spectra (X)

- **[X1]** P. Norman, A. Dreuw, "Simulating X-ray Spectroscopies and Calculating Core-Excited States of Molecules," *Chem. Rev.* **118**, 7208–7248 (2018). [doi:10.1021/acs.chemrev.8b00156](https://doi.org/10.1021/acs.chemrev.8b00156)
  *Why:* the reference review: the core–valence separation, relaxation, relativistic effects and the methods (TDDFT, ADC, CC, multiconfigurational) for XAS, XES and RIXS.
- **[X2]** N. A. Besley, "Density Functional Theory Based Methods for the Calculation of X-ray Spectroscopy," *Acc. Chem. Res.* **53**, 1306–1315 (2020). [doi:10.1021/acs.accounts.0c00171](https://doi.org/10.1021/acs.accounts.0c00171)
  *Why:* the DFT side (TDDFT with core restrictions, ΔSCF), useful for cheap cross-checks of multiconfigurational core spectra.
- **[X3]** L. S. Cederbaum, W. Domcke, J. Schirmer, "Many-body theory of core holes," *Phys. Rev. A* **22**, 206–222 (1980). [doi:10.1103/PhysRevA.22.206](https://doi.org/10.1103/PhysRevA.22.206)
  *Why:* the origin of the core–valence separation (CVS) approximation used by most core-state methods.
- **[X4]** J. Wenzel, M. Wormit, A. Dreuw, "Calculating core-level excitations and x-ray absorption spectra of medium-sized closed-shell molecules with the algebraic-diagrammatic construction scheme for the polarization propagator," *J. Comput. Chem.* **35**, 1900–1915 (2014). [doi:10.1002/jcc.23703](https://doi.org/10.1002/jcc.23703)
  *Why:* CVS-ADC for XAS, a single-reference cross-check at the ground-state geometry.
- **[X5]** M. L. Vidal, X. Feng, E. Epifanovsky, A. I. Krylov, S. Coriani, "New and Efficient Equation-of-Motion Coupled-Cluster Framework for Core-Excited and Core-Ionized States," *J. Chem. Theory Comput.* **15**, 3117–3133 (2019). [doi:10.1021/acs.jctc.9b00039](https://doi.org/10.1021/acs.jctc.9b00039)
  *Why:* CVS-EOM-CCSD for core-excited and core-ionized states, a high-accuracy reference for K-edge benchmarks.
- **[X6]** I. Josefsson, K. Kunnus, S. Schreck, A. Föhlisch, F. de Groot, P. Wernet, M. Odelius, "Ab Initio Calculations of X-ray Spectra: Atomic Multiplet and Molecular Orbital Effects in a Multiconfigurational SCF Approach to the L-Edge Spectra of Transition Metal Complexes," *J. Phys. Chem. Lett.* **3**, 3565–3570 (2012). [doi:10.1021/jz301479j](https://doi.org/10.1021/jz301479j)
  *Why:* the multiconfigurational (restricted-active-space) approach to L-edge XAS and RIXS, which treats molecular-orbital and atomic-multiplet effects together. It is the starting point of RAS-based X-ray spectroscopy in (Open)Molcas.
- **[X7]** M. G. Delcey, L. K. Sørensen, M. Vacher, R. C. Couto, M. Lundberg, "Efficient calculations of a large number of highly excited states for multiconfigurational wavefunctions," *J. Comput. Chem.* **40**, 1789–1799 (2019). [doi:10.1002/jcc.25832](https://doi.org/10.1002/jcc.25832)
  *Why:* the HEXS projection in OpenMolcas, which removes the configurations with a full core space so that core-excited roots can be targeted directly.
- **[X8]** F. Montorsi, F. Segatta, A. Nenov, S. Mukamel, M. Garavelli, "Soft X-ray Spectroscopy Simulations with Multiconfigurational Wave Function Theory: Spectrum Completeness, Sub-eV Accuracy, and Quantitative Reproduction of Line Shapes," *J. Chem. Theory Comput.* **18**, 1003–1016 (2022). [doi:10.1021/acs.jctc.1c00566](https://doi.org/10.1021/acs.jctc.1c00566)
  *Why:* RASSCF/RASPT2 combined with a displaced-harmonic-oscillator model gives K-edge XANES and XPS of small organic molecules with sub-eV accuracy and correct line shapes, including vibrationally resolved bands.

- **[X9]** B. N. C. Tenorio, T. A. Voß, S. I. Bokarev, P. Decleva, S. Coriani, "Multireference Approach to Normal and Resonant Auger Spectra Based on the One-Center Approximation," *J. Chem. Theory Comput.* **18**, 4387–4407 (2022). [doi:10.1021/acs.jctc.2c00252](https://doi.org/10.1021/acs.jctc.2c00252)
  *Why:* the method behind AugerOca (RASSI two-electron Auger densities + one-centre atomic integrals), used by the auger skill.
- **[X10]** J. P. Cryan, J. M. Glownia, J. Andreasson, A. Belkacem, N. Berrah, C. I. Blaga et al., "Molecular frame Auger electron energy spectrum from N2," *J. Phys. B* **45**, 055601 (2012). [doi:10.1088/0953-4075/45/5/055601](https://doi.org/10.1088/0953-4075/45/5/055601)
  *Why:* the N2 KLL benchmark of case-studies Example D: an unaligned spectrum (Fig. 5, vector graphics) and absolute KEs, widths and yields for 9 final states, with revised (1πu)⁻² assignments.
- **[X11]** S. L. Sorensen, C. Miron, R. Feifel, M.-N. Piancastelli, O. Björneholm, S. Svensson, "The influence of the σ resonance on the Auger decay of core-ionized molecular nitrogen," *Chem. Phys. Lett.* **456**, 1–6 (2008). [doi:10.1016/j.cplett.2008.03.015](https://doi.org/10.1016/j.cplett.2008.03.015)
  *Why:* the second N2 KLL line table; where it and Cryan agree within 0.2 eV defines the robust lines of Example D.
- **[X12]** E. J. McGuire, "K-Shell Auger Transition Rates and Fluorescence Yields for Elements Be-Ar," *Phys. Rev.* **185**, 1–6 (1969). [doi:10.1103/PhysRev.185.1](https://doi.org/10.1103/PhysRev.185.1)
  *Why:* the source of the McGuire one-centre integral table (PyPI auger-oca 2.0.0) used instead of the defective nitrogen block shipped with OpenMolcas v26.06.
- **[X13]** D. L. Walters, C. P. Bhalla, "Nonrelativistic K-shell Auger rates and matrix elements for 4 < Z ≤ 54," *At. Data Nucl. Data Tables* **3**, 301–315 (1971). [doi:10.1016/S0092-640X(71)80013-X](https://doi.org/10.1016/S0092-640X(71)80013-X)
  *Why:* the source cited in the header of the OpenMolcas AugerOca table; the reference to check the suspected entries (reported-bugs OM-001, OM-004).
- **[X14]** M. O. Krause, J. H. Oliver, "Natural widths of atomic K and L levels, Kα X-ray lines and several KLL Auger lines," *J. Phys. Chem. Ref. Data* **8**, 329–338 (1979). [doi:10.1063/1.555595](https://doi.org/10.1063/1.555595)
  *Why:* atomic K-level widths: the sanity scale for computed molecular core-hole lifetimes (a second-row K shell is ~0.1 eV, not eV).

## 5. X-ray and attosecond probes of nonadiabatic dynamics (P)

- **[P1]** M. Kowalewski, B. P. Fingerhut, K. E. Dorfman, K. Bennett, S. Mukamel, "Simulating Coherent Multidimensional Spectroscopy of Nonadiabatic Molecular Processes: From the Infrared to the X-ray Regime," *Chem. Rev.* **117**, 12165–12226 (2017). [doi:10.1021/acs.chemrev.7b00081](https://doi.org/10.1021/acs.chemrev.7b00081)
  *Why:* the theory of (X-ray) signals from nonadiabatic dynamics: populations vs electronic coherences, and the signal expressions for wavepacket and trajectory simulations.
- **[P2]** S. P. Neville, V. Averbukh, S. Patchkovskii, M. Ruberti, R. Yun, M. Chergui, A. Stolow, M. S. Schuurman, "Beyond structure: ultrafast X-ray absorption spectroscopy as a probe of non-adiabatic wavepacket dynamics," *Faraday Discuss.* **194**, 117–145 (2016). [doi:10.1039/C6FD00117C](https://doi.org/10.1039/C6FD00117C)
  *Why:* the first on-the-fly transient-XAS simulation (multiple spawning + ADC cross sections, ethylene): how well the probe projects out electronic character, and how sensitive the computed spectrum is.
- **[P3]** S. P. Neville, M. Chergui, A. Stolow, M. S. Schuurman, "Ultrafast X-Ray Spectroscopy of Conical Intersections," *Phys. Rev. Lett.* **120**, 243001 (2018). [doi:10.1103/PhysRevLett.120.243001](https://doi.org/10.1103/PhysRevLett.120.243001)
  *Why:* computed transient XAS and XPS of ethylene. The XAS carries a clear signature of the wavepacket near the conical intersections, through charge localization.
- **[P4]** C. D. Rankine, T. J. Penfold, "Progress in the Theory of X-ray Spectroscopy: From Quantum Chemistry to Machine Learning and Ultrafast Dynamics," *J. Phys. Chem. A* **125**, 4276–4293 (2021). [doi:10.1021/acs.jpca.0c11267](https://doi.org/10.1021/acs.jpca.0c11267)
  *Why:* an overview of transient-XAS theory and the coupling of spectra to dynamics.
- **[P5]** S. Tsuru, M. L. Vidal, M. Pápai, A. I. Krylov, K. B. Møller, S. Coriani, "An assessment of different electronic structure approaches for modeling time-resolved x-ray absorption spectroscopy," *Struct. Dyn.* **8**, 024101 (2021). [doi:10.1063/4.0000070](https://doi.org/10.1063/4.0000070)
  *Why:* compares EOM-CCSD protocols (with and without the maximum-overlap method) and MOM-TDDFT for excited-state XAS of uracil, thymine and acetylacetone. Read it before you trust excited-state absorption lines from a single method.
- **[P6]** T. J. A. Wolf, R. H. Myhre, J. P. Cryan, S. Coriani, R. J. Squibb, A. Battistoni, et al., M. Gühr, "Probing ultrafast ππ*/nπ* internal conversion in organic chromophores via K-edge resonant absorption," *Nat. Commun.* **8**, 29 (2017). [doi:10.1038/s41467-017-00069-7](https://doi.org/10.1038/s41467-017-00069-7)
  *Why:* thymine at the O K-edge. The n-hole of the nπ* state opens a new resonance, which times the ππ*→nπ* conversion (60 ± 30 fs), confirmed by coupled-cluster calculations. A model case of a state-specific X-ray line.
- **[P7]** R. Santra, V. S. Yakovlev, T. Pfeifer, Z.-H. Loh, "Theory of attosecond transient absorption spectroscopy of strong-field-generated ions," *Phys. Rev. A* **83**, 033405 (2011). [doi:10.1103/PhysRevA.83.033405](https://doi.org/10.1103/PhysRevA.83.033405)
  *Why:* the density-matrix theory of attosecond transient absorption: how populations and coherences of the ion enter the absorption signal.
- **[P8]** M. Wu, S. Chen, S. Camp, K. J. Schafer, M. B. Gaarde, "Theory of strong-field attosecond transient absorption," *J. Phys. B* **49**, 062003 (2016). [doi:10.1088/0953-4075/49/6/062003](https://doi.org/10.1088/0953-4075/49/6/062003)
  *Why:* the tutorial review of ATAS theory (response function, dressed-state features, propagation effects).
- **[P9]** R. Geneaux, H. J. B. Marroux, A. Guggenmos, D. M. Neumark, S. R. Leone, "Transient absorption spectroscopy using high harmonic generation: a review of ultrafast X-ray dynamics in molecules and solids," *Phil. Trans. R. Soc. A* **377**, 20170463 (2019). [doi:10.1098/rsta.2017.0463](https://doi.org/10.1098/rsta.2017.0463)
  *Why:* the experimental side of table-top X-ray transient absorption: what is measured and how it is processed.

## 6. Electron density and bonding analysis (B)

- **[B1]** A. D. Becke, K. E. Edgecombe, "A simple measure of electron localization in atomic and molecular systems," *J. Chem. Phys.* **92**, 5397–5403 (1990). [doi:10.1063/1.458517](https://doi.org/10.1063/1.458517)
  *Why:* the definition of the electron localization function (ELF).
- **[B2]** B. Silvi, A. Savin, "Classification of chemical bonds based on topological analysis of electron localization functions," *Nature* **371**, 683–686 (1994). [doi:10.1038/371683a0](https://doi.org/10.1038/371683a0)
  *Why:* ELF basins (core, bonding, lone pair) and their populations: how to turn an ELF map into a bonding statement.
- **[B3]** F. Feixas, E. Matito, M. Duran, M. Solà, B. Silvi, "Electron Localization Function at the Correlated Level: A Natural Orbital Formulation," *J. Chem. Theory Comput.* **6**, 2736–2742 (2010). [doi:10.1021/ct1003548](https://doi.org/10.1021/ct1003548)
  *Why:* ELF from natural orbitals and occupations of a correlated (e.g. CASSCF) wavefunction, the form to use for multiconfigurational states.
- **[B4]** T. Burnus, M. A. L. Marques, E. K. U. Gross, "Time-dependent electron localization function," *Phys. Rev. A* **71**, 010501 (2005). [doi:10.1103/PhysRevA.71.010501](https://doi.org/10.1103/PhysRevA.71.010501)
  *Why:* the ELF generalized to time-dependent states (with the current-density term), for wavepacket densities.
- **[B5]** X. Krokidis, S. Noury, B. Silvi, "Characterization of Elementary Chemical Processes by Catastrophe Theory," *J. Phys. Chem. A* **101**, 7277–7282 (1997). [doi:10.1021/jp9711508](https://doi.org/10.1021/jp9711508)
  *Why:* bonding evolution theory: follow ELF basins along a reaction path and identify bond breaking and formation as topological events.
- **[B6]** K. Takatsuka, T. Fueno, K. Yamaguchi, "Distribution of odd electrons in ground-state molecules," *Theor. Chim. Acta* **48**, 175–183 (1978). [doi:10.1007/BF00549017](https://doi.org/10.1007/BF00549017)
  *Why:* the odd-electron (unpaired) density from the one-particle density matrix.
- **[B7]** V. N. Staroverov, E. R. Davidson, "Distribution of effectively unpaired electrons," *Chem. Phys. Lett.* **330**, 161–168 (2000). [doi:10.1016/S0009-2614(00)01088-5](https://doi.org/10.1016/S0009-2614%2800%2901088-5)
  *Why:* compares definitions of effectively unpaired electrons and their spatial distribution.
- **[B8]** M. Head-Gordon, "Characterizing unpaired electrons from the one-particle density matrix," *Chem. Phys. Lett.* **372**, 508–511 (2003). [doi:10.1016/S0009-2614(03)00422-6](https://doi.org/10.1016/S0009-2614%2803%2900422-6)
  *Why:* the number of unpaired electrons from natural occupations (the n_u index). A robust single number for radical character along a dissociation.
- **[B9]** K. Yamaguchi, "The electronic structures of biradicals in the unrestricted Hartree-Fock approximation," *Chem. Phys. Lett.* **33**, 330–335 (1975). [doi:10.1016/0009-2614(75)80169-2](https://doi.org/10.1016/0009-2614%2875%2980169-2)
  *Why:* the origin of the diradical-character index.
- **[B10]** A. D. Becke, "A multicenter numerical integration scheme for polyatomic molecules," *J. Chem. Phys.* **88**, 2547–2553 (1988). [doi:10.1063/1.454033](https://doi.org/10.1063/1.454033)
  *Why:* Becke's fuzzy-cell partitioning of space into atomic regions. Use it for grid-based atomic populations of densities and difference densities.

## 7. Photoionization and electron scattering (I)

- **[I1]** Z. Mašín, J. Benda, J. D. Gorfinkiel, A. G. Harvey, J. Tennyson, "UKRmol+: A suite for modelling electronic processes in molecules interacting with electrons, positrons and photons using the R-matrix method," *Comput. Phys. Commun.* **249**, 107092 (2020). [doi:10.1016/j.cpc.2019.107092](https://doi.org/10.1016/j.cpc.2019.107092)
  *Why:* the UKRmol+ reference: the inner/outer region, the continuum basis, and the photoionization outputs.
- **[I2]** P. G. Burke, *R-Matrix Theory of Atomic Collisions: Application to Atomic, Molecular and Optical Processes* (Springer, Berlin, Heidelberg, 2011). [doi:10.1007/978-3-642-15931-2](https://doi.org/10.1007/978-3-642-15931-2)
  *Why:* the textbook of R-matrix theory.
- **[I3]** J. Tennyson, "Electron–molecule collision calculations using the R-matrix method," *Phys. Rep.* **491**, 29–76 (2010). [doi:10.1016/j.physrep.2010.02.001](https://doi.org/10.1016/j.physrep.2010.02.001)
  *Why:* the molecular R-matrix method in practice: target models, close coupling, convergence.
- **[I4]** A. C. Brown, G. S. J. Armstrong, J. Benda, D. D. A. Clarke, J. Wragg, K. R. Hamilton, Z. Mašín, J. D. Gorfinkiel, H. W. van der Hart, "RMT: R-matrix with time-dependence. Solving the semi-relativistic, time-dependent Schrödinger equation for general, multielectron atoms and molecules in intense, ultrashort, arbitrarily polarized laser pulses," *Comput. Phys. Commun.* **250**, 107062 (2020). [doi:10.1016/j.cpc.2019.107062](https://doi.org/10.1016/j.cpc.2019.107062)
  *Why:* the time-dependent R-matrix code for attosecond/strong-field problems, which can take UKRmol+ molecular data.
- **[I5]** A. G. Harvey, D. S. Brambila, F. Morales, O. Smirnova, "An R-matrix approach to electron–photon–molecule collisions: photoelectron angular distributions from aligned molecules," *J. Phys. B* **47**, 215005 (2014). [doi:10.1088/0953-4075/47/21/215005](https://doi.org/10.1088/0953-4075/47/21/215005)
  *Why:* molecular-frame photoionization dipoles and angular distributions from R-matrix calculations.
- **[I6]** J. Benda, Z. Mašín, "Multi-photon above threshold ionization of multi-electron atoms and molecules using the R-matrix approach," *Sci. Rep.* **11**, 11686 (2021). [doi:10.1038/s41598-021-89733-z](https://doi.org/10.1038/s41598-021-89733-z)
  *Why:* perturbative multiphoton ionization amplitudes of any order from the molecular R-matrix, with the free–free dipoles done analytically in the outer region. A model for using UKRmol+ dipoles beyond one-photon cross sections.
- **[I7]** A. Stolow, A. E. Bragg, D. M. Neumark, "Femtosecond Time-Resolved Photoelectron Spectroscopy," *Chem. Rev.* **104**, 1719–1758 (2004). [doi:10.1021/cr020683w](https://doi.org/10.1021/cr020683w)
  *Why:* the review of time-resolved photoionization as a probe of excited-state dynamics, including its theory (ionization correlations, Koopmans-type selection).
- **[I8]** C. M. Oana, A. I. Krylov, "Dyson orbitals for ionization from the ground and electronically excited states within equation-of-motion coupled-cluster formalism: Theory, implementation, and examples," *J. Chem. Phys.* **127**, 234106 (2007). [doi:10.1063/1.2805393](https://doi.org/10.1063/1.2805393)
  *Why:* Dyson orbitals as the one-electron bound part of the photoionization amplitude, including ionization from excited states.
- **[I9]** C. M. Oana, A. I. Krylov, "Cross sections and photoelectron angular distributions in photodetachment from negative ions using equation-of-motion coupled-cluster Dyson orbitals," *J. Chem. Phys.* **131**, 124114 (2009). [doi:10.1063/1.3231143](https://doi.org/10.1063/1.3231143)
  *Why:* the partial-wave formulation of Dyson-orbital cross sections and angular distributions.
- **[I10]** S. Gozem, A. O. Gunina, T. Ichino, D. L. Osborn, J. F. Stanton, A. I. Krylov, "Photoelectron Wave Function in Photoionization: Plane Wave or Coulomb Wave?," *J. Phys. Chem. Lett.* **6**, 4532–4540 (2015). [doi:10.1021/acs.jpclett.5b01891](https://doi.org/10.1021/acs.jpclett.5b01891)
  *Why:* Coulomb instead of plane waves for ionization into a cation.
- **[I12]** D. Rolles, M. Braune, S. Cvejanović, O. Geßner et al., "Isotope-induced partial localization of core electrons in the homonuclear molecule N2," *Nature* **437**, 711–715 (2005). [doi:10.1038/nature04040](https://doi.org/10.1038/nature04040)
  *Why:* experimental two-centre (double-slit-type) interference and core-hole localization in N 1s photoionization.
- **[I13]** M. S. Schöffler, J. Titze, N. Petridis, T. Jahnke et al., "Ultrafast Probing of Core Hole Localization in N2," *Science* **320**, 920–923 (2008). [doi:10.1126/science.1154989](https://doi.org/10.1126/science.1154989)
  *Why:* molecular-frame (coincidence) measurement of core-hole localization; the interference shows only in the molecular frame.
- **[I11]** H. D. Cohen, U. Fano, "Interference in the Photo-Ionization of Molecules," *Phys. Rev.* **150**, 30–33 (1966). [doi:10.1103/PhysRev.150.30](https://doi.org/10.1103/PhysRev.150.30)
  *Why:* two-centre interference of electrons emitted from different atoms, which sets the visibility of core-hole coherences in angle-integrated XPS.
- **[I14]** C. Marante, L. Argenti, F. Martín, "Hybrid Gaussian–B-spline basis for the electronic continuum: Photoionization of atomic hydrogen," *Phys. Rev. A* **90**, 012506 (2014). [doi:10.1103/PhysRevA.90.012506](https://doi.org/10.1103/PhysRevA.90.012506)
  *Why:* the GABS basis XCHEM is built on (monocentric Gaussians + B-splines) and its accuracy for the continuum.
- **[I15]** C. Marante, M. Klinker, I. Corral, J. González-Vázquez, L. Argenti, F. Martín, "Hybrid-Basis Close-Coupling Interface to Quantum Chemistry Packages for the Treatment of Ionization Problems," *J. Chem. Theory Comput.* **13**, 499–514 (2017). [doi:10.1021/acs.jctc.6b00907](https://doi.org/10.1021/acs.jctc.6b00907)
  *Why:* the XCHEM method paper: close coupling with quantum-chemistry parent ions, the augmented states, the integrals; the reference to cite for the code.
- **[I16]** C. Marante, M. Klinker, T. Kjellsson, E. Lindroth, J. González-Vázquez, L. Argenti, F. Martín, "Photoionization using the xchem approach: Total and partial cross sections of Ne and resonance parameters above the 2s²2p⁵ threshold," *Phys. Rev. A* **96**, 022507 (2017). [doi:10.1103/PhysRevA.96.022507](https://doi.org/10.1103/PhysRevA.96.022507)
  *Why:* the validation of XCHEM against an independent atomic method: total and partial cross sections and resonance parameters.
- **[I17]** M. Klinker, C. Marante, L. Argenti, J. González-Vázquez, F. Martín, "Electron Correlation in the Ionization Continuum of Molecules: Photoionization of N₂ in the Vicinity of the Hopfield Series of Autoionizing States," *J. Phys. Chem. Lett.* **9**, 756–762 (2018). [doi:10.1021/acs.jpclett.7b03220](https://doi.org/10.1021/acs.jpclett.7b03220)
  *Why:* the first molecular XCHEM application: autoionizing series that need correlated, coupled channels.
- **[I18]** M. Klinker, C. Marante, L. Argenti, J. González-Vázquez, F. Martín, "Partial cross sections and interfering resonances in photoionization of molecular nitrogen," *Phys. Rev. A* **98**, 033413 (2018). [doi:10.1103/PhysRevA.98.033413](https://doi.org/10.1103/PhysRevA.98.033413)
  *Why:* ion-resolved cross sections and interfering resonances: what the close-coupling channels buy over single-channel models.
- **[I19]** V. J. Borràs, J. González-Vázquez, L. Argenti, F. Martín, "Molecular-Frame Photoelectron Angular Distributions of CO in the Vicinity of Feshbach Resonances: An XCHEM Approach," *J. Chem. Theory Comput.* **17**, 6330–6339 (2021). [doi:10.1021/acs.jctc.1c00480](https://doi.org/10.1021/acs.jctc.1c00480)
  *Why:* MFPADs from XCHEM near resonances; the method behind the `&mfpad` module.
- **[I20]** P. Fernández-Milán, V. J. Borràs, J. González-Vázquez, F. Martín, "Photoionization of the water molecule with XCHEM," *J. Chem. Phys.* **158**, 134305 (2023). [doi:10.1063/5.0139738](https://doi.org/10.1063/5.0139738)
  *Why:* XCHEM on a polyatomic molecule: the size of system it handles, the settings and the comparison with measurement.
- **[I21]** V. J. Borràs, J. González-Vázquez, L. Argenti, F. Martín, "Attosecond photoionization delays in the vicinity of molecular Feshbach resonances," *Sci. Adv.* **9**, eade3855 (2023). [doi:10.1126/sciadv.ade3855](https://doi.org/10.1126/sciadv.ade3855)
  *Why:* photoionization (RABBITT-type) delays near resonances from XCHEM: the attosecond observable it was built for.
- **[I22]** F. A. Gianturco, R. R. Lucchese, N. Sanna, "Calculation of low-energy elastic cross sections for electron-CF4 scattering," *J. Chem. Phys.* **100**, 6464–6471 (1994). [doi:10.1063/1.467237](https://doi.org/10.1063/1.467237)
  *Why:* one of the two papers ePolyScat asks users to cite: the single-centre expansion and the scattering method of the code (epolyscat skill).
- **[I23]** A. P. P. Natalense, R. R. Lucchese, "Cross section and asymmetry parameter calculation for sulfur 1s photoionization of SF6," *J. Chem. Phys.* **111**, 5344–5348 (1999). [doi:10.1063/1.479794](https://doi.org/10.1063/1.479794); erratum *J. Chem. Phys.* **112**, 501 (2000), [doi:10.1063/1.480641](https://doi.org/10.1063/1.480641)
  *Why:* the second paper ePolyScat asks users to cite: its photoionization formulation (σ and β); cite the erratum with it.
- **[I24]** C. M. Truesdale, S. Southworth, P. H. Kobrin, D. W. Lindle, G. Thornton, D. A. Shirley, "Photoelectron angular distributions of H2O," *J. Chem. Phys.* **76**, 860–865 (1982). [doi:10.1063/1.443058](https://doi.org/10.1063/1.443058)
  *Why:* measured partial cross sections and β of water's outer-valence ionization; the published part of the reference data of the xchem water runs (`xchem/references/workflow_and_inputs.md` §5).
- **[I25]** C. M. Truesdale, "Molecular photoemission studies using synchrotron radiation," report LBL-15902, Lawrence Berkeley Laboratory (1983; Ph.D. thesis, University of California, Berkeley). [OSTI 6293060](https://www.osti.gov/biblio/6293060)
  *Why:* its Table I holds the measured water partial cross sections the xchem water runs are compared with.

## 8. PySCF (Y)

- **[Y1]** Q. Sun, T. C. Berkelbach, N. S. Blunt, G. H. Booth, S. Guo, Z. Li, et al., G. K.-L. Chan, "PySCF: the Python-based simulations of chemistry framework," *WIREs Comput. Mol. Sci.* **8**, e1340 (2018). [doi:10.1002/wcms.1340](https://doi.org/10.1002/wcms.1340)
  *Why:* the design of PySCF (modular Python on fast integral back ends), and why it suits prototyping and cross-checks.
- **[Y2]** Q. Sun, X. Zhang, S. Banerjee, P. Bao, M. Barbry, N. S. Blunt, et al., G. K.-L. Chan, "Recent developments in the PySCF program package," *J. Chem. Phys.* **153**, 024109 (2020). [doi:10.1063/5.0006074](https://doi.org/10.1063/5.0006074)
  *Why:* the feature reference (TDDFT, CASSCF, relativistic and property modules, interfaces). Check here before you write your own code.
- **[Y3]** M. F. Herbst, M. Scheurer, T. Fransson, D. R. Rehn, A. Dreuw, "adcc: A versatile toolkit for rapid development of algebraic-diagrammatic construction methods," *WIREs Comput. Mol. Sci.* **10**, e1462 (2020). [doi:10.1002/wcms.1462](https://doi.org/10.1002/wcms.1462)
  *Why:* ADC (including CVS-ADC for core excitations) on top of an SCF from host programs such as PySCF. A quick single-reference core-spectrum cross-check.

## 9. Quantum (wavepacket) dynamics: MCTDH, vMCG, vibronic models (Q)

- **[Q1]** H.-D. Meyer, U. Manthe, L. S. Cederbaum, "The multi-configurational time-dependent Hartree approach," *Chem. Phys. Lett.* **165**, 73–78 (1990). [doi:10.1016/0009-2614(90)87014-I](https://doi.org/10.1016/0009-2614%2890%2987014-I)
  *Why:* the original MCTDH paper.
- **[Q2]** M. H. Beck, A. Jäckle, G. A. Worth, H.-D. Meyer, "The multiconfiguration time-dependent Hartree (MCTDH) method: a highly efficient algorithm for propagating wavepackets," *Phys. Rep.* **324**, 1–105 (2000). [doi:10.1016/S0370-1573(99)00047-2](https://doi.org/10.1016/S0370-1573%2899%2900047-2)
  *Why:* the standard MCTDH review (equations of motion, sum-of-products operators, natural populations as a convergence measure, spectra). The package authors ask for it to be cited.
- **[Q3]** H.-D. Meyer, F. Gatti, G. A. Worth (eds.), *Multidimensional Quantum Dynamics: MCTDH Theory and Applications* (Wiley-VCH, Weinheim, 2009). [doi:10.1002/9783527627400](https://doi.org/10.1002/9783527627400)
  *Why:* the book: theory, ML-MCTDH, potential fitting, and the nonadiabatic and spectroscopy applications chapter by chapter.
- **[Q4]** H. Wang, M. Thoss, "Multilayer formulation of the multiconfiguration time-dependent Hartree theory," *J. Chem. Phys.* **119**, 1289–1299 (2003). [doi:10.1063/1.1580111](https://doi.org/10.1063/1.1580111)
  *Why:* ML-MCTDH, which makes tens to hundreds of modes tractable.
- **[Q5]** O. Vendrell, H.-D. Meyer, "Multilayer multiconfiguration time-dependent Hartree method: Implementation and applications to a Henon–Heiles Hamiltonian and to pyrazine," *J. Chem. Phys.* **134**, 044135 (2011). [doi:10.1063/1.3535541](https://doi.org/10.1063/1.3535541)
  *Why:* the ML-MCTDH implementation in the Heidelberg package (cite it when you use ML-MCTDH there), with a vibronic (pyrazine) example.
- **[Q6]** G. A. Worth, "Quantics: A general purpose package for Quantum molecular dynamics simulations," *Comput. Phys. Commun.* **248**, 107040 (2020). [doi:10.1016/j.cpc.2019.107040](https://doi.org/10.1016/j.cpc.2019.107040)
  *Why:* the Quantics package (MCTDH, ML-MCTDH, G-MCTDH, vMCG and DD-vMCG, VCHam fitting) and its history.
- **[Q7]** H. Köppel, W. Domcke, L. S. Cederbaum, "Multimode Molecular Dynamics Beyond the Born-Oppenheimer Approximation," *Adv. Chem. Phys.* **57**, 59–246 (1984). [doi:10.1002/9780470142813.ch2](https://doi.org/10.1002/9780470142813.ch2)
  *Why:* the foundation of vibronic-coupling (LVC/QVC) model Hamiltonians, with symmetry selection rules for the coupling constants.
- **[Q8]** G. W. Richings, I. Polyak, K. E. Spinlove, G. A. Worth, I. Burghardt, B. Lasorne, "Quantum dynamics simulations using Gaussian wavepackets: the vMCG method," *Int. Rev. Phys. Chem.* **34**, 269–308 (2015). [doi:10.1080/0144235X.2015.1051354](https://doi.org/10.1080/0144235X.2015.1051354)
  *Why:* vMCG and its direct-dynamics form DD-vMCG, the route when no global model Hamiltonian is possible.
- **[Q9]** S. Gómez, M. Heindl, A. Szabadi, L. González, "From Surface Hopping to Quantum Dynamics and Back. Finding Essential Electronic and Nuclear Degrees of Freedom and Optimal Surface Hopping Parameters," *J. Phys. Chem. A* **123**, 8321–8332 (2019). [doi:10.1021/acs.jpca.9b06103](https://doi.org/10.1021/acs.jpca.9b06103)
  *Why:* a workflow that links SHARC and MCTDH on the same LVC model: choose the important modes and states, and calibrate surface-hopping settings against quantum dynamics.
- **[Q10]** L. S. Cederbaum, F. Tarantelli, "Nuclear dynamics of decaying states: A time-dependent formulation," *J. Chem. Phys.* **98**, 9691–9706 (1993). [doi:10.1063/1.464348](https://doi.org/10.1063/1.464348)
  *Why:* the time-dependent picture of excitation to a decaying (e.g. core-hole) state and its decay into final states, with the cross sections expressed through wavepackets. The basis for treating Auger decay during nuclear motion.
- **[Q11]** F. Gel'mukhanov, M. Odelius, S. P. Polyutov, A. Föhlisch, V. Kimberg, "Dynamics of resonant x-ray and Auger scattering," *Rev. Mod. Phys.* **93**, 035001 (2021). [doi:10.1103/RevModPhys.93.035001](https://doi.org/10.1103/RevModPhys.93.035001)
  *Why:* the review of electron–nuclear dynamics in resonant X-ray (RIXS) and resonant Auger scattering, including how detuning controls the effective scattering duration and hence how much nuclear motion the spectrum sees.
- **[Q12]** A. Freibert, D. Mendive-Tapia, N. Huse, O. Vendrell, "Femtosecond x-ray absorption spectroscopy of pyrazine at the nitrogen K-edge: on the validity of the Lorentzian limit," *J. Phys. B* **54**, 244003 (2021). [doi:10.1088/1361-6455/ac3846](https://doi.org/10.1088/1361-6455/ac3846)
  *Why:* MCTDH in both the valence and the core-excited manifolds, with explicit pump and probe pulses. The short-time ("Lorentzian") approximation, which neglects nuclear motion after the probe, reproduces the populations but misses vibronic features of the transient XAS, even with the short N 1s lifetime.
- **[Q13]** F. Segatta, D. Aranda, F. Aleotti, F. Montorsi, S. Mukamel, M. Garavelli, F. Santoro, A. Nenov, "Time-Resolved X-ray Absorption Spectroscopy: An MCTDH Quantum Dynamics Protocol," *J. Chem. Theory Comput.* **20**, 307–322 (2024). [doi:10.1021/acs.jctc.3c00953](https://doi.org/10.1021/acs.jctc.3c00953)
  *Why:* linear and pump–probe X-ray signal expressions for MCTDH dynamics, including the limit where the core-hole lifetime is much shorter than the nuclear and population dynamics. Full and approximate treatments are compared on a carbon K-edge transient absorption.
- **[Q14]** E. Rodríguez-Cuenca, A. Picón, S. Oberli, A. I. Kuleff, O. Vendrell, "Core-Hole Coherent Spectroscopy in Molecules," *Phys. Rev. Lett.* **132**, 263202 (2024). [doi:10.1103/PhysRevLett.132.263202](https://doi.org/10.1103/PhysRevLett.132.263202)
  *Why:* a coherent superposition of the two N 1s → π\* core-excited states of N₂O (ΔE ≈ 3.6 eV, 1.14 fs beats). XMS-CASPT2 surfaces plus MCTDH show that nuclear motion and Auger decay leave several beats before decoherence. A time-resolved XPS scheme with harmonic up-conversion at an XFEL is proposed to see them. A small benchmark for core-hole wavepacket work.
- **[Q15]** E. Rodríguez-Cuenca, A. I. Kuleff, O. Vendrell, "Enhancing Vibronic-Coupling Hamiltonian Parameterization with Machine Learning: The PyVCHAM Tool," *J. Chem. Theory Comput.* **22**, 5388–5398 (2026). [doi:10.1021/acs.jctc.6c00058](https://doi.org/10.1021/acs.jctc.6c00058)
  *Why:* ML-assisted fitting of vibronic-coupling Hamiltonians to ab initio points, an alternative to overlap-based LVC parametrization.
- **[Q16]** A. Raab, G. A. Worth, H.-D. Meyer, L. S. Cederbaum, "Molecular dynamics of pyrazine after excitation to the S2 electronic state using a realistic 24-mode model Hamiltonian," *J. Chem. Phys.* **110**, 936–946 (1999). [doi:10.1063/1.478061](https://doi.org/10.1063/1.478061)
  *Why:* the 4- and 24-mode pyrazine S2/S1 vibronic-coupling models behind the Heidelberg operators `pyr4+.op` / `pyr24+.op`, the classic MCTDH benchmark (mctdh `references/benchmark_pyrazine.md`).
- **[Q17]** H. R. Larsson, D. J. Tannor, "Dynamical pruning of the multiconfiguration time-dependent Hartree (DP-MCTDH) method: An efficient approach for multidimensional quantum dynamics," *J. Chem. Phys.* **147**, 044103 (2017). [doi:10.1063/1.4993219](https://doi.org/10.1063/1.4993219)
  *Why:* prints the primitive grid per mode and the mode combination for the 24-mode pyrazine model, and an independent ML-MCTDH re-run of the converged autocorrelation (a realistic late-time tolerance).
- **[Q18]** E. W. Fischer, P. Saalfrank, "A thermofield-based multilayer multiconfigurational time-dependent Hartree approach to non-adiabatic quantum dynamics at finite temperature," *J. Chem. Phys.* **155**, 134109 (2021). [doi:10.1063/5.0064013](https://doi.org/10.1063/5.0064013)
  *Why:* published 4-mode pyrazine populations (ML-MCTDH and the earlier ρMCTDH), autocorrelation and spectrum, for the bilinear and the linear Raab models: digitizable targets: their populations agree with an exact propagation to ≤ 4 × 10⁻³, their autocorrelation to 0.016 at late times.
- **[Q19]** L. P. Lindoy, D. Rodrigo-Albert, Y. Rath, I. Rungger, "pyTTN: An open-source toolbox for open and closed system quantum dynamics simulations using tree tensor networks," *J. Chem. Phys.* **163**, 202501 (2025). [doi:10.1063/5.0301775](https://doi.org/10.1063/5.0301775)
  *Why:* an open (Apache-2.0) tree-tensor-network (ML-MCTDH-type) code with a 24-mode pyrazine example and a single-core cost table; its pyrazine Hamiltonian enters the interstate bilinears once, not twice as the Heidelberg operator does.
- **[Q20]** J. Ren, W. Li, T. Jiang, Y. Wang, Z. Shuai, "Time-dependent density matrix renormalization group method for quantum dynamics in complex systems," *WIREs Comput. Mol. Sci.* **12**, e1614 (2022). [doi:10.1002/wcms.1614](https://doi.org/10.1002/wcms.1614)
  *Why:* the TD-DMRG / TDVP methods behind Renormalizer, the open MCTDH-type engine of the mctdh skill.
- **[Q21]** U. Manthe, "A multilayer multiconfigurational time-dependent Hartree approach for quantum dynamics on general potential energy surfaces," *J. Chem. Phys.* **128**, 164116 (2008). [doi:10.1063/1.2902982](https://doi.org/10.1063/1.2902982)
  *Why:* with Wang & Thoss 2003, the original multilayer MCTDH formulation behind `mctdh/scripts/ml_mctdh.py` (cited there, not consulted).
- **[Q22]** D. Mendive-Tapia, H.-D. Meyer, "Regularizing the MCTDH equations of motion through an optimal choice on-the-fly (i.e., spawning) of unoccupied single-particle functions," *J. Chem. Phys.* **153**, 234114 (2020). [doi:10.1063/5.0035581](https://doi.org/10.1063/5.0035581)
  *Why:* on-the-fly choice of unoccupied SPFs, the Heidelberg dynamicWF option; the automatic SPF growth of `ml_mctdh.py auto` is inspired by it (not the same rule).

## 10. FAIR data and reproducibility (F)

- **[F1]** M. D. Wilkinson, M. Dumontier, I. J. Aalbersberg, G. Appleton, M. Axton, A. Baak, et al., B. Mons, "The FAIR Guiding Principles for scientific data management and stewardship," *Sci. Data* **3**, 160018 (2016). [doi:10.1038/sdata.2016.18](https://doi.org/10.1038/sdata.2016.18)
  *Why:* the FAIR principles (findable, accessible, interoperable, reusable). The checklist for what to deposit with a paper.
- **[F2]** M. Barker, N. P. Chue Hong, D. S. Katz, A.-L. Lamprecht, C. Martinez-Ortiz, F. Psomopoulos, et al., T. Honeyman, "Introducing the FAIR Principles for research software," *Sci. Data* **9**, 622 (2022). [doi:10.1038/s41597-022-01710-x](https://doi.org/10.1038/s41597-022-01710-x)
  *Why:* FAIR for code: versions, identifiers, metadata, licences. This applies to patched binaries, wrappers and analysis scripts.
- **[F3]** S. P. Huber, S. Zoupanos, M. Uhrin, L. Talirz, L. Kahle, R. Häuselmann, et al., G. Pizzi, "AiiDA 1.0, a scalable computational infrastructure for automated reproducible workflows and data provenance," *Sci. Data* **7**, 300 (2020). [doi:10.1038/s41597-020-00638-4](https://doi.org/10.1038/s41597-020-00638-4)
  *Why:* provenance tracking for multi-stage workflows. Useful as a model even if you keep your own launch/status scripts.
- **[F4]** E. Posenitskiy, V. G. Chilkuri, A. Ammar, M. Hapka, K. Pernal, R. Shinde, et al., A. Scemama, "TREXIO: A file format and library for quantum chemistry," *J. Chem. Phys.* **158**, 174801 (2023). [doi:10.1063/5.0148161](https://doi.org/10.1063/5.0148161)
  *Why:* a program-independent format for wavefunction data, a candidate for depositing orbitals and CI vectors.
- **[F5]** G. K. Sandve, A. Nekrutenko, J. Taylor, E. Hovig, "Ten Simple Rules for Reproducible Computational Research," *PLoS Comput. Biol.* **9**, e1003285 (2013). [doi:10.1371/journal.pcbi.1003285](https://doi.org/10.1371/journal.pcbi.1003285)
  *Why:* the minimal reproducibility rules: record every step, version everything, keep the raw outputs behind each figure.

---

## Not included (could not be verified, or no such paper)
- **"The SHARC 4.0 paper":** no journal article describing SHARC 4.0 was found in Crossref or on sharc-md.org. The developers ask for the SHARC4.1 software DOI [H4] plus [H3]; the SHARC 4 interface redesign is [H5].
- **A dedicated paper on "how many trajectories"** for surface-hopping statistics: none could be verified. The topic is covered in [S1] (FAQ and checklist) and in [D1].
- **"Halbert" (core-excited vibronic models):** no matching publication could be identified, so it was left out. The verified MCTDH/vibronic X-ray works are [Q11]–[Q13] and the mctdh skill's references.
- **Author-list correction:** the Chem. Rev. 2017 X-ray review usually quoted as "Kowalewski, Bennett, Mukamel" has five authors (Kowalewski, Fingerhut, Dorfman, Bennett, Mukamel), see [P1].
