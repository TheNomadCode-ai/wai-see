import subprocess
import sys
import os
import platform
import shutil


def _run_if_available(command):
    executable = command[0]
    if shutil.which(executable):
        subprocess.Popen(command)
        return True
    return False

def open_in_avogadro(file_path):
    if not os.path.exists(file_path):
        print(f"Error: {file_path} does not exist.")
        return

    system = platform.system()
    try:
        if system == "Windows":
            if not _run_if_available(["avogadro", file_path]):
                print("Avogadro executable not found. Install Avogadro and add it to PATH.")
        elif system == "Linux":
            linux_commands = [
                ["avogadro", file_path],
                ["avogadro2", file_path],
                ["avogadro3", file_path],
            ]

            for command in linux_commands:
                if _run_if_available(command):
                    return

            if _run_if_available(["xdg-open", file_path]):
                print("Avogadro executable not found. Opened file with default Linux app via xdg-open.")
                return

            print("Avogadro executable not found. Install Avogadro and add it to PATH.")
        elif system == "Darwin":  # macOS
            if not _run_if_available(["open", "-a", "Avogadro", file_path]):
                print("Avogadro executable not found. Install Avogadro and ensure it is accessible.")
        else:
            print("Unsupported OS. Please open the file manually.")
    except FileNotFoundError:
        print("Avogadro executable not found. Make sure Avogadro is installed and in your PATH.")

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python open_avogadro.py <path_to_xyz_file>")
        sys.exit(1)

    xyz_file = sys.argv[1]
    open_in_avogadro(xyz_file)
