import os
import sys
import shutil
import threading
import subprocess
import platform
import re
import json
import traceback
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from polymer_job_runner import LocalJobRunner


class VitrimerDesignApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Vitrimer Design")
        self.root.geometry("1280x820")
        self.root.minsize(1080, 700)

        self.base_dir = Path(__file__).resolve().parent.parent
        self.inputs_dir = self.base_dir / "input_files"
        self.outputs_dir = self.base_dir / "output_files"
        self.logs_dir = self.outputs_dir / "logs"
        self.inputs_dir.mkdir(exist_ok=True)
        self.outputs_dir.mkdir(exist_ok=True)
        self.logs_dir.mkdir(exist_ok=True)

        self.current_packed_xyz = None
        self.current_data_file = None
        self.current_step = 1
        self.last_traj_xyz = None
        self.last_times8_xyz = None
        self.worker_thread = None
        self.is_busy = False
        self.activity_job = None
        self.activity_index = 0
        self.spinner_frames = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]
        self.parallel_jobs_dir = self.outputs_dir / "parallel_jobs"
        self.parallel_jobs_dir.mkdir(exist_ok=True)
        self.parallel_runner = LocalJobRunner(max_workers=2)
        self.parallel_status_cache = {}
        self.last_anneal_data = None

        self._seed_input_files()
        self._setup_style()
        self._build_menu()
        self._build_main_layout()
        self._build_floating_avogadro_panel()
        self._refresh_file_dropdowns()
        self._poll_parallel_jobs()

    def _seed_input_files(self):
        for src in self.base_dir.glob("*.xyz"):
            dst = self.inputs_dir / src.name
            if src.exists() and not dst.exists():
                shutil.copy2(src, dst)

        for filename in ["ffield.reax.cho", "colvars.in.txt"]:
            src = self.base_dir / filename
            dst = self.inputs_dir / filename
            if src.exists() and not dst.exists():
                shutil.copy2(src, dst)

        for src in (self.base_dir / "config").glob("in.reaxff*.txt"):
            dst = self.inputs_dir / src.name
            if src.exists() and not dst.exists():
                shutil.copy2(src, dst)

    def _setup_style(self):
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        self.root.configure(bg="#0f172a")
        style.configure("TFrame", background="#0f172a")
        style.configure("Card.TFrame", background="#111827")
        style.configure("Title.TLabel", background="#0f172a", foreground="#f8fafc", font=("Segoe UI", 24, "bold"))
        style.configure("Sub.TLabel", background="#111827", foreground="#e5e7eb", font=("Segoe UI", 11))
        style.configure("Head.TLabel", background="#111827", foreground="#f8fafc", font=("Segoe UI", 13, "bold"))
        style.configure("TLabel", background="#111827", foreground="#e5e7eb", font=("Segoe UI", 10))
        style.configure("TButton", font=("Segoe UI", 10, "bold"), padding=8)
        style.configure("Accent.TButton", font=("Segoe UI", 10, "bold"), padding=9)
        style.map("Accent.TButton", background=[("active", "#2563eb"), ("!disabled", "#1d4ed8")], foreground=[("!disabled", "white")])
        style.configure("TLabelframe", background="#111827", foreground="#f8fafc")
        style.configure("TLabelframe.Label", background="#111827", foreground="#f8fafc", font=("Segoe UI", 11, "bold"))
        style.configure("TEntry", fieldbackground="#1f2937", foreground="#f8fafc")
        style.configure("TCombobox", fieldbackground="#1f2937")

    def _build_menu(self):
        menubar = tk.Menu(self.root)
        files_menu = tk.Menu(menubar, tearoff=0)
        files_menu.add_command(label="Open File Manager", command=self.open_file_manager)
        files_menu.add_separator()
        files_menu.add_command(label="Open Input Folder", command=lambda: self._open_path(self.inputs_dir))
        files_menu.add_command(label="Open Output Folder", command=lambda: self._open_path(self.outputs_dir))
        files_menu.add_separator()
        files_menu.add_command(label="Refresh Files", command=self._refresh_file_dropdowns)
        menubar.add_cascade(label="Files", menu=files_menu)
        self.root.config(menu=menubar)

    def _build_main_layout(self):
        outer = ttk.Frame(self.root, padding=18)
        outer.pack(fill="both", expand=True)

        title = ttk.Label(outer, text="Vitrimer Design", style="Title.TLabel")
        title.pack(anchor="w", pady=(0, 14))

        main = ttk.Frame(outer)
        main.pack(fill="both", expand=True)
        main.columnconfigure(0, weight=3)
        main.columnconfigure(1, weight=2)

        left_col = ttk.Frame(main)
        left_col.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        right_col = ttk.Frame(main)
        right_col.grid(row=0, column=1, sticky="nsew")

        self._build_pack_card(left_col)
        self._build_conversion_card(left_col)
        self._build_polymer_card(left_col)
        self._build_status_card(right_col)
        self._build_parallel_card(right_col)
        self._build_anneal_modulus_card(right_col)

    def _build_pack_card(self, parent):
        card = ttk.Frame(parent, style="Card.TFrame", padding=16)
        card.pack(fill="x", pady=(0, 10))

        ttk.Label(card, text="1) Pack Molecules", style="Head.TLabel").grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 10))

        ttk.Label(card, text="Epoxy file (DGEBA)").grid(row=1, column=0, sticky="w", pady=4)
        self.epoxy_cb = ttk.Combobox(card, state="readonly")
        self.epoxy_cb.grid(row=1, column=1, sticky="ew", pady=4, padx=(8, 0))

        ttk.Label(card, text="Acid file").grid(row=2, column=0, sticky="w", pady=4)
        self.acid_cb = ttk.Combobox(card, state="readonly")
        self.acid_cb.grid(row=2, column=1, sticky="ew", pady=4, padx=(8, 0))

        ttk.Label(card, text="DGEBA stoichiometry").grid(row=3, column=0, sticky="w", pady=4)
        self.epoxy_count = tk.StringVar(value="20")
        ttk.Entry(card, textvariable=self.epoxy_count).grid(row=3, column=1, sticky="ew", pady=4, padx=(8, 0))

        ttk.Label(card, text="Oxalic stoichiometry").grid(row=4, column=0, sticky="w", pady=4)
        self.acid_count = tk.StringVar(value="10")
        ttk.Entry(card, textvariable=self.acid_count).grid(row=4, column=1, sticky="ew", pady=4, padx=(8, 0))

        ttk.Label(card, text="Box size (Å)").grid(row=5, column=0, sticky="w", pady=4)
        self.pack_box_size = tk.StringVar(value="40")
        ttk.Entry(card, textvariable=self.pack_box_size).grid(row=5, column=1, sticky="ew", pady=4, padx=(8, 0))

        self.pack_btn = ttk.Button(card, text="Pack", style="Accent.TButton", command=self.handle_pack)
        self.pack_btn.grid(row=6, column=0, columnspan=2, sticky="ew", pady=(12, 0))

        card.columnconfigure(1, weight=1)

    def _build_conversion_card(self, parent):
        card = ttk.Frame(parent, style="Card.TFrame", padding=16)
        card.pack(fill="x", pady=(0, 10))

        ttk.Label(card, text="2) Convert to LAMMPS", style="Head.TLabel").grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 10))

        ttk.Label(card, text="Input XYZ").grid(row=1, column=0, sticky="w", pady=4)
        self.xyz_var = tk.StringVar()
        ttk.Entry(card, textvariable=self.xyz_var).grid(row=1, column=1, sticky="ew", pady=4, padx=(8, 0))

        ttk.Label(card, text="a / b / c (Å)").grid(row=2, column=0, sticky="w", pady=4)
        abc_frame = ttk.Frame(card)
        abc_frame.grid(row=2, column=1, sticky="ew", pady=4, padx=(8, 0))
        self.box_a = tk.StringVar(value="20")
        self.box_b = tk.StringVar(value="20")
        self.box_c = tk.StringVar(value="20")
        ttk.Entry(abc_frame, textvariable=self.box_a, width=8).pack(side="left", padx=(0, 4))
        ttk.Entry(abc_frame, textvariable=self.box_b, width=8).pack(side="left", padx=4)
        ttk.Entry(abc_frame, textvariable=self.box_c, width=8).pack(side="left", padx=4)

        ttk.Label(card, text="LAMMPS output name").grid(row=3, column=0, sticky="w", pady=4)
        self.lammps_out_name = tk.StringVar(value="data.lammps")
        ttk.Entry(card, textvariable=self.lammps_out_name).grid(row=3, column=1, sticky="ew", pady=4, padx=(8, 0))

        self.convert_btn = ttk.Button(card, text="Convert to .lammps format", style="Accent.TButton", command=self.handle_convert)
        self.convert_btn.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(12, 0))

        card.columnconfigure(1, weight=1)

    def _build_polymer_card(self, parent):
        card = ttk.Frame(parent, style="Card.TFrame", padding=16)
        card.pack(fill="both", expand=True)

        ttk.Label(card, text="3) Polymerization Pipeline", style="Head.TLabel").grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 10))

        ttk.Label(card, text="Current step").grid(row=1, column=0, sticky="w", pady=4)
        self.step_label_var = tk.StringVar(value="Step 1")
        ttk.Label(card, textvariable=self.step_label_var).grid(row=1, column=1, sticky="w", pady=4)

        self.poly_inputs = {
            "run_steps": tk.StringVar(value="150000"),
            "epox_O": tk.StringVar(value="1"),
            "epox_C": tk.StringVar(value="10"),
            "acid_C": tk.StringVar(value="10"),
            "acid_O": tk.StringVar(value="50"),
            "H_acid": tk.StringVar(value="56"),
            "O_epoxide": tk.StringVar(value="1"),
            "centers_epox": tk.StringVar(value="1.433"),
            "centers_acid": tk.StringVar(value="3.0"),
            "centers_proton": tk.StringVar(value="3.101"),
            "force_epox": tk.StringVar(value="0.8"),
            "force_acid": tk.StringVar(value="8.0"),
            "force_proton": tk.StringVar(value="5.0"),
            "target_num_steps": tk.StringVar(value="10000"),
            "colvars_file": tk.StringVar(value="colvars.in.txt"),
            "lammps_path": tk.StringVar(value=self._default_lammps_executable()),
            "packmol_box_step": tk.StringVar(value="60"),
            "packmol_tolerance_step": tk.StringVar(value="2.0"),
        }

        fields = [
            ("LAMMPS run steps", "run_steps"),
            ("O_epoxide atom", "epox_O"),
            ("C_epoxide atom", "epox_C"),
            ("Acid C atom", "acid_C"),
            ("Acid O atom", "acid_O"),
            ("H_acid atom", "H_acid"),
            ("O_epoxide (proton)", "O_epoxide"),
            ("Centers epoxide", "centers_epox"),
            ("Centers acid", "centers_acid"),
            ("Centers proton", "centers_proton"),
            ("Force constant epoxide", "force_epox"),
            ("Force constant acid", "force_acid"),
            ("Force constant proton", "force_proton"),
            ("targetNumSteps", "target_num_steps"),
            ("LAMMPS executable", "lammps_path"),
            ("Step pack box size", "packmol_box_step"),
            ("Step pack tolerance", "packmol_tolerance_step"),
        ]

        split_index = (len(fields) + 1) // 2
        r = 2
        for idx, (label, key) in enumerate(fields):
            col = 0 if idx < split_index else 2
            row = r + (idx if idx < split_index else idx - split_index)
            ttk.Label(card, text=label).grid(row=row, column=col, sticky="w", pady=3, padx=(0, 8))
            ttk.Entry(card, textvariable=self.poly_inputs[key], width=28).grid(row=row, column=col + 1, sticky="ew", pady=3)

        base_row = r + split_index
        ttk.Label(card, text="Colvars file (optional)").grid(row=base_row, column=0, sticky="w", pady=(8, 3), padx=(0, 8))
        self.colvars_cb = ttk.Combobox(card, textvariable=self.poly_inputs["colvars_file"])
        self.colvars_cb.grid(row=base_row, column=1, sticky="ew", pady=(8, 3), padx=(0, 8))
        ttk.Button(card, text="Browse/Add File", command=self.handle_select_colvars_file).grid(
            row=base_row, column=2, columnspan=2, sticky="ew", pady=(8, 3)
        )

        self.run_poly_btn = ttk.Button(card, text="Run Polymerization (Current Step)", style="Accent.TButton", command=self.handle_run_polymerization)
        self.run_poly_btn.grid(row=base_row + 1, column=0, columnspan=2, sticky="ew", pady=(10, 4), padx=(0, 8))

        self.double_btn = ttk.Button(card, text="Double via Packmol (Prepare Next Step)", command=self.handle_double_and_prepare)
        self.double_btn.grid(row=base_row + 1, column=2, columnspan=2, sticky="ew", pady=(10, 4))

        self.times8_btn = ttk.Button(card, text="Run Times 8 (After Step 4)", command=self.handle_times8_placeholder)
        self.times8_btn.grid(row=base_row + 2, column=0, columnspan=4, sticky="ew", pady=(4, 0))

        self.times8_convert_btn = ttk.Button(
            card,
            text="Convert Times 8 XYZ to .lammps (VMD)",
            command=self.handle_convert_times8_to_lammps,
        )
        self.times8_convert_btn.grid(row=base_row + 3, column=0, columnspan=4, sticky="ew", pady=(4, 0))

        for c in range(4):
            card.columnconfigure(c, weight=1)

    def _build_status_card(self, parent):
        card = ttk.Frame(parent, style="Card.TFrame", padding=16)
        card.pack(fill="both", expand=True, pady=(0, 10))

        ttk.Label(card, text="Pipeline Status", style="Head.TLabel").pack(anchor="w")
        ttk.Label(card, text="Packmol/Avogadro/LAMMPS execution logs").pack(anchor="w", pady=(0, 8))

        self.progress = ttk.Progressbar(card, mode="indeterminate")
        self.progress.pack(fill="x", pady=(0, 8))

        self.status_var = tk.StringVar(value="Idle")
        ttk.Label(card, textvariable=self.status_var).pack(anchor="w", pady=(0, 8))

        self.activity_var = tk.StringVar(value="Ready")
        ttk.Label(card, textvariable=self.activity_var, style="Sub.TLabel").pack(anchor="w", pady=(0, 8))

        self.log_text = tk.Text(card, height=28, bg="#0b1220", fg="#e5e7eb", insertbackground="white", relief="flat")
        self.log_text.pack(fill="both", expand=True)
        self.log("UI initialized. Select files and start packing.")

    def _build_parallel_card(self, parent):
        card = ttk.Frame(parent, style="Card.TFrame", padding=16)
        card.pack(fill="both", expand=False)

        ttk.Label(card, text="4) Parallel Job Runner", style="Head.TLabel").grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 10))

        self.parallel_job_name = tk.StringVar(value="poly_job")
        self.parallel_workers = tk.StringVar(value="2")

        ttk.Label(card, text="Job name prefix").grid(row=1, column=0, sticky="w", pady=3)
        ttk.Entry(card, textvariable=self.parallel_job_name, width=24).grid(row=1, column=1, sticky="ew", pady=3, padx=(8, 0))

        ttk.Label(card, text="Max workers").grid(row=2, column=0, sticky="w", pady=3)
        ttk.Entry(card, textvariable=self.parallel_workers, width=24).grid(row=2, column=1, sticky="ew", pady=3, padx=(8, 0))

        ttk.Button(card, text="Queue Current Setup", command=self.handle_queue_parallel_job).grid(row=1, column=2, sticky="ew", padx=(10, 0), pady=3)
        ttk.Button(card, text="Start Queue", command=self.handle_start_parallel_queue).grid(row=2, column=2, sticky="ew", padx=(10, 0), pady=3)
        ttk.Button(card, text="Stop Queue", command=self.handle_stop_parallel_queue).grid(row=3, column=2, sticky="ew", padx=(10, 0), pady=3)

        ttk.Label(card, text="Queued / Running / Completed Jobs").grid(row=3, column=0, columnspan=2, sticky="w", pady=(8, 4))
        self.parallel_jobs_list = tk.Listbox(card, height=8, bg="#0b1220", fg="#e5e7eb")
        self.parallel_jobs_list.grid(row=4, column=0, columnspan=3, sticky="nsew", pady=(0, 6))

        ttk.Button(card, text="Open Selected Job Folder", command=self.handle_open_selected_parallel_job).grid(
            row=5, column=0, columnspan=3, sticky="ew", pady=(4, 0)
        )

        card.columnconfigure(1, weight=1)
        card.rowconfigure(4, weight=1)

    def _build_anneal_modulus_card(self, parent):
        card = ttk.Frame(parent, style="Card.TFrame", padding=16)
        card.pack(fill="both", expand=True, pady=(10, 0))

        ttk.Label(card, text="5) Annealing + Young's Modulus", style="Head.TLabel").grid(
            row=0, column=0, columnspan=4, sticky="w", pady=(0, 10)
        )

        self.anneal_inputs = {
            "data_file": tk.StringVar(value=""),
            "force_file": tk.StringVar(value="ffield.reax.cho"),
            "anneal_in": tk.StringVar(value="in.reaxff (Annealing).txt"),
            "step": tk.StringVar(value="1"),
        }

        ttk.Label(card, text="Anneal data.lammps").grid(row=1, column=0, sticky="w", pady=3)
        self.anneal_data_cb = ttk.Combobox(card, textvariable=self.anneal_inputs["data_file"])
        self.anneal_data_cb.grid(row=1, column=1, sticky="ew", pady=3, padx=(8, 0))

        ttk.Label(card, text="Anneal force field").grid(row=2, column=0, sticky="w", pady=3)
        self.anneal_force_cb = ttk.Combobox(card, textvariable=self.anneal_inputs["force_file"])
        self.anneal_force_cb.grid(row=2, column=1, sticky="ew", pady=3, padx=(8, 0))

        ttk.Label(card, text="Anneal in.reaxff").grid(row=3, column=0, sticky="w", pady=3)
        self.anneal_in_cb = ttk.Combobox(card, textvariable=self.anneal_inputs["anneal_in"])
        self.anneal_in_cb.grid(row=3, column=1, sticky="ew", pady=3, padx=(8, 0))

        ttk.Label(card, text="Anneal step").grid(row=4, column=0, sticky="w", pady=3)
        ttk.Entry(card, textvariable=self.anneal_inputs["step"], width=10).grid(row=4, column=1, sticky="w", pady=3, padx=(8, 0))

        self.run_anneal_btn = ttk.Button(card, text="Run Annealing Step", command=self.handle_run_annealing_step)
        self.run_anneal_btn.grid(row=1, column=2, columnspan=2, sticky="ew", padx=(10, 0), pady=3)

        self.next_anneal_btn = ttk.Button(card, text="Proceed to Next Annealing Step", command=self.handle_next_annealing_step)
        self.next_anneal_btn.grid(row=2, column=2, columnspan=2, sticky="ew", padx=(10, 0), pady=3)

        self.refresh_anneal_btn = ttk.Button(card, text="Refresh Annealing Files", command=self._refresh_file_dropdowns)
        self.refresh_anneal_btn.grid(row=3, column=2, columnspan=2, sticky="ew", padx=(10, 0), pady=3)

        ttk.Separator(card, orient="horizontal").grid(row=5, column=0, columnspan=4, sticky="ew", pady=(10, 10))

        self.modulus_inputs = {
            "data_file": tk.StringVar(value=""),
            "force_file": tk.StringVar(value="ffield.reax.cho"),
            "axis": tk.StringVar(value="X"),
            "strained_file": tk.StringVar(value="in.reaxff_strained_x.txt"),
            "strain_percent": tk.StringVar(value="20"),
            "initial_lx": tk.StringVar(value="30.897585"),
            "nsteps": tk.StringVar(value="400000"),
        }

        ttk.Label(card, text="Modulus data.lammps").grid(row=6, column=0, sticky="w", pady=3)
        self.modulus_data_cb = ttk.Combobox(card, textvariable=self.modulus_inputs["data_file"])
        self.modulus_data_cb.grid(row=6, column=1, sticky="ew", pady=3, padx=(8, 0))

        ttk.Label(card, text="Axis (X/Y/Z)").grid(row=7, column=0, sticky="w", pady=3)
        self.modulus_axis_cb = ttk.Combobox(card, values=["X", "Y", "Z"], state="readonly", textvariable=self.modulus_inputs["axis"])
        self.modulus_axis_cb.grid(row=7, column=1, sticky="ew", pady=3, padx=(8, 0))
        self.modulus_axis_cb.bind("<<ComboboxSelected>>", self._on_modulus_axis_changed)

        ttk.Label(card, text="Strained in.reaxff").grid(row=8, column=0, sticky="w", pady=3)
        self.modulus_strained_cb = ttk.Combobox(card, textvariable=self.modulus_inputs["strained_file"])
        self.modulus_strained_cb.grid(row=8, column=1, sticky="ew", pady=3, padx=(8, 0))

        ttk.Label(card, text="Force field").grid(row=9, column=0, sticky="w", pady=3)
        self.modulus_force_cb = ttk.Combobox(card, textvariable=self.modulus_inputs["force_file"])
        self.modulus_force_cb.grid(row=9, column=1, sticky="ew", pady=3, padx=(8, 0))

        ttk.Label(card, text="Strain %").grid(row=6, column=2, sticky="w", pady=3, padx=(10, 0))
        ttk.Entry(card, textvariable=self.modulus_inputs["strain_percent"], width=12).grid(row=6, column=3, sticky="ew", pady=3)

        ttk.Label(card, text="Initial Lx").grid(row=7, column=2, sticky="w", pady=3, padx=(10, 0))
        ttk.Entry(card, textvariable=self.modulus_inputs["initial_lx"], width=12).grid(row=7, column=3, sticky="ew", pady=3)

        ttk.Label(card, text="nsteps (<=2e6)").grid(row=8, column=2, sticky="w", pady=3, padx=(10, 0))
        ttk.Entry(card, textvariable=self.modulus_inputs["nsteps"], width=12).grid(row=8, column=3, sticky="ew", pady=3)

        self.run_modulus_btn = ttk.Button(card, text="Run Young's Modulus", command=self.handle_run_youngs_modulus)
        self.run_modulus_btn.grid(row=9, column=2, columnspan=2, sticky="ew", pady=3, padx=(10, 0))

        for c in range(4):
            card.columnconfigure(c, weight=1)

    def _build_floating_avogadro_panel(self):
        self.avogadro_panel = tk.Toplevel(self.root)
        self.avogadro_panel.title("Avogadro")
        self.avogadro_panel.attributes("-topmost", True)
        self.avogadro_panel.resizable(False, False)

        self.avogadro_small = True
        self.avogadro_path_var = tk.StringVar(value="No structure opened yet")

        panel = ttk.Frame(self.avogadro_panel, padding=10, style="Card.TFrame")
        panel.pack(fill="both", expand=True)

        ttk.Label(panel, text="Avogadro Preview", style="Head.TLabel").pack(anchor="w")
        self.avogadro_info = ttk.Label(panel, textvariable=self.avogadro_path_var, style="Sub.TLabel", wraplength=280)
        self.avogadro_info.pack(anchor="w", pady=(6, 10))

        self.open_avogadro_btn = ttk.Button(panel, text="Open / Focus Avogadro", command=self._open_current_in_avogadro)
        self.open_avogadro_btn.pack(fill="x")

        self.toggle_panel_btn = ttk.Button(panel, text="Expand", command=self._toggle_avogadro_panel)
        self.toggle_panel_btn.pack(fill="x", pady=(6, 0))

        self._reposition_avogadro_panel()
        self.root.bind("<Configure>", lambda _e: self._reposition_avogadro_panel())

    def _reposition_avogadro_panel(self):
        self.root.update_idletasks()
        rx = self.root.winfo_x()
        ry = self.root.winfo_y()
        rw = self.root.winfo_width()
        width, height = (320, 170) if self.avogadro_small else (460, 290)
        x = rx + rw - width - 20
        y = ry + 70
        self.avogadro_panel.geometry(f"{width}x{height}+{x}+{y}")

    def _toggle_avogadro_panel(self):
        self.avogadro_small = not self.avogadro_small
        self.toggle_panel_btn.configure(text="Expand" if self.avogadro_small else "Minimize")
        self._reposition_avogadro_panel()

    def _refresh_file_dropdowns(self):
        self._seed_input_files()
        xyz_files = sorted([p.name for p in self.inputs_dir.glob("*.xyz")])
        colvars_files = sorted([p.name for p in self.inputs_dir.glob("*") if p.is_file() and "colvars" in p.name.lower()])
        force_files = sorted([p.name for p in self.inputs_dir.glob("*") if p.is_file() and "ffield" in p.name.lower()])
        anneal_in_files = sorted([p.name for p in self.inputs_dir.glob("in.reaxff*") if p.is_file() and "anneal" in p.name.lower()])
        strained_in_files = sorted([p.name for p in self.inputs_dir.glob("in.reaxff*") if p.is_file() and "strained" in p.name.lower()])
        output_data_files = sorted([str(p.relative_to(self.base_dir)) for p in self.outputs_dir.rglob("*.lammps") if p.is_file()])
        local_data_files = sorted([p.name for p in self.base_dir.glob("*.lammps") if p.is_file()])
        data_file_options = [*output_data_files, *local_data_files]

        dgeba_file = "dgeba.orcainp.xyz"
        epoxy_values = [dgeba_file] if dgeba_file in xyz_files else []
        self.epoxy_cb["values"] = epoxy_values
        self.epoxy_cb.set(dgeba_file if epoxy_values else "")

        acid_values = [name for name in xyz_files if name != dgeba_file]
        if "oxalic_acid.orcainp.xyz" in acid_values:
            acid_values.remove("oxalic_acid.orcainp.xyz")
            acid_values = ["oxalic_acid.orcainp.xyz", *acid_values]

        self.acid_cb["values"] = acid_values
        self.acid_cb.set(acid_values[0] if acid_values else "")

        if hasattr(self, "colvars_cb"):
            self.colvars_cb["values"] = colvars_files
            current = self.poly_inputs["colvars_file"].get().strip()
            if current:
                self.colvars_cb.set(current)
            elif colvars_files:
                self.colvars_cb.set(colvars_files[0])

        if hasattr(self, "anneal_data_cb"):
            self.anneal_data_cb["values"] = data_file_options
            current = self.anneal_inputs["data_file"].get().strip()
            if current:
                self.anneal_data_cb.set(current)
            elif self.current_data_file and Path(self.current_data_file).exists():
                current_data_path = Path(self.current_data_file)
                try:
                    display_value = str(current_data_path.relative_to(self.base_dir))
                except ValueError:
                    display_value = str(current_data_path)
                self.anneal_data_cb.set(display_value)
            elif data_file_options:
                self.anneal_data_cb.set(data_file_options[-1])

            self.anneal_force_cb["values"] = force_files
            if not self.anneal_inputs["force_file"].get().strip() and force_files:
                self.anneal_force_cb.set(force_files[0])

            self.anneal_in_cb["values"] = anneal_in_files
            current_anneal = self.anneal_inputs["anneal_in"].get().strip()
            if current_anneal:
                self.anneal_in_cb.set(current_anneal)
            elif anneal_in_files:
                self.anneal_in_cb.set(anneal_in_files[0])

        if hasattr(self, "modulus_data_cb"):
            self.modulus_data_cb["values"] = data_file_options
            current_mod_data = self.modulus_inputs["data_file"].get().strip()
            if current_mod_data:
                self.modulus_data_cb.set(current_mod_data)
            elif self.last_anneal_data and Path(self.last_anneal_data).exists():
                anneal_data_path = Path(self.last_anneal_data)
                try:
                    display_value = str(anneal_data_path.relative_to(self.base_dir))
                except ValueError:
                    display_value = str(anneal_data_path)
                self.modulus_data_cb.set(display_value)
            elif self.current_data_file and Path(self.current_data_file).exists():
                current_data_path = Path(self.current_data_file)
                try:
                    display_value = str(current_data_path.relative_to(self.base_dir))
                except ValueError:
                    display_value = str(current_data_path)
                self.modulus_data_cb.set(display_value)
            elif data_file_options:
                self.modulus_data_cb.set(data_file_options[-1])

            self.modulus_force_cb["values"] = force_files
            if not self.modulus_inputs["force_file"].get().strip() and force_files:
                self.modulus_force_cb.set(force_files[0])

            self.modulus_strained_cb["values"] = strained_in_files
            self._set_default_strained_file(strained_in_files)

    def _set_busy(self, busy: bool, status: str = ""):
        self.is_busy = busy
        controls = [
            self.pack_btn,
            self.convert_btn,
            self.run_poly_btn,
            self.double_btn,
            self.times8_btn,
            self.times8_convert_btn,
            self.run_anneal_btn,
            self.next_anneal_btn,
            self.refresh_anneal_btn,
            self.run_modulus_btn,
            self.open_avogadro_btn,
        ]
        if hasattr(self, "parallel_jobs_list"):
            pass
        for widget in controls:
            widget.configure(state="disabled" if busy else "normal")

        if busy:
            self.progress.start(10)
            self._start_activity_animation()
        else:
            self.progress.stop()
            self._stop_activity_animation()

        if status:
            self.status_var.set(status)

    def _start_activity_animation(self):
        if self.activity_job is not None:
            return
        self.activity_var.set("Working...")
        self._animate_activity()

    def _animate_activity(self):
        if not self.is_busy:
            return
        frame = self.spinner_frames[self.activity_index % len(self.spinner_frames)]
        self.activity_var.set(f"{frame} Processing...")
        self.activity_index += 1
        self.activity_job = self.root.after(120, self._animate_activity)

    def _stop_activity_animation(self):
        if self.activity_job is not None:
            self.root.after_cancel(self.activity_job)
            self.activity_job = None
        self.activity_var.set("Ready")

    def _run_background(self, target, status_text):
        if self.is_busy:
            messagebox.showwarning("Busy", "A task is already running. Please wait.")
            return

        self._set_busy(True, status_text)

        def wrapped():
            try:
                target()
                self.root.after(0, lambda: self.status_var.set("Completed successfully"))
            except Exception as exc:
                error_log_path = self._write_error_log("background_task", exc)
                self.root.after(0, lambda: messagebox.showerror("Error", str(exc)))
                self.log(f"ERROR: {exc}")
                self.log(f"Error log written: {error_log_path}")
                self.root.after(0, lambda: self.status_var.set("Failed - check error/logs"))
            finally:
                self.root.after(0, lambda: self._set_busy(False, "Idle"))

        self.worker_thread = threading.Thread(target=wrapped, daemon=True)
        self.worker_thread.start()

    def log(self, text: str):
        self.log_text.insert("end", text + "\n")
        self.log_text.see("end")

    def _write_error_log(self, context: str, exc: Exception, command=None, output_tail: str = "") -> Path:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_context = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in context.lower()).strip("_")
        safe_context = safe_context or "runtime"
        log_path = self.logs_dir / f"error_{safe_context}_{stamp}.log"

        cmd_text = ""
        if command is not None:
            if isinstance(command, str):
                cmd_text = command
            else:
                cmd_text = " ".join(map(str, command))

        content = [
            f"Timestamp: {datetime.now().isoformat(timespec='seconds')}",
            f"Context: {context}",
            f"OS: {platform.system()} {platform.release()}",
            f"Python: {sys.version}",
            f"Error type: {type(exc).__name__}",
            f"Error: {exc}",
        ]
        if cmd_text:
            content.append(f"Command: {cmd_text}")
        if output_tail:
            content.extend(["", "Output tail:", output_tail])

        content.extend(["", "Traceback:", traceback.format_exc()])
        log_path.write_text("\n".join(content) + "\n", encoding="utf-8")
        return log_path

    def _open_path(self, path: Path):
        if not path.exists():
            return
        os.startfile(str(path))

    def _default_lammps_executable(self) -> str:
        system = platform.system()
        if system == "Windows":
            return r"C:\LAMMPS\bin\lmp_serial.exe"

        for candidate in self._lammps_command_candidates():
            resolved = shutil.which(candidate)
            if resolved:
                return resolved

        for candidate_path in self._lammps_path_candidates_for_platform():
            if candidate_path.exists() and candidate_path.is_file():
                return str(candidate_path)
        return "lmp"

    def _lammps_command_candidates(self):
        return ["lmp", "lmp_serial", "lmp_mpi", "lammps"]

    def _lammps_path_candidates_for_platform(self):
        system = platform.system()
        candidates = []
        if system == "Linux":
            candidates.extend(
                [
                    Path("/usr/bin/lmp"),
                    Path("/usr/local/bin/lmp"),
                    Path("/usr/bin/lmp_serial"),
                    Path("/usr/local/bin/lmp_serial"),
                    Path("/mnt/c/LAMMPS/bin/lmp_serial.exe"),
                    Path("/mnt/c/LAMMPS/bin/lmp.exe"),
                    Path("/mnt/c/Program Files/LAMMPS/bin/lmp_serial.exe"),
                    Path("/mnt/c/Program Files/LAMMPS/bin/lmp.exe"),
                ]
            )
        elif system == "Windows":
            candidates.extend(
                [
                    Path(r"C:\LAMMPS\bin\lmp_serial.exe"),
                    Path(r"C:\LAMMPS\bin\lmp.exe"),
                    Path(r"C:\Program Files\LAMMPS\bin\lmp_serial.exe"),
                    Path(r"C:\Program Files\LAMMPS\bin\lmp.exe"),
                ]
            )
        return candidates

    def _convert_windows_path_for_wsl(self, value: str) -> str:
        if platform.system() != "Linux":
            return value
        match = re.match(r"^([A-Za-z]):\\(.+)$", value)
        if not match:
            return value
        drive = match.group(1).lower()
        tail = match.group(2).replace("\\", "/")
        return f"/mnt/{drive}/{tail}"

    def _resolve_lammps_executable(self, configured_value: str):
        raw = (configured_value or "").strip()
        if not raw:
            raw = self._default_lammps_executable()

        raw = self._convert_windows_path_for_wsl(raw)

        explicit_path = Path(raw)
        if explicit_path.exists() and explicit_path.is_file():
            return str(explicit_path)

        from_path = shutil.which(raw)
        if from_path:
            return from_path

        for candidate in self._lammps_command_candidates():
            resolved = shutil.which(candidate)
            if resolved:
                return resolved

        for candidate_path in self._lammps_path_candidates_for_platform():
            if candidate_path.exists() and candidate_path.is_file():
                return str(candidate_path)
        return None

    def open_file_manager(self):
        win = tk.Toplevel(self.root)
        win.title("Input / Output Files")
        win.geometry("900x560")

        container = ttk.Frame(win, padding=12)
        container.pack(fill="both", expand=True)
        container.columnconfigure(0, weight=1)
        container.columnconfigure(1, weight=1)
        container.rowconfigure(1, weight=1)

        ttk.Label(container, text="Input Files", style="Head.TLabel").grid(row=0, column=0, sticky="w", pady=(0, 8))
        ttk.Label(container, text="Output Files", style="Head.TLabel").grid(row=0, column=1, sticky="w", pady=(0, 8), padx=(10, 0))

        input_list = tk.Listbox(container, bg="#0b1220", fg="#e5e7eb")
        output_list = tk.Listbox(container, bg="#0b1220", fg="#e5e7eb")
        input_list.grid(row=1, column=0, sticky="nsew")
        output_list.grid(row=1, column=1, sticky="nsew", padx=(10, 0))

        input_paths = []
        output_paths = []

        def refresh_lists():
            input_list.delete(0, "end")
            output_list.delete(0, "end")
            input_paths[:] = sorted([p for p in self.inputs_dir.rglob("*") if p.is_file()])
            output_paths[:] = sorted([p for p in self.outputs_dir.rglob("*") if p.is_file()])
            for p in input_paths:
                input_list.insert("end", str(p.relative_to(self.base_dir)))
            for p in output_paths:
                output_list.insert("end", str(p.relative_to(self.base_dir)))

        refresh_lists()

        def open_selected(listbox, source_paths):
            sel = listbox.curselection()
            if not sel:
                return
            target = source_paths[sel[0]]
            if target.exists():
                os.startfile(str(target))

        def add_file_to_inputs():
            src = filedialog.askopenfilename(title="Add file to input_files")
            if not src:
                return
            src_path = Path(src)
            dst_path = self.inputs_dir / src_path.name
            if src_path.resolve() != dst_path.resolve():
                shutil.copy2(src_path, dst_path)
            refresh_lists()
            self._refresh_file_dropdowns()
            self.log(f"Added input file: {dst_path}")

        btn_row = ttk.Frame(container)
        btn_row.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        ttk.Button(btn_row, text="Add File to Inputs", command=add_file_to_inputs).pack(side="left")
        ttk.Button(btn_row, text="Open Selected Input", command=lambda: open_selected(input_list, input_paths)).pack(side="left")
        ttk.Button(btn_row, text="Open Selected Output", command=lambda: open_selected(output_list, output_paths)).pack(side="left", padx=8)
        ttk.Button(btn_row, text="Open Input Folder", command=lambda: self._open_path(self.inputs_dir)).pack(side="left", padx=8)
        ttk.Button(btn_row, text="Open Output Folder", command=lambda: self._open_path(self.outputs_dir)).pack(side="left")

    def handle_select_colvars_file(self):
        selected = filedialog.askopenfilename(
            title="Select colvars file",
            filetypes=[("Colvars files", "*.txt *.in *.colvars"), ("All files", "*.*")],
        )
        if not selected:
            return
        src_path = Path(selected)
        dst_path = self.inputs_dir / src_path.name
        if src_path.resolve() != dst_path.resolve():
            shutil.copy2(src_path, dst_path)
        self.poly_inputs["colvars_file"].set(dst_path.name)
        self._refresh_file_dropdowns()
        self.log(f"Selected colvars file: {dst_path}")

    def _run_subprocess(self, cmd, cwd=None, shell=False):
        display_cmd = cmd if isinstance(cmd, str) else " ".join(map(str, cmd))
        if isinstance(cmd, str):
            self.log(f"$ {cmd}")
        else:
            self.log(f"$ {display_cmd}")
        process = subprocess.Popen(
            cmd,
            cwd=str(cwd) if cwd else None,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            shell=shell,
        )
        collected = []
        for line in process.stdout:
            stripped = line.rstrip()
            collected.append(stripped)
            self.root.after(0, lambda l=stripped: self.log(l))
        code = process.wait()
        if code != 0:
            tail = "\n".join(collected[-12:]) if collected else "No command output captured."
            error_log_path = self._write_error_log(
                context="subprocess",
                exc=RuntimeError(f"Command failed with exit code {code}"),
                command=display_cmd,
                output_tail=tail,
            )
            raise RuntimeError(
                f"Command failed with exit code {code}: {display_cmd}\n\nLast output:\n{tail}\n\nError log: {error_log_path}"
            )

    def _resolve_file_choice(self, selected_value: str):
        raw = (selected_value or "").strip()
        if not raw:
            return None
        candidate = Path(raw)
        possible = [candidate, self.base_dir / raw, self.inputs_dir / raw]
        for path in possible:
            if path.exists() and path.is_file():
                return path
        return None

    def _find_first_output_file(self, folder: Path, patterns):
        for pattern in patterns:
            matches = sorted(folder.glob(pattern))
            for path in matches:
                if path.is_file():
                    return path
        return None

    def _plot_dat_file(self, dat_path: Path, title: str):
        xs = []
        ys = []
        for line in dat_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            parts = line.strip().split()
            if len(parts) < 2:
                continue
            try:
                x_val = float(parts[0])
                y_val = float(parts[1])
            except ValueError:
                continue
            xs.append(x_val)
            ys.append(y_val)

        if not xs:
            self.log(f"No numeric 2-column data found in {dat_path.name} for plotting.")
            return

        try:
            import importlib

            plt = importlib.import_module("matplotlib.pyplot")

            fig, ax = plt.subplots(figsize=(7, 4))
            ax.plot(xs, ys, color="#1d4ed8", linewidth=1.8)
            ax.set_title(title)
            ax.set_xlabel("X")
            ax.set_ylabel("Y")
            ax.grid(True, alpha=0.3)
            fig.tight_layout()

            plot_path = dat_path.with_suffix(".png")
            fig.savefig(plot_path, dpi=140)
            plt.close(fig)
            os.startfile(str(plot_path))
            self.log(f"Plot generated: {plot_path}")
        except Exception as exc:
            self.log(f"Could not auto-plot {dat_path.name}: {exc}")

    def _set_default_strained_file(self, strained_files):
        axis = self.modulus_inputs["axis"].get().strip().upper()
        key = f"strained_{axis.lower()}"
        target = None
        for name in strained_files:
            lowered = name.lower().replace(" ", "")
            if key in lowered:
                target = name
                break
        if target:
            self.modulus_strained_cb.set(target)
        elif strained_files and not self.modulus_inputs["strained_file"].get().strip():
            self.modulus_strained_cb.set(strained_files[0])

    def _on_modulus_axis_changed(self, _event=None):
        if hasattr(self, "modulus_strained_cb"):
            strained_files = list(self.modulus_strained_cb["values"])
            self._set_default_strained_file(strained_files)

    def _resolve_colvars_source(self):
        selected_colvars = self.poly_inputs["colvars_file"].get().strip()
        if not selected_colvars:
            return None
        possible = [Path(selected_colvars), self.inputs_dir / selected_colvars, self.base_dir / selected_colvars]
        for candidate in possible:
            if candidate.exists() and candidate.is_file():
                return candidate
        return None

    def _prepare_simulation_inputs(self, target_dir: Path):
        if not self.current_data_file or not Path(self.current_data_file).exists():
            raise RuntimeError("No LAMMPS data file available. Run conversion first.")

        target_dir.mkdir(parents=True, exist_ok=True)
        data_copy = target_dir / "data.lammps"
        shutil.copy2(self.current_data_file, data_copy)

        force_src = self.inputs_dir / "ffield.reax.cho"
        if not force_src.exists():
            force_src = self.base_dir / "ffield.reax.cho"
        if not force_src.exists():
            raise RuntimeError("Force field file ffield.reax.cho not found.")
        force_copy = target_dir / "ffield.reax.cho"
        shutil.copy2(force_src, force_copy)

        colvars_path = target_dir / "colvars.in.txt"
        colvars_source = self._resolve_colvars_source()
        if colvars_source:
            shutil.copy2(colvars_source, colvars_path)
        else:
            self._write_colvars(colvars_path)

        self._apply_force_constants_to_colvars(colvars_path)
        self._write_lammps_input(target_dir / "in.reaxff.txt", "data.lammps", "ffield.reax.cho")

        manifest = {
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "step": self.current_step,
            "source_data_file": str(self.current_data_file),
            "lammps_exec": self.poly_inputs["lammps_path"].get().strip(),
            "run_steps": self.poly_inputs["run_steps"].get().strip(),
            "targetNumSteps": self.poly_inputs["target_num_steps"].get().strip(),
            "centers": {
                "epoxide": self.poly_inputs["centers_epox"].get().strip(),
                "acid": self.poly_inputs["centers_acid"].get().strip(),
                "proton": self.poly_inputs["centers_proton"].get().strip(),
            },
            "force_constants": {
                "epoxide": self.poly_inputs["force_epox"].get().strip(),
                "acid": self.poly_inputs["force_acid"].get().strip(),
                "proton": self.poly_inputs["force_proton"].get().strip(),
            },
            "colvars_source": str(colvars_source) if colvars_source else "generated",
        }
        (target_dir / "job_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    def handle_queue_parallel_job(self):
        try:
            configured_lammps = self.poly_inputs["lammps_path"].get().strip()
            lammps_exec = self._resolve_lammps_executable(configured_lammps)
            if not lammps_exec:
                raise RuntimeError(
                    "LAMMPS executable not found. Set a valid executable path or command name in the UI."
                )
            self.poly_inputs["lammps_path"].set(lammps_exec)

            prefix = self.parallel_job_name.get().strip() or "poly_job"
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            job_name = f"{prefix}_{stamp}"
            job_dir = self.parallel_jobs_dir / job_name
            self._prepare_simulation_inputs(job_dir)

            job_id = self.parallel_runner.queue_job(
                name=job_name,
                command=[lammps_exec, "-in", "in.reaxff.txt"],
                cwd=job_dir,
            )
            self.log(f"Queued parallel job {job_name} ({job_id})")
            self._refresh_parallel_jobs_list()
        except Exception as exc:
            messagebox.showerror("Queue Error", str(exc))

    def handle_start_parallel_queue(self):
        try:
            workers = int(self.parallel_workers.get().strip())
            if workers < 1:
                raise ValueError("Workers must be >= 1")
            self.parallel_runner.set_max_workers(workers)
            self.parallel_runner.start()
            self.log(f"Parallel queue started with {workers} worker(s).")
            self._refresh_parallel_jobs_list()
        except Exception as exc:
            messagebox.showerror("Parallel Runner Error", str(exc))

    def handle_stop_parallel_queue(self):
        self.parallel_runner.stop()
        self.log("Parallel queue stopped. Running jobs may continue until process exit.")
        self._refresh_parallel_jobs_list()

    def _refresh_parallel_jobs_list(self):
        if not hasattr(self, "parallel_jobs_list"):
            return

        snapshot = self.parallel_runner.get_jobs_snapshot()
        self.parallel_jobs_list.delete(0, "end")
        for item in snapshot:
            line = f"[{item['status']}] {item['name']}"
            if item.get("return_code") is not None:
                line += f" (code={item['return_code']})"
            self.parallel_jobs_list.insert("end", line)

            prev = self.parallel_status_cache.get(item["job_id"])
            current = item["status"]
            if prev != current:
                self.parallel_status_cache[item["job_id"]] = current
                if prev is not None:
                    self.log(f"Parallel job update: {item['name']} -> {current}")

    def _poll_parallel_jobs(self):
        self._refresh_parallel_jobs_list()
        self.root.after(1200, self._poll_parallel_jobs)

    def handle_open_selected_parallel_job(self):
        if not hasattr(self, "parallel_jobs_list"):
            return
        sel = self.parallel_jobs_list.curselection()
        if not sel:
            return
        snapshot = self.parallel_runner.get_jobs_snapshot()
        index = sel[0]
        if index >= len(snapshot):
            return
        job_path = Path(snapshot[index]["cwd"])
        if job_path.exists():
            os.startfile(str(job_path))

    def handle_pack(self):
        def task():
            epoxy_file = self.epoxy_cb.get().strip()
            acid_file = self.acid_cb.get().strip()
            if not epoxy_file or not acid_file:
                raise RuntimeError("Please select both molecule XYZ files.")

            epoxy_n = int(self.epoxy_count.get().strip())
            acid_n = int(self.acid_count.get().strip())
            box_size = float(self.pack_box_size.get().strip())

            epoxy_path = self.inputs_dir / epoxy_file
            acid_path = self.inputs_dir / acid_file
            if not epoxy_path.exists() or not acid_path.exists():
                raise RuntimeError("Selected input molecule files are missing in input_files.")

            pack_dir = self.outputs_dir / "step0_pack"
            pack_dir.mkdir(parents=True, exist_ok=True)

            packed_xyz = pack_dir / f"packed_epoxy{epoxy_n}_acid{acid_n}.xyz"
            inp_file = pack_dir / "packmol_auto.inp"

            local_epoxy = pack_dir / "epoxy_input.xyz"
            local_acid = pack_dir / "acid_input.xyz"
            shutil.copy2(epoxy_path, local_epoxy)
            shutil.copy2(acid_path, local_acid)

            packmol_text = f"""
tolerance 2.0
filetype xyz
output {packed_xyz.name}

structure {local_epoxy.name}
  number {epoxy_n}
  inside box 0. 0. 0. {box_size} {box_size} {box_size}
end structure

structure {local_acid.name}
  number {acid_n}
  inside box 0. 0. 0. {box_size} {box_size} {box_size}
end structure
"""
            inp_file.write_text(packmol_text.strip() + "\n", encoding="utf-8")

            self.log("Running Packmol for initial packing...")
            self._run_subprocess(f'packmol < "{inp_file.name}"', cwd=pack_dir, shell=True)

            if not packed_xyz.exists():
                raise RuntimeError("Packmol completed but packed xyz was not generated.")

            self.current_packed_xyz = packed_xyz
            self.root.after(0, lambda: self.xyz_var.set(str(packed_xyz)))
            self.avogadro_path_var.set(str(packed_xyz))
            self.log(f"Packed structure generated: {packed_xyz}")

            self._open_in_avogadro(str(packed_xyz))

        self._run_background(task, "Packing molecules...")

    def _open_in_avogadro(self, xyz_path: str):
        system = platform.system()
        commands = []
        if system == "Windows":
            commands = [["avogadro", xyz_path]]
        elif system == "Linux":
            commands = [
                ["avogadro", xyz_path],
                ["avogadro2", xyz_path],
                ["avogadro3", xyz_path],
                ["xdg-open", xyz_path],
            ]
        elif system == "Darwin":
            commands = [["open", "-a", "Avogadro", xyz_path]]

        if not commands:
            self.log("Unsupported OS for auto-open in Avogadro.")
            return

        permission_errors = []
        for cmd in commands:
            executable = cmd[0]
            if shutil.which(executable) is None:
                continue
            try:
                subprocess.Popen(cmd)
                self.log(f"Opened in Avogadro: {xyz_path}")
                return
            except PermissionError as exc:
                permission_errors.append((cmd, exc))
            except FileNotFoundError:
                continue

        if permission_errors:
            first_cmd, first_exc = permission_errors[0]
            error_log_path = self._write_error_log("avogadro_permission", first_exc, command=first_cmd)
            self.log(f"Permission denied while launching Avogadro command: {' '.join(map(str, first_cmd))}")
            self.log("On Linux, this usually means the binary exists but execute permission is missing.")
            self.log(f"Error log written: {error_log_path}")
            return

        self.log("Avogadro executable not found in PATH.")

    def _open_current_in_avogadro(self):
        if not self.current_packed_xyz or not Path(self.current_packed_xyz).exists():
            messagebox.showwarning("No structure", "No packed structure available yet.")
            return
        self._open_in_avogadro(str(self.current_packed_xyz))

    def handle_convert(self):
        def task():
            xyz_path = Path(self.xyz_var.get().strip())
            if not xyz_path.exists():
                raise RuntimeError("XYZ file path is invalid.")

            out_name = self.lammps_out_name.get().strip() or "data.lammps"
            out_name = out_name if out_name.endswith(".lammps") else f"{out_name}.lammps"

            stage_dir = self.outputs_dir / f"step{self.current_step}_prepare"
            stage_dir.mkdir(parents=True, exist_ok=True)
            output_file = stage_dir / out_name

            a = float(self.box_a.get().strip())
            b = float(self.box_b.get().strip())
            c = float(self.box_c.get().strip())

            self._convert_xyz_to_lammps_with_vmd(xyz_path, output_file, a, b, c)

            self.current_data_file = output_file
            self.log(f"LAMMPS file ready: {output_file}")

        self._run_background(task, "Converting XYZ to LAMMPS...")

    def _convert_xyz_to_lammps_with_vmd(self, xyz_path: Path, output_file: Path, a: float, b: float, c: float):
        stage_dir = output_file.parent
        tcl_script = stage_dir / "temp_vmd_script.tcl"
        tcl_script.write_text(
            f"""
package require topotools
mol new {{{xyz_path.as_posix()}}} type xyz waitfor all

topo guessatom element name
set sel [atomselect top all]
$sel set charge 0.0
molinfo top set a {a}
molinfo top set b {b}
molinfo top set c {c}
molinfo top set alpha 90
molinfo top set beta 90
molinfo top set gamma 90

topo writelammpsdata {{{output_file.as_posix()}}} charge
puts \"LAMMPS file written: {output_file.as_posix()}\"
quit
""".strip() + "\n",
            encoding="utf-8",
        )

        self.log("Running VMD conversion to LAMMPS format...")
        self._run_subprocess(["vmd", "-dispdev", "text", "-e", tcl_script.name], cwd=stage_dir)

        if not output_file.exists():
            raise RuntimeError("VMD finished but LAMMPS output file was not generated.")

    def _write_colvars(self, path: Path):
        epox_O = self.poly_inputs["epox_O"].get().strip()
        epox_C = self.poly_inputs["epox_C"].get().strip()
        acid_C = self.poly_inputs["acid_C"].get().strip()
        acid_O = self.poly_inputs["acid_O"].get().strip()
        H_acid = self.poly_inputs["H_acid"].get().strip()
        O_epoxide = self.poly_inputs["O_epoxide"].get().strip()

        centers_epox = float(self.poly_inputs["centers_epox"].get().strip())
        centers_acid = float(self.poly_inputs["centers_acid"].get().strip())
        centers_proton = float(self.poly_inputs["centers_proton"].get().strip())
        force_epox = float(self.poly_inputs["force_epox"].get().strip())
        force_acid = float(self.poly_inputs["force_acid"].get().strip())
        force_proton = float(self.poly_inputs["force_proton"].get().strip())
        target_num_steps = self.poly_inputs["target_num_steps"].get().strip()

        walls = [
            (centers_epox - 2, centers_epox + 2),
            (centers_acid - 2, centers_acid + 2),
            (centers_proton - 2, centers_proton + 2),
        ]

        text = f"""colvarsTrajFrequency 100
colvarsRestartFrequency 1000

# Epoxide C-O breaking
colvar {{
  name dist_CO_epoxide
  width 0.10
  distance {{
    group1 {{ atomNumbers {epox_O} }}
    group2 {{ atomNumbers {epox_C} }}
  }}
}}
harmonic {{
  colvars dist_CO_epoxide
  centers {centers_epox}
  targetCenters 2.439
  targetNumSteps {target_num_steps}
    forceConstant {force_epox}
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
    group1 {{ atomNumbers {acid_C} }}
    group2 {{ atomNumbers {acid_O} }}
  }}
}}
harmonic {{
  colvars dist_CO_acid
  centers {centers_acid}
  targetCenters 1.43
  targetNumSteps {target_num_steps}
    forceConstant {force_acid}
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
    group1 {{ atomNumbers {H_acid} }}
    group2 {{ atomNumbers {O_epoxide} }}
  }}
}}
harmonic {{
  colvars d_H_diff
  centers {centers_proton}
  targetCenters 1.1
  targetNumSteps {target_num_steps}
    forceConstant {force_proton}
}}
harmonicWalls {{
  colvars d_H_diff
  lowerWalls {walls[2][0]}
  lowerWallConstant 2.0
  upperWalls {walls[2][1]}
  upperWallConstant 2.0
}}
"""
        path.write_text(text, encoding="utf-8")

    def _apply_force_constants_to_colvars(self, path: Path):
        force_values = [
            float(self.poly_inputs["force_epox"].get().strip()),
            float(self.poly_inputs["force_acid"].get().strip()),
            float(self.poly_inputs["force_proton"].get().strip()),
        ]
        lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
        updated_lines = []
        match_count = 0

        for line in lines:
            if re.match(r"^\s*forceConstant\s+", line):
                if match_count < len(force_values):
                    indent = re.match(r"^(\s*)", line).group(1)
                    value = force_values[match_count]
                    newline = "\n" if line.endswith("\n") else ""
                    line = f"{indent}forceConstant {value}{newline}"
                match_count += 1
            updated_lines.append(line)

        if match_count < len(force_values):
            raise RuntimeError("Selected colvars file does not contain all expected forceConstant entries.")

        path.write_text("".join(updated_lines), encoding="utf-8")

    def _write_lammps_input(self, path: Path, data_filename: str, forcefield_filename: str):
        run_steps = self.poly_inputs["run_steps"].get().strip()
        text = f"""units real
atom_style charge
atom_modify map yes
boundary p p p

read_data {data_filename}

pair_style reaxff NULL
pair_coeff * * {forcefield_filename} C H O

neighbor 2.0 bin
neigh_modify every 10 delay 0 check yes
timestep 0.05

fix qeq all qeq/reax 1 0.0 10.0 1e-6 reaxff

thermo 200
thermo_style custom step temp pe ke etotal press
dump traj all xyz 100 traj.xyz
dump_modify traj element C H O
fix reaxbond all reaxff/bonds 100 bonds.txt

fix colvars all colvars colvars.in.txt

fix nvt_prod all nvt temp 423.0 423.0 100.0
run {run_steps}

unfix colvars
unfix nvt_prod
unfix reaxbond
undump traj
write_data final.data
"""
        path.write_text(text, encoding="utf-8")

    def handle_run_polymerization(self):
        def task():
            if self.current_step > 4:
                raise RuntimeError("All 4 polymerization steps are already completed.")

            if not self.current_data_file or not Path(self.current_data_file).exists():
                raise RuntimeError("No LAMMPS data file available. Run conversion first.")

            configured_lammps = self.poly_inputs["lammps_path"].get().strip()
            lammps_exec = self._resolve_lammps_executable(configured_lammps)
            if not lammps_exec:
                raise RuntimeError(
                    "LAMMPS executable not found. Set a valid executable path or command name in the UI "
                    "(examples on Linux: lmp, lmp_serial, lmp_mpi)."
                )

            self.root.after(0, lambda: self.poly_inputs["lammps_path"].set(lammps_exec))

            step_dir = self.outputs_dir / f"poly_step{self.current_step}"
            self._prepare_simulation_inputs(step_dir)

            self.log(f"Running polymerization step {self.current_step}...")
            self._run_subprocess([lammps_exec, "-in", "in.reaxff.txt"], cwd=step_dir)

            traj_file = step_dir / "traj.xyz"
            if not traj_file.exists():
                raise RuntimeError("LAMMPS run completed but traj.xyz was not generated.")

            self.last_traj_xyz = traj_file
            self.log(f"Step {self.current_step} complete. Output trajectory: {traj_file}")

        self._run_background(task, f"Running polymerization step {self.current_step}...")

    def handle_double_and_prepare(self):
        def task():
            if self.current_step >= 4:
                raise RuntimeError("Step doubling is only needed up to step 4 completion.")
            if not self.last_traj_xyz or not Path(self.last_traj_xyz).exists():
                raise RuntimeError("Run polymerization first so traj.xyz is available.")

            next_step = self.current_step + 1
            stage_dir = self.outputs_dir / f"prepare_step{next_step}"
            stage_dir.mkdir(parents=True, exist_ok=True)

            box_size = float(self.poly_inputs["packmol_box_step"].get().strip())
            tolerance = float(self.poly_inputs["packmol_tolerance_step"].get().strip())

            packed_xyz = stage_dir / f"packed_stage{next_step}.xyz"
            packmol_input = stage_dir / "packmol_stage.inp"
            local_traj = stage_dir / "input_traj.xyz"
            shutil.copy2(self.last_traj_xyz, local_traj)

            packmol_text = f"""
tolerance {tolerance}
filetype xyz
output {packed_xyz.name}

structure {local_traj.name}
  number 2
  inside box 0. 0. 0. {box_size}. {box_size}. {box_size}.
end structure
"""
            packmol_input.write_text(packmol_text.strip() + "\n", encoding="utf-8")

            self.log(f"Doubling trajectory for step {next_step} with Packmol...")
            self._run_subprocess(f'packmol < "{packmol_input.name}"', cwd=stage_dir, shell=True)

            if not packed_xyz.exists():
                raise RuntimeError("Step doubling failed: packed xyz not generated.")

            a = float(self.box_a.get().strip())
            b = float(self.box_b.get().strip())
            c = float(self.box_c.get().strip())
            lammps_file = stage_dir / "data.lammps"
            tcl_script = stage_dir / "temp_vmd_script.tcl"
            tcl_script.write_text(
                f"""
package require topotools
mol new {{{packed_xyz.as_posix()}}} type xyz waitfor all

topo guessatom element name
set sel [atomselect top all]
$sel set charge 0.0
molinfo top set a {a}
molinfo top set b {b}
molinfo top set c {c}
molinfo top set alpha 90
molinfo top set beta 90
molinfo top set gamma 90

topo writelammpsdata {{{lammps_file.as_posix()}}} charge
puts \"LAMMPS file written: {lammps_file.as_posix()}\"
quit
""".strip() + "\n",
                encoding="utf-8",
            )

            self.log(f"Converting doubled xyz for step {next_step}...")
            self._run_subprocess(["vmd", "-dispdev", "text", "-e", tcl_script.name], cwd=stage_dir)

            if not lammps_file.exists():
                raise RuntimeError("VMD conversion failed for next step preparation.")

            self.current_data_file = lammps_file
            self.current_packed_xyz = packed_xyz
            self.current_step = next_step
            self.step_label_var.set(f"Step {self.current_step}")
            self.log(f"Prepared step {self.current_step}. Ready to run polymerization.")

        self._run_background(task, "Preparing next step with Packmol...")

    def handle_times8_placeholder(self):
        def task():
            if self.current_step < 4:
                raise RuntimeError("Times 8 is available only after completing step 4 polymerization.")
            if not self.last_traj_xyz or not Path(self.last_traj_xyz).exists():
                raise RuntimeError("Step 4 trajectory not found. Run polymerization step 4 first.")

            stage_dir = self.outputs_dir / "times8_after_step4"
            stage_dir.mkdir(parents=True, exist_ok=True)

            box_size = float(self.poly_inputs["packmol_box_step"].get().strip())
            tolerance = float(self.poly_inputs["packmol_tolerance_step"].get().strip())

            local_traj = stage_dir / "input_traj_step4.xyz"
            shutil.copy2(self.last_traj_xyz, local_traj)

            packed_xyz = stage_dir / "packed_times8.xyz"
            packmol_input = stage_dir / "packmol_times8.inp"

            packmol_text = f"""
tolerance {tolerance}
filetype xyz
output {packed_xyz.name}

structure {local_traj.name}
  number 8
  inside box 0. 0. 0. {box_size}. {box_size}. {box_size}.
end structure
"""
            packmol_input.write_text(packmol_text.strip() + "\n", encoding="utf-8")

            self.log("Running Packmol times-8 from step 4 trajectory...")
            self._run_subprocess(f'packmol < "{packmol_input.name}"', cwd=stage_dir, shell=True)

            if not packed_xyz.exists():
                raise RuntimeError("Times-8 packing failed: packed_times8.xyz was not generated.")

            self.current_packed_xyz = packed_xyz
            self.last_times8_xyz = packed_xyz
            self.root.after(0, lambda: self.xyz_var.set(str(packed_xyz)))
            self.avogadro_path_var.set(str(packed_xyz))
            self.log(f"Times-8 packed structure generated: {packed_xyz}")

        self._run_background(task, "Running times-8 packing...")

    def handle_convert_times8_to_lammps(self):
        def task():
            times8_xyz = self.last_times8_xyz
            if not times8_xyz or not Path(times8_xyz).exists():
                default_times8 = self.outputs_dir / "times8_after_step4" / "packed_times8.xyz"
                if default_times8.exists():
                    times8_xyz = default_times8
                else:
                    raise RuntimeError("Times-8 XYZ not found. Run Times 8 packing first.")

            stage_dir = self.outputs_dir / "times8_after_step4"
            stage_dir.mkdir(parents=True, exist_ok=True)

            out_name = self.lammps_out_name.get().strip() or "data_times8.lammps"
            out_name = out_name if out_name.endswith(".lammps") else f"{out_name}.lammps"
            output_file = stage_dir / out_name

            a = float(self.box_a.get().strip())
            b = float(self.box_b.get().strip())
            c = float(self.box_c.get().strip())

            self.log("Converting Times-8 XYZ to LAMMPS using VMD...")
            self._convert_xyz_to_lammps_with_vmd(Path(times8_xyz), output_file, a, b, c)

            self.current_data_file = output_file
            self.log(f"Times-8 LAMMPS file ready for annealing: {output_file}")
            self.root.after(0, self._refresh_file_dropdowns)

        self._run_background(task, "Converting Times-8 XYZ to LAMMPS...")

    def handle_next_annealing_step(self):
        try:
            current_step = int(self.anneal_inputs["step"].get().strip())
            self.anneal_inputs["step"].set(str(current_step + 1))
            self.log(f"Annealing step advanced to {current_step + 1}.")
        except ValueError:
            messagebox.showerror("Invalid step", "Annealing step must be an integer.")

    def handle_run_annealing_step(self):
        def task():
            step = int(self.anneal_inputs["step"].get().strip())
            if step < 1:
                raise RuntimeError("Annealing step must be >= 1.")

            configured_lammps = self.poly_inputs["lammps_path"].get().strip()
            lammps_exec = self._resolve_lammps_executable(configured_lammps)
            if not lammps_exec:
                raise RuntimeError("LAMMPS executable not found. Configure it in polymerization settings.")

            data_src = self._resolve_file_choice(self.anneal_inputs["data_file"].get())
            if data_src is None:
                if self.current_data_file and Path(self.current_data_file).exists():
                    data_src = Path(self.current_data_file)
                else:
                    raise RuntimeError("Select valid annealing data.lammps file.")

            force_src = self._resolve_file_choice(self.anneal_inputs["force_file"].get())
            if force_src is None:
                raise RuntimeError("Select valid force field file for annealing.")

            in_src = self._resolve_file_choice(self.anneal_inputs["anneal_in"].get())
            if in_src is None:
                raise RuntimeError("Select valid in.reaxff (Annealing) file.")

            stage_dir = self.outputs_dir / f"annealing_step{step}"
            stage_dir.mkdir(parents=True, exist_ok=True)

            data_copy = stage_dir / "data.lammps"
            force_copy = stage_dir / force_src.name
            in_copy = stage_dir / "in.reaxff_annealing.txt"
            shutil.copy2(data_src, data_copy)
            shutil.copy2(force_src, force_copy)
            shutil.copy2(in_src, in_copy)

            self.log(f"Running annealing step {step}...")
            self._run_subprocess([lammps_exec, "-in", in_copy.name], cwd=stage_dir)

            traj_file = self._find_first_output_file(stage_dir, ["traj.xyz", "Trajectory.XYZ", "*.xyz"])
            if traj_file is None:
                raise RuntimeError("Annealing run completed but trajectory xyz file was not found.")

            self.last_traj_xyz = traj_file
            self._open_in_avogadro(str(traj_file))
            self.log(f"Annealing trajectory: {traj_file}")

            dat_file = self._find_first_output_file(stage_dir, ["*.dat"])
            if dat_file is not None:
                self._plot_dat_file(dat_file, f"Annealing Step {step}")
            else:
                self.log("No .dat file found after annealing run.")

            output_lammps = stage_dir / f"data_anneal_step{step}.lammps"
            a = float(self.box_a.get().strip())
            b = float(self.box_b.get().strip())
            c = float(self.box_c.get().strip())
            self.log("Converting annealing trajectory to LAMMPS data using VMD...")
            self._convert_xyz_to_lammps_with_vmd(traj_file, output_lammps, a, b, c)

            self.current_data_file = output_lammps
            self.last_anneal_data = output_lammps
            self.root.after(0, lambda: self.anneal_inputs["data_file"].set(str(output_lammps.relative_to(self.base_dir))))
            self.root.after(0, lambda: self.modulus_inputs["data_file"].set(str(output_lammps.relative_to(self.base_dir))))
            self.log(f"Annealing step {step} complete. Latest data.lammps: {output_lammps}")
            self.root.after(0, self._refresh_file_dropdowns)

        self._run_background(task, "Running annealing step...")

    def handle_run_youngs_modulus(self):
        def task():
            configured_lammps = self.poly_inputs["lammps_path"].get().strip()
            lammps_exec = self._resolve_lammps_executable(configured_lammps)
            if not lammps_exec:
                raise RuntimeError("LAMMPS executable not found. Configure it in polymerization settings.")

            data_src = self._resolve_file_choice(self.modulus_inputs["data_file"].get())
            if data_src is None:
                if self.current_data_file and Path(self.current_data_file).exists():
                    data_src = Path(self.current_data_file)
                else:
                    raise RuntimeError("Select valid data.lammps for Young's modulus.")

            force_src = self._resolve_file_choice(self.modulus_inputs["force_file"].get())
            if force_src is None:
                raise RuntimeError("Select valid force field file.")

            in_template = self._resolve_file_choice(self.modulus_inputs["strained_file"].get())
            if in_template is None:
                raise RuntimeError("Select valid strained input template file.")

            strain_percent = float(self.modulus_inputs["strain_percent"].get().strip())
            initial_lx = float(self.modulus_inputs["initial_lx"].get().strip())
            nsteps = int(self.modulus_inputs["nsteps"].get().strip())
            if nsteps < 1 or nsteps > 2_000_000:
                raise RuntimeError("nsteps must be between 1 and 2,000,000.")

            delta_lx = initial_lx * (strain_percent / 100.0)
            axis = self.modulus_inputs["axis"].get().strip().upper() or "X"

            stage_dir = self.outputs_dir / f"youngs_modulus_{axis.lower()}"
            stage_dir.mkdir(parents=True, exist_ok=True)

            data_copy = stage_dir / "data.lammps"
            force_copy = stage_dir / force_src.name
            in_run = stage_dir / f"in.reaxff_strained_{axis.lower()}.txt"
            shutil.copy2(data_src, data_copy)
            shutil.copy2(force_src, force_copy)

            text = in_template.read_text(encoding="utf-8")
            text = re.sub(r"^\s*variable\s+nsteps\s+equal\s+\d+\s*$", f"variable nsteps equal {nsteps}", text, flags=re.MULTILINE)
            text = re.sub(
                r"^\s*fix\s+deform\s+all\s+deform\s+1\s+delta\s+0\s+[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?\s+units\s+box\s+remap\s+x\s*$",
                f"fix deform all deform 1  delta 0 {delta_lx:.6f} units box remap x",
                text,
                flags=re.MULTILINE,
            )
            text = re.sub(
                r"#\s*ΔLx\s*=\s*.*?→\s*.*?strain",
                f"# ΔLx = {delta_lx:.6f} → {strain_percent:.2f}% strain",
                text,
            )
            text = re.sub(
                r"#\s*Initial\s*Lx\s*=\s*.*",
                f"# Initial Lx = {initial_lx:.6f}",
                text,
            )
            in_run.write_text(text, encoding="utf-8")

            self.log(f"Running Young's modulus simulation ({axis}-direction)...")
            self._run_subprocess([lammps_exec, "-in", in_run.name], cwd=stage_dir)

            traj_file = self._find_first_output_file(stage_dir, ["traj.xyz", "Trajectory.XYZ", "*.xyz"])
            if traj_file is None:
                raise RuntimeError("Young's modulus run completed but trajectory xyz file was not found.")

            self._open_in_avogadro(str(traj_file))
            self.log(f"Young's modulus trajectory: {traj_file}")

            dat_file = self._find_first_output_file(stage_dir, ["stress_strain.dat", "*.dat"])
            if dat_file is not None:
                self._plot_dat_file(dat_file, f"Stress-Strain ({axis})")
            else:
                self.log("No stress-strain .dat file found.")

        self._run_background(task, "Running Young's modulus simulation...")


def main():
    root = tk.Tk()
    app = VitrimerDesignApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
