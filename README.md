# Vitrimer Design Pipeline

A desktop workflow for vitrimer model preparation and polymerization simulation setup using Packmol, Avogadro, VMD, and LAMMPS.

## Highlights

- Tkinter UI for end-to-end workflow management
- Packmol packing and VMD conversion helpers
- Polymerization controls with editable colvars force constants
- Local parallel job runner for queuing multiple simulation runs
- Per-job manifests and logs for reproducibility

## Project Structure

- `ui/vitrimer_design_ui.py` — main application UI
- `scripts/run_polymerisation_windows.py` — standalone polymerization script
- `scripts/polymer_job_runner.py` — local parallel queue runner
- `scripts/` — pipeline automation scripts (packing, conversion, helpers)
- `config/` — LAMMPS ReaxFF input configuration files
- `input_files/` — local private inputs (ignored by git)
- `output_files/` — generated artifacts and logs (ignored by git)
- `docs/STRUCTURE.md` — detailed directory layout

## Requirements

Install and configure externally:

- Python 3.10+
- Packmol
- Avogadro
- VMD (with TopoTools)
- LAMMPS executable (`lmp`, `lmp_serial`, etc.)

## Quick Start

1. Create and activate a Python environment.
2. Launch the UI:

   ```bash
   python ui/vitrimer_design_ui.py
   ```

3. Follow pipeline cards in order:
   - Pack molecules
   - Convert to LAMMPS
   - Configure polymerization and run
   - (Optional) Queue parallel jobs in the parallel runner panel

## Data Privacy / Repo Hygiene

This repository intentionally ignores simulation input data and generated outputs:

- `input_files/` contents are not tracked
- chemistry input artifacts (e.g., `.xyz`, force field input files) are ignored
- `output_files/` and logs are ignored

Use `input_files/.gitkeep` and `output_files/.gitkeep` to retain folder structure without exposing data.

## License

Add your preferred license before public release.
