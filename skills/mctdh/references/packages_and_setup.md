# Packages and setup: Heidelberg MCTDH, Quantics, and running them on S3DF

**Status:** the free route (Renormalizer TDVP-MPS + exact grid, `scripts/setup_dynamics_env.sh`) is installed and validated [validated 18 Nov 2026, Example B]. The Heidelberg MCTDH package and Quantics (on request, not open source) are optional and not yet run here.
- Facts about the codes come from their websites and documentation (checked 17 Nov 2026) and are tagged **[documentation]**.
- Advice is tagged **[general guidance]**.
- Papers are listed at the end (DOIs checked against Crossref).

## 1. The two packages

### Heidelberg MCTDH package [documentation]
- **Website:** https://www.pci.uni-heidelberg.de/tc/mctdh.html. **Documentation:** https://www.pci.uni-heidelberg.de/tc/usr/mctdh/doc/index.html (plus a User's Guide PDF).
- **Version:** 8.6. The citation page gives "Current version: 8.6.9 (2025)". The ML-MCTDH algorithm is in versions 8.5 and 8.6. Executables carry the version suffix (e.g. `autospec86`).
- **Availability:** distributed on request to researchers (contact on the website). [general guidance] Do not copy the code or binaries into shared trees for people who have not obtained it themselves.
- **Scope:** per the website, the traditional MCTDH algorithm is in general best suited for 4–12 degrees of freedom; the multilayer form treats much larger systems.
- **Programs in the package:**
  - **MCTDH:** propagation, relaxation and improved relaxation (eigenstates), Lanczos diagonalisation. `propagation exact` gives a numerically exact propagation in the full primitive product basis, the reference for convergence tests.
  - **Potential fitting:** Potfit, Monte-Carlo Potfit, CPD tools, Multi-Layer Potfit.
  - **VCHam:** parametrizes vibronic-coupling Hamiltonians and fits model dipole/polarizability surfaces.
  - **Analysis:** `autospec`, `crosscorr`, `flux`, `rdauto`, `rdcheck`, `rdgpop`, `rdsteps`, `showd1d`, `showsys`, `showspf`, …
  - **Elk:** the automatic program test.
- **Citation (from the package's citation page):**
  - **The package:** G. A. Worth, M. H. Beck, A. Jäckle, H.-D. Meyer, *The MCTDH Package*, Version 8.2 (2000); H.-D. Meyer, Version 8.3 (2002), Version 8.4 (2007); O. Vendrell, H.-D. Meyer, Version 8.5 (2013). Give the version you used.
  - **Papers:** the review (Beck et al. 2000) and the original papers (Meyer, Manthe, Cederbaum 1990; Manthe, Meyer, Cederbaum 1992).
  - **With ML-MCTDH, also:** Vendrell & Meyer 2011 (and Wang & Thoss 2003; Manthe 2008).

### Quantics [documentation]
- **Website:** https://www.chem.ucl.ac.uk/quantics/ (documentation v2.2 linked there). It grew out of the Heidelberg package (history in Worth, CPC 2020). It is hosted on GitLab and available on request (a GitLab account is needed).
- **Capabilities** (documentation "About" page):
  - **Wavepacket methods:** standard MCTDH, ML-MCTDH, G-MCTDH and numerically exact propagation;
  - **Gaussian wavepackets:** vMCG and direct dynamics (DD-vMCG);
  - **Classical methods:** classical trajectories and surface hopping (incl. DD-TSH);
  - **Other run types:** relaxation/improved relaxation, Lanczos and filter diagonalisation, density-matrix propagation (open systems, thermal relaxation), optimal/local control;
  - **Fitting:** natural-potential fitting and VCHam.
  - **Operators** may contain time-dependent terms (laser fields), and CAPs can be used.
- **DD-vMCG electronic structure:** the input documentation lists `qcprogram` = Gaussian, Molpro, Molcas, Q-Chem, ORCA, QoMMMa or External.
  - The QC points are stored in a database and interpolated (Shepard).
  - Since v1.3 the documentation lists MPI for DD-vMCG and the interface to QC programs.
  - Diabatization: propagation diabatisation [literature: Richings & Worth 2015; Christopoulou et al. 2021].
- **Cite:** Worth 2020 (Quantics). For vMCG: Worth & Burghardt 2003 and Richings et al. 2015. For DD-vMCG: Worth, Robb & Lasorne 2008 and Christopoulou et al. 2021.

### Open-source alternatives [licences checked on GitHub/GitLab/PyPI, 18 Nov 2026; features from the READMEs; only Renormalizer has been run here (Example B)]
- **Not open source:**
  - Heidelberg MCTDH and Quantics: on request.
  - Public repositories **without a licence** are not open source and cannot legally be reused, e.g. a public C++ ML-MCTDH implementation on GitHub with no licence. Check the licence, not the visibility.
- **Open codes:**

| Code | Licence | Use |
|---|---|---|
| Renormalizer (github shuaigroup/Renormalizer; install from GitHub, since PyPI only had an old 0.0.11 sdist on 18 Nov 2026) | Apache-2.0 | MPS/TD-DMRG and tree tensor networks (ML-MCTDH-like), automatic sum-of-products operators, finite temperature, spectra |
| PyTDSCF (github QCLovers/PyTDSCF) | GPL-3.0 | MCTDH and MPS-MCTDH, nonadiabatic populations, autocorrelation spectra, JAX/GPU. Non-Hermitian terms are not mentioned in its README |
| PyVCHAM (gitlab tc-heidelberg/pyvcham; `pip install pyvcham`, **Python 3.10–3.12 only**, TensorFlow ≥ 2.17) | MIT | ML/autodiff fit of vibronic-coupling Hamiltonians from OpenMolcas or adcc data, exported as JSON for MCTDH-type codes [literature: Rodríguez-Cuenca 2026]. Its examples include core-excited ADC(2)-x data along all 12 normal modes of C₂H₂F₂ (`Examples/c2h2f2`), a reusable core-block benchmark |
| SHARC 4 LVC scripts (github sharc-md/sharc) | GPL-3.0 | κ/λ/γ from ±δ overlaps; SH on the same model |
| QDng (github quantum-dynamics-ng/QDng) | GPL-3.0-only | Exact grid dynamics in C++: several states with couplings, laser fields, optimal control |
| WavePacket (sourceforge wavepacket) | GPLv2 | Grid TDSE and Lindblad dynamics, coupled surfaces, fields (C++/MATLAB/Python) |
| ElVibRot-TnumTana (github lauvergn) | GNU GPL/LGPL files | Curvilinear coordinates with a numerical kinetic-energy operator; wavepackets with time-dependent H |
| pySpawn17 (github blevine37) | MIT | Full multiple spawning |
| pyTTN (gitlab.npl.co.uk/qsm/pyttn; licence file checked 14 Dec 2026) | Apache-2.0 | C++/Python tree tensor networks (ML-MCTDH-type), adaptive one-site TDVP, open and closed systems; ships a 24-mode pyrazine example (its Hamiltonian enters the interstate bilinears once, half the Heidelberg operator's strength) |
| MPSQD (github qiangshi-group/MPSQD) | MIT | MPS TDSE and HEOM; its `examples/tools` holds public copies of the Heidelberg pyrazine operators `pyr4+.op` / `pyr24+.op` |

- **Renormalizer as the MCTDH-type engine** [validated 18 Nov 2026, N₂O core-hole coherence replication]:
  - **Install:** run `../scripts/setup_dynamics_env.sh <venv> <python> [--with-pyscf]`.
    - It builds an isolated venv with `numpy<2.3 scipy<1.16 h5py matplotlib pillow sympy opt_einsum pyyaml pytest qutip print-tree2` and Renormalizer from GitHub, pinned to the tested commit `3507afde`.
    - It then runs the self-tests (~8 min, one core).
    - Manual equivalent: the same pip lines, then `pip install git+https://github.com/shuaigroup/Renormalizer.git@3507afde83fd6f408c1c2198aad4dfe455d88312`.
  - **Provenance:** github.com/shuaigroup/Renormalizer (Shuai group; Apache-2.0); tested commit `3507afde` (merge of 14 Oct 2026).
    - The GitHub code still reports version 0.0.11, the same label as the June 2024 PyPI release, although it is >2 years newer.
    - Record the commit (`pip show` cannot tell them apart; read `direct_url.json` in the dist-info).
  - **What it is:** a tensor-network (MPS / TD-DMRG, tree tensor network) code, not MCTDH. It uses the same Dirac–Frenkel/TDVP variational principle; an MPS is a linear tree, and ML-MCTDH is a general tree. Call results "MCTDH-type", not "MCTDH".
  - **Benchmark first:** its shipped `vibronic/tests/test_pyr4.py` (4-mode pyrazine vs the MCTDH reference populations it ships, = smoke test T4) passed 4/4 in 19 s. Its tolerance is 0.02 (absolute), and the shipped reference curve is itself 3.5 × 10⁻³ from the exact answer at 100 fs: for tighter checks use an exact propagation (`scripts/vc_wavepacket.py exact`). [validated 14 Dec 2026]
  - **Model:** `BasisMultiElectron([states])` + `BasisSHO(mode, ω, n)`. Ops `"p^2"` (×½), `"x^n"` for polynomial potentials; `BasisSHO`'s x is mass-weighted, so q^n = ω^{n/2} x^n. Electronic projectors `Op(r"a^\dagger a", [i, j])`.
  - **Coherent launch without MPS surgery:**
    - start from `Mps.hartree_product_state(model, {state: [c1, c2]})` (a coefficient vector on the electronic site);
    - relax the vibrational part in imaginary time (`evolve(mpo, -1j*dτ)` + `normalize("mps_and_coeff")`) under H_relax = Σ_s |s⟩⟨s|(T + V_S0) in the *same* model;
    - then evolve with the real H.
    - Replacing site tensors by hand breaks the quantum-number bookkeeping (`svd_qn` reshape error).
  - **TDVP-PS cannot grow the bond dimension:** call `expand_bond_dimension(mpo, include_ex=False)` once.
    - Without it, a product state stays mean-field (the coherence frozen at its initial value).
    - Re-expanding an expanded MPS, or zero-coefficient terms in the Hamiltonian, trip `assert ret_mpsi.any()`.
  - **Coherence:** `mps.expectation(Mpo(model, Op(r"a^\dagger a", [i, j])))` = ⟨χ_i|χ_j⟩ directly. Check the sign of Im against an exact grid; an extra `conj()` was caught that way.
  - **Accuracy:** 2-mode test vs analytic 5×10⁻¹¹ (T9); vs an exact split-operator grid on the same 2-state, 2-mode N₂O-like Hamiltonian, complex χ₁₂ within 1.2×10⁻³ (T10). Both runs take seconds.
  - **On a real ab initio surface** (2D XMS-CASPT2, 2 core-excited states + S₀):
    - an order-6 polynomial fit in S₀ dimensionless normal coordinates gave RMS 2.4–2.7 meV (max ~20 meV at the 3 eV window edge);
    - the fit changes χ₁₂ by ≤ 5×10⁻³;
    - Renormalizer vs the exact grid on the identical polynomial gave \|Δχ₁₂\| ≤ 2×10⁻³ (purity ≤ 1×10⁻³), in ~15 s (SHO basis 50, bond 20, dt 0.01 fs).
    - [validated 18 Nov 2026]
- **Tree tensor networks (the ML-MCTDH format) in Renormalizer** (`renormalizer.tn`) [calls validated 14 Dec 2026 on 4-mode pyrazine; 24-mode statements: run 15 Dec 2026]:
  - tree: `BasisTree.binary_mctdh(basis, contract_primitive=True)` (every primitive contracted to SPFs) or a custom
    tree of `TreeNodeBasis` nodes; the electronic node at the root above a binary tree of the vibrations worked well;
  - `TTNO(tree, ham_terms)`, `TTNS(tree, condition)`, then `ttns.compress_config = CompressConfig(fixed, max_bonddim=M)`
    and `expand_bond_dimension_general(ttns, ttno, ex_mps=None)` once (TDVP-PS cannot grow M); `EvolveConfig(tdvp_ps)`;
  - observables: `ttns.expectation(TTNO(tree, op))`, `ttns.overlap(bra)` = ⟨bra|self⟩, `calc_1dof_rdm` (basis edges);
  - the installed wheel has no `tn` tests; the repository's `renormalizer/tn/tests/test_evolve.py` and
    `example/ttns/sbm_zt.py` show the calls.
  - Cost on one core (24-mode pyrazine, 25 sites, dt 0.25 fs; production runs, per fs of propagation): tree TN 6 / 24
    / 95 s at M = 20 / 32 / 48; MPS 21 / 86 s at M = 20 / 40. At equal wall time the tree is 2–5× closer to the
    converged ML-MCTDH autocorrelation than the MPS up to 150 fs; at equal M the accuracy is comparable. Time a short
    probe, but do not quote it as the production cost: 1-fs probes with start-up misestimated these by up to 2×
    (tree: too high; MPS: too low).
    [run 15 Dec 2026]
- **MPS overlaps:** `Mps.dot` does not conjugate: ⟨a|b⟩ = `a.conj().dot(b)`, and a(2t) = `psi.dot(psi)`. [validated 14 Dec 2026]
- **Decay without non-Hermitian support:** with one constant Γ per core state and no back-coupling, apply e^(−Γt/2ħ) to the amplitudes afterwards (golden rule 6). An open propagator therefore does not need complex potentials for lifetime-limited core dynamics. [general guidance]
- **Cross-check an open tensor-network code against an exact grid** on a ≤ 4-mode reduction before production (the analogue of `propagation exact`). Test compiled Python packages on the target node type first (see [pyscf](../../pyscf/SKILL.md)). [general guidance]

### Which engine for which job [general guidance, built on the literature]
The Heidelberg-package view. For the open engines AUQChem ships, with the evidence for each, what to install
and the chains with the other skills, see [choosing_an_engine.md](choosing_an_engine.md).

| Job | Engine | Why |
|---|---|---|
| ≤ ~12 active modes, a few states, LVC/QVC | MCTDH (multi-set) | Converges to the exact result; spectra from autocorrelations |
| Tens to hundreds of modes, LVC (incl. bath modes) | ML-MCTDH | Tree tensor format [literature: Wang & Thoss 2003; Vendrell & Meyer 2011] |
| Benchmark of the above on ≤ 4–5 modes | `propagation exact` | Numerically exact in the same input framework |
| No global model possible (bond breaking, large amplitude) | DD-vMCG (Quantics) | On-the-fly potentials with quantum nuclei [literature: Richings 2015; Bennett 2024] |
| Statistics, settings scans, SH calibration | SHARC on the same LVC | Cheap, and comparable with MCTDH [literature: Plasser 2019; Zobel 2021] |

## 2. Operator and input files (structure from the shipped examples) [documentation]
- **Copy the conventions from the shipped vibronic examples, never from memory.** For instance:
  - `operators/pyr4+.op`: the 4-mode bilinear pyrazine model of Raab et al. 1999;
  - `inputs/pyr6.inp`: the 6-mode pyrazine input, combined modes, multi-set.
- **The pattern of an LVC operator file** (our own schematic for a 2-state, 2-mode model written from the published
  Hamiltonian form, not a copy of a shipped file; values are placeholders, energies in eV):
```
PARAMETER-SECTION
w1 = 0.10 , ev          # mode frequencies
w2 = 0.20 , ev
e1 = -0.40 , ev         # diabatic vertical energies (relative)
e2 =  0.40 , ev
k1_s1 = -0.05 , ev      # kappa: intrastate linear coupling of the totally symmetric mode
k1_s2 =  0.10 , ev
l2 = 0.15 , ev          # lambda: interstate coupling of the coupling mode
end-parameter-section
HAMILTONIAN-SECTION
 modes   | el | q1 | q2
w1       |2  KE                 # kinetic energy (KE already contains 1/2)
0.5*w1   |2  q^2                # harmonic potential w/2 Q^2
w2       |3  KE
0.5*w2   |3  q^2
e1       |1 S1&1                # diagonal electronic energies
e2       |1 S2&2
k1_s1    |1 S1&1  |2 q          # kappa terms
k1_s2    |1 S2&2  |2 q
l2       |1 S1&2  |3 q          # lambda term (off-diagonal)
end-hamiltonian-section
end-operator
```
- Check the conventions (factor 2 on bilinear terms, how gamma is written, units) against the package's own shipped
  vibronic examples (e.g. the 4-mode bilinear pyrazine model of Raab et al. 1999 and the 6-mode pyrazine input), never
  from memory. AUQChem's free route builds the same model with `scripts/fit_sop_model.py` (sum-of-products in normal
  coordinates) for Renormalizer.
- **And in `pyr6.inp`:**
  - `RUN-SECTION` (`propagation`, `tfinal`, `tout`, `tpsi`, `auto steps gridpop`);
  - `OPERATOR-SECTION` (`opname`);
  - `SPF-BASIS-SECTION` (`multi-set`; combined modes, e.g. `v10a, v6a = 13, 10`, i.e. SPFs per electronic state);
  - `PRIMITIVE-BASIS-SECTION` (`HO` DVRs with N, centre, frequency, mass; `el el 2`);
  - `INTEGRATOR-SECTION`;
  - `INIT_WF-SECTION` (`build`, `init_state`, HO functions).
- **Rules from the Hamiltonian documentation:**
  - parameters are always real;
  - the imaginary unit `I` may appear in the coefficient column or any DOF column, which gives complex SOC elements and −iΓ/2 decay terms;
  - there must be no sums or brackets in a Hamiltonian line;
  - CAPs are defined in the `LABELS-SECTION`, e.g. `CAP[ … ]` with position, strength, order and side (see "Built-in Symbols").
- **Initial states:**
  - a relaxation run for the vibrational ground state;
  - then `operate` in the INIT_WF section to apply a dipole operator, i.e. vertical excitation or the X-ray probe step.
- **Electronic coordinate conventions:** check how `S1&2` is defined (symmetric pair vs one-sided) in "Built-in Symbols" before you enter complex couplings. Test with the 2-state SOC smoke test in validation_and_staged_plan.md. [general guidance]

## 3. Output files and analysis [documentation]
- **Output files:**
  - `auto`: the autocorrelation;
  - `autoe`: the autocorrelation computed with the least important natural orbital omitted, an error estimate;
  - `gridpop`: grid populations;
  - `psi`: the wavefunction (written every `tpsi`);
  - `steps`, `output`, `timing`, `speed`;
  - `check`: read with `rdcheck` (state populations, natural populations, expectation values).
- **`autospec`:**
  - computes the spectrum from the autocorrelation with the weight exp(−(t/τ)^iexp) times optional cos^n filters;
  - **width conversion:** FWHM = 1.32 eV fs/τ (iexp = 1) or 2.2 eV fs/τ (iexp = 2);
  - **lifetime damping:** for a core-hole width Γ (FWHM), use iexp = 1 and τ[fs] = 1.32/Γ[eV];
  - check the time axis and normalization of `auto` in the output documentation before you convert.
- **Other tools:**
  - `crosscorr`: cross-correlation of two propagations (pump–probe and RIXS-type signals);
  - `rdgpop`: grid populations at the grid edges (basis adequacy);
  - `showd1d` / `showsys`: reduced densities and 2D cuts of the potentials;
  - `flux`: flux into CAPs (dissociation yields).

## 4. S3DF notes [general guidance]
- **Build:**
  - use a Fortran compiler with BLAS/LAPACK from group or system software, not from the assistant's sandbox;
  - compile on the node architecture you will run on;
  - run the package's Elk tests on a compute node before any production. Compiled packages have failed on the AMD nodes before; see [pyscf](../../pyscf/SKILL.md) and [hpc-s3df](../../hpc-s3df/SKILL.md).
- **Where:**
  - install under the software root (`<software-root>/mctdh/<version>`, registered; hpc-s3df software_root.md), never in `$HOME` or a project folder;
  - write a `VERSION` file (package version, compiler, flags, date, Elk test result);
  - keep licensed sources readable only by licensed users.
- **How it runs:**
  - MCTDH runs as single-node, shared-memory jobs [literature: Brill & Meyer 2009 on the shared-memory parallelization]; request one node or a fraction of one with matching threads;
  - DD-vMCG instead drives many electronic-structure single points. Treat it like a trajectory ensemble: per-call timeouts and retries, node-local scratch for OpenMolcas, and a database that is only appended to. The hpc-s3df patterns apply.
- **Files:**
  - `psi` files can be large: set `tpsi` to what the analysis needs, run in scratch, and copy back `auto`, `check`, `gridpop`, `output`, the `.op`/`.inp` files and the analysis results;
  - keep the operator generator script and its input parameters with the results.
- **Convergence scans** (SPFs, grids, trees, integrator tolerances) are many independent jobs. Use Slurm arrays with the launch/status design of hpc-s3df, and one directory per variant with its own input.
- **Before a long run:**
  - run 5–10 fs, read the `timing`/`speed` output and the memory estimate, and extrapolate the cost;
  - for a large SPF product, switch to ML-MCTDH rather than adding cores.

## References (verified against Crossref, 16–17 Nov 2026)
- H.-D. Meyer, U. Manthe, L. S. Cederbaum, "The multi-configurational time-dependent Hartree approach," *Chem. Phys. Lett.* **165**, 73–78 (1990). [doi:10.1016/0009-2614(90)87014-I](https://doi.org/10.1016/0009-2614%2890%2987014-I)
- U. Manthe, H.-D. Meyer, L. S. Cederbaum, "Wave-packet dynamics within the multiconfiguration Hartree framework: General aspects and application to NOCl," *J. Chem. Phys.* **97**, 3199–3213 (1992). [doi:10.1063/1.463007](https://doi.org/10.1063/1.463007)
- M. H. Beck, A. Jäckle, G. A. Worth, H.-D. Meyer, "The multiconfiguration time-dependent Hartree (MCTDH) method: a highly efficient algorithm for propagating wavepackets," *Phys. Rep.* **324**, 1–105 (2000). [doi:10.1016/S0370-1573(99)00047-2](https://doi.org/10.1016/S0370-1573%2899%2900047-2)
- H.-D. Meyer, "Studying molecular quantum dynamics with the multiconfiguration time-dependent Hartree method," *WIREs Comput. Mol. Sci.* **2**, 351–374 (2012). [doi:10.1002/wcms.87](https://doi.org/10.1002/wcms.87)
- H.-D. Meyer, F. Gatti, G. A. Worth (eds.), *Multidimensional Quantum Dynamics: MCTDH Theory and Applications* (Wiley-VCH, Weinheim, 2009). [doi:10.1002/9783527627400](https://doi.org/10.1002/9783527627400)
- M. Brill, H.-D. Meyer, "Shared Memory Parallelization of the Multiconfiguration Time-Dependent Hartree Method," in *Multidimensional Quantum Dynamics* (Wiley-VCH, 2009), pp. 149–160. [doi:10.1002/9783527627400.ch15](https://doi.org/10.1002/9783527627400.ch15)
- H. Wang, M. Thoss, "Multilayer formulation of the multiconfiguration time-dependent Hartree theory," *J. Chem. Phys.* **119**, 1289–1299 (2003). [doi:10.1063/1.1580111](https://doi.org/10.1063/1.1580111)
- U. Manthe, "A multilayer multiconfigurational time-dependent Hartree approach for quantum dynamics on general potential energy surfaces," *J. Chem. Phys.* **128**, 164116 (2008). [doi:10.1063/1.2902982](https://doi.org/10.1063/1.2902982)
- O. Vendrell, H.-D. Meyer, "Multilayer multiconfiguration time-dependent Hartree method: Implementation and applications to a Henon–Heiles Hamiltonian and to pyrazine," *J. Chem. Phys.* **134**, 044135 (2011). [doi:10.1063/1.3535541](https://doi.org/10.1063/1.3535541)
- H. Wang, "Multilayer Multiconfiguration Time-Dependent Hartree Theory," *J. Phys. Chem. A* **119**, 7951–7965 (2015). [doi:10.1021/acs.jpca.5b03256](https://doi.org/10.1021/acs.jpca.5b03256)
- A. Jäckle, H.-D. Meyer, "Product representation of potential energy surfaces," *J. Chem. Phys.* **104**, 7974–7984 (1996). [doi:10.1063/1.471513](https://doi.org/10.1063/1.471513) (potfit)
- M. H. Beck, H.-D. Meyer, "An efficient and robust integration scheme for the equations of motion of the multiconfiguration time-dependent Hartree (MCTDH) method," *Z. Phys. D* **42**, 113–129 (1997). [doi:10.1007/s004600050342](https://doi.org/10.1007/s004600050342) (CMF integrator)
- I. Burghardt, H.-D. Meyer, L. S. Cederbaum, "Approaches to the approximate treatment of complex molecular systems by the multiconfiguration time-dependent Hartree method," *J. Chem. Phys.* **111**, 2927–2939 (1999). [doi:10.1063/1.479574](https://doi.org/10.1063/1.479574) (G-MCTDH)
- G. A. Worth, "Quantics: A general purpose package for Quantum molecular dynamics simulations," *Comput. Phys. Commun.* **248**, 107040 (2020). [doi:10.1016/j.cpc.2019.107040](https://doi.org/10.1016/j.cpc.2019.107040)
- G. A. Worth, I. Burghardt, "Full quantum mechanical molecular dynamics using Gaussian wavepackets," *Chem. Phys. Lett.* **368**, 502–508 (2003). [doi:10.1016/S0009-2614(02)01920-6](https://doi.org/10.1016/S0009-2614%2802%2901920-6)
- G. W. Richings, I. Polyak, K. E. Spinlove, G. A. Worth, I. Burghardt, B. Lasorne, "Quantum dynamics simulations using Gaussian wavepackets: the vMCG method," *Int. Rev. Phys. Chem.* **34**, 269–308 (2015). [doi:10.1080/0144235X.2015.1051354](https://doi.org/10.1080/0144235X.2015.1051354)
- G. A. Worth, M. A. Robb, B. Lasorne, "Solving the time-dependent Schrödinger equation for nuclear motion in one step: direct dynamics of non-adiabatic systems," *Mol. Phys.* **106**, 2077–2091 (2008). [doi:10.1080/00268970802172503](https://doi.org/10.1080/00268970802172503)
- G. W. Richings, G. A. Worth, "A Practical Diabatisation Scheme for Use with the Direct-Dynamics Variational Multi-Configuration Gaussian Method," *J. Phys. Chem. A* **119**, 12457–12470 (2015). [doi:10.1021/acs.jpca.5b07921](https://doi.org/10.1021/acs.jpca.5b07921)
- G. Christopoulou, A. Freibert, G. A. Worth, "Improved algorithm for the direct dynamics variational multi-configurational Gaussian method," *J. Chem. Phys.* **154**, 124127 (2021). [doi:10.1063/5.0043720](https://doi.org/10.1063/5.0043720)
- T. J. Penfold, M. Pápai, K. B. Møller, G. A. Worth, "Excited state dynamics initiated by an electromagnetic field within the Variational Multi-Configurational Gaussian (vMCG) method," *Comput. Theor. Chem.* **1160**, 24–30 (2019). [doi:10.1016/j.comptc.2019.05.012](https://doi.org/10.1016/j.comptc.2019.05.012)
- O. Bennett, A. Freibert, K. E. Spinlove, G. A. Worth, "Prediction through quantum dynamics simulations: Photo-excited cyclobutanone," *J. Chem. Phys.* **160**, 174305 (2024). [doi:10.1063/5.0203654](https://doi.org/10.1063/5.0203654) (MCTDH on a vibronic model and DD-vMCG on the fly for the same molecule: a worked comparison of the two routes)
- A. Raab, G. A. Worth, H.-D. Meyer, L. S. Cederbaum, "Molecular dynamics of pyrazine after excitation to the S2 electronic state using a realistic 24-mode model Hamiltonian," *J. Chem. Phys.* **110**, 936–946 (1999). [doi:10.1063/1.478061](https://doi.org/10.1063/1.478061)
- F. Plasser, S. Gómez, M. F. S. J. Menger, S. Mai, L. González, *Phys. Chem. Chem. Phys.* **21**, 57–69 (2019). [doi:10.1039/C8CP05662E](https://doi.org/10.1039/C8CP05662E)
- J. P. Zobel, M. Heindl, F. Plasser, S. Mai, L. González, *Acc. Chem. Res.* **54**, 3760–3771 (2021). [doi:10.1021/acs.accounts.1c00485](https://doi.org/10.1021/acs.accounts.1c00485)
