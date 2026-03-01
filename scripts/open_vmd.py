import subprocess
import sys
import os

def convert_xyz_to_lammps(xyz_file, output_file,
                          a, b, c,
                          alpha=90, beta=90, gamma=90):

    if not os.path.exists(xyz_file):
        print(f"Error: {xyz_file} not found.")
        return

    # Create temporary VMD TCL script
    tcl_script = f"""
package require topotools

# Load xyz file
mol new {xyz_file} type xyz waitfor all

# Guess element types from atom names
topo guessatom element name

# Select all atoms
set sel [atomselect top all]

# Set initial charges to zero
$sel set charge 0.0

# Set simulation box
molinfo top set a {a}
molinfo top set b {b}
molinfo top set c {c}
molinfo top set alpha {alpha}
molinfo top set beta {beta}
molinfo top set gamma {gamma}

# Write LAMMPS data file (atom_style charge)
topo writelammpsdata {output_file} charge

puts "LAMMPS file written: {output_file}"
quit
"""

    with open("temp_vmd_script.tcl", "w") as f:
        f.write(tcl_script)

    # Run VMD in text mode
    cmd = ["vmd", "-dispdev", "text", "-e", "temp_vmd_script.tcl"]
    subprocess.run(cmd, check=True)

    os.remove("temp_vmd_script.tcl")

    print(f"\nConversion complete: {output_file}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage:")
        print("python3 xyz_to_lammps_reax.py input.xyz")
        sys.exit(1)

    xyz_file = sys.argv[1]
    output_file = xyz_file.replace(".xyz", ".lammps")

    # 🔥 Set your box dimensions here (can later automate this)
    convert_xyz_to_lammps(
        xyz_file,
        output_file,
        a=20,
        b=20,
        c=20
    )