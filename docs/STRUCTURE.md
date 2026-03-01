# Repository Structure

This document describes the organisation of the `wai-see` repository after the
2026-03 reorganisation.

```
wai-see/
├── scripts/                        # Automation and pipeline scripts
│   ├── 1_packmol_packing.py        # Step 1 – pack molecules with Packmol
│   ├── 2_avogadro_opening.py       # Step 2 – open output in Avogadro
│   ├── 3_lammps_conversion.py      # Step 3 – convert to LAMMPS format
│   ├── polymer_job_runner.py       # Local parallel job-queue runner
│   ├── run_packmol_times8.py       # Batch Packmol helper (×8 replications)
│   ├── run_packmol_2nd_step.py     # Second-stage Packmol packing helper
│   ├── run_polymerisation_windows.py  # Standalone polymerisation script
│   └── open_vmd.py                 # VMD launch helper
├── ui/
│   └── vitrimer_design_ui.py       # Main Tkinter desktop application
├── config/                         # LAMMPS input configuration files
│   ├── in.reaxff_annealing.txt
│   ├── in.reaxff_strained_x.txt
│   ├── in.reaxff_strained_y.txt
│   └── in.reaxff_strained_z.txt
├── input_files/                    # Private simulation inputs (git-ignored)
├── output_files/                   # Generated artefacts and logs (git-ignored)
├── docs/
│   └── STRUCTURE.md                # This file
├── README.md
└── .gitignore
```

## Directory descriptions

| Directory | Purpose |
|-----------|---------|
| `scripts/` | All Python automation scripts used in the vitrimer preparation pipeline. |
| `ui/` | The Tkinter GUI application (`vitrimer_design_ui.py`). |
| `config/` | LAMMPS ReaxFF input files for annealing and strain simulations. |
| `input_files/` | Local private inputs (molecule files, force-field data). Not tracked by git. |
| `output_files/` | Simulation outputs and logs. Not tracked by git. |
| `docs/` | Project documentation. |
