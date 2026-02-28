import subprocess
import sys
import os

def convert_xyz_to_lammps(xyz_file):
    if not os.path.exists(xyz_file):
        print(f"Error: {xyz_file} not found.")
        return

    output_file = xyz_file.replace(".xyz", ".data")

    # Create temporary TCL script for VMD
    tcl_script = f"""
package require topotools

mol new {xyz_file} type xyz waitfor all

topo guessbonds
topo guessatomtypes
topo guessangles
topo guessdihedrals

topo writelammpsdata {output_file} full

puts "LAMMPS file written: {output_file}"
quit
"""

    with open("temp_vmd_script.tcl", "w") as f:
        f.write(tcl_script)

    # Run VMD in text mode
    cmd = ["vmd", "-dispdev", "text", "-e", "temp_vmd_script.tcl"]
    subprocess.run(cmd, check=True)

    # Remove temp script
    os.remove("temp_vmd_script.tcl")

    print(f"\nConversion complete: {output_file}")

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python3 xyz_to_lammps.py <file.xyz>")
        sys.exit(1)

    convert_xyz_to_lammps(sys.argv[1])

#eslai run garne code is python3 xyz_to_lammps.py packed_epoxy10_acid5.xyz
