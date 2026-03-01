import subprocess
import os

# ---------------- USER INPUT ----------------

input_xyz = input("Enter LAMMPS output xyz filename (e.g. polymerized.xyz): ")
box_size = float(input("Enter box size (e.g. 60): "))
tolerance = float(input("Enter packmol tolerance (e.g. 2.0): "))

output_xyz = "packed_stage2.xyz"
packmol_input = "packmol_stage2.inp"

# ---------------- CREATE PACKMOL INPUT FILE ----------------

packmol_text = f"""
tolerance {tolerance}
filetype xyz
output {output_xyz}

structure {input_xyz}
  number 2
  inside box 0. 0. 0. {box_size}. {box_size}. {box_size}.
end structure
"""

with open(packmol_input, "w") as f:
    f.write(packmol_text)

print("Packmol input file created.")

# ---------------- RUN PACKMOL ----------------

print("\nRunning Packmol...\n")

# This assumes packmol is in your PATH
process = subprocess.run(
    f"packmol < {packmol_input}",
    shell=True
)

if process.returncode != 0:
    print("Packmol failed. Check installation or input file.")
else:
    print("Packing completed successfully.")
    print(f"Output file: {output_xyz}")

