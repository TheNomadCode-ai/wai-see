import subprocess
from pathlib import Path


def main():
    print("Packmol Times-8 Runner")
    print("Use this after polymerization step 4 trajectory is ready.\n")

    input_xyz_raw = input("Enter LAMMPS trajectory xyz filename/path (e.g. traj.xyz): ").strip()
    if not input_xyz_raw:
        raise ValueError("Input xyz path is required.")

    input_xyz = Path(input_xyz_raw)
    if not input_xyz.exists():
        raise FileNotFoundError(f"Input xyz file not found: {input_xyz}")

    box_size = float(input("Enter box size (e.g. 120): ").strip())
    tolerance = float(input("Enter packmol tolerance (e.g. 2.0): ").strip())

    output_xyz = input("Enter output xyz filename (default packed_times8.xyz): ").strip() or "packed_times8.xyz"
    packmol_input = "packmol_times8.inp"

    packmol_text = f"""
tolerance {tolerance}
filetype xyz
output {output_xyz}

structure {input_xyz.as_posix()}
  number 8
  inside box 0. 0. 0. {box_size}. {box_size}. {box_size}.
end structure
"""

    Path(packmol_input).write_text(packmol_text.strip() + "\n", encoding="utf-8")
    print(f"Packmol input file created: {packmol_input}")

    print("\nRunning Packmol (x8)...\n")
    process = subprocess.run(f'packmol < "{packmol_input}"', shell=True)

    if process.returncode != 0:
        print("Packmol failed. Check installation or input file.")
    else:
        print("Times-8 packing completed successfully.")
        print(f"Output file: {output_xyz}")


if __name__ == "__main__":
    main()
