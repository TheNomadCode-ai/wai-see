import argparse
import subprocess
import os

def generate_packmol_input(epoxy_n, acid_n, box_size):
    output_name = f"packed_epoxy{epoxy_n}_acid{acid_n}.xyz"
    input_name = "packmol_auto.inp"

    content = f"""
tolerance 2.0
filetype xyz
output {output_name}

structure dgeba.xyz
  number {epoxy_n}
  inside box 0. 0. 0. {box_size} {box_size} {box_size}
end structure

structure oxalic.xyz
  number {acid_n}
  inside box 0. 0. 0. {box_size} {box_size} {box_size}
end structure
"""

    with open(input_name, "w") as f:
        f.write(content)

    return input_name, output_name


def run_packmol(input_file):
    print("Running Packmol...")
    subprocess.run(f"packmol < {input_file}", shell=True, check=True)
    print("Packmol finished.")


def main():
    parser = argparse.ArgumentParser(description="Automated Packmol Polymer Packing")

    parser.add_argument("--epoxy", type=int, required=True,
                        help="Number of DGEBA molecules")

    parser.add_argument("--acid", type=int, required=True,
                        help="Number of Oxalic Acid molecules")

    parser.add_argument("--box", type=float, default=40.0,
                        help="Box size (default = 40 Å)")

    args = parser.parse_args()

    input_file, output_file = generate_packmol_input(
        args.epoxy,
        args.acid,
        args.box
    )

    run_packmol(input_file)

    print(f"\nPacked structure generated: {output_file}")


if __name__ == "__main__":
    main()

# yo code dine terminal ma epoxy 20 ota and acid 10 ota stoichiometry ko lai  python run_pack.py --epoxy 20 --acid 10