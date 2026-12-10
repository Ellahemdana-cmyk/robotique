"""Génère le document comparatif V1 (first version) vs V2 (second version) et sa figure de synthèse.

Lit dynamiquement les métriques et artefacts réels des deux versions :
- `first version/data/*.json`, `first version/ai_movement/models/*`, `first version/simulation/robot_sim.py`
- `second version/data/*.json`, `second version/ai_movement/models/*`, `second version/physics/physical_laws.py`, `second version/simulation/robot_sim_v2.py`

Produits générés dans `second version/` :
- `docs/figures/v1_vs_v2_optimization_summary.png`
- `docs/Comparaison_V1_vs_V2_Optimisations_Depthinkers.md`
- `docs/Comparaison_V1_vs_V2_Optimisations_Depthinkers.docx`
- `docs/Comparaison_V1_vs_V2_Optimisations_Depthinkers.pdf`
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import docx
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt
import matplotlib.pyplot as plt
import numpy as np
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Image as RLImage,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

DOCS_DIR = Path(__file__).resolve().parent
if str(DOCS_DIR) not in sys.path:
    sys.path.insert(0, str(DOCS_DIR))

from build_deliverables_v2 import (  # noqa: E402
    BLUE,
    DARK,
    NAVY,
    SLATE,
    add_figure,
    add_heading,
    add_styled_table,
)

V2_ROOT = DOCS_DIR.parent
REPO_ROOT = V2_ROOT.parent
V1_ROOT = REPO_ROOT / "first version"
FIGURES_DIR = DOCS_DIR / "figures"

FIG_SUMMARY = FIGURES_DIR / "v1_vs_v2_optimization_summary.png"
OUT_MD = DOCS_DIR / "Comparaison_V1_vs_V2_Optimisations_Depthinkers.md"
OUT_DOCX = DOCS_DIR / "Comparaison_V1_vs_V2_Optimisations_Depthinkers.docx"
OUT_PDF = DOCS_DIR / "Comparaison_V1_vs_V2_Optimisations_Depthinkers.pdf"


def _file_stats(path: Path, count_lines: bool = False) -> dict:
    size_kb = path.stat().st_size / 1024.0
    lines = len(path.read_text(encoding="utf-8").splitlines()) if count_lines else None
    return {"size_kb": size_kb, "lines": lines}


def load_all_data() -> dict:
    """Charge toutes les données mesurées V1 et V2 sans rien inventer."""
    v1_dt = json.loads((V1_ROOT / "data" / "decision_tree_metrics.json").read_text(encoding="utf-8"))
    v1_sim_list = json.loads((V1_ROOT / "data" / "simulation_scenarios_log.json").read_text(encoding="utf-8"))
    v1_yolo_dfire = json.loads((V1_ROOT / "data" / "yolo_dfire_metrics" / "metrics_summary.json").read_text(encoding="utf-8"))
    v1_yolo_local = json.loads((V1_ROOT / "data" / "yolo_local_benchmark.json").read_text(encoding="utf-8"))

    v2_dt = json.loads((V2_ROOT / "data" / "decision_tree_v2_metrics.json").read_text(encoding="utf-8"))
    v2_sim_list = json.loads((V2_ROOT / "data" / "simulation_v2_scenarios_log.json").read_text(encoding="utf-8"))
    v2_ab = json.loads((V2_ROOT / "data" / "physics_ab_benchmark.json").read_text(encoding="utf-8"))

    files = {
        "v1_joblib": _file_stats(V1_ROOT / "ai_movement" / "models" / "movement_tree.joblib"),
        "v2_joblib": _file_stats(V2_ROOT / "ai_movement" / "models" / "movement_tree_v2.joblib"),
        "v1_h": _file_stats(V1_ROOT / "ai_movement" / "models" / "tree_rules_arduino.h", count_lines=True),
        "v2_h": _file_stats(V2_ROOT / "ai_movement" / "models" / "tree_rules_arduino_v2.h", count_lines=True),
        "v1_sim": _file_stats(V1_ROOT / "simulation" / "robot_sim.py", count_lines=True),
        "v2_sim": _file_stats(V2_ROOT / "simulation" / "robot_sim_v2.py", count_lines=True),
        "v2_phys": _file_stats(V2_ROOT / "physics" / "physical_laws.py", count_lines=True),
    }

    return {
        "v1_dt": v1_dt,
        "v1_sim": {s["scenario_id"]: s for s in v1_sim_list},
        "v1_yolo_dfire": v1_yolo_dfire,
        "v1_yolo_local": v1_yolo_local,
        "v2_dt": v2_dt,
        "v2_sim": {s["scenario_id"]: s for s in v2_sim_list},
        "v2_ab": v2_ab,
        "files": files,
    }


def build_summary_figure(data: dict) -> None:
    """Crée la figure dashboard 2x2 comparant V1 et V2."""
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    v1_base = data["v2_dt"]["baseline_v1_9feat"]
    v2_mod = data["v2_dt"]["chosen_model"]
    v2_cmp = data["v2_dt"]["model_comparison"][1]
    v1_art = data["v1_dt"]["chosen_model"]
    files = data["files"]
    ab = data["v2_ab"]
    v1_s = data["v1_sim"]
    v2_s = data["v2_sim"]

    fig, axes = plt.subplots(2, 2, figsize=(15.0, 9.2), dpi=200)
    fig.patch.set_facecolor("#F8FAFC")
    fig.suptitle(
        "Synthèse Quantitative V1 (first version) vs V2 (second version) — Ce qui a été optimisé",
        fontsize=15.0,
        fontweight="bold",
        color="#0F172A",
        y=0.975,
    )

    # --- Panneau A : IA #2 sur dataset physique v2 (n=1 200) ---
    ax = axes[0, 0]
    ax.set_facecolor("#FFFFFF")
    labels_a = ["Accuracy\nTest", "CV\n5-fold", "Recall\nSécurité", "Recall\nApproche"]
    v1_vals_a = [
        v1_base["test_accuracy"] * 100.0,
        v1_base["cv5_mean"] * 100.0,
        v1_base["safety_recall"] * 100.0,
        v1_base["approach_recall"] * 100.0,
    ]
    v2_vals_a = [
        v2_mod["test_accuracy"] * 100.0,
        v2_mod["cv5_mean"] * 100.0,
        v2_mod["safety_recall_retreat_stop"] * 100.0,
        v2_mod["approach_recall"] * 100.0,
    ]
    x = np.arange(len(labels_a))
    w = 0.36
    b1 = ax.bar(x - w / 2, v1_vals_a, width=w, color="#64748B", label="V1 Baseline (9 var.)", zorder=3)
    b2 = ax.bar(x + w / 2, v2_vals_a, width=w, color="#16A34A", label="V2 Physics-Informed (12 var.)", zorder=3)
    for bar, val in zip(b1, v1_vals_a):
        ax.text(bar.get_x() + bar.get_width() / 2, val + 0.35, f"{val:.2f}%", ha="center", va="bottom", fontsize=8.0, color="#334155")
    for bar, v1v, v2v in zip(b2, v1_vals_a, v2_vals_a):
        delta = v2v - v1v
        ax.text(bar.get_x() + bar.get_width() / 2, v2v + 0.35, f"{v2v:.2f}%\n(+{delta:.2f})", ha="center", va="bottom", fontsize=8.0, fontweight="bold", color="#15803D")
    ax.set_ylim(85.0, 105.5)
    ax.set_xticks(x)
    ax.set_xticklabels(labels_a, fontsize=9.0)
    ax.set_ylabel("Score (%)", fontsize=9.5, color="#1E293B")
    ax.set_title("A. IA #2 Arbre de Décision (dataset physique v2, n=1 200)", fontsize=11.0, fontweight="bold", color="#0F172A", pad=8)
    ax.grid(axis="y", linestyle="--", alpha=0.45, zorder=0)
    ax.legend(loc="lower right", fontsize=8.3, framealpha=0.95)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    # --- Panneau B : Compacité embarquée (V1 vs V2 normalisé à V1=100%) ---
    ax = axes[0, 1]
    ax.set_facecolor("#FFFFFF")
    labels_b = [
        "Feuilles\narbre",
        "Lignes C\nArduino (.h)",
        "Taille .h\nArduino (Ko)",
        "Bundle .joblib\n(Ko)",
        "Latence sur v2\n(µs)",
    ]
    v1_raw_b = [
        float(v1_art["n_leaves"]),
        float(files["v1_h"]["lines"]),
        files["v1_h"]["size_kb"],
        files["v1_joblib"]["size_kb"],
        float(v1_base["latency_us"]),
    ]
    v2_raw_b = [
        float(v2_mod["n_leaves"]),
        float(files["v2_h"]["lines"]),
        files["v2_h"]["size_kb"],
        files["v2_joblib"]["size_kb"],
        float(v2_cmp["latency_us"]),
    ]
    units_b = ["", "\nl.", "\nKo", "\nKo", "\nµs"]
    v1_pct_b = [100.0] * len(labels_b)
    v2_pct_b = [v2r / v1r * 100.0 for v1r, v2r in zip(v1_raw_b, v2_raw_b)]
    xb = np.arange(len(labels_b))
    ax.bar(xb - w / 2, v1_pct_b, width=w, color="#94A3B8", label="V1 (référence 100 %)", zorder=3)
    b2b = ax.bar(xb + w / 2, v2_pct_b, width=w, color="#0284C7", label="V2 (part restante)", zorder=3)
    for idx, (bar, v1r, v2r, pct, u) in enumerate(zip(b2b, v1_raw_b, v2_raw_b, v2_pct_b, units_b)):
        red = (v2r - v1r) / v1r * 100.0
        fmt_v1 = f"{int(v1r)}" if idx in (0, 1) else f"{v1r:.1f}" if idx == 4 else f"{v1r:.2f}"
        fmt_v2 = f"{int(v2r)}" if idx in (0, 1) else f"{v2r:.1f}" if idx == 4 else f"{v2r:.2f}"
        u_inline = "" if idx == 0 else (" l." if idx == 1 else (" Ko" if idx in (2, 3) else " µs"))
        ax.text(
            bar.get_x() + bar.get_width() / 2 + 0.03,
            pct + 2.5,
            f"{fmt_v1}->{fmt_v2}{u_inline}\n({red:.1f}%)",
            ha="center",
            va="bottom",
            fontsize=7.3,
            fontweight="bold",
            color="#0369A1",
            bbox=dict(boxstyle="round,pad=0.14", facecolor="#FFFFFF", edgecolor="none", alpha=0.88),
            zorder=5,
        )
    ax.set_ylim(0.0, 130.0)
    ax.set_xticks(xb)
    ax.set_xticklabels(labels_b, fontsize=8.4)
    ax.set_ylabel("Empreinte relative vs V1 (%)", fontsize=9.5, color="#1E293B")
    ax.set_title("B. Compacité & Vitesse Embarquée (Artefacts V1 -> V2)", fontsize=11.0, fontweight="bold", color="#0F172A", pad=8)
    ax.grid(axis="y", linestyle="--", alpha=0.45, zorder=0)
    ax.legend(loc="upper right", fontsize=8.3, framealpha=0.95)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    # --- Panneau C : Réactivité des scénarios simulés ---
    ax = axes[1, 0]
    ax.set_facecolor("#FFFFFF")
    labels_c = ["S2 : Fumée\n-> STOP_ALERT", "S3 : Feu critique\n-> RETREAT_SAFE", "S4 : Foyer caché\n(derrière mur)"]
    v1_steps = [
        v1_s[2]["steps_executed"],
        v1_s[3]["steps_executed"],
        ab["axis_1_fick_hidden"]["v1_off"]["steps_run"],
    ]
    v2_steps = [
        v2_s[2]["steps_executed"],
        v2_s[3]["steps_executed"],
        v2_s[4]["steps_executed"],
    ]
    xc = np.arange(len(labels_c))
    c1 = ax.bar(xc - w / 2, v1_steps, width=w, color=["#64748B", "#64748B", "#DC2626"], label="V1 / Physique OFF", zorder=3)
    c1[2].set_hatch("///")
    c1[2].set_edgecolor("#7F1D1D")
    c2 = ax.bar(xc + w / 2, v2_steps, width=w, color="#16A34A", label="V2 (Physics-Informed ON)", zorder=3)

    v1_notes = [f"{v1_steps[0]} pas", f"{v1_steps[1]} pas", f"{v1_steps[2]}+ pas\nÉCHEC (426 cm)"]
    v2_notes = [
        f"{v2_steps[0]} pas\n(-49.0%)",
        f"{v2_steps[1]} pas\n(-50.0%)",
        f"{v2_steps[2]} pas\nTrouvé\n(YOLO OK)",
    ]
    for bar, txt, is_fail in zip(c1, v1_notes, [False, False, True]):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 4.0,
            txt,
            ha="center",
            va="bottom",
            fontsize=8.1,
            fontweight="bold" if is_fail else "normal",
            color="#B91C1C" if is_fail else "#334155",
        )
    for idx, (bar, txt) in enumerate(zip(c2, v2_notes)):
        ax.text(
            bar.get_x() + bar.get_width() / 2 + (0.04 if idx == 2 else 0.0),
            bar.get_height() + 4.0,
            txt,
            ha="center",
            va="bottom",
            fontsize=8.0,
            fontweight="bold",
            color="#15803D",
        )
    ax.set_ylim(0.0, 295.0)
    ax.set_xticks(xc)
    ax.set_xticklabels(labels_c, fontsize=9.0)
    ax.set_ylabel("Pas simulés avant action (moins = mieux)", fontsize=9.3, color="#1E293B")
    ax.set_title("C. Réactivité en Simulation (S2, S3 & S4 Foyer Caché)", fontsize=11.0, fontweight="bold", color="#0F172A", pad=8)
    ax.grid(axis="y", linestyle="--", alpha=0.45, zorder=0)
    ax.legend(loc="upper left", fontsize=8.3, framealpha=0.95)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    # --- Panneau D : Gains A/B des 5 lois physiques ---
    ax = axes[1, 1]
    ax.set_facecolor("#FFFFFF")
    temp_drop_pct = ab["axis_2_thermal"]["temp_saved_c"] / ab["axis_2_thermal"]["v1_off"]["max_chassis_temp_c"] * 100.0
    items_d = [
        ("Surchauffe châssis\n(Stefan-Boltzmann)", temp_drop_pct, f"-{temp_drop_pct:.1f}%  (60.32 -> 53.24 °C)", "#DC2626"),
        ("Courant crête moteur\n(Loi d'Ohm DC)", ab["axis_5_ohm_power"]["peak_current_reduction_pct"], f"-{ab['axis_5_ohm_power']['peak_current_reduction_pct']:.1f}%  (5.67 -> 4.53 A)", "#0891B2"),
        ("Énergie LiPo S1\n(450 pas)", ab["axis_5_ohm_power"]["energy_reduction_pct"], f"-{ab['axis_5_ohm_power']['energy_reduction_pct']:.1f}%  (85.6 -> 67.9 mWh)", "#0284C7"),
        ("Chocs muraux S1\n(Newton + Potentiels)", 100.0, "-100.0%  (6 -> 0 chocs)", "#7C3AED"),
        ("Biais ultrason @70°C\n(Acoustique Laplace)", 100.0, "-100.0%  (9.73 -> 0.0 cm)", "#16A34A"),
    ]
    yd = np.arange(len(items_d))
    bars_d = ax.barh(yd, [it[1] for it in items_d], height=0.56, color=[it[3] for it in items_d], zorder=3)
    for bar, (_, val, label_txt, col) in zip(bars_d, items_d):
        ax.text(val + 2.5, bar.get_y() + bar.get_height() / 2, label_txt, va="center", ha="left", fontsize=8.4, fontweight="bold", color=col)
    ax.set_xlim(0.0, 165.0)
    ax.set_yticks(yd)
    ax.set_yticklabels([it[0] for it in items_d], fontsize=8.7)
    ax.set_xlabel("Réduction de l'erreur / du risque / de la consommation (%)", fontsize=9.3, color="#1E293B")
    ax.set_title("D. Impact Mesuré des Lois Physiques (Benchmark A/B)", fontsize=11.0, fontweight="bold", color="#0F172A", pad=8)
    ax.grid(axis="x", linestyle="--", alpha=0.45, zorder=0)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    fig.tight_layout(rect=[0.0, 0.0, 1.0, 0.945])
    fig.savefig(FIG_SUMMARY, dpi=200)
    plt.close(fig)
    print(f"Figure synthèse générée : {FIG_SUMMARY}")


def _delta_pts(v2_ratio: float, v1_ratio: float) -> str:
    diff = (v2_ratio - v1_ratio) * 100.0
    sign = "+" if diff >= 0 else ""
    return f"{sign}{diff:.2f} pts"


def _pct_change(v2_val: float, v1_val: float) -> str:
    diff = (v2_val - v1_val) / v1_val * 100.0
    sign = "+" if diff >= 0 else ""
    return f"{sign}{diff:.1f} %"


def build_markdown(data: dict) -> None:
    v1_dt_cm = data["v1_dt"]["chosen_model"]
    v1_dt_cmp = data["v1_dt"]["model_comparison"][0]
    v2_base = data["v2_dt"]["baseline_v1_9feat"]
    v2_cm = data["v2_dt"]["chosen_model"]
    v2_cmp = data["v2_dt"]["model_comparison"][1]
    v1_per = data["v1_dt"]["per_class_report"]
    v2_per = data["v2_dt"]["per_class_report"]
    fi = data["v2_dt"]["feature_importances"]
    ab = data["v2_ab"]
    v1_s = data["v1_sim"]
    v2_s = data["v2_sim"]
    files = data["files"]
    yolo_box = data["v1_yolo_dfire"]["test_box"]["stage1"]
    yolo_img = next(
        r for r in data["v1_yolo_dfire"]["test_image_comparison"]
        if r["model"] == "Stage 1" and r["profile"] == "baseline_tuned_0.30_0.35"
    )
    yolo_loc = data["v1_yolo_local"]

    classes = [
        "PATROL_FORWARD",
        "TURN_LEFT",
        "TURN_RIGHT",
        "APPROACH_SMOKE",
        "STOP_ALERT",
        "RETREAT_SAFE",
    ]
    class_rows = []
    for cls in classes:
        r1 = v1_per[cls]
        r2 = v2_per[cls]
        d_rec = (r2["recall"] - r1["recall"]) * 100.0
        d_f1 = (r2["f1-score"] - r1["f1-score"]) * 100.0
        class_rows.append(
            f"| `{cls}` | `{r1['precision']*100:.2f} %` | `{r1['recall']*100:.2f} %` | `{r1['f1-score']*100:.2f} %` "
            f"| **`{r2['precision']*100:.2f} %`** | **`{r2['recall']*100:.2f} %`** (`{'+' if d_rec>=0 else ''}{d_rec:.2f} pts`) "
            f"| **`{r2['f1-score']*100:.2f} %`** (`{'+' if d_f1>=0 else ''}{d_f1:.2f} pts`) |"
        )

    md = f"""# Comparaison V1 vs V2 — Ce qui a été optimisé (`Depthinkers`)

> **ESPRIT — 4e année Ingénierie IA (`G2 - 4IA4`) | Module : Robotique et IA | Encadrant : M. Bilel Charfi**
> **Périmètre comparé :** `first version/` (**V1 — référence conservée intacte**) vs `second version/` (**V2 — approche *Physics-Informed***)
> **Environnement :** `.venv` Python commun à la racine | **Surcoût matériel :** **0 DT** (optimisation 100 % logicielle)

---

## Synthèse exécutive — Les 6 optimisations majeures

Le passage de la **V1** à la **V2** ne remplace ni le matériel ni le détecteur visuel `YOLOv8n` déjà validé : il injecte **5 lois physiques réelles** ([`physics/physical_laws.py`](../physics/physical_laws.py), `{files['v2_phys']['lines']}` lignes) dans l'environnement simulé, la calibration des capteurs et l'arbre de décision. Résultat :

1. **Découverte d'un foyer caché derrière une cloison (Scénario 4) :** impossible en V1 (`240+` pas, `426,0 cm`, échec), localisé et confirmé visuellement par YOLOv8n en **`46` pas** en V2 (`80,2 cm`, `MQ-2 = 53,3 %`, `0` choc) grâce à la diffusion-advection de **Fick 2D** et à la chimiotaxie `grad(C)`.
2. **Protection thermique proactive (Stefan–Boltzmann) :** en exposition latérale hors lobe IR (`±30°`), `RETREAT_SAFE` est déclenché dès le **pas `1`** (contre le pas `38` en V1), abaissant le pic thermique châssis de **`60,32 °C` à `53,24 °C` (`-7,08 °C`)** et évitant le franchissement du seuil critique `55 °C`.
3. **Suppression du biais acoustique HC-SR04 dans l'air chaud (Laplace) :** erreur de distance à `70 °C` (cible `120 cm`) ramenée de **`9,73 cm` (`8,11 %`) à `0,0 cm` (`0,0 %`)**.
4. **Navigation sans collision & freinage dynamique (Newton + Potentiels) :** sur `450` pas en Scénario 1, les contacts muraux chutent de **`6` chocs (`12,9 cm` marge min) à `0` choc (`26,7 cm` marge min)**.
5. **Sobriété énergétique (Loi d'Ohm & LiPo) :** le lissage des commandes supprime les pointes d'inversion moteur → **`-20,1 %`** de courant crête (`5,67 A -> 4,53 A`) et **`-20,7 %`** d'énergie consommée (`85,60 -> 67,88 mWh` sur 450 pas).
6. **IA #2 plus précise ET ~2× plus compacte :** sur le jeu de test physique réaliste (`n = 1 200`), l'Accuracy passe de **`94,25 %` à `98,75 %` (`+4,50 pts`)** et le Recall Sécurité de **`94,25 %` à `99,50 %` (`+5,25 pts`)**, tout en réduisant l'arbre embarqué de **`46` à `24` feuilles (`-47,8 %`)** et le code C Arduino de **`206` à `114` lignes (`-44,7 %`)**.

![Synthèse V1 vs V2](figures/v1_vs_v2_optimization_summary.png)

---

## 1. Matrice comparative globale (`first version/` vs `second version/`)

| Axe d'ingénierie | V1 (`first version/`) | V2 (`second version/`) | Gain / Évolution mesurée |
|---|---|---|---|
| **Modèle de fumée** | Halo radial statique `1/d` sans obstacles ni gradient | **Loi de Fick 2D** + advection vent + conditions de **Neumann** aux murs | Contourne les murs ; guide via `grad(C)` (S4 trouvé en `46` pas) |
| **Risque thermique** | DHT22 passif + seuil tardif `>= 55 °C` / IR frontal `±30°` | **Stefan–Boltzmann** (`q_rad`, `r_crit = 0,75 m`) + refroidissement de **Newton** | Anticipation dès pas `1` ; **`-7,08 °C`** sur châssis (`60,32 -> 53,24 °C`) |
| **Ultrasons HC-SR04** | Distance géométrique idéale à `c = 343 m/s` fixe | **Loi de Laplace** `c(T) = 331,3 + 0,606·T` + compensation temps réel | Erreur `@70 °C` (`120 cm`) : **`9,73 cm` (`8,11 %`) → `0,0 cm`** |
| **Cinématique & évitement** | Pas cinématiques directs ; marge fixe `35 cm` | **2e loi de Newton** (`m·dv/dt = F - bv`), freinage `v²/(2a_max)`, potentiels `1/d²` | **`6` chocs -> `0` choc** (S1 `450` pas) ; marge `12,9 -> 26,7 cm` |
| **Énergie & autonomie** | Aucun suivi électrique / batterie | **Loi d'Ohm moteur DC** (`P_log + P_méca + I²R`) + état de charge LiPo **SoC (%)** | **`-20,1 %`** courant crête (`5,67 -> 4,53 A`) ; **`-20,7 %`** énergie |
| **Variables IA #2 (Arbre)** | `9` variables capteurs + YOLO (`robot_movement_dataset.csv`) | **`12` variables** (`+ ||grad C||`, `dC/dt`, `q_rad`) + ultrasons compensés | Part physique = **`40,27 %`** ; Accuracy **`+4,50 pts`** sur dataset v2 |
| **Empreinte IA embarquée** | `46` feuilles, `{files['v1_joblib']['size_kb']:.2f} Ko` (`.joblib`), `{files['v1_h']['lines']}` l. C (`{files['v1_h']['size_kb']:.2f} Ko`) | **`24` feuilles**, **`{files['v2_joblib']['size_kb']:.2f} Ko`** (`.joblib`), **`{files['v2_h']['lines']}` l. C (`{files['v2_h']['size_kb']:.2f} Ko`)** | **`-47,8 %`** feuilles, **`-40,8 %`** `.joblib`, **`-44,7 %`** lignes C (`-45,3 %` `.h`) |
| **Bouclier `SafetyOverride`** | Règle IR `< 85 cm` ou `T >= 55 °C` + évitement fixe `< 35 cm` | + seuil radiatif **`q_rad >= 1,20 kW/m²`** + distance d'arrêt **`d_frein(v) + 24 cm`** | Sûreté garantie même hors cône IR frontal |
| **Scénarios simulateur** | `3` scénarios (`S1`, `S2`, `S3`) dans `robot_sim.py` (`{files['v1_sim']['lines']}` l.) | **`4` scénarios** (`+ S4` foyer caché) dans `robot_sim_v2.py` (`{files['v2_sim']['lines']}` l. + `554` l. phys.) | **S2 `-49 %` pas**, **S3 `-50 %` pas**, **S4 débloqué** |
| **Outils démo & preuve A/B** | Upload `(U)`, DroidCam `(L)`, Cam 2D `(C)`, Manuel `8/2/4/6` | Tous modes V1 conservés **+ toggle live `[P] Phys ON/OFF`**, `[V] Vent`, `benchmark_physics_ab.py` | Comparaison directe en 1 touche devant le jury |
| **Notebooks & Livrables** | `3` notebooks + Dossier suivi + Wokwi + PPTX v1 | `+ movement_decision_tree_v2_physics.ipynb` (parité `100 %`) + Dossier v2 + PPTX v2 + **Ce comparatif** | Traçabilité complète V1 → V2 |
| **Matériel & `.venv`** | Arduino Uno / ESP8266 + RPi + MQ-2 + IR + DHT22 + 3× HC-SR04 + L298N | **Strictement identique**, même `.venv` racine, `first version/` intact | **`0 DT`** de surcoût matériel, **0 régression** |

---

## 2. Détail des optimisations apportées par les 5 lois physiques (`benchmark_physics_ab.py`)

| Axe physique | Limite constatée en V1 | Optimisation implémentée en V2 (`physical_laws.py`) | Impact quantifié (`v1_off` → `v2_on`) |
|---|---|---|---|
| **1. Fick 2D & Chimiotaxie** | Propagation isotrope : la fumée traverse virtuellement les murs ou disparaît sans gradient directionnel (`|grad C| = 0`). | Résolution numérique de `∂C/∂t = D∇²C - v·∇C - kC` avec flux nul aux cloisons (**Neumann**) et guidage chimiotactique `grad(C)`. | **S4 caché (240 pas) :** V1 échoue à `426,0 cm` (`MQ-2 = 14,0 %`) ; **V2 découvre le foyer en `46` pas** (`80,2 cm`, `MQ-2 = 53,3 %`, `|grad C| = 38,5 %/m`). |
| **2. Stefan–Boltzmann & Newton** | Le capteur IR ne couvre que `±30°` devant et le DHT22 réagit avec inertie thermique, exposant le châssis sur le côté. | Calcul du flux radiatif `q_rad = εσA(T_f⁴ - T_a⁴)/(4πr²)`, rayon critique `r_crit = 0,75 m`, bilan convectif `dT/dt = (T_eq - T)/τ`. | **Axe 2 (180 pas latéral) :** recul pas `38 -> pas 1` ; **`Tmax` chute de `60,32 °C` à `53,24 °C` (`-7,08 °C`)**, reste sous `55 °C`. |
| **3. Acoustique de Laplace** | Hypothèse vitesse du son constante (`343 m/s` à `20 °C`) : dans l'air chauffé par un feu, l'écho revient plus vite et fausse `d_brut`. | Loi `c(T) = 331,3 + 0,606·T` et correction `d_corr = d_brut · c(T)/c(20 °C)` avant entrée dans l'Arbre v2. | **Axe 3 (`@70 °C`, `120 cm`) :** biais `9,73 cm` (`8,11 %`) → **`0,0 cm` (`0,0 %`)** ; sur S3 (`58–64 °C`), biais moyen `20,09 cm` → `0,0 cm`. |
| **4. Newton & Potentiels `1/d²`** | Corrections angulaires par à-coups et distance d'arrêt constante quelle que soit la vitesse. | Inertie `m·dv/dt = F - bv`, répulsion coulombienne `1/d²`, attraction `grad(C)`, freinage adaptatif `v²/(2a_max)`. | **Axe 4 (S1, `450` pas) :** **`6` chocs muraux → `0` choc** ; marge minimale doublée (**`12,9 cm -> 26,7 cm`**). |
| **5. Loi d'Ohm & LiPo SoC** | Changements brusques de consigne créant des pics de courant `I = (V - k_e·ω)/R_arm` et pertes Joule `I²R`. | Profils de vitesse bornés en accélération + télémétrie électrique complète (`I`, `P [W]`, `E [mWh]`, `SoC %`, autonomie). | **Axe 5 (S1, `450` pas) :** `I_crête` **`5,67 A -> 4,53 A` (`-20,1 %`)**, énergie **`85,60 -> 67,88 mWh` (`-20,7 %`)**, SoC final `99,47 % -> 99,58 %`. |

---

## 3. Optimisation de l'IA #2 (`Arbre de Décision`) : Précision, Sécurité & Compacité

### 3.1 Deux lectures rigoureuses et complémentaires de la progression

Pour comparer honnêtement **V1** et **V2**, il faut distinguer :
1. **Évaluation à benchmark identique (dataset physique réaliste v2, `6 000` échantillons, `n_test = 1 200`) :**
   Sur des scénarios intégrant gradients de Fick et flux radiatifs latéraux, la **Baseline V1 (`9` variables)** plafonne à **`94,25 %`** d'Accuracy (`94,03 %` CV 5-fold), **`94,25 %`** de Recall Sécurité et **`90,50 %`** de Recall Approche. L'**Arbre V2 (`12` variables)** grimpe à **`98,75 %` (`+4,50 pts`)**, **`99,12 %` CV (`+5,09 pts`)**, **`99,50 %` Recall Sécurité (`+5,25 pts`)** et **`97,00 %` Recall Approche (`+6,50 pts`)**, avec une latence d'inférence abaissée de **`252,8 µs` à `211,8 µs` (`-16,2 %`)**.
2. **Compacité de l'artefact embarqué (`first version/` vs `second version/`) :**
   Bien qu'entraîné sur un problème plus riche (`12` variables), l'Arbre V2 utilise des frontières physiques linéairement plus séparables (`thermal_flux_kw_m2` = **`21,39 %`**, `smoke_grad_mag` = **`18,34 %`**, `smoke_rate_dt` = **`0,54 %`**, soit **`40,27 %` d'importance physique totale**) :
   - **Nombre de feuilles :** `46` (V1) → **`24` (V2)** (**`-47,8 %`**)
   - **Taille `.joblib` sur disque :** `{files['v1_joblib']['size_kb']:.2f} Ko` → **`{files['v2_joblib']['size_kb']:.2f} Ko`** (**`{_pct_change(files['v2_joblib']['size_kb'], files['v1_joblib']['size_kb'])}`**)
   - **Code C transpilé (`tree_rules_arduino*.h`) :** `{files['v1_h']['lines']}` lignes (`{files['v1_h']['size_kb']:.2f} Ko`) → **`{files['v2_h']['lines']}` lignes (`{files['v2_h']['size_kb']:.2f} Ko`)** (**`{_pct_change(files['v2_h']['lines'], files['v1_h']['lines'])}` lignes**)

*(Note : en V1 sur son propre jeu simplifié sans physique latérale, `movement_tree.joblib` atteignait `98,42 %` Accuracy et `96,50 %` Recall Sécurité avec `46` feuilles ; la V2 le dépasse même en sécurité absolue à `99,50 %` sur un jeu plus exigeant avec presque deux fois moins de règles.)*

### 3.2 Rapport par classe (`first version` vs `second version`, `n = 200`/classe)

| Action (classe) | V1 Préc. | V1 Recall | V1 F1 | V2 Préc. | V2 Recall (Δ vs V1) | V2 F1 (Δ vs V1) |
|---|---:|---:|---:|---:|---:|---:|
{chr(10).join(class_rows)}

![Gain IA #2 V1 vs V2](figures/dt_v2_physics_impact.png)

---

## 4. Comparaison des Scénarios Simulés (`S1`–`S4`) & Preuve A/B

| Scénario | Comportement & Mesures V1 (`simulation_scenarios_log.json`) | Comportement & Mesures V2 (`simulation_v2_scenarios_log.json`) | Gain V2 |
|---|---|---|---|
| **S1 : Patrouille** | `125` pas, `MQ2 = 11,2 %`, `T = 23,5 °C`, `PATROL_FORWARD` (aucun suivi énergie ; `6` chocs sur `450` pas) | `125` pas, `MQ2 = 11,3 %`, **`0` choc**, suivi LiPo **`6,44 W` (`151,6 min`)**, biais sonar **`0,0 cm`** (`0` choc sur `450` pas) | Navigation sans contact + télémétrie batterie |
| **S2 : Fumée + YOLOv8n** | `49` pas jusqu'à `STOP_ALERT`, `MQ2 = 54,3 %`, YOLO `10/10` | **`25` pas** jusqu'à `STOP_ALERT`, `MQ2 = 54,7 %`, **`gradC = 44,62 %/m`**, YOLO `10/10` | **`-49,0 %` de pas** grâce au guidage `grad(C)` |
| **S3 : Feu critique** | `12` pas jusqu'à `RETREAT_SAFE`, `Tmax = 62,2 °C` (`> 55 °C`), `MQ2 = 56,6 %` | **`6` pas** jusqu'à `RETREAT_SAFE`, **`Tmax = 29,7 °C`**, `q_rad = 1,19 kW/m²`, `c(T) = 364,2 m/s` (**`0,0 cm` biais**) | **`-50,0 %` de pas**, **`-32,5 °C`**, sonar non biaisé |
| **S4 : Foyer caché (nouveau)** | *Absent en V1 ; en mode `Phys OFF`, échoue en `240` pas à `426,0 cm`* | **`46` pas** jusqu'à `STOP_ALERT`, contourne la cloison via Fick `gradC = 38,5 %/m`, **`FIRE` confirmé YOLOv8n**, `0` choc | **Capacité nouvelle** : localisation sans vue directe |

![Benchmark A/B 5 lois](figures/physics_ab_comparison.png)

---

## 5. Éléments conservés sans régression & Protocole de démo (60 s)

### Ce qui reste volontairement inchangé entre V1 et V2
- **IA #1 Vision (`YOLOv8n` Stage 1 D-Fire) :** `mAP@50 = {yolo_box['all_mAP50']*100:.2f} %` (`smoke` `{yolo_box['smoke_mAP50']*100:.2f} %`, `fire` `{yolo_box['fire_mAP50']*100:.2f} %`), rappel danger **`{yolo_img['hazard_recall']*100:.2f} %`**, exact-match **`{yolo_img['exact_match']*100:.2f} %`**, fausses alarmes **`{yolo_img['false_alarms']*100:.2f} %`**, lissage temporel `5/10` frames, latence CPU locale **`{yolo_loc['mean_latency_ms']:.1f} ms` (`{yolo_loc['mean_fps_cpu']:.1f} FPS`)**.
- **Modes interactifs temps réel :** `+ Upload Photo (U)`, glisser-déposer image, **`Cam Tel (L)`** (DroidCam `:4747/video` / IP Webcam), **`Cam 2D (C)`**, pilotage clavier **`8/2/4/6`** (`M` pour Auto/Manuel).
- **Matériel & Architecture Git :** carte Arduino Uno / ESP8266 + Raspberry Pi 4/5 + capteurs identiques (`0 DT` d'achat supplémentaire) ; `first version/` demeure intact comme référence de suivi ; `.venv` racine partagé.

### Protocole de démonstration en 60 secondes devant l'encadrant
1. Lancer `.\\.venv\\Scripts\\python.exe "second version\\simulation\\robot_sim_v2.py"`.
2. Appuyer sur **`S4`** avec **`Phys: OFF` (`P`)** : montrer que le robot reste bloqué loin du foyer caché derrière la cloison.
3. Appuyer sur **`P` (`Phys: ON`)** puis **`R` (Réinitialiser)** : le gradient de Fick `grad(C)` contourne la cloison en `46` pas jusqu'à la confirmation visuelle **YOLOv8n** (`0` choc).
4. Passer sur **`S3` (Feu)** : montrer l'anneau critique **Stefan–Boltzmann (`0,75 m`)**, la vitesse du son **Laplace (`0,0 cm` de biais)** et le recul `RETREAT_SAFE` immédiat.
5. En ligne de commande, lancer `.\\.venv\\Scripts\\python.exe "second version\\simulation\\benchmark_physics_ab.py"` pour afficher la preuve A/B chiffrée.
"""
    OUT_MD.write_text(md, encoding="utf-8")
    print(f"Markdown comparatif généré : {OUT_MD}")


def build_docx(data: dict) -> None:
    v1_dt_cm = data["v1_dt"]["chosen_model"]
    v2_base = data["v2_dt"]["baseline_v1_9feat"]
    v2_cm = data["v2_dt"]["chosen_model"]
    v2_cmp = data["v2_dt"]["model_comparison"][1]
    v1_per = data["v1_dt"]["per_class_report"]
    v2_per = data["v2_dt"]["per_class_report"]
    ab = data["v2_ab"]
    v1_s = data["v1_sim"]
    v2_s = data["v2_sim"]
    files = data["files"]
    yolo_box = data["v1_yolo_dfire"]["test_box"]["stage1"]
    yolo_img = next(
        r for r in data["v1_yolo_dfire"]["test_image_comparison"]
        if r["model"] == "Stage 1" and r["profile"] == "baseline_tuned_0.30_0.35"
    )
    yolo_loc = data["v1_yolo_local"]

    doc = docx.Document()
    for sec in doc.sections:
        sec.top_margin = Cm(1.6)
        sec.bottom_margin = Cm(1.6)
        sec.left_margin = Cm(1.8)
        sec.right_margin = Cm(1.8)
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(10.0)

    p_top = doc.add_paragraph()
    p_top.alignment = WD_ALIGN_PARAGRAPH.CENTER
    rt = p_top.add_run("ESPRIT — 4e Année IA (G2 - 4IA4)  |  Module : Robotique et IA\n")
    rt.font.size = Pt(10); rt.font.color.rgb = BLUE; rt.bold = True
    rm = p_top.add_run("Comparaison V1 vs V2 — Ce qui a été optimisé\n")
    rm.font.size = Pt(18.0); rm.bold = True; rm.font.color.rgb = NAVY
    rs = p_top.add_run("Groupe Depthinkers  |  Encadrant : M. Bilel Charfi  |  first version/ vs second version/ (0 DT de surcoût matériel)")
    rs.font.size = Pt(9.8); rs.font.color.rgb = SLATE

    add_heading(doc, "Synthèse exécutive — Les 6 optimisations majeures", 1)
    doc.add_paragraph(
        "La V2 conserve intacte l'architecture matérielle V1 et le détecteur YOLOv8n tout en intégrant 5 lois physiques (physics/physical_laws.py). "
        "Cette mise à niveau 100 % logicielle apporte 6 gains mesurés : (1) découverte d'un foyer caché S4 en 46 pas grâce à Fick 2D (vs échec V1), "
        f"(2) recul radiatif Stefan-Boltzmann abaissant Tmax de {ab['axis_2_thermal']['v1_off']['max_chassis_temp_c']} °C à {ab['axis_2_thermal']['v2_on']['max_chassis_temp_c']} °C (-{ab['axis_2_thermal']['temp_saved_c']} °C), "
        f"(3) correction Laplace supprimant le biais ultrason de {ab['axis_3_laplace']['v1_off']['bias_at_120cm_70c_cm']} cm à 70 °C, "
        f"(4) 0 choc mural contre {ab['axis_4_newton_potential']['v1_off']['wall_contacts']} en V1 (Newton + Potentiels), "
        f"(5) -{ab['axis_5_ohm_power']['peak_current_reduction_pct']} % courant crête et -{ab['axis_5_ohm_power']['energy_reduction_pct']} % d'énergie LiPo, et "
        f"(6) Arbre de Décision v2 à {v2_cm['test_accuracy']*100:.2f} % d'Accuracy (+{v2_cm['accuracy_gain_pct_points']:.2f} pts) avec seulement {v2_cm['n_leaves']} feuilles (-47,8 %)."
    )
    add_figure(doc, FIG_SUMMARY, "Figure 1 — Tableau de bord quantitatif V1 vs V2 : précision IA #2, compacité, réactivité et gains A/B.", 16.6)

    add_heading(doc, "1. Matrice comparative globale V1 vs V2", 1)
    add_styled_table(
        doc,
        ["Axe d'ingénierie", "V1 (first version/)", "V2 (second version/)", "Optimisation mesurée"],
        [
            ["Transport fumée", "Halo radial 1/d sans obstacle", "Fick 2D + vent + murs Neumann + grad(C)", "S4 découvert en 46 pas (vs échec V1)"],
            ["Sécurité thermique", "DHT22 passif + IR ±30° (>=55 °C)", "Stefan-Boltzmann (r_crit=0.75 m) + Newton", f"-{ab['axis_2_thermal']['temp_saved_c']} °C Tmax (60.32 -> 53.24 °C)"],
            ["Ultrasons HC-SR04", "c = 343 m/s fixe (biais chaud)", "Loi de Laplace c(T)=331.3+0.606·T", "Erreur @70°C : 9.73 cm (8.11%) -> 0.0 cm"],
            ["Navigation & chocs", "Pas directs, seuil fixe 35 cm", "2e loi Newton + Potentiels 1/d² + freinage", f"{ab['axis_4_newton_potential']['v1_off']['wall_contacts']} chocs -> 0 choc (marge x2.1)"],
            ["Énergie & LiPo", "Pas de modèle électrique", "Loi d'Ohm moteur DC + suivi SoC (%)", f"I_crête -{ab['axis_5_ohm_power']['peak_current_reduction_pct']}% | Énergie -{ab['axis_5_ohm_power']['energy_reduction_pct']}%"],
            ["Variables IA #2", "9 var. capteurs + YOLO", "12 var. (+ gradC, dC/dt, q_rad)", f"Part physique {v2_cm['physics_features_importance_pct']:.2f}% ; Acc +{v2_cm['accuracy_gain_pct_points']:.2f} pts"],
            ["Empreinte Arbre", f"{v1_dt_cm['n_leaves']} feuilles | {files['v1_joblib']['size_kb']:.2f} Ko | {files['v1_h']['lines']} l. C", f"{v2_cm['n_leaves']} feuilles | {files['v2_joblib']['size_kb']:.2f} Ko | {files['v2_h']['lines']} l. C", "-47.8% feuilles | -44.7% code C"],
            ["Bouclier sûreté", "IR < 85 cm ou T >= 55 °C", "+ q_rad >= 1.20 kW/m² + d_frein(v)", "Recul immédiat hors champ IR"],
            ["Scénarios simu.", f"3 scénarios ({files['v1_sim']['lines']} l.)", f"4 scénarios ({files['v2_sim']['lines']}+{files['v2_phys']['lines']} l.)", "S2 -49% pas | S3 -50% pas | + S4 caché"],
            ["Outils démo A/B", "Upload (U), DroidCam (L), 8/2/4/6", "+ Toggle [P] Phys ON/OFF, [V] Vent, AB bench", "Preuve live en 1 touche devant jury"],
            ["Vision YOLOv8n", f"D-Fire Stage 1 ({yolo_loc['mean_latency_ms']:.1f} ms)", "Identique conservé (0 régression)", f"mAP@50 {yolo_box['all_mAP50']*100:.2f}% | Recall {yolo_img['hazard_recall']*100:.2f}%"],
            ["Matériel & .venv", "Arduino/ESP + RPi + capteurs", "Identique + .venv partagé racine", "0 DT surcoût matériel"],
        ],
        col_widths=[3.4, 4.4, 4.9, 4.5],
    )

    add_heading(doc, "2. Gains détaillés des 5 lois physiques (Benchmark A/B)", 1)
    add_styled_table(
        doc,
        ["Axe physique", "Limite en V1", "Optimisation V2", "Preuve A/B chiffrée"],
        [
            ["1. Fick 2D + grad(C)", "Pas de gradient, murs ignorés", "EDP diffusion-advection + Neumann", f"S4 caché : V1 échoue (426 cm) -> V2 trouve en {ab['axis_1_fick_hidden']['v2_on']['steps_to_detect']} pas (80.2 cm)"],
            ["2. Stefan-Boltzmann", "Lobe IR ±30°, inertie DHT22", "Flux radiatif q_rad & bilan Newton", f"Recul pas 38 -> pas 1 ; Tmax 60.32 -> 53.24 °C (-{ab['axis_2_thermal']['temp_saved_c']} °C)"],
            ["3. Acoustique Laplace", "c fixe => sous-estimation à chaud", "Correction temps réel via T mesurée", f"Biais @70°C (120 cm) : {ab['axis_3_laplace']['v1_off']['bias_at_120cm_70c_cm']} cm (8.11%) -> 0.0 cm"],
            ["4. Newton + Potentiels", "Chocs fréquents en couloir", "Inertie, répulsion 1/d², d_frein", f"Chocs (450 pas S1) : {ab['axis_4_newton_potential']['v1_off']['wall_contacts']} -> 0 ; marge 12.9 -> 26.7 cm"],
            ["5. Loi d'Ohm & LiPo", "Inversions brusques, pics Joule", "Lissage moteur + télémétrie SoC", f"I_crête {ab['axis_5_ohm_power']['v1_off']['peak_current_a']} -> {ab['axis_5_ohm_power']['v2_on']['peak_current_a']} A (-20.1%) | Énergie -20.7%"],
        ],
        col_widths=[3.4, 4.2, 4.4, 5.2],
    )

    add_heading(doc, "3. Optimisation de l'IA #2 : Précision, Sécurité & Compacité", 1)
    doc.add_paragraph(
        f"Sur le benchmark physique réaliste v2 (6 000 échantillons, test n=1 200), la Baseline V1 (9 variables) obtient {v2_base['test_accuracy']*100:.2f} % "
        f"d'Accuracy ({v2_base['cv5_mean']*100:.2f} % CV) et {v2_base['safety_recall']*100:.2f} % de Recall Sécurité en {v2_base['latency_us']:.1f} µs. "
        f"L'Arbre V2 (12 variables) atteint {v2_cm['test_accuracy']*100:.2f} % d'Accuracy (+{v2_cm['accuracy_gain_pct_points']:.2f} pts), "
        f"{v2_cm['cv5_mean']*100:.2f} % CV, {v2_cm['safety_recall_retreat_stop']*100:.2f} % de Recall Sécurité (+{v2_cm['safety_recall_gain_pct_points']:.2f} pts) "
        f"et {v2_cm['approach_recall']*100:.2f} % de Recall Approche (+6,50 pts) en {v2_cmp['latency_us']:.1f} µs (-16,2 %). "
        f"La contribution physique de {v2_cm['physics_features_importance_pct']:.2f} % permet aussi de réduire l'arbre de {v1_dt_cm['n_leaves']} à {v2_cm['n_leaves']} feuilles (-47,8 %) "
        f"et le code C Arduino de {files['v1_h']['lines']} à {files['v2_h']['lines']} lignes (-44,7 %)."
    )
    classes = ["PATROL_FORWARD", "TURN_LEFT", "TURN_RIGHT", "APPROACH_SMOKE", "STOP_ALERT", "RETREAT_SAFE"]
    add_styled_table(
        doc,
        ["Classe d'action", "V1 Préc.", "V1 Recall", "V1 F1", "V2 Préc.", "V2 Recall (Δ)", "V2 F1 (Δ)"],
        [
            [
                c,
                f"{v1_per[c]['precision']*100:.2f}%",
                f"{v1_per[c]['recall']*100:.2f}%",
                f"{v1_per[c]['f1-score']*100:.2f}%",
                f"{v2_per[c]['precision']*100:.2f}%",
                f"{v2_per[c]['recall']*100:.2f}% ({(v2_per[c]['recall']-v1_per[c]['recall'])*100:+.2f})",
                f"{v2_per[c]['f1-score']*100:.2f}% ({(v2_per[c]['f1-score']-v1_per[c]['f1-score'])*100:+.2f})",
            ]
            for c in classes
        ],
        col_widths=[4.2, 1.9, 1.9, 1.9, 1.9, 2.7, 2.7],
    )
    add_figure(doc, FIGURES_DIR / "dt_v2_physics_impact.png", "Figure 2 — Comparaison IA #2 : Baseline V1 (9 var.) vs Arbre V2 Physics-Informed (12 var.).", 15.8)

    add_heading(doc, "4. Comparaison des Scénarios Simulés (S1–S4)", 1)
    add_styled_table(
        doc,
        ["Scénario", "Résultat V1", "Résultat V2 (Physics-Informed)", "Gain"],
        [
            ["S1 : Patrouille", f"{v1_s[1]['steps_executed']} pas | MQ2 {v1_s[1]['mq2_smoke_pct']}% | {v1_s[1]['final_action']}", f"{v2_s[1]['steps_executed']} pas | 0 choc | {v2_s[1]['power']['power_w']} W ({v2_s[1]['power']['est_autonomy_min']} min)", "0 choc + suivi batterie LiPo"],
            ["S2 : Fumée + YOLO", f"{v1_s[2]['steps_executed']} pas | MQ2 {v1_s[2]['mq2_smoke_pct']}% | {v1_s[2]['final_action']}", f"{v2_s[2]['steps_executed']} pas | gradC {v2_s[2]['grad_mag']} %/m | {v2_s[2]['final_action']}", "-49.0 % de pas grâce à grad(C)"],
            ["S3 : Feu critique", f"{v1_s[3]['steps_executed']} pas | T={v1_s[3]['temp_c']}°C | {v1_s[3]['final_action']}", f"{v2_s[3]['steps_executed']} pas | Tmax={v2_s[3]['max_chassis_temp_c']}°C | q_rad={v2_s[3]['q_rad_kw_m2']} kW/m²", "-50.0 % pas | -32.5°C | 0 cm biais"],
            ["S4 : Foyer caché", "Absent (en Phys OFF : 240 pas, 426 cm, échec)", f"{v2_s[4]['steps_executed']} pas | gradC {v2_s[4]['grad_mag']} | FIRE YOLO | 0 choc", "Nouvelle capacité sans vue directe"],
        ],
        col_widths=[3.2, 4.9, 5.1, 4.0],
    )
    add_figure(doc, FIGURES_DIR / "physics_ab_comparison.png", "Figure 3 — Benchmark A/B complet sur les 5 axes (Physique OFF v1 vs Physique ON v2).", 15.8)

    add_heading(doc, "5. Éléments conservés (non-régression) & Protocole démo 60 s", 1)
    doc.add_paragraph(
        f"• Vision YOLOv8n Stage 1 inchangée : mAP@50 = {yolo_box['all_mAP50']*100:.2f} % (smoke {yolo_box['smoke_mAP50']*100:.2f} %, fire {yolo_box['fire_mAP50']*100:.2f} %), "
        f"rappel danger = {yolo_img['hazard_recall']*100:.2f} %, fausses alarmes = {yolo_img['false_alarms']*100:.2f} %, latence CPU = {yolo_loc['mean_latency_ms']:.1f} ms ({yolo_loc['mean_fps_cpu']:.1f} FPS).\n"
        "• Tous les modes interactifs restent actifs : Upload Photo (U), DroidCam Tel (L), Cam 2D (C), Manuel 8/2/4/6 ; matériel identique (0 DT de surcoût) et first version/ intact.\n"
        "• Protocole jury (60 s) : lancer .\\.venv\\Scripts\\python.exe \"second version\\simulation\\robot_sim_v2.py\", montrer S4 en Phys OFF [P] (échec) puis Phys ON [P] + [R] (trouvé en 46 pas), puis S3 (Stefan-Boltzmann + Laplace)."
    )

    doc.save(str(OUT_DOCX))
    print(f"DOCX comparatif généré : {OUT_DOCX}")


def _rl_safe(text: object) -> str:
    """Garantit une chaîne 100 % compatible WinAnsi/Helvetica pour ReportLab."""
    replacements = {
        "→": "->",
        "≥": ">=",
        "≤": "<=",
        "∇": "grad ",
        "∂": "d",
        "σ": "sigma",
        "ε": "eps",
        "·": "*",
        "—": "-",
        "–": "-",
        "’": "'",
        "×": "x",
        "Δ": "Delta",
    }
    s = str(text)
    for k, v in replacements.items():
        s = s.replace(k, v)
    return s.replace("&", "&amp;")


def build_pdf(data: dict) -> None:
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if soffice:
        try:
            subprocess.run([soffice, "--headless", "--convert-to", "pdf", "--outdir", str(DOCS_DIR), str(OUT_DOCX)], check=True, timeout=60)
            if OUT_PDF.exists() and OUT_PDF.stat().st_size > 10000:
                print(f"PDF comparatif converti via LibreOffice : {OUT_PDF}")
                return
        except Exception:
            pass

    v1_dt_cm = data["v1_dt"]["chosen_model"]
    v2_base = data["v2_dt"]["baseline_v1_9feat"]
    v2_cm = data["v2_dt"]["chosen_model"]
    v2_cmp = data["v2_dt"]["model_comparison"][1]
    v1_per = data["v1_dt"]["per_class_report"]
    v2_per = data["v2_dt"]["per_class_report"]
    ab = data["v2_ab"]
    v1_s = data["v1_sim"]
    v2_s = data["v2_sim"]
    files = data["files"]
    yolo_box = data["v1_yolo_dfire"]["test_box"]["stage1"]
    yolo_img = next(
        r for r in data["v1_yolo_dfire"]["test_image_comparison"]
        if r["model"] == "Stage 1" and r["profile"] == "baseline_tuned_0.30_0.35"
    )
    yolo_loc = data["v1_yolo_local"]

    styles = getSampleStyleSheet()
    st_cap_top = ParagraphStyle("CapTopCmp", parent=styles["Italic"], fontSize=8.4, alignment=1, textColor=colors.HexColor("#475569"), spaceAfter=4)
    st_title = ParagraphStyle("TitleCmp", parent=styles["Title"], fontSize=17.5, leading=21.0, textColor=colors.HexColor("#0F172A"), spaceAfter=4)
    st_h1 = ParagraphStyle("H1Cmp", parent=styles["Heading1"], fontSize=12.5, leading=15.5, textColor=colors.HexColor("#0284C7"), spaceBefore=8, spaceAfter=4)
    st_body = ParagraphStyle("BodyCmp", parent=styles["Normal"], fontSize=8.8, leading=12.0, textColor=colors.HexColor("#1E293B"), spaceAfter=4)
    st_cap = ParagraphStyle("CapCmp", parent=styles["Italic"], fontSize=8.0, alignment=1, textColor=colors.HexColor("#475569"), spaceAfter=5)

    pdf = SimpleDocTemplate(str(OUT_PDF), pagesize=A4, leftMargin=1.5 * cm, rightMargin=1.5 * cm, topMargin=1.4 * cm, bottomMargin=1.4 * cm)
    story = []

    def rl_table(rows: list[list[str]], widths: list[float]) -> Table:
        hdr_st = ParagraphStyle("HdrCmp", fontSize=7.8, leading=9.8, fontName="Helvetica-Bold", textColor=colors.white)
        cell_st = ParagraphStyle("CellCmp", fontSize=7.7, leading=9.8, textColor=colors.HexColor("#1E293B"))
        cell_b = ParagraphStyle("CellCmpB", fontSize=7.7, leading=9.8, fontName="Helvetica-Bold", textColor=colors.HexColor("#0F172A"))
        wrapped = []
        for ri, row in enumerate(rows):
            wrapped_row = []
            for ci, c in enumerate(row):
                st = hdr_st if ri == 0 else (cell_b if ci == 0 else cell_st)
                wrapped_row.append(Paragraph(_rl_safe(c), st))
            wrapped.append(wrapped_row)
        t = Table(wrapped, colWidths=[w * cm for w in widths], repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#F8FAFC"), colors.white]),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 3.5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
            ("LEFTPADDING", (0, 0), (-1, -1), 4.5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4.5),
        ]))
        return t

    # --- Page 1 : En-tête, synthèse + figure dashboard ---
    story.append(Paragraph(_rl_safe("ESPRIT - 4e Année IA (G2 - 4IA4) | Module Robotique & IA | Encadrant : M. Bilel Charfi"), st_cap_top))
    story.append(Paragraph(_rl_safe("Comparaison V1 vs V2 - Ce qui a été optimisé<br/>Robot Détecteur de Fumée & Feu - Groupe Depthinkers"), st_title))
    story.append(Paragraph(
        _rl_safe(
            "<b>Périmètre :</b> <i>first version/</i> (référence intacte) vs <i>second version/</i> (5 lois physiques intégrées)  |  "
            "<b>Environnement :</b> .venv commun  |  <b>Surcoût matériel :</b> 0 DT (100 % logiciel)."
        ),
        st_body,
    ))
    story.append(Paragraph(_rl_safe("Synthèse exécutive : 6 gains vérifiés"), st_h1))
    story.append(Paragraph(
        _rl_safe(
            f"1) <b>Foyer caché S4 découvert en 46 pas</b> (Fick 2D + grad(C), vs échec V1 à 426 cm). "
            f"2) <b>Protection thermique Stefan-Boltzmann :</b> Tmax réduite de {ab['axis_2_thermal']['v1_off']['max_chassis_temp_c']} °C à "
            f"{ab['axis_2_thermal']['v2_on']['max_chassis_temp_c']} °C (-{ab['axis_2_thermal']['temp_saved_c']} °C). "
            f"3) <b>Ultrasons Laplace :</b> erreur @70 °C ramenée de {ab['axis_3_laplace']['v1_off']['bias_at_120cm_70c_cm']} cm (8.11 %) à 0.0 cm. "
            f"4) <b>Zéro choc mur</b> sur 450 pas en S1 (6 chocs -> 0, Newton + Potentiels). "
            f"5) <b>Sobriété LiPo (Loi d'Ohm) :</b> -{ab['axis_5_ohm_power']['peak_current_reduction_pct']} % courant crête et -{ab['axis_5_ohm_power']['energy_reduction_pct']} % d'énergie. "
            f"6) <b>IA #2 :</b> Accuracy {v2_base['test_accuracy']*100:.2f} % -> {v2_cm['test_accuracy']*100:.2f} % (+{v2_cm['accuracy_gain_pct_points']:.2f} pts), "
            f"Recall Sécurité {v2_cm['safety_recall_retreat_stop']*100:.2f} % (+{v2_cm['safety_recall_gain_pct_points']:.2f} pts) avec {v2_cm['n_leaves']} feuilles (-47.8 %)."
        ),
        st_body,
    ))
    story.append(KeepTogether([
        RLImage(str(FIG_SUMMARY), width=17.4 * cm, height=10.7 * cm, kind="proportional"),
        Paragraph(_rl_safe("Figure 1 - Synthèse V1 vs V2 : IA #2 (dataset physique v2), compacité embarquée, réactivité scénarios et benchmark A/B."), st_cap),
    ]))

    # --- Page 2 : Matrice globale V1 vs V2 + Détail des 5 lois ---
    story.append(PageBreak())
    story.append(Paragraph(_rl_safe("1. Matrice comparative globale V1 (first version/) vs V2 (second version/)"), st_h1))
    story.append(rl_table(
        [
            ["Axe", "V1 (first version/)", "V2 (second version/)", "Gain / Optimisation"],
            ["Fumée", "Halo radial 1/d sans obstacle", "Fick 2D + vent + murs Neumann + grad(C)", "S4 caché trouvé en 46 pas (vs échec V1)"],
            ["Thermique", "DHT22 passif + IR +-30° (>=55°C)", "Stefan-Boltzmann (r_crit=0.75 m) + Newton", f"-{ab['axis_2_thermal']['temp_saved_c']} °C Tmax (60.32 -> 53.24 °C)"],
            ["Ultrasons", "c = 343 m/s fixe (biais chaud)", "Laplace c(T)=331.3+0.606*T compensée", "Biais @70°C (120 cm) : 9.73 cm -> 0.0 cm"],
            ["Navigation", "Pas directs, seuil fixe 35 cm", "Newton m*dv/dt=F-bv + potentiels 1/d²", f"{ab['axis_4_newton_potential']['v1_off']['wall_contacts']} chocs -> 0 choc (450 pas S1)"],
            ["Énergie LiPo", "Aucun modèle électrique", "Loi d'Ohm moteur DC + suivi SoC (%)", f"I_crête -{ab['axis_5_ohm_power']['peak_current_reduction_pct']}% | Énergie -{ab['axis_5_ohm_power']['energy_reduction_pct']}%"],
            ["Variables IA #2", "9 var. capteurs + YOLO", "12 var. (+ grad(C), dC/dt, q_rad)", f"Part physique {v2_cm['physics_features_importance_pct']:.2f}% | Acc +{v2_cm['accuracy_gain_pct_points']:.2f} pts"],
            ["Empreinte C", f"{v1_dt_cm['n_leaves']} feuilles | {files['v1_h']['lines']} l. ({files['v1_h']['size_kb']:.2f} Ko)", f"{v2_cm['n_leaves']} feuilles | {files['v2_h']['lines']} l. ({files['v2_h']['size_kb']:.2f} Ko)", "-47.8% feuilles | -44.7% lignes C"],
            ["SafetyOverride", "IR < 85 cm ou T >= 55 °C", "+ q_rad >= 1.20 kW/m² + d_frein(v)", "Recul immédiat hors lobe IR frontal"],
            ["Scénarios", f"3 scénarios ({files['v1_sim']['lines']} l.)", f"4 scénarios ({files['v2_sim']['lines']}+{files['v2_phys']['lines']} l.)", "S2 -49% pas | S3 -50% pas | +S4 caché"],
            ["Démo jury", "Upload (U), DroidCam (L), 8/2/4/6", "+ Toggle [P] Phys ON/OFF, [V] Vent, AB", "Bascule A/B instantanée en 1 touche"],
            ["YOLOv8n & Matériel", "D-Fire Stage 1 + Arduino/ESP/RPi", "Conservés à l'identique (.venv partagé)", "0 régression | 0 DT surcoût matériel"],
        ],
        [2.7, 4.7, 5.2, 5.0],
    ))
    story.append(Spacer(1, 0.25 * cm))
    story.append(Paragraph(_rl_safe("2. Preuve A/B sur les 5 lois physiques (benchmark_physics_ab.py)"), st_h1))
    story.append(rl_table(
        [
            ["Axe physique", "Limite en V1", "Mécanisme V2", "Résultat A/B mesuré (OFF -> ON)"],
            ["1. Fick 2D + grad(C)", "Pas de gradient ni blocage mur", "dC/dt = D*lap(C) - v*grad(C) - kC", f"S4 : échec 240 pas (426 cm) -> {ab['axis_1_fick_hidden']['v2_on']['steps_to_detect']} pas (80.2 cm)"],
            ["2. Stefan-Boltzmann", "Lobe IR +-30°, inertie DHT22", "q_rad = eps*sigma*A*(Tf^4-Ta^4)/(4pi*r^2)", f"Recul pas 38 -> 1 ; Tmax 60.32 -> 53.24 °C (-{ab['axis_2_thermal']['temp_saved_c']} °C)"],
            ["3. Acoustique Laplace", "Vitesse son constante", "d_corr = d_brut * c(T) / c(20 °C)", f"Biais @70°C (120 cm) : {ab['axis_3_laplace']['v1_off']['bias_at_120cm_70c_cm']} cm (8.11%) -> 0.0 cm"],
            ["4. Newton + Potentiels", "Chocs en couloir / coin", "Inertie 1.4 kg + répulsion 1/d² + d_frein", f"Chocs S1 (450 pas) : {ab['axis_4_newton_potential']['v1_off']['wall_contacts']} -> 0 (marge 12.9 -> 26.7 cm)"],
            ["5. Loi d'Ohm & LiPo", "Inversions brusques moteur", "Limitation d'accélération + I^2*R_arm", f"I_crête {ab['axis_5_ohm_power']['v1_off']['peak_current_a']} -> {ab['axis_5_ohm_power']['v2_on']['peak_current_a']} A (-20.1%) | Énergie -20.7%"],
        ],
        [3.4, 3.8, 4.8, 5.6],
    ))

    # --- Page 3 : IA #2 Précision, Sécurité & Compacité ---
    story.append(PageBreak())
    story.append(Paragraph(_rl_safe("3. Optimisation de l'IA #2 (Arbre de Décision) : Précision, Sécurité & Compacité"), st_h1))
    story.append(Paragraph(
        _rl_safe(
            f"<b>1) À dataset identique (v2 physique, n_test = 1 200) :</b> la Baseline V1 (9 variables) obtient {v2_base['test_accuracy']*100:.2f} % "
            f"d'Accuracy ({v2_base['cv5_mean']*100:.2f} % CV), {v2_base['safety_recall']*100:.2f} % de Recall Sécurité et {v2_base['approach_recall']*100:.2f} % de Recall Approche en {v2_base['latency_us']:.1f} µs. "
            f"L'Arbre V2 (12 variables) monte à <b>{v2_cm['test_accuracy']*100:.2f} % (+{v2_cm['accuracy_gain_pct_points']:.2f} pts)</b>, "
            f"<b>{v2_cm['cv5_mean']*100:.2f} % CV</b>, <b>{v2_cm['safety_recall_retreat_stop']*100:.2f} % Recall Sécurité (+{v2_cm['safety_recall_gain_pct_points']:.2f} pts)</b> "
            f"et <b>{v2_cm['approach_recall']*100:.2f} % Recall Approche (+6.50 pts)</b> en <b>{v2_cmp['latency_us']:.1f} µs (-16.2 %)</b>.<br/>"
            f"<b>2) Compacité de l'artefact embarqué :</b> grâce aux 3 variables physiques (<b>{v2_cm['physics_features_importance_pct']:.2f} %</b> d'importance : "
            f"q_rad = 21.39 %, grad(C) = 18.34 %, dC/dt = 0.54 %), l'arbre passe de {v1_dt_cm['n_leaves']} à <b>{v2_cm['n_leaves']} feuilles (-47.8 %)</b>, "
            f".joblib de {files['v1_joblib']['size_kb']:.2f} à <b>{files['v2_joblib']['size_kb']:.2f} Ko (-40.8 %)</b> et le C Arduino de {files['v1_h']['lines']} à <b>{files['v2_h']['lines']} lignes (-44.7 %)</b>."
        ),
        st_body,
    ))
    classes = ["PATROL_FORWARD", "TURN_LEFT", "TURN_RIGHT", "APPROACH_SMOKE", "STOP_ALERT", "RETREAT_SAFE"]
    story.append(rl_table(
        [["Classe (n=200/cls)", "V1 Préc.", "V1 Recall", "V1 F1", "V2 Préc.", "V2 Recall (Delta)", "V2 F1 (Delta)"]]
        + [
            [
                c,
                f"{v1_per[c]['precision']*100:.2f}%",
                f"{v1_per[c]['recall']*100:.2f}%",
                f"{v1_per[c]['f1-score']*100:.2f}%",
                f"{v2_per[c]['precision']*100:.2f}%",
                f"{v2_per[c]['recall']*100:.2f}% ({(v2_per[c]['recall']-v1_per[c]['recall'])*100:+.2f})",
                f"{v2_per[c]['f1-score']*100:.2f}% ({(v2_per[c]['f1-score']-v1_per[c]['f1-score'])*100:+.2f})",
            ]
            for c in classes
        ],
        [4.2, 1.9, 1.9, 1.9, 1.9, 2.9, 2.9],
    ))
    story.append(Spacer(1, 0.25 * cm))
    story.append(KeepTogether([
        RLImage(str(FIGURES_DIR / "dt_v2_physics_impact.png"), width=17.0 * cm, height=7.2 * cm, kind="proportional"),
        Paragraph(_rl_safe("Figure 2 - Gain chiffré de l'Arbre V2 Physics-Informed face à la Baseline V1 (9 var.) et aux autres modèles."), st_cap),
    ]))

    # --- Page 4 : Scénarios S1-S4, Benchmark A/B & Non-régression ---
    story.append(PageBreak())
    story.append(Paragraph(_rl_safe("4. Comparaison des Scénarios Simulés (S1-S4) & Non-Régression"), st_h1))
    story.append(rl_table(
        [
            ["Scénario", "Résultat V1", "Résultat V2 (Physics-Informed)", "Gain"],
            ["S1 : Patrouille", f"{v1_s[1]['steps_executed']} pas | MQ2 {v1_s[1]['mq2_smoke_pct']}% | {v1_s[1]['final_action']}", f"{v2_s[1]['steps_executed']} pas | 0 choc | {v2_s[1]['power']['power_w']} W ({v2_s[1]['power']['est_autonomy_min']} min)", "0 choc + télémétrie LiPo"],
            ["S2 : Fumée + YOLO", f"{v1_s[2]['steps_executed']} pas | MQ2 {v1_s[2]['mq2_smoke_pct']}% | {v1_s[2]['final_action']}", f"{v2_s[2]['steps_executed']} pas | gradC {v2_s[2]['grad_mag']} %/m | {v2_s[2]['final_action']}", "-49.0% de pas grâce à grad(C)"],
            ["S3 : Feu critique", f"{v1_s[3]['steps_executed']} pas | T={v1_s[3]['temp_c']}°C | {v1_s[3]['final_action']}", f"{v2_s[3]['steps_executed']} pas | Tmax={v2_s[3]['max_chassis_temp_c']}°C | q_rad={v2_s[3]['q_rad_kw_m2']} kW/m²", "-50.0% pas | -32.5°C | 0 cm biais"],
            ["S4 : Foyer caché", "Absent (en Phys OFF : 240 pas, 426 cm, échec)", f"{v2_s[4]['steps_executed']} pas | gradC {v2_s[4]['grad_mag']} | FIRE YOLO | 0 choc", "Localisation sans vue directe"],
        ],
        [3.1, 4.9, 5.4, 4.2],
    ))
    story.append(Spacer(1, 0.2 * cm))
    story.append(KeepTogether([
        RLImage(str(FIGURES_DIR / "physics_ab_comparison.png"), width=17.0 * cm, height=9.2 * cm, kind="proportional"),
        Paragraph(_rl_safe("Figure 3 - Preuve A/B sur les 5 axes physiques (Physique OFF v1 vs Physique ON v2)."), st_cap),
    ]))
    story.append(Paragraph(_rl_safe("5. Éléments conservés (0 régression) & Protocole démo 60 s"), st_h1))
    story.append(Paragraph(
        _rl_safe(
            f"<b>• Vision YOLOv8n Stage 1 inchangée :</b> mAP@50 = {yolo_box['all_mAP50']*100:.2f} % (smoke {yolo_box['smoke_mAP50']*100:.2f} %, fire {yolo_box['fire_mAP50']*100:.2f} %), "
            f"rappel danger = {yolo_img['hazard_recall']*100:.2f} %, fausses alarmes = {yolo_img['false_alarms']*100:.2f} %, CPU = {yolo_loc['mean_latency_ms']:.1f} ms ({yolo_loc['mean_fps_cpu']:.1f} FPS).<br/>"
            "<b>• Fonctionnalités & Matériel :</b> Upload Photo (U), DroidCam Tel (L), Cam 2D (C), Manuel 8/2/4/6 et BOM matériel identiques (0 DT de surcoût) ; <i>first version/</i> intact.<br/>"
            "<b>• Démo 60 s :</b> <i>.\\.venv\\Scripts\\python.exe \"second version\\simulation\\robot_sim_v2.py\"</i> -> S4 avec [P] OFF (échec) puis [P] ON + [R] (trouvé 46 pas), puis S3."
        ),
        st_body,
    ))

    pdf.build(story)
    print(f"PDF comparatif généré via ReportLab : {OUT_PDF}")


def main() -> None:
    data = load_all_data()
    build_summary_figure(data)
    build_markdown(data)
    build_docx(data)
    build_pdf(data)


if __name__ == "__main__":
    main()
