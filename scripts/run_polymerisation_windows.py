import os
import re
import shutil
import subprocess
from pathlib import Path


def ask_inputs():
    run_steps = input("Enter LAMMPS run steps (e.g. 150000): ").strip()

    print("\n--- Update Atom Numbers ---")
    epox_O = input("Enter atom number for O_epoxide: ").strip()
    epox_C = input("Enter atom number for C_epoxide: ").strip()

    acid_C = input("Enter atom number for C_epoxide (acid formation block): ").strip()
    acid_O = input("Enter atom number for O_acid: ").strip()

    H_acid = input("Enter atom number for H_acid: ").strip()
    O_epoxide = input("Enter atom number for O_epoxide (proton transfer block): ").strip()

    print("\n--- Update Colvars Parameters ---")
    centers_epox = float(input("Enter centers value for Epoxide breaking block: ").strip())
    centers_acid = float(input("Enter centers value for Acid formation block: ").strip())
    centers_proton = float(input("Enter centers value for Proton transfer block: ").strip())
    force_epox = float(input("Enter forceConstant for Epoxide breaking block (default 0.8): ").strip() or "0.8")
    force_acid = float(input("Enter forceConstant for Acid formation block (default 8.0): ").strip() or "8.0")
    force_proton = float(input("Enter forceConstant for Proton transfer block (default 5.0): ").strip() or "5.0")
    target_num_steps = input("Enter targetNumSteps value (e.g. 10000): ").strip()

    return {
        "run_steps": run_steps,
        "epox_O": epox_O,
        "epox_C": epox_C,
        "acid_C": acid_C,
        "acid_O": acid_O,
        "H_acid": H_acid,
        "O_epoxide": O_epoxide,
        "centers_epox": centers_epox,
        "centers_acid": centers_acid,
        "centers_proton": centers_proton,
        "force_epox": force_epox,
        "force_acid": force_acid,
        "force_proton": force_proton,
        "target_num_steps": target_num_steps,
    }


def resolve_lammps_executable(workdir: Path):
    env_path = os.environ.get("LAMMPS_EXE", "").strip()
    if env_path:
        exe = Path(env_path)
        if exe.exists():
            return str(exe)

    local_candidates = [
        workdir / "lmp_serial.exe",
        workdir / "lmp.exe",
        workdir / "lmp_mpi.exe",
        Path(r"C:\LAMMPS\bin\lmp_serial.exe"),
        Path(r"C:\LAMMPS\bin\lmp.exe"),
        Path(r"C:\LAMMPS\bin\lmp_mpi.exe"),
    ]

    for candidate in local_candidates:
        if candidate.exists():
            return str(candidate)

    for cmd_name in ["lmp_serial", "lmp", "lmp_mpi"]:
        found = shutil.which(cmd_name)
        if found:
            return found

    return None


def update_in_reaxff(in_file: Path, run_steps: str):
    if not in_file.exists():
        raise FileNotFoundError(f"Missing file: {in_file}")

    content = in_file.read_text(encoding="utf-8")
    updated, count = re.subn(r"^\s*run\s+\d+\s*$", f"run {run_steps}", content, flags=re.MULTILINE)

    if count == 0:
        updated = content.rstrip() + f"\nrun {run_steps}\n"

    in_file.write_text(updated, encoding="utf-8")
    print("Updated run steps in in.reaxff.txt")


def generate_colvars(colvars_file: Path, params: dict):
    walls = [
        (params["centers_epox"] - 2, params["centers_epox"] + 2),
        (params["centers_acid"] - 2, params["centers_acid"] + 2),
        (params["centers_proton"] - 2, params["centers_proton"] + 2),
    ]

    colvars_text = f"""colvarsTrajFrequency 100
colvarsRestartFrequency 1000

# Epoxide C-O breaking
colvar {{
  name dist_CO_epoxide
  width 0.10
  distance {{
    group1 {{ atomNumbers {params['epox_O']} }}
    group2 {{ atomNumbers {params['epox_C']} }}
  }}
}}
harmonic {{
  colvars dist_CO_epoxide
  centers {params['centers_epox']}
  targetCenters 2.439
  targetNumSteps {params['target_num_steps']}
  forceConstant {params['force_epox']}
}}
harmonicWalls {{
  colvars dist_CO_epoxide
  lowerWalls {walls[0][0]}
  lowerWallConstant 5.0
  upperWalls {walls[0][1]}
  upperWallConstant 5.0
}}

# C(epoxide) - O(acid) bond formation
colvar {{
  name dist_CO_acid
  width 0.10
  distance {{
    group1 {{ atomNumbers {params['acid_C']} }}
    group2 {{ atomNumbers {params['acid_O']} }}
  }}
}}
harmonic {{
  colvars dist_CO_acid
  centers {params['centers_acid']}
  targetCenters 1.43
  targetNumSteps {params['target_num_steps']}
  forceConstant {params['force_acid']}
}}
harmonicWalls {{
  colvars dist_CO_acid
  lowerWalls {walls[1][0]}
  lowerWallConstant 5.0
  upperWalls {walls[1][1]}
  upperWallConstant 5.0
}}

# Proton transfer
colvar {{
  name d_H_diff
  width 0.1
  distance {{
    group1 {{ atomNumbers {params['H_acid']} }}
    group2 {{ atomNumbers {params['O_epoxide']} }}
  }}
}}
harmonic {{
  colvars d_H_diff
  centers {params['centers_proton']}
  targetCenters 1.1
  targetNumSteps {params['target_num_steps']}
  forceConstant {params['force_proton']}
}}
harmonicWalls {{
  colvars d_H_diff
  lowerWalls {walls[2][0]}
  lowerWallConstant 2.0
  upperWalls {walls[2][1]}
  upperWallConstant 2.0
}}
"""

    colvars_file.write_text(colvars_text, encoding="utf-8")
    print("New colvars.in.txt generated successfully.")


def run_lammps(lammps_exe: str, workdir: Path):
    in_file = workdir / "in.reaxff.txt"
    if not in_file.exists():
        raise FileNotFoundError("in.reaxff.txt not found in current folder.")

    print("\nStarting LAMMPS polymerisation run...\n")
    result = subprocess.run([lammps_exe, "-in", "in.reaxff.txt"], cwd=str(workdir))

    if result.returncode != 0:
        raise RuntimeError(f"LAMMPS exited with code {result.returncode}")

    print("\nSimulation finished.")


def main():
    workdir = Path.cwd()
    params = ask_inputs()

    update_in_reaxff(workdir / "in.reaxff.txt", params["run_steps"])
    generate_colvars(workdir / "colvars.in.txt", params)

    lammps_exe = resolve_lammps_executable(workdir)
    if not lammps_exe:
        raise FileNotFoundError(
            "LAMMPS executable not found. Set LAMMPS_EXE env var or install lmp/lmp_serial in PATH."
        )

    print(f"Using LAMMPS executable: {lammps_exe}")
    run_lammps(lammps_exe, workdir)


if __name__ == "__main__":
    main()
