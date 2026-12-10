"""Génère le schéma d'architecture des 5 lois physiques de Depthinkers v2."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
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
    title_col: str = "#0F172A",
    sub_col: str = "#334155",
) -> None:
    patch = FancyBboxPatch(
        (x, y),
        w,
        h,
        boxstyle="round,pad=0.010,rounding_size=0.018",
        facecolor=face,
        edgecolor=edge,
        linewidth=2.0,
    )
    ax.add_patch(patch)
    cx = x + w / 2.0
    ax.text(cx, y + h * 0.68, title, ha="center", va="center", fontsize=9.8, fontweight="bold", color=title_col)
    ax.text(cx, y + h * 0.30, subtitle, ha="center", va="center", fontsize=8.0, color=sub_col, linespacing=1.25)


def draw_arrow(ax, p1: tuple[float, float], p2: tuple[float, float], label: str = "", color: str = "#475569", lx: float = 0.0, ly: float = 0.0) -> None:
    arr = FancyArrowPatch(p1, p2, arrowstyle="-|>", mutation_scale=13, linewidth=1.8, color=color)
    ax.add_patch(arr)
    if label:
        mx = 0.5 * (p1[0] + p2[0]) + lx
        my = 0.5 * (p1[1] + p2[1]) + ly
        ax.text(
            mx,
            my,
            label,
            ha="center",
            va="center",
            fontsize=7.6,
            fontweight="bold",
            color=color,
            bbox=dict(boxstyle="round,pad=0.16", facecolor="#FFFFFF", edgecolor="#CBD5E1", linewidth=0.7),
        )


def build_physics_architecture(out_path: Path) -> None:
    fig, ax = plt.subplots(figsize=(14.8, 8.0), dpi=200)
    fig.patch.set_facecolor("#F8FAFC")
    ax.set_facecolor("#F8FAFC")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    ax.text(0.5, 0.955, "Architecture Physics-Informed v2 — Groupe Depthinkers", ha="center", va="center", fontsize=15.0, fontweight="bold", color="#0F172A")
    ax.text(0.5, 0.918, "Comment 5 lois physiques transforment les mesures capteurs en sécurité accrue, localisation cachée et économie d'énergie", ha="center", va="center", fontsize=10.2, color="#475569")

    # Colonne gauche : 3 Lois de Perception & Environnement
    ax.text(0.03, 0.855, "1. PERCEPTION & ENVIRONNEMENT PHYSIQUE", fontsize=9.8, fontweight="bold", color="#0369A1")
    draw_box(
        ax, 0.03, 0.67, 0.28, 0.15,
        "Loi 1 : Diffusion-Advection de Fick 2D",
        "∂C/∂t = D∇²C - v·∇C - kC (Neumann sur murs)\n→ Sorties MQ-2 (%) + gradient ∇C + dC/dt\n→ Effet : trouve foyer caché (S4, 46 pas vs échec)",
        "#EFF6FF", "#0284C7", "#0369A1",
    )
    draw_box(
        ax, 0.03, 0.46, 0.28, 0.16,
        "Loi 2 : Stefan-Boltzmann & Newton Therm.",
        "q_rad = εσA(Tf⁴ - Tamb⁴)/(4πr²) | dT/dt = (Teq-T)/τ\n→ Flux radiatif [kW/m²] & distance critique 0.75 m\n→ Effet : évite surchauffe châssis (-7.1 °C vs v1)",
        "#FEF2F2", "#DC2626", "#991B1B",
    )
    draw_box(
        ax, 0.03, 0.25, 0.28, 0.16,
        "Loi 3 : Acoustique de Laplace (HC-SR04)",
        "c(T) = 331.3 + 0.606·T  →  d_corr = d_brut · c(T)/c(20°)\n→ Corrige la vitesse du son dans l'air chaud incendie\n→ Effet : erreur distance @70°C réduite 8.11% → 0.0%",
        "#ECFDF5", "#16A34A", "#15803D",
    )

    # Bloc Vision parallèle
    draw_box(
        ax, 0.03, 0.06, 0.28, 0.14,
        "IA #1 : Vision YOLOv8n (Raspberry Pi / Caméra)",
        "Détection smoke/fire + lissage 5/10 frames + offset_x\nSupports : Caméra 2D | Upload Photo | DroidCam Tel",
        "#FFF7ED", "#EA580C", "#C2410C",
    )

    # Colonne centrale : IA #2 Physics-Informed + Bouclier
    ax.text(0.38, 0.855, "2. FUSION & DÉCISION PHYSICS-INFORMED", fontsize=9.8, fontweight="bold", color="#15803D")
    draw_box(
        ax, 0.37, 0.56, 0.27, 0.25,
        "IA #2 : Arbre de Décision v2 (12 variables)",
        "9 capteurs/YOLO (compensés Laplace)\n+ 3 lois : ||∇C|| Fick, dC/dt, q_rad Stefan-B.\n\nAccuracy : 98.75 % (+4.50 pts vs v1)\nRecall Sécurité : 99.50 % (+5.25 pts vs v1)\n24 feuilles | 8.9 Ko | ~212 µs | Part Physique 40.3%",
        "#F0FDF4", "#16A34A", "#14532D",
    )
    draw_box(
        ax, 0.37, 0.28, 0.27, 0.20,
        "Bouclier Physique & SafetyOverride",
        "1) Si q_rad >= 1.20 kW/m² -> RETREAT_SAFE\n2) Si Flamme IR < 85 cm ou T >= 55 °C -> Recul\n3) Si d_front < d_freinage(v) + 24 cm -> Évitement\nGarantit la sûreté même sur cas imprévu",
        "#FEFCE8", "#CA8A04", "#854D0E",
    )
    draw_box(
        ax, 0.37, 0.06, 0.27, 0.15,
        "Axes volontairement hors périmètre (Phase S4)",
        "• CFD Navier-Stokes 3D (trop lourd pour 35 FPS)\n• Glissement pneus rigide (châssis indoor lent)\n• Bilan radioactif/chimie combustion multi-espèces",
        "#F1F5F9", "#64748B", "#334155",
    )

    # Colonne droite : Contrôle dynamique & Bilan Énergie
    ax.text(0.70, 0.855, "3. MOUVEMENT & ÉNERGIE (EFFET POSITIF)", fontsize=9.8, fontweight="bold", color="#6D28D9")
    draw_box(
        ax, 0.70, 0.58, 0.27, 0.22,
        "Loi 4 : Champs de Potentiels + Newton 2e Loi",
        "F_tot = F_coulomb(1/d²) + F_chimiotaxie(∇C) + F_th\nm·dv/dt = F_moteur - b·v  |  d_frein = v²/(2·a_max)\n\n→ Effet S1 (450 pas) : 6 chocs murs (v1) → 0 choc (v2)",
        "#FAF5FF", "#7C3AED", "#5B21B6",
    )
    draw_box(
        ax, 0.70, 0.30, 0.27, 0.21,
        "Loi 5 : Loi d'Ohm Moteur DC & Batterie LiPo",
        "P_elec = P_logique + P_meca + I²·R_armature\nTrajectoires lissées -> supprime pics d'inversion\n\n→ Effet : -20.1 % courant crête | -20.7 % énergie",
        "#ECFEFF", "#0891B2", "#0E7490",
    )
    draw_box(
        ax, 0.70, 0.06, 0.27, 0.17,
        "Robot Physique & Simulateur A/B Temps Réel",
        "Bascule live [P] Physique ON/OFF dans robot_sim_v2\nAlarme Buzzer/LED + Wi-Fi JSON + LiPo SoC (%)",
        "#EFF6FF", "#1D4ED8", "#1E3A8A",
    )

    # Flèches de flux
    draw_arrow(ax, (0.31, 0.745), (0.37, 0.72), "MQ-2, ∇C, dC/dt", "#0284C7", ly=0.025)
    draw_arrow(ax, (0.31, 0.54), (0.37, 0.65), "q_rad, T_châssis", "#DC2626", ly=0.022)
    draw_arrow(ax, (0.31, 0.33), (0.37, 0.60), "3× d_corr", "#16A34A", lx=-0.01, ly=-0.04)
    draw_arrow(ax, (0.31, 0.13), (0.37, 0.57), "YOLO conf + ox", "#EA580C", lx=-0.015, ly=-0.07)

    draw_arrow(ax, (0.505, 0.56), (0.505, 0.48), "Action brute", "#16A34A", lx=0.06)
    draw_arrow(ax, (0.64, 0.38), (0.70, 0.66), "Action + ∇C + q_rad", "#7C3AED", lx=-0.01, ly=0.04)
    draw_arrow(ax, (0.835, 0.58), (0.835, 0.51), "F_moteur, v, a", "#0891B2", lx=0.055)
    draw_arrow(ax, (0.835, 0.30), (0.835, 0.23), "PWM sûr + SoC%", "#1D4ED8", lx=0.055)

    plt.tight_layout()
    fig.savefig(out_path, dpi=200)
    plt.close(fig)


def main() -> None:
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    out = FIGURES_DIR / "physics_laws_architecture.png"
    build_physics_architecture(out)
    print(f"Schéma généré : {out}")


if __name__ == "__main__":
    main()
