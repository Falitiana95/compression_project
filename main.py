#!/usr/bin/env python3
"""
Interface graphique – Compression de Données
Projet étudiant.

Organisation des techniques :
  - Texte  → Zstandard, Zlib, Lzip
  - Audio  → WMA, DTS, E-AC-3
  - Image  → AVIF, Djvu, VP8

Librairies utilisées : Pillow, zstandard, numpy
"""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
from pathlib import Path
import mimetypes
from datetime import datetime
from io import BytesIO

from compressors.engine import (
    compress_data, decompress_data, get_size_info, save_bin, load_bin
)
from compressors.pure_compressors import TECHNIQUES
from utils.metrics import compute_all_metrics

try:
    from PIL import Image, ImageTk
    HAS_PIL = True
except ImportError:
    HAS_PIL = False


# ------------------------------------------------------------------
# Organisation des techniques par type de fichier
# ------------------------------------------------------------------
TECHNIQUES_BY_TYPE = {
    "texte":  ["Zstandard", "Zlib", "Lzip"],
    "audio":  ["WMA", "DTS", "E-AC-3"],
    "image":  ["AVIF", "Djvu", "VP8"],
    "binaire": list(TECHNIQUES.keys()),   # toutes
    "auto":   list(TECHNIQUES.keys()),
}

DEFAULT_TECH = {
    "texte": "Zlib",
    "audio": "WMA",
    "image": "AVIF",
    "binaire": "Zlib",
    "auto": "Zlib",
}


class CompressionApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Compression de Données – Examen Technique")
        self.geometry("1120x800")
        self.minsize(920, 680)

        self.style = ttk.Style(self)
        try:
            self.style.theme_use("clam")
        except Exception:
            pass
        self._configure_styles()

        # État
        self.original_data: bytes = b""
        self.original_path: Path | None = None
        self.file_type: str = "unknown"          # text / image / audio / binary
        self.compressed_data: bytes = b""
        self.decompressed_data: bytes = b""
        self.current_technique: str = "Zlib"
        self.output_dir = Path("output")
        self.output_dir.mkdir(exist_ok=True)
        self.last_metrics: dict = {}
        self.tech_buttons: list = []             # pour pouvoir les détruire/recréer

        self._build_ui()
        self._set_status("Prêt – Chargez un fichier pour commencer")

    # ------------------------------------------------------------------
    # Styles
    # ------------------------------------------------------------------
    def _configure_styles(self):
        self.style.configure("Title.TLabel", font=("Segoe UI", 16, "bold"))
        self.style.configure("Subtitle.TLabel", font=("Segoe UI", 9), foreground="#555555")
        self.style.configure("Header.TLabel", font=("Segoe UI", 11, "bold"))
        self.style.configure("Value.TLabel", font=("Consolas", 10))
        self.style.configure("Card.TLabelframe", padding=12)
        self.style.configure("Card.TLabelframe.Label", font=("Segoe UI", 10, "bold"))
        self.style.configure("Accent.TButton", font=("Segoe UI", 10, "bold"))
        self.style.configure("Tech.TRadiobutton", font=("Segoe UI", 10))

    # ------------------------------------------------------------------
    # Construction de l'interface
    # ------------------------------------------------------------------
    def _build_ui(self):
        # ===== Header =====
        header = ttk.Frame(self, padding=(16, 12))
        header.pack(fill=tk.X)
        ttk.Label(header, text="Compression de Données", style="Title.TLabel").pack(side=tk.LEFT)
        ttk.Label(
            header,
            text="  •  Texte (Zstd/Zlib/Lzip)  •  Audio (WMA/DTS/E-AC-3)  •  Image (AVIF/Djvu/VP8)",
            style="Subtitle.TLabel"
        ).pack(side=tk.LEFT, padx=(12, 0))

        # ===== Zone principale =====
        main = ttk.Frame(self, padding=(12, 0, 12, 6))
        main.pack(fill=tk.BOTH, expand=True)

        left = ttk.Frame(main)
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 8))

        right = ttk.Frame(main)
        right.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(8, 0))

        # ---------- Colonne gauche ----------
        # 1. Fichier
        file_card = ttk.LabelFrame(left, text="1. Fichier source", style="Card.TLabelframe")
        file_card.pack(fill=tk.X, pady=(0, 10))

        self.file_name_var = tk.StringVar(value="Aucun fichier sélectionné")
        self.file_info_var = tk.StringVar(value="")

        ttk.Label(file_card, textvariable=self.file_name_var, style="Header.TLabel").pack(anchor="w")
        ttk.Label(file_card, textvariable=self.file_info_var, style="Subtitle.TLabel").pack(anchor="w", pady=(2, 8))

        # Sélecteur de type
        type_row = ttk.Frame(file_card)
        type_row.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(type_row, text="Type de fichier :", font=("Segoe UI", 10)).pack(side=tk.LEFT)
        self.file_type_var = tk.StringVar(value="auto")
        self.type_combo = ttk.Combobox(
            type_row,
            textvariable=self.file_type_var,
            values=["auto", "texte", "image", "audio", "binaire"],
            state="readonly",
            width=14
        )
        self.type_combo.pack(side=tk.LEFT, padx=(10, 0))
        self.type_combo.bind("<<ComboboxSelected>>", self._on_type_changed)

        btn_row = ttk.Frame(file_card)
        btn_row.pack(fill=tk.X)
        ttk.Button(btn_row, text="📂  Ouvrir un fichier…", command=self.open_file).pack(side=tk.LEFT)
        ttk.Button(btn_row, text="Effacer", command=self.clear_file).pack(side=tk.LEFT, padx=8)

        # 2. Technique (dynamique)
        self.tech_card = ttk.LabelFrame(left, text="2. Technique de compression", style="Card.TLabelframe")
        self.tech_card.pack(fill=tk.X, pady=(0, 10))

        self.technique_var = tk.StringVar(value="Zlib")
        self.tech_info_var = tk.StringVar(value="Choisissez d’abord le type de fichier pour voir les techniques adaptées.")

        self.tech_grid = ttk.Frame(self.tech_card)
        self.tech_grid.pack(fill=tk.X, pady=4)

        # Label d'info (doit exister avant l'appel à _rebuild_techniques)
        ttk.Label(self.tech_card, textvariable=self.tech_info_var, style="Subtitle.TLabel", wraplength=380).pack(anchor="w", pady=(6, 0))

        self._rebuild_techniques("auto")   # affiche toutes au démarrage

        # 3. Actions
        action_card = ttk.LabelFrame(left, text="3. Actions", style="Card.TLabelframe")
        action_card.pack(fill=tk.X, pady=(0, 10))

        btn_frame = ttk.Frame(action_card)
        btn_frame.pack(fill=tk.X)

        self.btn_compress = ttk.Button(btn_frame, text="⬇  Compresser", command=self.do_compress, style="Accent.TButton")
        self.btn_compress.pack(side=tk.LEFT, padx=(0, 6))

        self.btn_decompress = ttk.Button(btn_frame, text="⬆  Décompresser", command=self.do_decompress)
        self.btn_decompress.pack(side=tk.LEFT, padx=(0, 6))

        self.btn_full = ttk.Button(btn_frame, text="⚡  Cycle complet", command=self.do_full_cycle)
        self.btn_full.pack(side=tk.LEFT, padx=(0, 6))

        ttk.Button(btn_frame, text="💾  Sauver décompressé", command=self.save_decompressed).pack(side=tk.LEFT)

        self.progress = ttk.Progressbar(action_card, mode="indeterminate")
        self.progress.pack(fill=tk.X, pady=(12, 0))

        # ---------- Colonne droite : Résultats ----------
        notebook = ttk.Notebook(right)
        notebook.pack(fill=tk.BOTH, expand=True)

        # --- Onglet Résumé ---
        tab_summary = ttk.Frame(notebook, padding=10)
        notebook.add(tab_summary, text="  Résumé  ")

        # Cartes métriques (ligne 1)
        metrics_frame = ttk.Frame(tab_summary)
        metrics_frame.pack(fill=tk.X, pady=(0, 8))

        self.card_orig = self._make_metric_card(metrics_frame, "Taille originale", "—")
        self.card_orig.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 5))
        self.card_comp = self._make_metric_card(metrics_frame, "Taille compressée", "—")
        self.card_comp.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        self.card_ratio = self._make_metric_card(metrics_frame, "Taux de compression", "—")
        self.card_ratio.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(5, 0))

        # Cartes métriques (ligne 2)
        metrics_frame2 = ttk.Frame(tab_summary)
        metrics_frame2.pack(fill=tk.X, pady=(0, 10))

        self.card_tcomp = self._make_metric_card(metrics_frame2, "Temps compression", "—")
        self.card_tcomp.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 5))
        self.card_tdecomp = self._make_metric_card(metrics_frame2, "Temps décompression", "—")
        self.card_tdecomp.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        self.card_match = self._make_metric_card(metrics_frame2, "Intégrité", "—")
        self.card_match.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(5, 0))

        # Qualité
        quality_card = ttk.LabelFrame(tab_summary, text="Métriques de qualité", style="Card.TLabelframe")
        quality_card.pack(fill=tk.X, pady=(0, 10))

        qgrid = ttk.Frame(quality_card)
        qgrid.pack(fill=tk.X)
        self.lbl_mse = self._metric_row(qgrid, 0, "MSE")
        self.lbl_mae = self._metric_row(qgrid, 1, "MAE")
        self.lbl_psnr = self._metric_row(qgrid, 2, "PSNR")
        self.lbl_ssim = self._metric_row(qgrid, 3, "SSIM")

        # Journal
        log_card = ttk.LabelFrame(tab_summary, text="Journal des opérations", style="Card.TLabelframe")
        log_card.pack(fill=tk.BOTH, expand=True)

        self.log_text = scrolledtext.ScrolledText(
            log_card, height=9, font=("Consolas", 9), wrap=tk.WORD,
            state="disabled", background="#f7f9fc"
        )
        self.log_text.pack(fill=tk.BOTH, expand=True)

        # --- Onglet Aperçu ---
        tab_preview = ttk.Frame(notebook, padding=10)
        notebook.add(tab_preview, text="  Aperçu  ")

        self.preview_text = scrolledtext.ScrolledText(
            tab_preview, font=("Consolas", 9), wrap=tk.WORD, state="disabled"
        )
        self.preview_text.pack(fill=tk.BOTH, expand=True)

        # ===== Status bar =====
        status_frame = ttk.Frame(self, padding=(12, 5))
        status_frame.pack(fill=tk.X, side=tk.BOTTOM)
        self.status_var = tk.StringVar(value="Prêt")
        ttk.Label(status_frame, textvariable=self.status_var, anchor="w").pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.time_var = tk.StringVar(value="")
        ttk.Label(status_frame, textvariable=self.time_var, anchor="e").pack(side=tk.RIGHT)

    # ------------------------------------------------------------------
    # Helpers UI
    # ------------------------------------------------------------------
    def _make_metric_card(self, parent, title: str, value: str) -> ttk.Frame:
        frame = ttk.Frame(parent, relief="groove", padding=10)
        ttk.Label(frame, text=title, style="Subtitle.TLabel").pack(anchor="w")
        lbl = ttk.Label(frame, text=value, style="Header.TLabel")
        lbl.pack(anchor="w", pady=(3, 0))
        frame.value_label = lbl  # type: ignore
        return frame

    def _metric_row(self, parent, row: int, name: str):
        ttk.Label(parent, text=f"{name} :", width=8, anchor="e").grid(row=row, column=0, sticky="e", padx=(0, 8), pady=3)
        lbl = ttk.Label(parent, text="—", style="Value.TLabel")
        lbl.grid(row=row, column=1, sticky="w", pady=3)
        return lbl

    def _rebuild_techniques(self, type_key: str):
        """Recrée les radiobuttons selon le type de fichier choisi."""
        # Nettoyer les anciens boutons
        for w in self.tech_grid.winfo_children():
            w.destroy()
        self.tech_buttons.clear()

        techs = TECHNIQUES_BY_TYPE.get(type_key, list(TECHNIQUES.keys()))
        default = DEFAULT_TECH.get(type_key, "Zlib")
        self.technique_var.set(default)

        for i, tech in enumerate(techs):
            rb = ttk.Radiobutton(
                self.tech_grid,
                text=tech,
                variable=self.technique_var,
                value=tech,
                style="Tech.TRadiobutton"
            )
            rb.grid(row=0, column=i, sticky="w", padx=12, pady=4)
            self.tech_buttons.append(rb)

        # Texte d’aide
        help_text = {
            "texte":  "Techniques optimisées pour le texte : Zstandard, Zlib, Lzip",
            "audio":  "Techniques pour l’audio : WMA, DTS, E-AC-3",
            "image":  "Techniques pour l’image : AVIF, Djvu, VP8",
            "binaire": "Toutes les techniques sont disponibles",
            "auto":   "Toutes les techniques sont disponibles (détection auto)",
        }
        self.tech_info_var.set(help_text.get(type_key, ""))

    def _set_status(self, text: str):
        self.status_var.set(text)
        self.time_var.set(datetime.now().strftime("%H:%M:%S"))

    def _log(self, msg: str):
        self.log_text.configure(state="normal")
        self.log_text.insert(tk.END, f"[{datetime.now().strftime('%H:%M:%S')}] {msg}\n")
        self.log_text.see(tk.END)
        self.log_text.configure(state="disabled")

    def _set_preview(self, content: str):
        self.preview_text.configure(state="normal")
        self.preview_text.delete("1.0", tk.END)
        self.preview_text.insert(tk.END, content)
        self.preview_text.configure(state="disabled")

    def _update_metric_cards(self, info: dict | None = None, t_comp: float = 0, t_decomp: float = 0, match: bool | None = None):
        if info:
            self.card_orig.value_label.config(text=info["original_size_human"])
            self.card_comp.value_label.config(text=info["compressed_size_human"])
            ratio = info["ratio_percent"]
            color = "#0a7a2f" if ratio > 0 else "#b00020"
            self.card_ratio.value_label.config(text=f"{ratio} %", foreground=color)
        if t_comp:
            self.card_tcomp.value_label.config(text=f"{t_comp*1000:.1f} ms")
        if t_decomp:
            self.card_tdecomp.value_label.config(text=f"{t_decomp*1000:.1f} ms")
        if match is not None:
            if match:
                self.card_match.value_label.config(text="✓ Identique", foreground="#0a7a2f")
            else:
                self.card_match.value_label.config(text="✗ Différent", foreground="#b00020")

    def _update_quality(self, metrics: dict, is_image: bool = False):
        self.lbl_mse.config(text=f"{metrics.get('mse', 0):.6f}")
        self.lbl_mae.config(text=f"{metrics.get('mae', 0):.6f}")
        psnr = metrics.get("psnr", 0)
        self.lbl_psnr.config(text="∞ dB" if psnr == float("inf") else f"{psnr:.2f} dB")

        ssim_val = metrics.get("ssim")
        if is_image and ssim_val is not None:
            pixel_note = " (pixels)" if metrics.get("pixel_based") else " (octets)"
            self.lbl_ssim.config(text=f"{ssim_val:.6f}{pixel_note}")
        else:
            self.lbl_ssim.config(text="N/A")

    def _start_progress(self):
        self.progress.start(12)
        self.btn_compress.state(["disabled"])
        self.btn_decompress.state(["disabled"])
        self.btn_full.state(["disabled"])

    def _stop_progress(self):
        self.progress.stop()
        self.btn_compress.state(["!disabled"])
        self.btn_decompress.state(["!disabled"])
        self.btn_full.state(["!disabled"])

    # ------------------------------------------------------------------
    # Logique métier
    # ------------------------------------------------------------------
    def _detect_file_type(self, path: str) -> str:
        mime, _ = mimetypes.guess_type(path)
        if mime:
            if mime.startswith("text"):
                return "text"
            if mime.startswith("image"):
                return "image"
            if mime.startswith("audio"):
                return "audio"
            return "binary"
        ext = Path(path).suffix.lower()
        if ext in {".txt", ".md", ".csv", ".json", ".log", ".py", ".html", ".xml"}:
            return "text"
        if ext in {".png", ".gif", ".jpg", ".jpeg", ".bmp", ".ppm"}:
            return "image"
        if ext in {".wav", ".mp3", ".ogg", ".flac", ".wma"}:
            return "audio"
        return "binary"

    def _on_type_changed(self, event=None):
        choice = self.file_type_var.get()          # auto / texte / image / audio / binaire
        self._rebuild_techniques(choice)

        mapping = {"texte": "text", "image": "image", "audio": "audio", "binaire": "binary", "auto": "auto"}
        new_type = mapping.get(choice, "binary")

        if new_type == "auto" and self.original_path:
            self.file_type = self._detect_file_type(str(self.original_path))
            rev = {"text": "texte", "image": "image", "audio": "audio", "binary": "binaire"}
            self.file_type_var.set(rev.get(self.file_type, "binaire"))
            self._rebuild_techniques(self.file_type_var.get())
        else:
            self.file_type = new_type if new_type != "auto" else "binary"

        if self.original_path:
            size = len(self.original_data)
            self.file_info_var.set(f"{size:,} octets  •  type : {self.file_type}")
            self._log(f"Type de fichier → {self.file_type}  |  techniques mises à jour")

    def open_file(self):
        path = filedialog.askopenfilename(
            title="Choisir un fichier",
            filetypes=[
                ("Tous les fichiers", "*.*"),
                ("Texte", "*.txt *.md *.csv *.json *.log *.py"),
                ("Images", "*.png *.gif *.jpg *.jpeg *.bmp *.ppm"),
                ("Audio", "*.wav *.mp3 *.ogg *.flac *.wma"),
            ],
        )
        if not path:
            return

        self.original_path = Path(path)
        try:
            self.original_data = self.original_path.read_bytes()
        except Exception as e:
            messagebox.showerror("Erreur", f"Impossible de lire le fichier :\n{e}")
            return

        detected = self._detect_file_type(path)
        current_choice = self.file_type_var.get()

        if current_choice == "auto":
            self.file_type = detected
            rev = {"text": "texte", "image": "image", "audio": "audio", "binary": "binaire"}
            self.file_type_var.set(rev.get(detected, "binaire"))
            self._rebuild_techniques(self.file_type_var.get())
        else:
            mapping = {"texte": "text", "image": "image", "audio": "audio", "binaire": "binary"}
            self.file_type = mapping.get(current_choice, "binary")
            self._rebuild_techniques(current_choice)

        size = len(self.original_data)
        self.file_name_var.set(self.original_path.name)
        self.file_info_var.set(f"{size:,} octets  •  type : {self.file_type}")
        self._set_status(f"Fichier chargé : {self.original_path.name}")
        self._log(f"Fichier chargé → {self.original_path.name} ({size:,} o) [{self.file_type}]")

        # Reset
        self.compressed_data = b""
        self.decompressed_data = b""
        self._update_metric_cards()
        self._set_preview("")
        for lbl in (self.lbl_mse, self.lbl_mae, self.lbl_psnr, self.lbl_ssim):
            lbl.config(text="—")

    def clear_file(self):
        self.original_data = b""
        self.original_path = None
        self.file_type = "unknown"
        self.compressed_data = b""
        self.decompressed_data = b""
        self.file_name_var.set("Aucun fichier sélectionné")
        self.file_info_var.set("")
        self.file_type_var.set("auto")
        self._rebuild_techniques("auto")
        self._update_metric_cards()
        self._set_preview("")
        self._log("Fichier effacé")
        self._set_status("Prêt")

    def do_compress(self):
        if not self.original_data:
            messagebox.showwarning("Attention", "Chargez d'abord un fichier.")
            return

        technique = self.technique_var.get()
        self.current_technique = technique
        self._start_progress()
        self._set_status(f"Compression avec {technique}…")
        self.update_idletasks()

        try:
            compressed, t_comp = compress_data(self.original_data, technique)
            self.compressed_data = compressed
            info = get_size_info(self.original_data, compressed)

            bin_name = f"{self.original_path.stem}_{technique}.bin"
            bin_path = self.output_dir / bin_name
            save_bin(compressed, bin_path)

            self._update_metric_cards(info=info, t_comp=t_comp)
            self._log(
                f"Compression [{technique}] → {info['compressed_size_human']} "
                f"({info['ratio_percent']} %) en {t_comp*1000:.1f} ms  |  {bin_path.name}"
            )
            self._set_status(f"Compression terminée → {bin_path.name}")
        except Exception as e:
            messagebox.showerror("Erreur compression", str(e))
            self._log(f"ERREUR compression : {e}")
            self._set_status("Erreur")
        finally:
            self._stop_progress()

    def do_decompress(self):
        if not self.compressed_data:
            path = filedialog.askopenfilename(
                title="Choisir un fichier .bin compressé",
                initialdir=str(self.output_dir),
                filetypes=[("BIN", "*.bin"), ("Tous", "*.*")],
            )
            if not path:
                messagebox.showwarning("Attention", "Aucune donnée compressée disponible.")
                return
            self.compressed_data = load_bin(Path(path))
            name = Path(path).stem
            for t in TECHNIQUES:
                if t in name:
                    self.current_technique = t
                    self.technique_var.set(t)
                    break

        technique = self.current_technique
        self._start_progress()
        self._set_status(f"Décompression avec {technique}…")
        self.update_idletasks()

        try:
            decompressed, t_decomp = decompress_data(self.compressed_data, technique)
            self.decompressed_data = decompressed

            match = (decompressed == self.original_data) if self.original_data else None
            self._update_metric_cards(t_decomp=t_decomp, match=match)

            if self.original_data:
                is_img = self.file_type == "image"
                metrics = compute_all_metrics(self.original_data, decompressed, is_image=is_img)
                self.last_metrics = metrics
                self._update_quality(metrics, is_image=is_img)
                self._log(
                    f"Décompression [{technique}] → {len(decompressed):,} o en {t_decomp*1000:.1f} ms  |  "
                    f"intégrité : {'OK' if match else 'DIFFÉRENT'}"
                )
            else:
                self._log(f"Décompression [{technique}] → {len(decompressed):,} o en {t_decomp*1000:.1f} ms")

            self._show_preview(decompressed)
            self._set_status("Décompression terminée")
        except Exception as e:
            messagebox.showerror("Erreur décompression", str(e))
            self._log(f"ERREUR décompression : {e}")
            self._set_status("Erreur")
        finally:
            self._stop_progress()

    def do_full_cycle(self):
        if not self.original_data:
            messagebox.showwarning("Attention", "Chargez d'abord un fichier.")
            return
        self.do_compress()
        if self.compressed_data:
            self.do_decompress()

    def save_decompressed(self):
        if not self.decompressed_data:
            messagebox.showwarning("Attention", "Aucune donnée décompressée à sauvegarder.")
            return
        default_name = f"{self.original_path.stem}_restored{self.original_path.suffix}" if self.original_path else "restored.bin"
        path = filedialog.asksaveasfilename(
            title="Enregistrer le fichier décompressé",
            initialfile=default_name,
            defaultextension=self.original_path.suffix if self.original_path else ".bin",
        )
        if path:
            Path(path).write_bytes(self.decompressed_data)
            self._log(f"Fichier décompressé sauvegardé → {path}")
            self._set_status(f"Sauvegardé : {Path(path).name}")
            messagebox.showinfo("Succès", f"Fichier enregistré :\n{path}")

    def _show_preview(self, data: bytes):
        if self.file_type == "text":
            try:
                text = data.decode("utf-8", errors="replace")
                preview = text[:8000]
                if len(text) > 8000:
                    preview += "\n\n… [aperçu tronqué] …"
                self._set_preview(preview)
            except Exception:
                self._set_preview("[Impossible d'afficher le texte]")

        elif self.file_type == "image":
            msg = f"[Image – {len(data):,} octets]\n\n"

            if HAS_PIL:
                try:
                    img = Image.open(BytesIO(data))
                    w, h = img.size
                    mode = img.mode
                    fmt = img.format or "?"

                    # Créer une miniature pour l'aperçu
                    img_thumb = img.copy()
                    img_thumb.thumbnail((400, 300))
                    photo = ImageTk.PhotoImage(img_thumb)
                    self._preview_photo = photo  # garder la référence

                    msg += (
                        f"Format : {fmt}  |  Mode : {mode}\n"
                        f"Dimensions : {w} × {h} pixels\n\n"
                        "Image restaurée correctement.\n"
                        "Les métriques (MSE, PSNR, SSIM) sont calculées sur les vrais pixels.\n\n"
                        "→ Utilisez « Sauver décompressé » pour enregistrer le fichier."
                    )
                    self._set_preview(msg)

                    # Afficher la miniature dans le widget texte n'est pas idéal.
                    # On laisse le message informatif + l'utilisateur peut sauver.
                except Exception as e:
                    msg += (
                        f"Impossible d'ouvrir l'image avec Pillow.\n"
                        f"Erreur : {e}\n\n"
                        "Les données ont été décompressées.\n"
                        "Utilisez « Sauver décompressé » puis ouvrez le fichier."
                    )
                    self._set_preview(msg)
            else:
                msg += (
                    "Pillow n'est pas installé → pas d'analyse d'image avancée.\n"
                    "Installez avec :  pip install Pillow\n\n"
                    "Les données ont été compressées/décompressées.\n"
                    "Utilisez « Sauver décompressé » pour récupérer le fichier."
                )
                self._set_preview(msg)

        elif self.file_type == "audio":
            self._set_preview(
                f"[Audio – {len(data):,} octets]\n\n"
                "Lecture audio non intégrée.\n"
                "Les métriques MSE / MAE / PSNR sont calculées sur les données brutes.\n\n"
                "→ Utilisez « Sauver décompressé » puis ouvrez avec un lecteur audio."
            )
        else:
            hex_preview = data[:512].hex(" ")
            self._set_preview(
                f"[Binaire – {len(data):,} octets]\n\n"
                f"Aperçu hexadécimal (512 premiers octets) :\n\n{hex_preview}"
            )


def main():
    app = CompressionApp()
    app.mainloop()


if __name__ == "__main__":
    main()
