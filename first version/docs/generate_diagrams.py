"""Génération des schémas blocs d'architecture (Matérielle & Logicielle/IA).

Produit deux schémas haute résolution (200 DPI) dans `docs/figures/` :
- `architecture_materielle.png`
- `architecture_logicielle_ia.png`
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

ROOT = Path(__file__).resolve().parents[1]
FIGURES_DIR = ROOT / "docs" / "figures"


def draw_box(
    ax,
    x: float,
    y: float,
    w: float,
    h: float,
    title: str,
    subtitle: str,
    face: str,
    edge: str,
    title_color: str = "#0F172A",
    sub_color: str = "#334155",
) -> tuple[float, float, float, float]:
    """Dessine un bloc arrondi propre avec titre et sous-texte centrés."""
    patch = FancyBboxPatch(
        (x, y),
        w,
        h,
        boxstyle="round,pad=0.012,rounding_size=0.02",
        facecolor=face,
        edgecolor=edge,
        linewidth=2.0,
    )
    ax.add_patch(patch)
    cx = x + w / 2.0
    if subtitle:
        ax.text(cx, y + h * 0.67, title, ha="center", va="center", fontsize=10.5, fontweight="bold", color=title_color)
        ax.text(cx, y + h * 0.30, subtitle, ha="center", va="center", fontsize=8.4, color=sub_color, linespacing=1.28)
    else:
        ax.text(cx, y + h * 0.5, title, ha="center", va="center", fontsize=10.5, fontweight="bold", color=title_color)
    return (x, y, w, h)


def draw_arrow(
    ax,
    start: tuple[float, float],
    end: tuple[float, float],
    label: str = "",
    color: str = "#334155",
    rad: float = 0.0,
    lx_off: float = 0.0,
    ly_off: float = 0.02,
    lw: float = 1.9,
) -> None:
    """Trace une flèche nette et sa légende éventuelle."""
    arrow = FancyArrowPatch(
        start,
        end,
        arrowstyle="-|>,head_length=7,head_width=4.5",
        connectionstyle=f"arc3,rad={rad}",
        color=color,
        linewidth=lw,
    )
    ax.add_patch(arrow)
    if label:
        mx = 0.5 * (start[0] + end[0]) + lx_off
        my = 0.5 * (start[1] + end[1]) + ly_off
        ax.text(
            mx,
            my,
            label,
            ha="center",
            va="center",
            fontsize=8.0,
            fontweight="bold",
            color=color,
            bbox=dict(boxstyle="round,pad=0.18", facecolor="#FFFFFF", edgecolor="none", alpha=0.88),
        )


def build_hardware_diagram(out_path: Path) -> None:
    """Schéma bloc matériel complet du robot Depthinkers."""
    fig, ax = plt.subplots(figsize=(14.5, 8.5), dpi=200)
    fig.patch.set_facecolor("#F8FAFC")
    ax.set_facecolor("#F8FAFC")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    ax.text(
        0.5,
        0.955,
        "Architecture Matérielle — Robot Mobile Détecteur de Fumée & Feu (Depthinkers)",
        ha="center",
        va="center",
        fontsize=15,
        fontweight="bold",
        color="#0F172A",
    )
    ax.text(
        0.5,
        0.920,
        "Séparation Calcul IA (Raspberry Pi) / Acquisition Temps Réel (Arduino / ESP8266) / Puissance Moteurs",
        ha="center",
        va="center",
        fontsize=10.5,
        color="#475569",
    )

    # Bandeau Alimentation séparée (haut)
    draw_box(
        ax, 0.05, 0.78, 0.40, 0.10,
        "Alimentation Logique (5 V / 3 A)",
        "Powerbank USB-C régulé (Raspberry Pi + Caméra + Capteurs)\nIsolée des pics de courant des moteurs",
        face="#FEF3C7", edge="#D97706"
    )
    draw_box(
        ax, 0.55, 0.78, 0.40, 0.10,
        "Alimentation Puissance (7.4 V – 11.1 V)",
        "Batterie LiPo 2S/3S + Interrupteur d'arrêt d'urgence\nAlimente le pont en H L298N et les moteurs DC",
        face="#FFEDD5", edge="#EA580C"
    )

    # Colonne Gauche : Capteurs
    draw_box(
        ax, 0.04, 0.56, 0.24, 0.14,
        "Caméra Embarquée",
        "Pi Camera CSI ou Webcam USB\nFlux 640×480 @ 15–30 FPS",
        face="#E0F2FE", edge="#0284C7"
    )
    draw_box(
        ax, 0.04, 0.39, 0.24, 0.13,
        "Capteur Fumée / Gaz MQ-2",
        "Analogique A0 (0..1023, seuil 550)\n+ Comparateur numérique DO (D1)",
        face="#E0F2FE", edge="#0284C7"
    )
    draw_box(
        ax, 0.04, 0.23, 0.24, 0.13,
        "Capteur Flamme IR + DHT22",
        "Flamme IR (D2 actif LOW, 760–1100 nm)\n+ Température ambiante DHT22 (°C)",
        face="#E0F2FE", edge="#0284C7"
    )
    draw_box(
        ax, 0.04, 0.07, 0.24, 0.13,
        "3× Ultrasons HC-SR04",
        "Avant, Gauche (-42°), Droite (+42°)\nMesure obstacles 2 cm – 300 cm",
        face="#E0F2FE", edge="#0284C7"
    )

    # Colonne Centre : Cartes de calcul & acquisition
    draw_box(
        ax, 0.36, 0.49, 0.28, 0.21,
        "Raspberry Pi 4 / 5 (Cerveau IA)",
        "• Inférence Vision YOLOv8n (NCNN / ONNX)\n• Lissage temporel (5/10 frames)\n• Arbre de Décision (mouvement)\n• Journalisation & passerelle alertes",
        face="#DBEAFE", edge="#1D4ED8", title_color="#1E3A8A"
    )
    draw_box(
        ax, 0.36, 0.12, 0.28, 0.25,
        "Arduino Uno / ESP8266 NodeMCU",
        "• Acquisition temps réel MQ-2, IR, DHT22, HC-SR04\n• Filtrage & mémorisation flamme (3.5 s)\n• Endpoint Wi-Fi AP : 192.168.4.1/data (JSON)\n• Commande directe PWM moteurs & alarme",
        face="#DCFCE7", edge="#15803D", title_color="#14532D"
    )

    # Colonne Droite : Actionneurs & Terminaux (décalée légèrement à gauche pour laisser un couloir alim à droite)
    draw_box(
        ax, 0.70, 0.56, 0.23, 0.15,
        "Terminal Opérateur (Wi-Fi)",
        "Smartphone (APK ESP8266-FireGuard)\nou PC Portable (Tableau de bord)\nAlertes temps réel & télémétrie",
        face="#F3E8FF", edge="#7E22CE"
    )
    draw_box(
        ax, 0.70, 0.34, 0.23, 0.15,
        "Alarme Locale Embarquée",
        "Buzzer piézo (GPIO / D6)\nLED Rouge (Alerte) & LED Verte (OK)\nSignal sonore immédiat hors réseau",
        face="#FEE2E2", edge="#DC2626"
    )
    draw_box(
        ax, 0.70, 0.10, 0.23, 0.18,
        "Motorisation Différentielle",
        "Driver double pont en H L298N\n2 ou 4 Moteurs DC réductés\nAvance / Rotation G-D / Arrêt / Recul",
        face="#F1F5F9", edge="#334155"
    )

    # Flèches Alimentation (couloir extérieur droit sans croiser aucun bloc)
    draw_arrow(ax, (0.25, 0.78), (0.44, 0.70), "5V régulé", color="#B45309", ly_off=0.015)
    ax.plot([0.92, 0.965, 0.965], [0.78, 0.78, 0.19], color="#C2410C", linewidth=2.0)
    draw_arrow(ax, (0.965, 0.19), (0.93, 0.19), "", color="#C2410C", lw=2.0)
    ax.text(
        0.965,
        0.48,
        "7.4–11.1V\nPuissance",
        ha="center",
        va="center",
        fontsize=8.0,
        fontweight="bold",
        color="#C2410C",
        bbox=dict(boxstyle="round,pad=0.2", facecolor="#FFFFFF", edgecolor="#FDBA74"),
    )

    # Flèches Capteurs -> Cartes
    draw_arrow(ax, (0.28, 0.63), (0.36, 0.61), "CSI / USB", color="#0369A1", ly_off=0.025)
    draw_arrow(ax, (0.28, 0.45), (0.36, 0.30), "A0 + D1", color="#0369A1", ly_off=0.02)
    draw_arrow(ax, (0.28, 0.29), (0.36, 0.25), "D2 + Data", color="#0369A1", ly_off=0.02)
    draw_arrow(ax, (0.28, 0.14), (0.36, 0.17), "Trig / Echo", color="#0369A1", ly_off=-0.025)

    # Liaison RPi <-> Arduino/ESP
    draw_arrow(ax, (0.46, 0.37), (0.46, 0.49), "Mesures JSON\n(UART / Wi-Fi)", color="#15803D", lx_off=-0.065, ly_off=0.0)
    draw_arrow(ax, (0.54, 0.49), (0.54, 0.37), "Action décidée\n(115200 bauds)", color="#1D4ED8", lx_off=0.065, ly_off=0.0)

    # Flèches vers Actionneurs & Terminaux
    draw_arrow(ax, (0.64, 0.63), (0.70, 0.63), "Alertes", color="#7E22CE", ly_off=0.025)
    draw_arrow(ax, (0.64, 0.33), (0.70, 0.59), "HTTP /data", color="#7E22CE", rad=0.10, lx_off=-0.025, ly_off=0.045)
    draw_arrow(ax, (0.64, 0.26), (0.70, 0.40), "Signal Alarme", color="#DC2626", ly_off=0.03)
    draw_arrow(ax, (0.64, 0.19), (0.70, 0.19), "PWM + DIR", color="#334155", ly_off=0.025)

    plt.tight_layout()
    fig.savefig(out_path, dpi=200)
    plt.close(fig)


def build_software_diagram(out_path: Path) -> None:
    """Schéma bloc logiciel & place des deux modèles d'IA."""
    fig, ax = plt.subplots(figsize=(14.5, 8.2), dpi=200)
    fig.patch.set_facecolor("#F8FAFC")
    ax.set_facecolor("#F8FAFC")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    ax.text(
        0.5,
        0.955,
        "Architecture Logicielle & Pipeline Double IA — Groupe Depthinkers",
        ha="center",
        va="center",
        fontsize=15,
        fontweight="bold",
        color="#0F172A",
    )
    ax.text(
        0.5,
        0.920,
        "Fusion Perception Visuelle (YOLOv8n sur Raspberry Pi) + Capteurs Physiques -> Arbre de Décision & Safety Override",
        ha="center",
        va="center",
        fontsize=10.5,
        color="#475569",
    )

    # Branche Haute : Pipeline Vision YOLOv8n
    ax.text(0.04, 0.84, "BRANCHE 1 — VISION PAR ORDINATEUR (Raspberry Pi)", fontsize=10, fontweight="bold", color="#1D4ED8")
    draw_box(
        ax, 0.04, 0.63, 0.17, 0.17,
        "1. Acquisition Vidéo",
        "Flux caméra 640×480\nRedimensionnement\net normalisation RGB",
        face="#E0F2FE", edge="#0284C7"
    )
    draw_box(
        ax, 0.25, 0.63, 0.21, 0.17,
        "2. IA #1 : YOLOv8n",
        "Détection 2 classes (smoke, fire)\nPoids D-Fire (NCNN / ONNX)\nSeuils : S >= 0.30 | F >= 0.35",
        face="#FFEDD5", edge="#EA580C", title_color="#9A3412"
    )
    draw_box(
        ax, 0.50, 0.63, 0.18, 0.17,
        "3. Lissage Temporel",
        "Fenêtre glissante 10 frames\nAlerte confirmée si >= 5/10\n(coupe faux positifs isolés)",
        face="#FEF3C7", edge="#D97706"
    )

    # Branche Basse : Pipeline Capteurs Physiques
    ax.text(0.04, 0.45, "BRANCHE 2 — ACQUISITION CAPTEURS PHYSIQUES (Arduino / ESP8266)", fontsize=10, fontweight="bold", color="#15803D")
    draw_box(
        ax, 0.04, 0.24, 0.17, 0.17,
        "1. Lecture Capteurs",
        "• 3× HC-SR04 (cm)\n• MQ-2 A0 (0..100 %)\n• Flamme IR (D2) + DHT22",
        face="#DCFCE7", edge="#15803D"
    )
    draw_box(
        ax, 0.25, 0.24, 0.21, 0.17,
        "2. Filtrage & Latch",
        "Moyenne glissante MQ-2 (5 éch.)\nMémorisation impulsion flamme\n3.5 s (anti-perte HTTP/UART)",
        face="#DCFCE7", edge="#15803D"
    )
    draw_box(
        ax, 0.50, 0.24, 0.18, 0.17,
        "3. Fusion Vecteur d'État",
        "Vecteur 9 variables :\n[d_Av, d_G, d_D, MQ2, IR,\nTemp, Y_smoke, Y_fire, ox]",
        face="#DBEAFE", edge="#1D4ED8"
    )

    # Colonne Droite : Décision & Action
    draw_box(
        ax, 0.73, 0.56, 0.23, 0.23,
        "IA #2 : Arbre de Décision",
        "DecisionTreeClassifier (depth=8)\n~200 µs/décision | 14 Ko\n6 classes : PATROL, TURN_L/R,\nAPPROACH, STOP_ALERT, RETREAT",
        face="#DCFCE7", edge="#16A34A", title_color="#14532D"
    )
    draw_box(
        ax, 0.73, 0.34, 0.23, 0.16,
        "Couche SafetyOverride",
        "Règles déterministes prioritaires :\nFlamme IR < 85 cm ou T >= 55 °C\n-> Force RETREAT_SAFE immédiat",
        face="#FEE2E2", edge="#DC2626", title_color="#991B1B"
    )
    draw_box(
        ax, 0.73, 0.10, 0.23, 0.18,
        "Actionneurs & Alertes",
        "• Commandes PWM moteurs L298N\n• Buzzer + LED Rouge/Verte\n• JSON Wi-Fi /data + Snapshots",
        face="#F1F5F9", edge="#334155"
    )

    # Bandeau bas : Simulation & MLOps
    draw_box(
        ax, 0.04, 0.06, 0.64, 0.11,
        "Jumeau de Validation (Simulation Avant Câblage)",
        "Simulateur 2D Pygame (robot_sim.py) : exécute les MÊMES modèles YOLOv8n + Arbre de Décision en boucle fermée\n"
        "+ Circuit électronique Wokwi (diagram.json / sketch.ino) pour valider le câblage et la trame JSON UART",
        face="#EDE9FE", edge="#6D28D9", title_color="#4C1D95"
    )

    # Flèches Vision
    draw_arrow(ax, (0.21, 0.715), (0.25, 0.715), "", color="#0284C7")
    draw_arrow(ax, (0.46, 0.715), (0.50, 0.715), "Boîtes +\nConfiances", color="#EA580C", ly_off=0.035)
    draw_arrow(ax, (0.59, 0.63), (0.59, 0.41), "yolo_smoke,\nyolo_fire, ox", color="#D97706", lx_off=-0.065, ly_off=0.0)

    # Flèches Capteurs
    draw_arrow(ax, (0.21, 0.325), (0.25, 0.325), "", color="#15803D")
    draw_arrow(ax, (0.46, 0.325), (0.50, 0.325), "JSON\n115200b", color="#15803D", ly_off=0.03)

    # Flèches Fusion -> Arbre -> Safety -> Actionneurs
    draw_arrow(ax, (0.68, 0.34), (0.73, 0.64), "9 features", color="#1D4ED8", rad=-0.10, lx_off=0.022, ly_off=0.075)
    draw_arrow(ax, (0.845, 0.56), (0.845, 0.50), "Action prédite", color="#16A34A", lx_off=0.065, ly_off=0.0)
    draw_arrow(ax, (0.845, 0.34), (0.845, 0.28), "Commande sûre", color="#DC2626", lx_off=0.065, ly_off=0.0)

    plt.tight_layout()
    fig.savefig(out_path, dpi=200)
    plt.close(fig)


def build_dataset_analysis_figure(out_path: Path) -> None:
    """Génère la figure d'analyse exploratoire des deux datasets (D-Fire & Capteurs+Vision)."""
    fig, (ax1, ax2) = plt.subplots(
        1,
        2,
        figsize=(14.6, 4.9),
        dpi=200,
        gridspec_kw={"width_ratios": [1.02, 1.18], "wspace": 0.30},
    )
    fig.patch.set_facecolor("#F8FAFC")

    # --- Panneau gauche : D-Fire Splits & Déséquilibre ---
    ax1.set_facecolor("#FFFFFF")
    splits = ["Train\n(14 122 img)", "Val\n(3 099 img)", "Test\n(4 306 img)"]
    bg_counts = [6458, 1375, 2005]
    smoke_counts = [6894, 1550, 2081]
    fire_counts = [3828, 879, 1115]

    x = np.arange(len(splits))
    w = 0.25
    b1 = ax1.bar(x - w, bg_counts, width=w, label="Background / Sain (45,7 %)", color="#64748B", edgecolor="#334155", linewidth=0.6)
    b2 = ax1.bar(x, smoke_counts, width=w, label="Images Smoke (11 865 boîtes)", color="#0284C7", edgecolor="#0369A1", linewidth=0.6)
    b3 = ax1.bar(x + w, fire_counts, width=w, label="Images Fire (14 692 boîtes)", color="#EA580C", edgecolor="#C2410C", linewidth=0.6)

    for bars in (b1, b2, b3):
        for bar in bars:
            h = bar.get_height()
            ax1.text(
                bar.get_x() + bar.get_width() / 2.0,
                h + 120,
                f"{int(h):,}".replace(",", " "),
                ha="center",
                va="bottom",
                fontsize=8.0,
                fontweight="bold",
                color="#1E293B",
            )

    ax1.set_xticks(x)
    ax1.set_xticklabels(splits, fontsize=9.5, fontweight="bold", color="#0F172A")
    ax1.set_ylabel("Nombre d'images", fontsize=9.5, fontweight="bold", color="#334155")
    ax1.set_ylim(0, 8200)
    ax1.grid(axis="y", linestyle="--", alpha=0.35, color="#94A3B8")
    ax1.set_axisbelow(True)
    for spine in ("top", "right"):
        ax1.spines[spine].set_visible(False)

    ax1.set_title(
        "Dataset Vision D-Fire : 21 527 images (0 label manquant)",
        fontsize=11.0,
        fontweight="bold",
        color="#0F172A",
        pad=10,
    )
    ax1.legend(loc="upper right", fontsize=8.3, frameon=True, facecolor="#F8FAFC", edgecolor="#CBD5E1")
    ax1.text(
        0.97,
        0.64,
        "Constats EDA :\n• 45,7 % négatifs (anti-FP)\n• Fire sous-représenté (27,1 % train)\n  → oversampling +1 914 petits feux\n• Sanitisation boîtes [0, 1]",
        transform=ax1.transAxes,
        ha="right",
        va="top",
        fontsize=8.0,
        color="#0F172A",
        bbox=dict(boxstyle="round,pad=0.45", facecolor="#FEF3C7", edgecolor="#D97706", linewidth=1.0),
    )

    # --- Panneau droit : Profil moyen du dataset Capteurs+Vision ---
    csv_path = ROOT / "data" / "robot_movement_dataset.csv"
    df = pd.read_csv(csv_path)
    actions_order = [
        "PATROL_FORWARD",
        "TURN_LEFT",
        "TURN_RIGHT",
        "APPROACH_SMOKE",
        "STOP_ALERT",
        "RETREAT_SAFE",
    ]
    cols_meta = [
        ("dist_front_cm", "Dist. Av\n(cm)", lambda v: f"{v:.0f}"),
        ("mq2_smoke_pct", "MQ-2\n(%)", lambda v: f"{v:.1f}"),
        ("temp_c", "Temp\n(°C)", lambda v: f"{v:.1f}"),
        ("flame_ir", "Flamme\nIR (%)", lambda v: f"{v * 100:.0f}"),
        ("yolo_smoke_conf", "YOLO\nSmoke", lambda v: f"{v:.2f}"),
        ("yolo_fire_conf", "YOLO\nFire", lambda v: f"{v:.2f}"),
    ]

    grouped = df.groupby("action")[ [c[0] for c in cols_meta] ].mean().reindex(actions_order)
    raw_mat = grouped.to_numpy(dtype=float)
    col_min = raw_mat.min(axis=0, keepdims=True)
    col_ptp = np.maximum(np.ptp(raw_mat, axis=0, keepdims=True), 1e-9)
    norm_mat = (raw_mat - col_min) / col_ptp

    ax2.imshow(norm_mat, cmap="YlOrRd", aspect="auto", vmin=0.0, vmax=1.0)
    ax2.set_xticks(np.arange(len(cols_meta)))
    ax2.set_xticklabels([c[1] for c in cols_meta], fontsize=8.8, fontweight="bold", color="#0F172A")
    ax2.set_yticks(np.arange(len(actions_order)))
    ax2.set_yticklabels([f"{a} (1k)" for a in actions_order], fontsize=8.3, fontweight="bold", color="#0F172A")

    for r_i in range(len(actions_order)):
        for c_j, (_, _, fmt) in enumerate(cols_meta):
            val_txt = fmt(raw_mat[r_i, c_j])
            txt_col = "#FFFFFF" if norm_mat[r_i, c_j] > 0.60 else "#0F172A"
            ax2.text(
                c_j,
                r_i,
                val_txt,
                ha="center",
                va="center",
                fontsize=8.6,
                fontweight="bold",
                color=txt_col,
            )

    ax2.set_xticks(np.arange(-0.5, len(cols_meta), 1), minor=True)
    ax2.set_yticks(np.arange(-0.5, len(actions_order), 1), minor=True)
    ax2.grid(which="minor", color="#FFFFFF", linestyle="-", linewidth=1.4)
    ax2.tick_params(which="minor", bottom=False, left=False)
    ax2.set_title(
        "Dataset Capteurs+Vision : 6 000 éch. équilibrés (0 NaN, moy./classe)",
        fontsize=11.0,
        fontweight="bold",
        color="#0F172A",
        pad=10,
    )

    fig.subplots_adjust(left=0.06, right=0.985, top=0.88, bottom=0.14, wspace=0.34)
    fig.savefig(out_path, dpi=200)
    plt.close(fig)


def main() -> None:
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    hw_out = FIGURES_DIR / "architecture_materielle.png"
    sw_out = FIGURES_DIR / "architecture_logicielle_ia.png"
    ds_out = FIGURES_DIR / "dataset_analysis.png"
    build_hardware_diagram(hw_out)
    build_software_diagram(sw_out)
    build_dataset_analysis_figure(ds_out)
    print(f"Schémas générés :\n  - {hw_out}\n  - {sw_out}\n  - {ds_out}")


if __name__ == "__main__":
    main()
