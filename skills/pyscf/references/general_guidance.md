# PySCF: general guidance (not validated in these projects unless stated)

Everything here is **[general guidance]** (PySCF documentation or common practice) unless a line points to
[recipes_validated_here.md](recipes_validated_here.md) or [s3df_install_and_cpu_test.md](s3df_install_and_cpu_test.md).
Test before relying on it, and move a lesson to the validated files once it has held in a real run.

## 1. Where PySCF fits in this ecosystem
| task | PySCF role | production code |
|---|---|---|
| target orbitals for scattering | RHF/ROHF orbitals + Molden (validated for UKRmol+) | UKRmol+ |
| core-excited states | CVS/REW-TDA benchmark (validated); ΔSCF/MOM core holes (not tested) | OpenMolcas RASSCF/RASPT2 |
| valence excited states | TDA/TDDFT, quick SA-CASSCF for active-space prototyping | OpenMolcas XMS-CASPT2 |
| geometries, Hessians | DFT + geomeTRIC, analytic Hessians (validated) | — |
| custom one-electron integrals, orbitals on grids | `mol.intor`, `dft.numint.eval_ao`, Becke grids (validated) | any code with Molden/HDF5 output |
| wavefunction analysis (densities, ELF, charges) | possible, but numpy code reading OpenMolcas HDF5 was used instead (validated) | OpenMolcas RASSI densities |

## 2. Quick checks that are cheap in PySCF
- **SCF sanity:** compare E_HF with another code at the same geometry, basis and contraction (spherical vs Cartesian,
  basis-set version); differences > 1e-6 Ha usually mean different basis definitions or geometry units.
- **CASSCF prototyping:** `mcscf.CASSCF(mf, ncas, nelecas)`; select active orbitals explicitly (`mc.sort_mo`, or an
  AVAS projection, `pyscf.mcscf.avas`); state-average with `mc.state_average_([w1, w2, ...])`. Use it to test active
  spaces and root counts before an OpenMolcas run; final numbers should come from the production code.
- **Relativity:** PySCF offers spin-free X2C (`scf.RHF(mol).x2c()`), not DKH2; for heavy atoms do not expect exact
  energy agreement with OpenMolcas DKH2 + AMFI. Spin–orbit work stays in OpenMolcas.
- **Core holes:** ΔSCF with maximum-overlap constraints (`scf.addons.mom_occ`) gives relaxed core IPs; frozen-orbital
  (Koopmans) core IPs are too high by roughly 10–20 eV for 1s holes. A relaxed-core target for scattering would start
  here (open item in [ukrmolplus](../../ukrmolplus/SKILL.md)).
- **Gauge checks for bound–bound transitions:** nabla integrals (`int1e_ipovlp`, ⟨∇i|j⟩) give velocity-form transition
  moments to compare with length-form ones; for exact states they agree, otherwise the difference is a quality measure.
- **Origin tests:** translate the molecule and recompute dipole matrix elements between orthogonal states; they must not
  change (non-zero changes reveal overlap contamination).
- **Correlated cross-checks:** EOM-CCSD (`pyscf.cc`) and ADC (`pyscf.adc`) modules exist; check the installed version's
  documentation for core-valence-separation options before using them for K edges.

## 3. Interfaces
- **Molden** is the practical interchange format (PySCF ↔ UKRmol+ validated; OpenMolcas writes Molden files that
  `molden.load` can read). Verify after every conversion: reproduce the AO overlap or the orbital norms, and compare
  orbital energies/occupations.
- **Orbital ordering and signs differ between codes;** match orbitals by overlap and character, never by index.
- **Spherical harmonics conventions** (ordering of p as x, y, z vs m = −1, 0, +1; signs of d/f) differ between Molden,
  PySCF and OpenMolcas HDF5; the overlap-reproduction test catches all of them.
- `pyscf.tools.cubegen` writes cube files for orbitals/densities; FCIDUMP (`pyscf.tools.fcidump`) for external CI codes.

## 4. Performance and housekeeping on S3DF
- Threads: `OMP_NUM_THREADS` (check `pyscf.lib.num_threads()`); in environments that also contain MKL/OpenMPI set
  `MKL_NUM_THREADS` consistently and avoid nested MPI × OpenMP oversubscription.
- Memory: `mol.max_memory` (MB) per process; density fitting (`.density_fit()`) for large bases.
- Scratch: point PySCF's temporary directory (`PYSCF_TMPDIR`) to node-local `/lscratch/$USER` in Slurm jobs, never to
  the small home directory.
- Restarts: `mf.chkfile` and `mf.init_guess = 'chkfile'`; second-order SCF (`mf.newton()`) or level shifts for hard
  cases.
- Record `pyscf.__version__`, the build string (`conda list` or `pip show`), the microarch level, threads, functional
  definition and grid level in every results JSON (validated practice in `cvd`).

## 5. When not to use PySCF here
- Spin–orbit-coupled heavy-atom states, large RAS spaces, XMS-CASPT2 and RASSI property matrices → OpenMolcas.
- Continuum (scattering) states → UKRmol+.
- Any environment whose compiled build has not passed the CPU test of
  [s3df_install_and_cpu_test.md](s3df_install_and_cpu_test.md) §3.
