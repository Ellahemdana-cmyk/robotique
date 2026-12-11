"""Génère le Cahier des Charges officiel PDF de la Version 1 (`first version/`).

Lit dynamiquement les métriques vérifiées et les artefacts réels dans `first version/` :
- `data/yolo_dfire_metrics/metrics_summary.json`
- `data/yolo_local_benchmark.json`
- `data/decision_tree_metrics.json`
- `data/simulation_scenarios_log.json`
- `ai_movement/models/movement_tree.joblib` & `tree_rules_arduino.h`
- `docs/figures/*.png`

Produit :
- `first version/docs/Cahier_des_Charges_V1_Depthinkers.pdf`
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfgen import canvas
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

from build_deliverables import TEAM_MEMBERS, load_metrics  # noqa: E402

V1_ROOT = DOCS_DIR.parent
FIGURES_DIR = DOCS_DIR / "figures"
OUT_PDF = DOCS_DIR / "Cahier_des_Charges_V1_Depthinkers.pdf"

COL_NAVY = colors.HexColor("#0F172A")
COL_BLUE = colors.HexColor("#0284C7")
COL_BLUE_BG = colors.HexColor("#E0F2FE")
COL_GREEN = colors.HexColor("#15803D")
COL_GREEN_BG = colors.HexColor("#DCFCE7")
COL_DARK = colors.HexColor("#1E293B")
COL_SLATE = colors.HexColor("#475569")
COL_LIGHT = colors.HexColor("#F8FAFC")
COL_BORDER = colors.HexColor("#CBD5E1")

_AMP_RE = re.compile(r"&(?!(?:amp|lt|gt|nbsp|#\d+|#x[0-9a-fA-F]+);)")


def _rl_safe(text: object) -> str:
    """Garantit une chaîne 100 % compatible WinAnsi/Helvetica pour ReportLab."""
    replacements = {
        "→": "->",
        "↔": "<->",
        "≥": ">=",
        "≤": "<=",
        "≈": "~",
        "∇": "grad ",
        "∂": "d",
        "σ": "sigma",
        "ε": "eps",
        "·": "*",
        "—": "-",
        "–": "-",
        "’": "'",
        "×": "x",
        "Ω": "Ohm",
        "Δ": "Delta",
    }
    s = str(text)
    for k, v in replacements.items():
        s = s.replace(k, v)
    return _AMP_RE.sub("&amp;", s)


class NumberedCanvas(canvas.Canvas):
    """Ajoute en-tête et pied de page numéroté 'Page X / Y' à partir de la page 2."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._saved_page_states: list[dict] = []

    def showPage(self) -> None:
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self) -> None:
        total_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self._draw_chrome(total_pages)
            super().showPage()
        super().save()

    def _draw_chrome(self, total_pages: int) -> None:
        page_num = self._pageNumber
        width, height = A4
        if page_num == 1:
            return
        self.saveState()
        # En-tête
        self.setStrokeColor(COL_BORDER)
        self.setLineWidth(0.5)
        self.line(1.5 * cm, height - 1.15 * cm, width - 1.5 * cm, height - 1.15 * cm)
        self.setFont("Helvetica", 7.8)
        self.setFillColor(COL_SLATE)
        self.drawString(1.5 * cm, height - 1.02 * cm, "ESPRIT - 4e Année IA (G2 - 4IA4)  |  Module Robotique & IA")
        self.drawRightString(width - 1.5 * cm, height - 1.02 * cm, "Cahier des Charges V1 (CDC-DEPTHINKERS-V1.0)")

        # Pied de page
        self.line(1.5 * cm, 1.15 * cm, width - 1.5 * cm, 1.15 * cm)
        self.drawString(1.5 * cm, 0.78 * cm, "Groupe Depthinkers - Robot Détecteur de Fumée & Feu (first version/)")
        self.drawRightString(width - 1.5 * cm, 0.78 * cm, f"Page {page_num} / {total_pages}")
        self.restoreState()


def _model_file_stats() -> dict:
    joblib_p = V1_ROOT / "ai_movement" / "models" / "movement_tree.joblib"
    header_p = V1_ROOT / "ai_movement" / "models" / "tree_rules_arduino.h"
    sim_p = V1_ROOT / "simulation" / "robot_sim.py"
    return {
        "joblib_kb": joblib_p.stat().st_size / 1024.0,
        "header_kb": header_p.stat().st_size / 1024.0,
        "header_lines": len(header_p.read_text(encoding="utf-8").splitlines()),
        "sim_lines": len(sim_p.read_text(encoding="utf-8").splitlines()),
    }


def _rl_table(rows: list[list[str]], widths_cm: list[float], font_size: float = 7.9, pad_v: float = 3.6) -> Table:
    hdr_st = ParagraphStyle("CdcHdr", fontSize=font_size, leading=font_size + 2.0, fontName="Helvetica-Bold", textColor=colors.white)
    cell_st = ParagraphStyle("CdcCell", fontSize=font_size, leading=font_size + 2.1, textColor=COL_DARK)
    cell_b = ParagraphStyle("CdcCellB", fontSize=font_size, leading=font_size + 2.1, fontName="Helvetica-Bold", textColor=COL_NAVY)

    wrapped = []
    for ri, row in enumerate(rows):
        w_row = []
        for ci, val in enumerate(row):
            st = hdr_st if ri == 0 else (cell_b if ci == 0 else cell_st)
            w_row.append(Paragraph(_rl_safe(val), st))
        wrapped.append(w_row)

    t = Table(wrapped, colWidths=[w * cm for w in widths_cm], repeatRows=1)
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), COL_NAVY),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [COL_LIGHT, colors.white]),
                ("GRID", (0, 0), (-1, -1), 0.4, COL_BORDER),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), pad_v),
                ("BOTTOMPADDING", (0, 0), (-1, -1), pad_v),
                ("LEFTPADDING", (0, 0), (-1, -1), 4.5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4.5),
            ]
        )
    )
    return t


def _callout(title: str, body: str, bg=COL_BLUE_BG, border=COL_BLUE) -> Table:
    st_t = ParagraphStyle("CallT", fontSize=9.3, leading=12.0, fontName="Helvetica-Bold", textColor=COL_NAVY, spaceAfter=2)
    st_b = ParagraphStyle("CallB", fontSize=8.9, leading=12.2, textColor=COL_DARK)
    cell = [Paragraph(_rl_safe(title), st_t), Paragraph(_rl_safe(body), st_b)]
    t = Table([[cell]], colWidths=[17.6 * cm])
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), bg),
                ("LINEBEFORE", (0, 0), (0, -1), 3.2, border),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    return t


def _figure_block(filename: str, caption: str, max_w_cm: float, max_h_cm: float, st_cap: ParagraphStyle) -> KeepTogether:
    img_path = FIGURES_DIR / filename
    if not img_path.exists():
        raise FileNotFoundError(f"Figure requise absente : {img_path}")
    return KeepTogether(
        [
            RLImage(str(img_path), width=max_w_cm * cm, height=max_h_cm * cm, kind="proportional"),
            Paragraph(_rl_safe(caption), st_cap),
        ]
    )


def build_cahier_des_charges_pdf() -> None:
    metrics = load_metrics()
    fstats = _model_file_stats()

    dfire_win = metrics["dfire"]["test_box"]["winner"]
    dfire_img = next(
        r
        for r in metrics["dfire"]["test_image_comparison"]
        if r["model"] == "Stage 1" and r["profile"] == "baseline_tuned_0.30_0.35"
    )
    yolo_loc = metrics["yolo_local"]
    dt_cm = metrics["dt"]["chosen_model"]
    dt_cmp = metrics["dt"]["model_comparison"]
    sim_logs = metrics["sim"]

    styles = getSampleStyleSheet()
    st_h1 = ParagraphStyle("CdcH1", parent=styles["Heading1"], fontSize=13.0, leading=16.0, textColor=COL_BLUE, spaceBefore=9, spaceAfter=4, keepWithNext=True)
    st_h2 = ParagraphStyle("CdcH2", parent=styles["Heading2"], fontSize=10.5, leading=13.5, textColor=COL_NAVY, spaceBefore=6, spaceAfter=3, keepWithNext=True)
    st_body = ParagraphStyle("CdcBody", parent=styles["Normal"], fontSize=8.9, leading=12.3, textColor=COL_DARK, spaceAfter=4)
    st_cap = ParagraphStyle("CdcCap", parent=styles["Italic"], fontSize=7.9, leading=10.0, alignment=1, textColor=COL_SLATE, spaceAfter=5)

    pdf = SimpleDocTemplate(
        str(OUT_PDF),
        pagesize=A4,
        leftMargin=1.6 * cm,
        rightMargin=1.6 * cm,
        topMargin=1.5 * cm,
        bottomMargin=1.5 * cm,
        title="Cahier des Charges V1 - Robot Détecteur de Fumée & Feu (Depthinkers)",
        author="Groupe Depthinkers - ESPRIT 4IA4",
    )
    story = []

    # =========================================================================
    # PAGE 1 : PAGE DE GARDE OFFICIELLE & SOMMAIRE
    # =========================================================================
    st_ban_inst = ParagraphStyle("BanInst", fontSize=10.0, leading=13.0, alignment=1, fontName="Helvetica-Bold", textColor=colors.HexColor("#7DD3FC"), spaceAfter=6)
    st_ban_title = ParagraphStyle("BanTitle", fontSize=18.2, leading=22.0, alignment=1, fontName="Helvetica-Bold", textColor=colors.white, spaceAfter=6)
    st_ban_sub = ParagraphStyle("BanSub", fontSize=10.2, leading=13.5, alignment=1, textColor=colors.HexColor("#E2E8F0"))

    banner = Table(
        [
            [
                [
                    Paragraph(_rl_safe("ESPRIT - École Supérieure Privée d'Ingénierie et de Technologies<br/>4e Année Ingénierie IA (Classe G2 - 4IA4)  |  Module : Robotique et IA"), st_ban_inst),
                    Paragraph(_rl_safe("CAHIER DES CHARGES - VERSION 1 (v1.0)<br/>Robot Mobile Autonome de Détection de Fumée & Feu"), st_ban_title),
                    Paragraph(_rl_safe("Fusion Multi-Capteurs (MQ-2, Flamme IR KY-026, DHT22, 3x HC-SR04)<br/>Vision Embarquée YOLOv8n (Raspberry Pi) + Arbre de Décision + Jumeau Pygame/Wokwi"), st_ban_sub),
                ]
            ]
        ],
        colWidths=[17.6 * cm],
    )
    banner.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), COL_NAVY),
                ("LINEBELOW", (0, 0), (-1, -1), 4.0, COL_BLUE),
                ("TOPPADDING", (0, 0), (-1, -1), 16),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 16),
                ("LEFTPADDING", (0, 0), (-1, -1), 12),
                ("RIGHTPADDING", (0, 0), (-1, -1), 12),
            ]
        )
    )
    story.append(banner)
    story.append(Spacer(1, 0.35 * cm))

    story.append(Paragraph("Cartouche Documentaire", st_h2))
    story.append(
        _rl_table(
            [
                ["Propriété", "Valeur", "Propriété", "Valeur"],
                ["Référence", "CDC-DEPTHINKERS-V1.0", "Version couverte", "1.0 (dossier first version/)"],
                ["Date d'édition", "11 décembre 2026", "Groupe / Classe", "Depthinkers (G2 - 4IA4)"],
                ["Encadrant", "M. Bilel Charfi", "Statut", "Validé — Suivi & Prototype V1"],
                ["Dépôt GitHub", "https://github.com/Ellahemdana-cmyk/robotique", "Environnement", "Python (.venv) + Arduino/ESP8266"],
            ],
            [2.4, 6.7, 2.7, 5.8],
            font_size=7.7,
        )
    )
    story.append(Spacer(1, 0.25 * cm))

    story.append(Paragraph("Équipe Projet Depthinkers & Répartition des Pôles", st_h2))
    story.append(
        _rl_table(
            [["Membre", "Pôle principal", "Responsabilités dans le cadre de la V1"]]
            + [[m, p, r] for m, p, r in TEAM_MEMBERS],
            [3.4, 4.7, 9.5],
            font_size=8.0,
        )
    )
    story.append(Spacer(1, 0.25 * cm))

    story.append(Paragraph("Sommaire du Cahier des Charges V1", st_h2))
    story.append(
        _rl_table(
            [
                ["Section", "Intitulé", "Contenu clé"],
                ["Section 1", "Contexte, Problématique & Périmètre V1", "Limites de l'existant, utilisateurs cibles, objectif unique, inclus/exclus V1"],
                ["Section 2", "Spécification des Besoins & Exigences", "8 exigences fonctionnelles (EF1-EF8), 6 ENF (ENF1-ENF6), 5 règles SafetyOverride"],
                ["Section 3", "Architecture Matérielle, BOM & Câblage", "Dualité RPi + Arduino/ESP8266, séparation 5V/7.4V, nomenclature et brochage"],
                ["Section 4", "Architecture Logicielle & Contrats d'Interface", "Pipeline 4 couches, 9 variables FEATURE_ORDER, 6 actions motrices, JSON /data"],
                ["Section 5", "Choix IA, Analyse Données (EDA) & Métriques", "D-Fire (21 527 img), Dataset 6 000 éch., YOLOv8n Stage 1, Arbre de Décision vs MLP/RF/KNN"],
                ["Section 6", "Stratégie de Simulation, Validation & Traçabilité", "Pygame 2D + Wokwi, 3 scénarios validés (S1-S3), matrice de traçabilité complète"],
                ["Section 7", "Risques, Planning & Livrables V1", "6 risques majeurs & mitigations, planning 4 phases, inventaire des livrables first version/"],
            ],
            [2.2, 6.2, 9.2],
            font_size=7.9,
        )
    )

    # =========================================================================
    # SECTION 1 : CONTEXTE, PROBLEMATIQUE, PARTIES PRENANTES & PERIMETRE V1
    # =========================================================================
    story.append(PageBreak())
    story.append(Paragraph("1. Contexte, Problématique, Parties Prenantes & Périmètre V1", st_h1))
    story.append(
        Paragraph(
            "Dans les locaux techniques, ateliers, salles serveurs, laboratoires pédagogiques et petits entrepôts sans présence "
            "humaine permanente, un départ d'incendie débute fréquemment par une phase couvante émettant de la fumée avant "
            "l'apparition de flammes vives. Les détecteurs de fumée conventionnels fixés au plafond présentent trois insuffisances critiques :",
            st_body,
        )
    )
    story.append(
        Paragraph(
            "<b>1) Immobilisme géographique :</b> un capteur fixe ne couvre qu'un point unique et détecte tardivement un foyer éloigné ou partiellement cloisonné.<br/>"
            "<b>2) Absence de levée de doute visuelle :</b> un capteur physico-chimique isolé déclenche de fausses alertes (vapeur d'eau, poussière, aérosol) sans fournir d'image exploitable.<br/>"
            "<b>3) Passivité face au danger :</b> les dispositifs fixes ne peuvent ni se rapprocher prudemment pour confirmer une suspicion, ni adapter leur position pour protéger leurs composants face à une chaleur critique.",
            st_body,
        )
    )
    story.append(
        Paragraph(
            "<b>Utilisateurs et parties prenantes :</b> responsables sécurité des bâtiments/entrepôts, techniciens de maintenance et "
            "opérateurs recevant les alertes en temps réel via trois canaux complémentaires : alarme sonore/lumineuse embarquée (buzzer + LEDs), "
            "flux JSON Wi-Fi local (point d'accès <i>ESP8266-FireGuard</i> sur smartphone APK) et tableau de bord de supervision PC.",
            st_body,
        )
    )
    story.append(
        _callout(
            "Objectif principal de la Version 1 (en une phrase claire)",
            "Concevoir, simuler et déployer un robot mobile autonome capable de patrouiller sans collision, de détecter précocement "
            "la fumée et le feu par fusion de capteurs embarqués (MQ-2, Flamme IR, DHT22, 3x HC-SR04) et de vision par ordinateur "
            "YOLOv8n sur Raspberry Pi, puis de piloter ses déplacements en sécurité à l'aide d'un Arbre de Décision supervisé par un module SafetyOverride.",
        )
    )
    story.append(Spacer(1, 0.2 * cm))
    story.append(Paragraph("1.1 Délimitation du Périmètre Fonctionnel (Version 1)", st_h2))
    story.append(
        _rl_table(
            [
                ["Inclus dans la Version 1 (first version/)", "Volontairement hors périmètre de la Version 1"],
                [
                    "• Patrouille autonome différentielle avec évitement d'obstacles par 3x HC-SR04.\n"
                    "• Acquisition temps réel MQ-2 (gaz/fumée), Flamme IR KY-026 et température DHT22.\n"
                    "• Détection visuelle YOLOv8n (smoke, fire) sur Raspberry Pi avec lissage temporel 5/10 frames.\n"
                    "• Arbre de Décision à 9 variables (6 actions) + couche déterministe SafetyOverride.\n"
                    "• Double mode de contrôle : Autonome + Manuel clavier (8/2/4/6) + Upload Photo / DroidCam Tel.\n"
                    "• Validation en simulation Pygame 2D (3 scénarios) + maquette électronique Wokwi.",
                    "• Extinction active d'incendie (absence de pompe, buse CO2 ou canon à eau).\n"
                    "• Cartographie SLAM 3D / LiDAR rotatif ou infrastructure complète ROS2 distribuée.\n"
                    "• Modèles avancés de lois physiques continues (Fick 2D, Stefan-Boltzmann, Laplace, Newton/Potentiels, Loi d'Ohm), traités dans l'itération suivante (second version/).",
                ],
            ],
            [8.8, 8.8],
            font_size=8.0,
        )
    )

    # =========================================================================
    # SECTION 2 : SPECIFICATION DES BESOINS & EXIGENCES
    # =========================================================================
    story.append(Paragraph("2. Spécification des Besoins & Exigences", st_h1))
    story.append(Paragraph("2.1 Exigences Fonctionnelles (EF1 à EF8)", st_h2))
    story.append(
        _rl_table(
            [
                ["Code", "Exigence fonctionnelle", "Critère d'acceptation chiffré & comportement attendu", "Prio."],
                ["EF1", "Patrouille & évitement d'obstacles", "Mesure continue sur 3x HC-SR04 (Avant, Gauche -42°, Droite +42°) ; rotation TURN_LEFT/TURN_RIGHT dès dist_front < 35 cm.", "P0"],
                ["EF2", "Détection précoce fumée & gaz", "Lecture analogique MQ-2 sur A0 (0-1023) ; seuil calibré à 550/1023 (~54 %) déclenchant la vigilance / alerte.", "P0"],
                ["EF3", "Confirmation visuelle YOLOv8n", "Détection objets smoke (>= 0.30) et fire (>= 0.35) + orientation yolo_offset_x + lissage temporel >= 5/10 frames.", "P0"],
                ["EF4", "Détection flamme IR & surchauffe", "Flamme IR active à LOW (latch logiciel 3.5 s) ou température DHT22 >= 55 °C imposant RETREAT_SAFE.", "P0"],
                ["EF5", "Alarme locale & transmission Wi-Fi", "Buzzer piézo (1600/2400 Hz) + LEDs Rouge/Verte + serveur HTTP JSON /data (AP 192.168.4.1 / UART 115200 bauds).", "P1"],
                ["EF6", "Reprise en main manuelle d'urgence", "Bascule instantanée [M] Autonome/Manuel et pilotage direct 8/2/4/6 ou flèches directionnelles.", "P1"],
                ["EF7", "Test sur images & flux caméra réels", "Analyse immédiate par Upload Photo [U] (glisser-déposer) et flux vidéo smartphone en direct [L] (DroidCam / IP Webcam).", "P1"],
                ["EF8", "Jumeau de validation simulé", "Exécution de 3 scénarios reproductibles (S1, S2, S3) sous Pygame 2D + vérification câblage Arduino sous Wokwi.", "P1"],
            ],
            [1.3, 4.3, 10.6, 1.4],
            font_size=7.7,
        )
    )

    story.append(Spacer(1, 0.15 * cm))
    story.append(Paragraph("2.2 Exigences Non Fonctionnelles (ENF1 à ENF6) & Règles SafetyOverride", st_h2))
    story.append(
        _rl_table(
            [
                ["Code", "Exigence non fonctionnelle", "Métrique cible & contrainte de conception", "Prio."],
                ["ENF1", "Précision détection visuelle (D-Fire)", "Recall danger global >= 90 % sur scènes test D-Fire ; taux de fausses alarmes sur images saines <= 3 %.", "P0"],
                ["ENF2", "Réactivité temps réel embarquée", "Inférence Arbre de Décision < 1 ms ; boucle globale acquisition + vision + décision < 150 ms.", "P0"],
                ["ENF3", "Autonomie & isolation énergétique", "Autonomie >= 45 min ; séparation stricte rail logique 5V/3A (RPi) et rail puissance 7.4-11.1V (L298N) avec GND commun.", "P1"],
                ["ENF4", "Sûreté de fonctionnement intrinsèque", "Couche déterministe SafetyOverride prioritaire sur le modèle appris + interrupteur d'arrêt d'urgence physique.", "P0"],
                ["ENF5", "Portabilité & explicabilité IA", "Arbre de Décision interprétable transpilé en C pur (tree_rules_arduino.h) et poids vision exportés en ONNX/NCNN.", "P1"],
                ["ENF6", "Maintenabilité & traçabilité Git", "Dépôt structuré modulaire (first version/), scripts reproductibles et guide de soutenance croisée d'équipe.", "P1"],
            ],
            [1.3, 4.3, 10.6, 1.4],
            font_size=7.7,
        )
    )
    story.append(Spacer(1, 0.15 * cm))
    story.append(
        _rl_table(
            [
                ["Priorité", "Condition déclenchante (ai_vision/rpi_robot_node.py)", "Action imposée", "Alarme", "Justification sécurité"],
                ["1", "flame_ir == 1 et dist_front_cm < 85.0", "RETREAT_SAFE", "ON", "Flamme optique proche devant le châssis"],
                ["2", "temp_c >= 55.0 °C", "RETREAT_SAFE", "ON", "Protection thermique de l'électronique"],
                ["3", "mq2_smoke_pct >= 75.0 % et yolo_fire_conf >= 0.35", "RETREAT_SAFE", "ON", "Fumée critique confirmée avec flamme visible"],
                ["4", "dist_front_cm < 20.0 et action in {PATROL_FORWARD, APPROACH_SMOKE}", "TURN_LEFT / RIGHT", "ON", "Évitement d'urgence anti-collision (<20 cm)"],
                ["5", "yolo_confirmed (>= 5/10) et action == PATROL_FORWARD", "STOP_ALERT", "ON", "Gel de patrouille sur danger visuel confirmé"],
            ],
            [1.4, 6.7, 3.0, 1.4, 5.1],
            font_size=7.6,
        )
    )

    # =========================================================================
    # SECTION 3 : ARCHITECTURE MATERIELLE, BOM & CABLAGE
    # =========================================================================
    story.append(PageBreak())
    story.append(Paragraph("3. Architecture Matérielle, Nomenclature (BOM) & Plan de Câblage", st_h1))
    story.append(
        Paragraph(
            "L'architecture matérielle repose sur une dualité complémentaire entre une carte d'intelligence embarquée "
            "(<b>Raspberry Pi 4/5 + Caméra</b>) et un microcontrôleur d'acquisition temps réel (<b>Arduino Uno / ESP8266 NodeMCU</b>) : "
            "la Raspberry Pi exécute YOLOv8n (~3,2 M paramètres, impossible sur 2 Ko de RAM Arduino), tandis que l'Arduino/ESP8266 "
            "apporte l'ADC 10 bits natif pour le MQ-2, la gestion microseconde des 3x HC-SR04, le latch logiciel 3,5 s du capteur IR "
            "et le point d'accès Wi-Fi autonome <i>ESP8266-FireGuard</i>. Deux alimentations distinctes avec masse commune (<b>GND</b>) "
            "empêchent les chutes de tension (<i>brown-out</i>) des moteurs DC via le pont en H L298N de faire redémarrer la Raspberry Pi.",
            st_body,
        )
    )
    story.append(
        _figure_block(
            "architecture_materielle.png",
            "Figure 1 - Schéma bloc matériel V1 : dualité Raspberry Pi / Arduino-ESP8266, capteurs physiques, L298N et double alimentation.",
            17.2,
            8.2,
            st_cap,
        )
    )
    story.append(Paragraph("3.1 Nomenclature Matérielle (BOM indicative — hardware/BOM_et_Cablage.md)", st_h2))
    story.append(
        _rl_table(
            [
                ["Sous-système", "Composant / Référence", "Qté", "Rôle fonctionnel", "Coût (TND)"],
                ["Calcul IA", "Raspberry Pi 4 (4 Go) ou Pi 5 + microSD 32 Go", "1", "Exécute YOLOv8n (NCNN/ONNX), lissage 5/10 & Arbre", "~320 - 420"],
                ["Vision", "Pi Camera v2 ou Webcam USB HD (640x480)", "1", "Flux vidéo temps réel pour détection smoke/fire", "~45 - 75"],
                ["Acquisition / Wi-Fi", "Arduino Uno ou ESP8266 NodeMCU", "1", "Lecture capteurs + JSON HTTP /data + UART 115200 b", "~25 - 35"],
                ["Fumée / Gaz", "Capteur MQ-2 (analogique + LM393)", "1", "Détection gaz/fumée (0-1023, seuil ~54 %)", "~12"],
                ["Flamme optique", "Capteur Flamme IR KY-026 (760-1100 nm)", "1", "Détection rapide flamme (sortie DO active à LOW)", "~10"],
                ["Température", "Capteur DHT22 (ou DS18B20)", "1", "Surveillance thermique critique (>= 55 °C -> recul)", "~18"],
                ["Obstacles", "Capteurs ultrasons HC-SR04 (Av, G -42°, D +42°)", "3", "Détection d'obstacles 2-300 cm (< 35 cm -> évitement)", "~30 (3x10)"],
                ["Motorisation", "Châssis 2WD/4WD + Moteurs DC + Driver L298N", "1", "Traction différentielle pilotée par PWM & logique", "~65"],
                ["Alarme locale", "Buzzer piézo 5 V + LEDs Rouge/Verte + 2x R 220 Ohm", "1 lot", "Signal sonore et visuel autonome hors Wi-Fi", "~10"],
                ["Alimentation", "Powerbank 5V/3A (Logique) + LiPo 7.4-11.1V (Moteurs)", "1 lot", "Isolation rails + interrupteur arrêt d'urgence", "~120"],
            ],
            [2.9, 5.2, 1.1, 6.2, 2.2],
            font_size=7.5,
        )
    )
    story.append(Paragraph("<i>Budget total indicatif : ~655 - 785 TND prototype complet avec Raspberry Pi (~165 TND capteurs + châssis seul).</i>", st_cap))

    story.append(
        KeepTogether(
            [
                Paragraph("3.2 Plan de Câblage Référence (Arduino Uno / Wokwi & Option ESP8266 NodeMCU)", st_h2),
                _rl_table(
                    [
                        ["Module", "Broche module", "Arduino Uno (Robot / Wokwi)", "ESP8266 NodeMCU (Option Wi-Fi)", "Protocole / Remarque"],
                        ["MQ-2 Fumée", "AO / DO", "A0 / D3", "A0 / D1 (GPIO5)", "ADC 10 bits (seuil 550/1023)"],
                        ["Flamme IR KY-026", "DO", "D2 (INPUT_PULLUP)", "D2 (GPIO4)", "Actif à LOW (latch 3500 ms)"],
                        ["HC-SR04 Avant", "TRIG / ECHO", "D9 / D10", "GPIO multiplexés / UART", "Impulsion TRIG/ECHO (cm)"],
                        ["HC-SR04 G & D", "TRIG / ECHO", "D4/D5 (G) et D11/D12 (D)", "Reliés via Arduino/bridge", "Angles -42° et +42°"],
                        ["DHT22 Temp.", "DATA", "A1 (entrée digitale)", "GPIO libre / Arduino", "Seuil alerte >= 55 °C"],
                        ["LEDs & Buzzer", "Anode / +", "D8 (R), D7 (V), D6 (Buz.)", "D6 (GPIO12) Buzzer", "1600 Hz fumée / 2400 Hz feu"],
                        ["Pont en H L298N", "ENA, IN1..4, ENB", "PWM D5/D11 + sorties dig.", "Pilotage via RPi / Arduino", "Alimentation LiPo dédiée"],
                        ["Liaison RPi", "TX / RX / Wi-Fi", "USB Serial (115200 bauds)", "HTTP GET http://192.168.4.1/data", "Trame JSON temps réel"],
                    ],
                    [2.8, 2.5, 4.0, 4.1, 4.2],
                    font_size=7.5,
                ),
            ]
        )
    )
    story.append(Paragraph("3.3 Justification Électrique & Isolation Anti Brown-Out", st_h2))
    story.append(
        Paragraph(
            "<b>1) Problème de chute de tension :</b> au démarrage des moteurs DC (courant d'appel 1 à 2 A sous pont en H L298N), "
            "l'alimentation depuis une batterie unique provoque un effondrement transitoire (<i>brown-out</i>) entraînant le redémarrage "
            "intempestif de la Raspberry Pi et un risque de corruption de la carte microSD.<br/>"
            "<b>2) Architecture retenue en V1 :</b> séparation physique complète entre le rail logique <b>5 V / 3 A</b> (Powerbank USB-C "
            "dédié Raspberry Pi + caméra + capteurs) et le rail puissance <b>7,4 V - 11,1 V</b> (batterie LiPo 2S/3S dédiée au L298N et moteurs), "
            "avec <b>masse (GND) commune</b> obligatoire pour référencer les signaux PWM/UART et un interrupteur d'arrêt d'urgence accessible.",
            st_body,
        )
    )

    # =========================================================================
    # SECTION 4 : ARCHITECTURE LOGICIELLE & CONTRATS D'INTERFACE
    # =========================================================================
    story.append(PageBreak())
    story.append(Paragraph("4. Architecture Logicielle, Pipeline Double IA & Contrats d'Interface", st_h1))
    story.append(
        Paragraph(
            "Le logiciel embarqué sur la Raspberry Pi (<i>ai_vision/rpi_robot_node.py</i>) orchestre quatre couches modulaires en boucle "
            "fermée : (1) acquisition télémétrique JSON depuis l'ESP8266 ou l'Arduino Uno, (2) inférence vision YOLOv8n + lissage "
            "temporel sur fenêtre glissante de 10 frames, (3) fusion en un vecteur ordonné de 9 variables vers l'Arbre de Décision "
            "(<i>movement_tree.joblib</i>) suivie du bouclier <i>SafetyOverride</i>, et (4) émission de la commande motrice et de l'état d'alarme.",
            st_body,
        )
    )
    story.append(
        _figure_block(
            "architecture_logicielle_ia.png",
            "Figure 2 - Architecture logicielle V1 : fusion capteurs physiques + YOLOv8n -> Arbre de Décision (9 var.) -> SafetyOverride.",
            17.2,
            8.4,
            st_cap,
        )
    )
    story.append(Paragraph("4.1 Contrat d'Entrée IA #2 (<i>FEATURE_ORDER</i>, 9 Variables) & Sorties Motrices (6 Classes)", st_h2))
    story.append(
        _rl_table(
            [
                ["# / Variable FEATURE_ORDER", "Source / Protocole", "Plage attendue", "Rôle décisionnel dans l'Arbre V1"],
                ["1-3. dist_front / left / right_cm", "3x HC-SR04 (UART/HTTP)", "2.0 - 300.0 cm", "Navigation autonome et rotation évitement (< 35 cm)"],
                ["4. mq2_smoke_pct", "MQ-2 A0 (0-1023 -> %)", "0.0 - 100.0 %", "Seuil alerte fumée à 54 % ; renforce urgence >= 75 %"],
                ["5. flame_ir", "KY-026 D2 (latch 3.5 s)", "0 ou 1 (binaire)", "Présence optique directe de flamme (SafetyOverride < 85 cm)"],
                ["6. temp_c", "DHT22 A1", "18.0 - 95.0 °C", "Sécurité thermique critique (>= 55 °C -> RETREAT_SAFE)"],
                ["7. yolo_smoke_conf", "YOLOv8n (Raspberry Pi)", "0.00 - 1.00", "Confirmation visuelle fumée (seuil calibré >= 0.30)"],
                ["8. yolo_fire_conf", "YOLOv8n (Raspberry Pi)", "0.00 - 1.00", "Confirmation visuelle flamme (seuil calibré >= 0.35)"],
                ["9. yolo_offset_x", "Centre boîte englobante YOLO", "-1.00 - +1.00", "Alignement latéral gauche/droite pour approche ciblée"],
            ],
            [4.5, 3.6, 2.7, 6.8],
            font_size=7.6,
        )
    )
    story.append(Spacer(1, 0.15 * cm))
    story.append(
        _rl_table(
            [
                ["Commande motrice (Action)", "Comportement différentiel (L298N)", "Condition typique de déclenchement", "Alarme"],
                ["PATROL_FORWARD", "Avance en patrouille nominale", "Voie dégagée (>= 35 cm), pas de fumée/feu critique", "OFF"],
                ["TURN_LEFT / TURN_RIGHT", "Rotation différentielle gauche / droite", "Obstacle frontal < 35 cm ; côté gauche ou droit plus libre", "OFF (ON si <20 cm)"],
                ["APPROACH_SMOKE", "Approche modérée orientée par yolo_offset_x", "Fumée modérée ou visuelle à confirmer avant alerte", "Pré-alerte"],
                ["STOP_ALERT", "Immobilisation du châssis sur place", "Fumée >= 54 % avec confirmation YOLOv8n (>= 5/10 frames)", "ON (Buzzer+LED R)"],
                ["RETREAT_SAFE", "Marche arrière de mise en sécurité", "Flamme IR proche, température >= 55 °C ou feu YOLO intense", "ON (Urgence)"],
            ],
            [3.8, 4.3, 6.7, 2.8],
            font_size=7.6,
        )
    )

    # =========================================================================
    # SECTION 5 : CHOIX IA, ANALYSE DONNEES (EDA) & METRIQUES DE REUSSITE
    # =========================================================================
    story.append(PageBreak())
    story.append(Paragraph("5. Choix des Modèles d'IA, Analyse des Données (EDA) & Métriques de Réussite", st_h1))
    story.append(Paragraph("5.1 Sources des Données & Analyse Exploratoire (EDA)", st_h2))
    story.append(
        Paragraph(
            "<b>• Dataset D-Fire officiel (Gaia) :</b> <a href=\"https://github.com/gaiasd/DFireDataset\" color=\"#0284C7\"><u>https://github.com/gaiasd/DFireDataset</u></a><br/>"
            "<b>• Distribution Kaggle format YOLO :</b> <a href=\"https://www.kaggle.com/datasets/sayedgamal99/smoke-fire-detection-yolo\" color=\"#0284C7\"><u>https://www.kaggle.com/datasets/sayedgamal99/smoke-fire-detection-yolo</u></a><br/>"
            "<b>• Référence baseline YOLOv8n :</b> <a href=\"https://github.com/KrishSharma1903/fire-smoke-detection\" color=\"#0284C7\"><u>https://github.com/KrishSharma1903/fire-smoke-detection</u></a><br/>"
            "<b>• Dataset Capteurs+Vision V1 :</b> <a href=\"https://github.com/Ellahemdana-cmyk/robotique\" color=\"#0284C7\"><u>https://github.com/Ellahemdana-cmyk/robotique</u></a> (<i>first version/data/robot_movement_dataset.csv</i>)",
            st_body,
        )
    )
    story.append(
        _rl_table(
            [
                ["Split D-Fire", "Images (%)", "Background / Sain", "Boîtes smoke (img)", "Boîtes fire (img)", "Manquants"],
                ["Train", "14 122 (65,6 %)", "6 458 (45,7 %)", "7 794 (6 894 img)", "9 638 (3 828 img)", "0"],
                ["Val", "3 099 (14,4 %)", "1 375 (44,4 %)", "1 756 (1 550 img)", "2 176 (879 img)", "0"],
                ["Test officiel", "4 306 (20,0 %)", "2 005 (46,6 %)", "2 315 (2 081 img)", "2 878 (1 115 img)", "0"],
                ["Total D-Fire", "21 527 (100 %)", "9 838 (45,7 %)", "11 865 (10 525 img)", "14 692 (5 822 img)", "0"],
            ],
            [2.5, 2.7, 3.1, 3.6, 3.6, 2.1],
            font_size=7.6,
        )
    )
    story.append(
        Paragraph(
            "<b>Constats EDA & prétraitements V1 :</b> 45,7 % d'images négatives difficiles (nuages, couchers de soleil, paysages) limitent les fausses "
            "alertes à <b>1,55 %</b>. La classe <i>fire</i> n'apparaissant que dans 27,1 % des images train (2,52 boîtes/img), <b>+1 914 images</b> de petits feux ont été "
            "sur-échantillonnées (Stage 1) ; 4 boîtes hors-bornes (>1.0) ont été clampées dans [0, 1] sur train/val (test intact), avec <i>flipud=0.0</i> "
            "(cohérence gravitaire de la fumée). Le jeu tabulaire <i>robot_movement_dataset.csv</i> totalise <b>6 000 échantillons x 10 colonnes</b> (1 000/classe, 0 NaN, split 80/20).",
            st_body,
        )
    )
    story.append(
        _figure_block(
            "dataset_analysis.png",
            "Figure 3 - EDA des datasets D-Fire (21 527 images) et Capteurs+Vision V1 (6 000 échantillons, 6 classes équilibrées).",
            17.0,
            6.0,
            st_cap,
        )
    )

    story.append(PageBreak())
    story.append(Paragraph("5.2 IA #1 Vision (YOLOv8n D-Fire) & IA #2 Décision (Arbre de Décision)", st_h2))
    story.append(
        Paragraph(
            f"<b>• IA #1 Vision (YOLOv8n Stage 1 sur D-Fire, n = 4 306 images) :</b> localise chaque foyer/panache par boîte englobante (~3,2 M paramètres, poids "
            f"<i>best.pt</i>, <i>best_640.onnx</i> et <i>best_ncnn_640</i> pour Raspberry Pi). "
            f"Performances obtenues : <b>mAP@50 = {dfire_win['all_mAP50']*100:.2f} %</b> (smoke {dfire_win['smoke_mAP50']*100:.2f} %, fire {dfire_win['fire_mAP50']*100:.2f} %). "
            f"L'abaissement calibré des seuils à <b>0.30 (smoke) / 0.35 (fire)</b> porte le rappel danger à <b>{dfire_img['hazard_recall']*100:.2f} %</b> "
            f"(exact-match <b>{dfire_img['exact_match']*100:.2f} %</b>) pour seulement <b>{dfire_img['false_alarms']*100:.2f} %</b> de fausses alarmes image. "
            f"Benchmark CPU local : <b>{yolo_loc['mean_latency_ms']:.1f} ms ({yolo_loc['mean_fps_cpu']:.1f} FPS)</b>.",
            st_body,
        )
    )
    story.append(
        _figure_block(
            "yolo_prototype_grid.png",
            f"Figure 4 - Tests locaux CPU YOLOv8n : feu+fumée, fumée seule, scène saine et coucher de soleil ({yolo_loc['mean_latency_ms']:.1f} ms moy.).",
            16.2,
            8.2,
            st_cap,
        )
    )
    story.append(
        Paragraph(
            f"<b>• IA #2 Navigation (Arbre de Décision vs MLP, Random Forest et KNN, test n = 1 200) :</b> "
            f"retenu pour son explicabilité totale (<i>tree_rules.txt</i>), son absence de normalisation et sa compacité embarquée : "
            f"<b>{dt_cm['n_leaves']} feuilles</b> (max_depth={dt_cm['max_depth_limit']}), <b>{fstats['joblib_kb']:.2f} Ko</b> (.joblib), "
            f"transpilé en <b>{fstats['header_lines']} lignes de C pur</b> (<i>tree_rules_arduino.h</i>, {fstats['header_kb']:.2f} Ko) :",
            st_body,
        )
    )
    story.append(
        _rl_table(
            [["Modèle comparé (n = 1 200)", "Accuracy Test", "CV 5-fold", "Recall Sécurité", "Latence (1 éch.)", "Taille modèle"]]
            + [
                [
                    r["label_flat"],
                    f"{r['test_accuracy']*100:.2f} %",
                    f"{r['cv5_mean']*100:.2f} %",
                    f"{r['safety_recall']*100:.2f} %",
                    f"{r['latency_us']:.1f} µs",
                    f"{r['size_kb']:.2f} Ko",
                ]
                for r in dt_cmp
            ],
            [5.6, 2.3, 2.3, 2.6, 2.4, 2.4],
            font_size=7.6,
        )
    )
    story.append(Spacer(1, 0.15 * cm))
    story.append(
        _figure_block(
            "dt_model_comparison.png",
            "Figure 5 - Étude de profondeur optimale (max_depth=8) et benchmark comparatif de l'Arbre de Décision V1.",
            16.0,
            5.6,
            st_cap,
        )
    )

    # =========================================================================
    # SECTION 6 : STRATEGIE DE SIMULATION, VALIDATION & MATRICE DE TRACABILITE
    # =========================================================================
    story.append(PageBreak())
    story.append(Paragraph("6. Stratégie de Simulation, Plan de Validation & Matrice de Traçabilité", st_h1))
    story.append(Paragraph("6.1 Justification du Binôme Pygame 2D + Wokwi & Scénarios Validés (S1 à S3)", st_h2))
    story.append(
        _rl_table(
            [
                ["Critère de validation V1", "Pygame 2D (robot_sim.py)", "Wokwi (simulation/wokwi/)", "Webots / Gazebo (Écarté en V1)"],
                ["Exécution vrais modèles .pt / .joblib", "Oui en boucle fermée (1470 lignes)", "Non (microcontrôleur Arduino seul)", "Pont ROS2 complexe requis"],
                ["Capteurs simulés", "MQ-2 2D radial, IR ligne de vue, 3x HC-SR04", "Broches électriques MQ-2, HC-SR04, IR D2", "Pas de modèle gaz/MQ-2 natif simple"],
                ["Trames UART & brochage réel", "Niveau logique & télémétrie", "Oui : schéma + Serial JSON 115200 bauds", "Pas de câblage électrique broche à broche"],
            ],
            [3.6, 4.9, 4.8, 4.3],
            font_size=7.5,
        )
    )
    story.append(Spacer(1, 0.12 * cm))
    story.append(
        _rl_table(
            [["Scénario V1 (robot_sim.py)", "Pas", "Capteurs finaux", "YOLOv8n (lissage)", "Décision finale", "Alarme"]]
            + [
                [
                    s["scenario_name"],
                    f"{s['steps_executed']}",
                    f"MQ2={s['mq2_smoke_pct']}% | IR={s['flame_ir']} | T={s['temp_c']}°C",
                    f"S={s['yolo_smoke_conf']} / F={s['yolo_fire_conf']} ({s['yolo_hits']})",
                    s["final_action"],
                    "ON" if s["alarm_active"] else "OFF",
                ]
                for s in sim_logs
            ],
            [4.1, 1.0, 4.3, 3.6, 3.2, 1.4],
            font_size=7.4,
        )
    )
    story.append(
        _figure_block(
            "sim_scenario2_smoke_alert.png",
            "Figure 6 - Scénario 2 V1 : Fumée MQ-2 (54.3 %) + confirmation visuelle YOLOv8n (10/10) -> STOP_ALERT & Alarme ON.",
            15.6,
            6.1,
            st_cap,
        )
    )
    story.append(
        _figure_block(
            "sim_scenario3_fire_retreat.png",
            "Figure 7 - Scénario 3 V1 : Flamme IR active + T = 62.2 °C + YOLOv8n (fire 0.821) -> RETREAT_SAFE via SafetyOverride.",
            15.6,
            6.1,
            st_cap,
        )
    )

    story.append(PageBreak())
    story.append(
        KeepTogether(
            [
                Paragraph("6.2 Matrice de Traçabilité (Exigences -> Méthode de Validation -> Preuve V1)", st_h2),
                _rl_table(
                    [
                        ["Exigence", "Méthode de vérification", "Artefact / Preuve vérifiée en V1"],
                        ["EF1, EF8", "Simulation boucle fermée + rayonnement 3x HC-SR04", "simulation/robot_sim.py (S1 : 125 pas PATROL_FORWARD) + Wokwi D9/D10"],
                        ["EF2, EF4, EF5", "Test unitaire capteur + simulation Wokwi Serial 115200 b", "simulation/wokwi/diagram.json & sketch.ino ; simulation_scenarios_log.json (S2/S3)"],
                        ["EF3, ENF1", "Évaluation sur D-Fire (n=4 306) + benchmark CPU local", "data/yolo_dfire_metrics/metrics_summary.json (94.61% recall, 1.55% FP) + evaluate_prototype.py"],
                        ["EF6, EF7", "Test interactif clavier 8/2/4/6, Upload Photo [U], DroidCam [L]", "simulation/robot_sim.py (--camera, tk/OpenCV, mode manuel [M])"],
                        ["ENF2, ENF5", "Benchmark latence scikit-learn + génération code C", "data/decision_tree_metrics.json (198.9 µs, 98.42% Acc.) & tree_rules_arduino.h"],
                        ["ENF3, ENF4", "Audit câblage double rail + revue unitaire SafetyOverride", "hardware/BOM_et_Cablage.md & ai_vision/rpi_robot_node.py (apply_safety_override)"],
                        ["ENF6", "Vérification dépôt Git, notebooks exécutés & guide équipe", "README.md, notebooks/*.ipynb, docs/GUIDE_SOUTENANCE_EQUIPE.md"],
                    ],
                    [2.4, 6.4, 8.8],
                    font_size=7.2,
                    pad_v=2.3,
                ),
            ]
        )
    )

    # =========================================================================
    # SECTION 7 : RISQUES, PLANNING & LIVRABLES V1
    # =========================================================================
    story.append(Spacer(1, 0.06 * cm))
    story.append(Paragraph("7. Gestion des Risques, Organisation Projet & Livrables V1", st_h1))
    story.append(Paragraph("7.1 Analyse des Risques Techniques & Plans de Mitigation", st_h2))
    story.append(
        _rl_table(
            [
                ["Risque identifié", "Gravité", "Prob.", "Mesure de mitigation implémentée en V1"],
                ["Chute de tension moteurs (brown-out Raspberry Pi)", "Critique", "Élevée", "Séparation physique rail 5V/3A (logique) et LiPo 7.4-11.1V (L298N), GND commun."],
                ["Fausse alerte (soleil, vapeur, poussière)", "Majeure", "Moyenne", "Double validation MQ-2/YOLO + 45.7 % hard negatives D-Fire + lissage >= 5/10 frames."],
                ["Latence CPU YOLOv8n excessive sur Raspberry Pi", "Majeure", "Moyenne", "Modèle nano (67.1 ms PC local) + exports optimisés best_640.onnx et best_ncnn_640."],
                ["Coupure Wi-Fi avec le smartphone / PC opérateur", "Majeure", "Faible", "Traitement décisionnel 100 % embarqué + alarme locale buzzer & LEDs autonome."],
                ["Flamme proche ou hors champ caméra", "Critique", "Moyenne", "Capteur IR KY-026 (latch 3.5 s) + DHT22 >= 55 °C dans SafetyOverride (RETREAT_SAFE)."],
                ["Manque de reproductibilité / panne matérielle jury", "Majeure", "Faible", "Jumeau Pygame 2D (3 scénarios + Upload + DroidCam) + montage complet Wokwi."],
            ],
            [4.8, 1.7, 1.5, 9.6],
            font_size=7.2,
            pad_v=2.3,
        )
    )
    story.append(Spacer(1, 0.05 * cm))
    story.append(Paragraph("7.2 Planning de Réalisation V1 (4 Phases) & Inventaire des Livrables", st_h2))
    story.append(
        _rl_table(
            [
                ["Phase", "Activités principales", "Pôle responsable", "Statut V1"],
                ["Phase 1 : Cadrage & Architecture", "Contexte, EF/ENF, choix RPi+Arduino/ESP8266, BOM & câblage", "Cheffe de projet & Embarqué", "Validé"],
                ["Phase 2 : Données & Modèles IA", "EDA D-Fire, fine-tuning YOLOv8n (0.30/0.35), dataset 6 000 éch., Arbre vs MLP/RF/KNN", "Données, Modèles IA & MLOps", "Validé"],
                ["Phase 3 : Simulation & Électronique", "Simulateur Pygame 2D (S1-S3, Upload, DroidCam, 8/2/4/6) + schéma Wokwi JSON", "Simulation, IA & Embarqué", "Validé"],
                ["Phase 4 : Dossier, Dépôt & Soutenance", "Dossier suivi (MD/DOCX/PDF), PPTX, Guide soutenance croisée, Cahier des Charges V1", "Toute l'équipe Depthinkers", "Validé"],
            ],
            [3.8, 7.6, 4.2, 2.0],
            font_size=7.2,
            pad_v=2.3,
        )
    )
    story.append(Spacer(1, 0.05 * cm))
    story.append(
        _rl_table(
            [
                ["Répertoire first version/", "Contenu clé vérifié"],
                ["ai_vision/", "weights/ (best.pt, best_640.onnx, best_ncnn_640), evaluate_prototype.py, rpi_robot_node.py, samples/"],
                ["ai_movement/", f"generate_dataset.py, train_decision_tree.py, models/ (movement_tree.joblib {fstats['joblib_kb']:.2f} Ko, tree_rules_arduino.h {fstats['header_lines']} l.)"],
                ["notebooks/", "optimize_yolov8n_dfire.ipynb, movement_decision_tree.ipynb, fire_smoke_detection.ipynb"],
                ["simulation/", f"robot_sim.py ({fstats['sim_lines']} lignes Pygame 2D) + wokwi/ (diagram.json, sketch.ino, README.md)"],
                ["hardware/ & data/", "BOM_et_Cablage.md, robot_movement_dataset.csv, yolo_dfire_metrics/, decision_tree_metrics.json, simulation_scenarios_log.json"],
                ["docs/", "Cahier_des_Charges_V1_Depthinkers.pdf (présent document), Dossier_Suivi_Depthinkers (.md/.docx/.pdf), Presentation_Suivi_Depthinkers.pptx, GUIDE_SOUTENANCE_EQUIPE.md, figures/"],
            ],
            [3.6, 14.0],
            font_size=7.2,
            pad_v=2.3,
        )
    )
    story.append(Spacer(1, 0.08 * cm))
    story.append(
        _callout(
            "Validation & Perspective d'évolution",
            "L'ensemble des exigences EF1-EF8 et ENF1-ENF6 de la Version 1 est implémenté, simulé et vérifié dans first version/. "
            "Ce socle matériel et logiciel constitue la base de référence pour les évolutions Physics-Informed documentées séparément dans second version/.",
            bg=COL_GREEN_BG,
            border=COL_GREEN,
        )
    )

    pdf.build(story, canvasmaker=NumberedCanvas)
    print(f"Cahier des Charges V1 PDF généré : {OUT_PDF} ({OUT_PDF.stat().st_size} octets)")


def main() -> None:
    build_cahier_des_charges_pdf()


if __name__ == "__main__":
    main()
