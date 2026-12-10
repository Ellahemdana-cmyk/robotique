"""Génération des livrables finaux : Word (.docx), PDF (.pdf) et PowerPoint (.pptx).

Lit dynamiquement les métriques mesurées dans `data/` et intègre les schémas
et captures générés dans `docs/figures/` pour garantir une cohérence totale.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import docx
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Inches, Pt, RGBColor
from pptx import Presentation
from pptx.dml.color import RGBColor as PptxRGB
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches as PptxInches
from pptx.util import Pt as PptxPt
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

ROOT = Path(__file__).resolve().parents[1]
DOCS_DIR = ROOT / "docs"
FIGURES_DIR = DOCS_DIR / "figures"
DATA_DIR = ROOT / "data"

OUT_DOCX = DOCS_DIR / "Dossier_Suivi_Depthinkers.docx"
OUT_PDF = DOCS_DIR / "Dossier_Suivi_Depthinkers.pdf"
OUT_PPTX = DOCS_DIR / "Presentation_Suivi_Depthinkers.pptx"

NAVY = RGBColor(15, 23, 42)
BLUE = RGBColor(2, 132, 199)
SLATE = RGBColor(71, 85, 105)
DARK = RGBColor(30, 41, 59)

TEAM_MEMBERS = [
    ("Khaoula Riahi", "Cheffe de projet & Intégration", "Cahier des charges, coordination, intégration globale, présentation"),
    ("Eya Jallouli", "Responsable Données", "Dataset D-Fire, dataset capteurs+vision (6 000 éch.), qualité & splits"),
    ("Ella Hemdana", "Responsable Modèles IA", "YOLOv8n (seuils 0.30/0.35), Arbre de Décision, benchmark vs MLP/RF"),
    ("Ilyes Zaabouti", "Responsable Embarqué & Hardware", "ESP8266/Arduino, câblage MQ-2 / IR / HC-SR04 / DHT22, alimentation"),
    ("Iyed Rabhi", "Responsable MLOps & Git", "Export NCNN/ONNX, noeud RPi, structure dépôt Git & reproductibilité"),
    ("Ahmed Hbaieb", "Responsable Simulation & Tests", "Simulateur 2D Pygame, circuit Wokwi, validation des 3 scénarios"),
]


def load_metrics() -> dict:
    """Charge toutes les métriques vérifiées depuis `data/`."""
    dfire = json.loads((DATA_DIR / "yolo_dfire_metrics" / "metrics_summary.json").read_text(encoding="utf-8"))
    yolo_local = json.loads((DATA_DIR / "yolo_local_benchmark.json").read_text(encoding="utf-8"))
    dt_metrics = json.loads((DATA_DIR / "decision_tree_metrics.json").read_text(encoding="utf-8"))
    sim_logs = json.loads((DATA_DIR / "simulation_scenarios_log.json").read_text(encoding="utf-8"))
    return {
        "dfire": dfire,
        "yolo_local": yolo_local,
        "dt": dt_metrics,
        "sim": sim_logs,
    }


def _set_cell_bg(cell, hex_color: str) -> None:
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def _set_cell_margins(cell, top=100, bottom=100, left=140, right=140) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for m, val in [("top", top), ("bottom", bottom), ("left", left), ("right", right)]:
        node = OxmlElement(f"w:{m}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def add_styled_table(doc: docx.Document, headers: list[str], rows: list[list[str]], col_widths: list[float] | None = None) -> None:
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = "Table Grid"

    hdr_cells = table.rows[0].cells
    for i, h in enumerate(headers):
        _set_cell_bg(hdr_cells[i], "0F172A")
        _set_cell_margins(hdr_cells[i], top=110, bottom=110, left=130, right=130)
        p = hdr_cells[i].paragraphs[0]
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(2)
        run = p.add_run(h)
        run.bold = True
        run.font.size = Pt(9.5)
        run.font.color.rgb = RGBColor(255, 255, 255)
        if col_widths:
            hdr_cells[i].width = Cm(col_widths[i])

    for r_idx, row_vals in enumerate(rows):
        row_cells = table.rows[r_idx + 1].cells
        bg = "F8FAFC" if r_idx % 2 == 0 else "FFFFFF"
        for c_idx, val in enumerate(row_vals):
            _set_cell_bg(row_cells[c_idx], bg)
            _set_cell_margins(row_cells[c_idx], top=85, bottom=85, left=130, right=130)
            p = row_cells[c_idx].paragraphs[0]
            p.paragraph_format.space_before = Pt(1)
            p.paragraph_format.space_after = Pt(1)
            run = p.add_run(val)
            run.font.size = Pt(9.0)
            run.font.color.rgb = DARK
            if c_idx == 0:
                run.bold = True
            if col_widths:
                row_cells[c_idx].width = Cm(col_widths[c_idx])

    sp = doc.add_paragraph()
    sp.paragraph_format.space_after = Pt(4)


def add_callout(doc: docx.Document, title: str, body: str, bg_hex: str = "E0F2FE", border_hex: str = "0284C7") -> None:
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = tbl.cell(0, 0)
    _set_cell_bg(cell, bg_hex)
    _set_cell_margins(cell, top=130, bottom=130, left=180, right=160)
    tcPr = cell._tc.get_or_add_tcPr()
    borders = parse_xml(
        f'<w:tcBorders {nsdecls("w")}>'
        f'<w:top w:val="none"/><w:bottom w:val="none"/><w:right w:val="none"/>'
        f'<w:left w:val="single" w:sz="24" w:space="0" w:color="{border_hex}"/>'
        f"</w:tcBorders>"
    )
    tcPr.append(borders)
    p = cell.paragraphs[0]
    r1 = p.add_run(title + "\n")
    r1.bold = True
    r1.font.size = Pt(10.0)
    r1.font.color.rgb = NAVY
    r2 = p.add_run(body)
    r2.font.size = Pt(9.5)
    r2.font.color.rgb = DARK
    sp = doc.add_paragraph()
    sp.paragraph_format.space_after = Pt(4)


def add_heading(doc: docx.Document, text: str, level: int = 1) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(12 if level == 1 else 8)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.keep_with_next = True
    run = p.add_run(text)
    run.bold = True
    if level == 1:
        run.font.size = Pt(15)
        run.font.color.rgb = NAVY
        pBdr = parse_xml(f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="8" w:space="3" w:color="0284C7"/></w:pBdr>')
        p._p.get_or_add_pPr().append(pBdr)
    elif level == 2:
        run.font.size = Pt(12)
        run.font.color.rgb = BLUE
    else:
        run.font.size = Pt(10.5)
        run.font.color.rgb = SLATE


def add_figure(doc: docx.Document, img_path: Path, caption: str, width_cm: float = 16.0) -> None:
    if not img_path.exists():
        return
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(2)
    p.add_run().add_picture(str(img_path), width=Cm(width_cm))

    cap = doc.add_paragraph()
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap.paragraph_format.space_after = Pt(8)
    r = cap.add_run(caption)
    r.italic = True
    r.font.size = Pt(8.5)
    r.font.color.rgb = SLATE


def _add_page_number(run) -> None:
    fldChar1 = parse_xml(r'<w:fldChar %s w:fldCharType="begin"/>' % nsdecls("w"))
    instrText = parse_xml(r'<w:instrText %s xml:space="preserve"> PAGE </w:instrText>' % nsdecls("w"))
    fldChar2 = parse_xml(r'<w:fldChar %s w:fldCharType="separate"/>' % nsdecls("w"))
    fldChar3 = parse_xml(r'<w:fldChar %s w:fldCharType="end"/>' % nsdecls("w"))
    run._r.append(fldChar1)
    run._r.append(instrText)
    run._r.append(fldChar2)
    run._r.append(fldChar3)


def build_docx(metrics: dict) -> None:
    doc = docx.Document()
    for sec in doc.sections:
        sec.top_margin = Cm(1.8)
        sec.bottom_margin = Cm(1.8)
        sec.left_margin = Cm(1.9)
        sec.right_margin = Cm(1.9)
        sec.different_first_page_header_footer = True

        hdr = sec.header.paragraphs[0]
        hdr.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        rh = hdr.add_run("ESPRIT 4IA4 | Groupe Depthinkers — Dossier de Suivi Robot Détecteur de Fumée")
        rh.font.size = Pt(8.5)
        rh.font.color.rgb = SLATE

        ftr = sec.footer.paragraphs[0]
        ftr.alignment = WD_ALIGN_PARAGRAPH.CENTER
        rf1 = ftr.add_run("Projet Robotique & IA — Encadrant : M. Bilel Charfi  |  Page ")
        rf1.font.size = Pt(8.5)
        rf1.font.color.rgb = SLATE
        rf_pg = ftr.add_run()
        rf_pg.font.size = Pt(8.5)
        rf_pg.font.color.rgb = SLATE
        _add_page_number(rf_pg)

    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10.5)
    normal.font.color.rgb = DARK

    # --- PAGE DE GARDE ---
    p_inst = doc.add_paragraph()
    p_inst.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_inst.paragraph_format.space_before = Pt(24)
    r_inst = p_inst.add_run("ESPRIT — École Supérieure Privée d'Ingénierie et de Technologies\n4e Année Ingénierie IA (G2 - 4IA4)  ·  Module « Robotique et IA »")
    r_inst.bold = True
    r_inst.font.size = Pt(11.5)
    r_inst.font.color.rgb = BLUE

    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.space_before = Pt(34)
    p_title.paragraph_format.space_after = Pt(10)
    r_tit = p_title.add_run("Dossier de Suivi & Justifications Techniques\nRobot Mobile Autonome de Détection de Fumée & Feu")
    r_tit.bold = True
    r_tit.font.size = Pt(22)
    r_tit.font.color.rgb = NAVY

    p_sub = doc.add_paragraph()
    p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_sub.paragraph_format.space_after = Pt(24)
    r_sub = p_sub.add_run("Capteurs Embarqués (MQ-2, Flamme IR, 3× HC-SR04, DHT22)\n+ Vision YOLOv8n (Raspberry Pi) + Arbre de Décision (Navigation)\n+ Simulation Pygame 2D & Circuit Wokwi")
    r_sub.font.size = Pt(11.5)
    r_sub.font.color.rgb = SLATE

    add_styled_table(
        doc,
        ["Information projet", "Détail"],
        [
            ["Groupe", "Depthinkers (Classe G2 - 4IA4)"],
            ["Encadrant", "M. Bilel Charfi"],
            ["Date du suivi", "10 décembre 2026"],
            ["Couverture grille", "Section A (10 pts) + Section B (6 pts) + Section C (4 pts)"],
        ],
        col_widths=[5.5, 11.5],
    )

    add_heading(doc, "Composition du groupe Depthinkers & Répartition", level=2)
    add_styled_table(
        doc,
        ["Membre", "Pôle principal", "Responsabilités pour ce suivi"],
        [[m, p, r] for m, p, r in TEAM_MEMBERS],
        col_widths=[3.8, 4.7, 8.5],
    )
    doc.add_page_break()

    # --- SECTION A ---
    add_heading(doc, "Section A — Cahier des charges & Justifications (10 pts)", level=1)

    add_heading(doc, "A.1 Contexte, problématique et objectif", level=2)
    doc.add_paragraph(
        "Dans les locaux techniques, laboratoires, entrepôts ou ateliers sans surveillance permanente, un départ "
        "de feu couve souvent sous forme de fumée avant l'apparition de flammes ouvertes. Les détecteurs de fumée "
        "classiques fixés au plafond présentent trois limites majeures : (1) ils restent statiques et ne peuvent "
        "patrouiller plusieurs zones, (2) ils dépendent d'un unique signal physico-chimique sans confirmation "
        "visuelle (générant des fausses alertes à la vapeur ou à la poussière), et (3) ils n'adaptent aucun comportement "
        "d'évitement ou d'inspection face au danger."
    )
    doc.add_paragraph(
        "Utilisateurs visés : responsables de sécurité de bâtiments/ateliers, techniciens de maintenance et équipes "
        "de surveillance recevant des alertes horodatées et visuelles sur smartphone (APK Wi-Fi) ou poste PC."
    )
    add_callout(
        doc,
        "Objectif principal du projet (en une phrase)",
        "Concevoir, simuler et déployer un robot mobile autonome capable de patrouiller un local sans collision, "
        "de détecter précocement la fumée et le feu par fusion multi-capteurs (MQ-2, Flamme IR, DHT22) et vision "
        "embarquée YOLOv8n sur Raspberry Pi, puis de décider en temps réel son mouvement sûr via un Arbre de Décision.",
    )

    add_heading(doc, "A.2 Besoins et exigences fonctionnelles / non fonctionnelles", level=2)
    add_styled_table(
        doc,
        ["Code", "Exigence", "Catégorie", "Critère chiffré", "Priorité"],
        [
            ["EF1", "Patrouille autonome avec évitement d'obstacles", "Fonctionnelle", "Arrêt/rotation si front < 35 cm (3× HC-SR04)", "P0"],
            ["EF2", "Détection précoce de fumée & gaz", "Fonctionnelle", "MQ-2 A0 >= 550/1023 (~54 %) -> alerte", "P0"],
            ["EF3", "Confirmation visuelle par caméra (YOLOv8n)", "Fonctionnelle", "Lissage >= 5/10 frames (smoke/fire)", "P0"],
            ["EF4", "Détection flamme IR & température critique", "Fonctionnelle", "IR actif LOW + DHT22 >= 55 °C -> recul sûr", "P0"],
            ["EF5", "Alarme locale immédiate + alerte distante Wi-Fi", "Fonctionnelle", "Buzzer + LED rouge + JSON HTTP /data", "P1"],
            ["EF6", "Mode démo & jumeau simulé reproductible", "Fonctionnelle", "3 scénarios exécutables Pygame + Wokwi", "P1"],
            ["ENF1", "Précision de détection visuelle (D-Fire)", "Précision", "Recall danger >= 90 %, faux positifs <= 3 %", "P0"],
            ["ENF2", "Temps de réponse décision motrice", "Temps réel", "Arbre < 1 ms ; boucle complète < 150 ms", "P0"],
            ["ENF3", "Autonomie & isolation électrique", "Autonomie", ">= 45 min ; rails 5V logique / 7.4V moteurs séparés", "P1"],
            ["ENF4", "Sécurité intrinsèque du robot", "Sécurité", "Couche SafetyOverride prioritaire si feu proche", "P0"],
            ["ENF5", "Explicabilité & maintenabilité Git", "Qualité", "Règles arbre lisibles + dépôt structuré", "P1"],
        ],
        col_widths=[1.5, 5.2, 2.5, 6.0, 1.8],
    )

    add_heading(doc, "A.3 Architecture proposée (Matérielle, Logicielle & Place de l'IA)", level=2)
    doc.add_paragraph(
        "L'architecture suit une séparation stricte entre l'acquisition temps réel et le calcul d'intelligence artificielle :"
    )
    add_styled_table(
        doc,
        ["Élément", "Composant choisi", "Justification technique"],
        [
            ["Unité IA embarquée", "Raspberry Pi 4 / 5 + Caméra", "Indispensable pour exécuter YOLOv8n (PyTorch/ONNX/NCNN) à ~10–25 FPS ; impossible sur Arduino Uno (2 Ko RAM)."],
            ["Unité acquisition & Wi-Fi", "Arduino Uno / ESP8266 NodeMCU", "Fournit l'entrée analogique (ADC 10 bits pour MQ-2), le timing précis HC-SR04, le latch flamme 3.5 s et l'AP Wi-Fi /data."],
            ["Capteurs danger", "MQ-2 + Flamme IR + DHT22", "Complémentarité physique : le MQ-2 sent les gaz avant flamme, l'IR réagit en ms à la flamme, le DHT22 mesure la chaleur."],
            ["Capteurs navigation", "3× HC-SR04 (G, Av, D)", "Couverture frontale et latérale à bas coût pour décider PATROL, TURN_LEFT ou TURN_RIGHT sans LiDAR coûteux."],
            ["Actionneurs & terminaux", "L298N + Moteurs DC + Buzzer/LED + App", "Motorisation différentielle simple ; alarme locale autonome même en cas de coupure Wi-Fi + suivi sur smartphone/PC."],
            ["Alimentation", "Powerbank 5V/3A + LiPo 7.4–11.1V", "Séparation logique/puissance pour éviter les resets Raspberry Pi lors des pics d'appel de courant des moteurs."],
        ],
        col_widths=[3.4, 4.4, 9.2],
    )
    add_figure(
        doc,
        FIGURES_DIR / "architecture_materielle.png",
        "Figure 1 — Schéma bloc matériel : séparation logique/puissance, capteurs physiques, double carte et actionneurs.",
        width_cm=16.4,
    )
    add_figure(
        doc,
        FIGURES_DIR / "architecture_logicielle_ia.png",
        "Figure 2 — Schéma bloc logiciel : fusion YOLOv8n (lissage 5/10) + capteurs -> Arbre de Décision -> SafetyOverride.",
        width_cm=16.4,
    )

    # --- A.4 ---
    dfire_win = metrics["dfire"]["test_box"]["winner"]
    dfire_img = next(r for r in metrics["dfire"]["test_image_comparison"] if r["model"] == "Stage 1" and r["profile"] == "baseline_tuned_0.30_0.35")
    yolo_loc = metrics["yolo_local"]
    dt_cm = metrics["dt"]["chosen_model"]

    add_heading(doc, "A.4 Choix des modèles d'IA, des données et justifications", level=2)
    add_heading(doc, "0) Sources, Liens et Analyse Exploratoire des Datasets", level=3)
    doc.add_paragraph(
        "• Dataset D-Fire officiel (Gaia Solutions on Demand) : https://github.com/gaiasd/DFireDataset\n"
        "• Distribution Kaggle YOLO (utilisée pour l'entraînement) : https://www.kaggle.com/datasets/sayedgamal99/smoke-fire-detection-yolo\n"
        "• Référence baseline YOLOv8n (fire_smoke_detection.ipynb) : https://github.com/KrishSharma1903/fire-smoke-detection\n"
        "• Dataset Capteurs+Vision Depthinkers : https://github.com/Ellahemdana-cmyk/robotique (first version/data/robot_movement_dataset.csv)"
    )
    add_styled_table(
        doc,
        ["Split D-Fire", "Images (% total)", "Background / Sain", "Boîtes smoke (img)", "Boîtes fire (img)", "Manquants"],
        [
            ["Train", "14 122 (65,6 %)", "6 458 (45,7 %)", "7 794 (6 894)", "9 638 (3 828)", "0"],
            ["Val", "3 099 (14,4 %)", "1 375 (44,4 %)", "1 756 (1 550)", "2 176 (879)", "0"],
            ["Test", "4 306 (20,0 %)", "2 005 (46,6 %)", "2 315 (2 081)", "2 878 (1 115)", "0"],
            ["Total", "21 527 (100 %)", "9 838 (45,7 %)", "11 865 (10 525)", "14 692 (5 822)", "0"],
        ],
        col_widths=[2.1, 2.9, 2.8, 3.6, 3.6, 2.0],
    )
    doc.add_paragraph(
        "• Constats EDA & prétraitements D-Fire :\n"
        "  1) 45,7 % d'images négatives difficiles (nuages, couchers de soleil, paysages) réduisant les fausses alarmes à 1,55 % sur le test.\n"
        "  2) Déséquilibre fire vs smoke : fire n'apparaît que dans 27,1 % des images train (3 828 vs 6 894 pour smoke) avec 2,52 boîtes/image "
        "(petits foyers multiples) -> sur-échantillonnage déterministe de +1 914 images de petits feux en Stage 1 tout en gardant les 6 458 négatifs.\n"
        "  3) Audit qualité : 4 annotations hors-bornes (> 1.0, ex. WEB10769.jpg [1.0297]) détectées sur le test -> sanitisation/clampage [0, 1] sur train et val (test gardé intact).\n"
        "  4) Augmentations adaptées à la physique : mosaic=1.0 (coupé sur les 20 dernières epochs), mixup=0.1, fliplr=0.5, flipud=0.0 (la fumée monte).\n"
        "• Dataset Capteurs+Vision (robot_movement_dataset.csv) : 6 000 échantillons × 10 colonnes, 0 valeur manquante, "
        "parfaitement équilibré (1 000 éch./classe × 6 classes), split stratifié 80/20 (4 800 train / 1 200 test) + CV 5-fold :"
    )
    add_styled_table(
        doc,
        ["Variable", "Unité", "Min", "Méd.", "Moy.", "Max", "Observation EDA"],
        [
            ["dist_front_cm", "cm", "4.0", "76.2", "95.4", "296.5", "Évitement actif sous 35 cm"],
            ["dist_left_cm / right_cm", "cm", "5.8", "124.1", "132.2", "296.4", "Symétrie G/D (~132 cm)"],
            ["mq2_smoke_pct", "%", "0.0", "33.3", "38.4", "100.0", "Q3 = 54.0 %, aligné sur seuil 54 %"],
            ["flame_ir", "0/1", "0", "0", "0.09", "1", "9 % d'activation critique"],
            ["temp_c", "°C", "18.0", "31.9", "34.9", "93.9", "Recul d'urgence au-delà de 55 °C"],
            ["yolo_smoke / fire_conf", "score", "0.00", "0.26/0.14", "0.34/0.22", "1.00", "Activation >= 0.30 / 0.35"],
            ["yolo_offset_x", "norm.", "-0.93", "+0.02", "+0.01", "+0.94", "Centré, sert au guidage approche"],
        ],
        col_widths=[3.4, 1.5, 1.5, 1.8, 1.8, 1.6, 5.4],
    )
    add_figure(
        doc,
        FIGURES_DIR / "dataset_analysis.png",
        "Figure 3 — Analyse exploratoire des deux datasets : splits & déséquilibre D-Fire (21 527 images) et profil moyen capteurs+vision par classe (6 000 éch.).",
        width_cm=16.2,
    )

    add_heading(doc, "1) IA #1 — Vision par ordinateur sur Raspberry Pi : YOLOv8n (D-Fire)", level=3)
    doc.add_paragraph(
        "• Tâche & Source de données : Détection d'objets à 2 classes (smoke, fire) sur le dataset public D-Fire "
        "(21 527 images ; jeu de test officiel de 4 306 images dont 2 005 scènes saines sans feu ni fumée).\n"
        "• Pourquoi YOLOv8n ? Comparé à un classificateur d'image (MobileNet/ResNet du TP2) qui ne fournit qu'un label global, "
        "YOLOv8n localise précisément les panaches par boîtes englobantes (calcul de `yolo_offset_x` pour orienter le robot) tout en "
        "restant ultra-léger (~3,2 M paramètres, exporté en `best_640.onnx` et `best_ncnn_640`) pour la Raspberry Pi.\n"
        "• Pourquoi abaisser les seuils à 0.30 (smoke) / 0.35 (fire) + lissage 5/10 ? En sécurité incendie, un faux négatif est critique. "
        f"Sur D-Fire (4 306 images), ce réglage fait passer le rappel danger de 86,09 % (seuil 0.50) à {dfire_img['hazard_recall']*100:.2f} %, "
        f"pour seulement {dfire_img['false_alarms']*100:.2f} % de fausses alarmes image, ensuite neutralisées par la fenêtre temporelle 5/10 frames."
    )
    add_figure(
        doc,
        FIGURES_DIR / "yolo_prototype_grid.png",
        f"Figure 4 — Évaluation locale CPU YOLOv8n : latence moyenne {yolo_loc['mean_latency_ms']:.1f} ms ({yolo_loc['mean_fps_cpu']:.1f} FPS), 0 fausse alerte sur scène saine et coucher de soleil.",
        width_cm=15.8,
    )

    add_heading(doc, "2) IA #2 — Arbre de Décision pour la navigation & le mouvement", level=3)
    doc.add_paragraph(
        "• Tâche & Jeu de données : Classification multi-classe en 6 actions motrices (`PATROL_FORWARD`, `TURN_LEFT`, `TURN_RIGHT`, "
        "`APPROACH_SMOKE`, `STOP_ALERT`, `RETREAT_SAFE`) à partir de 9 variables fusionnées (3 distances HC-SR04, MQ-2 %, Flamme IR, DHT22 °C, "
        "confiance YOLO smoke, confiance YOLO fire, offset X). Jeu de données de 6 000 échantillons équilibrés (1 000/classe) avec bruit capteur réaliste.\n"
        f"• Pourquoi un Arbre de Décision (max_depth={dt_cm['max_depth_limit']}, {dt_cm['n_leaves']} feuilles) ? Dans la lignée du TP2 du cours, "
        "nous l'avons benchmarké face à un MLP (avec MinMaxScaler), un Random Forest (50 arbres) et KNN (k=5) :"
    )

    comp_rows = [
        [
            r["label_flat"],
            f"{r['test_accuracy']*100:.2f} %",
            f"{r['cv5_mean']*100:.2f} %",
            f"{r['safety_recall']*100:.2f} %",
            f"{r['latency_us']:.1f} µs",
            f"{r['size_kb']:.1f} Ko",
        ]
        for r in metrics["dt"]["model_comparison"]
    ]
    add_styled_table(
        doc,
        ["Modèle évalué", "Accuracy Test", "CV 5-fold", "Recall Sécurité", "Latence (1 éch.)", "Taille modèle"],
        comp_rows,
        col_widths=[5.4, 2.3, 2.2, 2.5, 2.4, 2.2],
    )
    add_callout(
        doc,
        "Justification du choix Arbre de Décision + SafetyOverride",
        f"L'Arbre de Décision atteint {dt_cm['test_accuracy']*100:.2f} % d'Accuracy et {dt_cm['safety_recall_retreat_stop']*100:.2f} % de rappel "
        f"sur les classes critiques en {metrics['dt']['model_comparison'][0]['latency_us']:.1f} µs (quasi 2× plus rapide que le MLP et 18× plus rapide que Random Forest), "
        f"ne pèse que {dt_cm['model_size_kb']:.1f} Ko, ne requiert aucune normalisation et s'exporte en code C pur (`tree_rules_arduino.h`). "
        "Une couche déterministe SafetyOverride s'y ajoute pour imposer RETREAT_SAFE si flamme IR proche (<85 cm) ou T >= 55 °C.",
        bg_hex="DCFCE7",
        border_hex="16A34A",
    )
    add_figure(
        doc,
        FIGURES_DIR / "dt_model_comparison.png",
        "Figure 5 — Étude de la profondeur optimale (max_depth=8) et benchmark comparatif face au MLP, Random Forest et KNN.",
        width_cm=16.0,
    )
    add_figure(
        doc,
        FIGURES_DIR / "dt_feature_importance.png",
        "Figure 6 — Contribution des 9 variables : synergie entre capteurs embarqués (MQ-2, HC-SR04, DHT22) et vision YOLOv8n.",
        width_cm=14.5,
    )
    add_figure(
        doc,
        FIGURES_DIR / "dt_confusion_matrix.png",
        "Figure 7 — Matrice de confusion de l'Arbre de Décision sur le jeu de test stratifié (n = 1 200).",
        width_cm=12.5,
    )

    # --- SECTION B ---
    doc.add_page_break()
    add_heading(doc, "Section B — Simulations & Prototypes IA (6 pts)", level=1)
    add_heading(doc, "B.6 Choix justifié des outils de simulation : Pygame 2D + Wokwi", level=2)
    add_styled_table(
        doc,
        ["Critère cahier des charges", "Pygame 2D (Simulation logique & IA)", "Wokwi (Circuit électronique)", "Webots / Gazebo (Écarté en phase 1)"],
        [
            ["Intégration directe Python/YOLOv8n/sklearn", "Native (exécute les vrais poids .pt et .joblib)", "Impossible (microcontrôleur seul)", "Possible mais complexe (pont ROS2 lourd)"],
            ["Simulation diffusion fumée 2D + capteurs", "Oui (MQ-2 radial, IR ligne de vue, 3× HC-SR04)", "MQ-2 / HC-SR04 unitaires manuels", "Pas de diffusion fumée gaz native simple"],
            ["Validation câblage Arduino & trame JSON", "Non (niveau logique/capteurs simulés)", "Oui (schéma exact + Serial 115200b)", "Non (pas de broches électriques réelles)"],
            ["Rapidité de mise en oeuvre (suivi S4)", "Très rapide, déterministe, portable", "Instantané dans le navigateur", "Coût de configuration élevé (~semaines)"],
        ],
        col_widths=[4.1, 4.4, 4.3, 4.2],
    )

    add_heading(doc, "B.7 Scénarios simulés exécutés devant l'encadrant", level=2)
    doc.add_paragraph(
        "Le simulateur Pygame 2D intègre trois scénarios préconfigurés (S1, S2, S3), le placement interactif "
        "de fumée/feu à la souris, un mode manuel complet (8/2/4/6), ainsi que l'analyse en direct d'une photo "
        "importée (+ Upload Photo / Glisser-Déposer) ou d'un flux vidéo téléphone temps réel via DroidCam / IP Webcam (Cam Tel)."
    )
    sim_rows = []
    for s in metrics["sim"]:
        sim_rows.append(
            [
                f"Scénario {s['scenario_id']}",
                f"{s['steps_executed']} pas",
                f"{s['mq2_smoke_pct']} % (IR={s['flame_ir']}, {s['temp_c']}°C)",
                f"S={s['yolo_smoke_conf']} / F={s['yolo_fire_conf']} ({s['yolo_hits']})",
                s["final_action"],
                "ON" if s["alarm_active"] else "OFF",
            ]
        )
    add_styled_table(
        doc,
        ["Scénario", "Durée", "Capteurs finaux", "YOLOv8n (lissage)", "Décision Arbre", "Alarme"],
        sim_rows,
        col_widths=[2.4, 1.8, 3.8, 3.6, 3.4, 1.8],
    )
    add_figure(
        doc,
        FIGURES_DIR / "sim_scenario1_patrol.png",
        "Figure 8 — Scénario 1 : Patrouille autonome & évitement d'obstacles par 3× HC-SR04 (0 fausse alerte).",
        width_cm=15.8,
    )
    add_figure(
        doc,
        FIGURES_DIR / "sim_scenario2_smoke_alert.png",
        "Figure 9 — Scénario 2 : Diffusion de fumée (MQ-2 >= 54 %) + confirmation YOLOv8n (10/10) -> STOP_ALERT.",
        width_cm=15.8,
    )
    add_figure(
        doc,
        FIGURES_DIR / "sim_scenario3_fire_retreat.png",
        "Figure 10 — Scénario 3 : Feu critique (Flamme IR + T > 55 °C + YOLOv8n fire) -> RETREAT_SAFE & alarme active.",
        width_cm=15.8,
    )

    add_heading(doc, "B.8 Synthèse chiffrée des prototypes IA", level=2)
    add_styled_table(
        doc,
        ["Prototype", "Jeu de test & métriques mesurées", "Artefact exécutable"],
        [
            [
                "IA #1 : Vision YOLOv8n",
                f"D-Fire (4 306 img) : mAP@50 = {dfire_win['all_mAP50']*100:.2f} %, Recall danger = {dfire_img['hazard_recall']*100:.2f} %, "
                f"Faux positifs = {dfire_img['false_alarms']*100:.2f} %. CPU local : {yolo_loc['mean_latency_ms']:.1f} ms ({yolo_loc['mean_fps_cpu']:.1f} FPS).",
                "notebooks/optimize_yolov8n_dfire.ipynb\nai_vision/evaluate_prototype.py\nai_vision/weights/best.pt",
            ],
            [
                "IA #2 : Arbre de Décision",
                f"Dataset 6 000 éch. (test n=1 200) : Accuracy = {dt_cm['test_accuracy']*100:.2f} %, F1-macro = {dt_cm['test_f1_macro']:.4f}, "
                f"Recall sécurité = {dt_cm['safety_recall_retreat_stop']*100:.2f} %, {dt_cm['n_leaves']} feuilles, "
                f"{metrics['dt']['model_comparison'][0]['latency_us']:.1f} µs, {dt_cm['model_size_kb']:.1f} Ko.",
                "notebooks/movement_decision_tree.ipynb\nai_movement/train_decision_tree.py\nai_movement/models/movement_tree.joblib",
            ],
        ],
        col_widths=[3.6, 8.6, 4.8],
    )

    # --- SECTION C ---
    add_heading(doc, "Section C — Organisation du travail & Communication (4 pts)", level=1)
    add_heading(doc, "C.9 Dépôt Git structuré & Matrice RACI", level=2)
    doc.add_paragraph(
        "Le projet est versionné sous GitHub (https://github.com/Ellahemdana-cmyk/robotique , dossier first version/ sur main) "
        "avec une arborescence modulaire (notebooks/, ai_vision/, ai_movement/, simulation/, hardware/, data/, docs/) et des commits atomiques "
        "par pôle fonctionnel. Chaque membre dispose d'un périmètre propre tout en participant à la revue croisée avant intégration."
    )
    add_styled_table(
        doc,
        ["Membre", "Rôle", "Livrables principaux & traçabilité Git"],
        [[m, p, r] for m, p, r in TEAM_MEMBERS],
        col_widths=[3.8, 4.7, 8.5],
    )

    add_heading(doc, "C.10 Préparation à la soutenance & Maîtrise transversale", level=2)
    doc.add_paragraph(
        "Pour répondre à l'exigence d'évaluation (« un membre choisi au hasard explique une partie qu'il n'a pas faite »), "
        "le document `docs/GUIDE_SOUTENANCE_EQUIPE.md` synthétise chaque brique en 30 secondes ainsi que les 12 questions "
        "techniques probables de l'encadrant. Une démonstration complète de 5 minutes combine la présentation PowerPoint, "
        "le simulateur Pygame en direct et le schéma électrique Wokwi."
    )

    doc.save(str(OUT_DOCX))
    print(f"DOCX généré : {OUT_DOCX}")


def convert_or_build_pdf(metrics: dict) -> None:
    """Convertit DOCX -> PDF si Word/LibreOffice dispo, sinon génère un PDF ReportLab."""
    # 1. Essayer LibreOffice si installé
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if soffice:
        try:
            subprocess.run(
                [soffice, "--headless", "--convert-to", "pdf", "--outdir", str(DOCS_DIR), str(OUT_DOCX)],
                check=True,
                timeout=60,
            )
            if OUT_PDF.exists() and OUT_PDF.stat().st_size > 10000:
                print(f"PDF converti via LibreOffice : {OUT_PDF}")
                return
        except Exception:
            pass

    # 2. Fallback ReportLab haute qualité
    styles = getSampleStyleSheet()
    st_title = ParagraphStyle("T", parent=styles["Title"], fontSize=20, textColor=colors.HexColor("#0F172A"), spaceAfter=10)
    st_h1 = ParagraphStyle("H1", parent=styles["Heading1"], fontSize=14, textColor=colors.HexColor("#0284C7"), spaceBefore=12, spaceAfter=6)
    st_h2 = ParagraphStyle("H2", parent=styles["Heading2"], fontSize=11.5, textColor=colors.HexColor("#0F172A"), spaceBefore=8, spaceAfter=4)
    st_body = ParagraphStyle("B", parent=styles["Normal"], fontSize=9.6, leading=13.5, textColor=colors.HexColor("#1E293B"), spaceAfter=6)
    st_cap = ParagraphStyle("C", parent=styles["Italic"], fontSize=8.3, alignment=1, textColor=colors.HexColor("#475569"), spaceAfter=8)

    pdf = SimpleDocTemplate(str(OUT_PDF), pagesize=A4, leftMargin=1.7 * cm, rightMargin=1.7 * cm, topMargin=1.7 * cm, bottomMargin=1.7 * cm)
    story = []

    story.append(Paragraph("ESPRIT — 4e Année IA (G2 - 4IA4) | Module Robotique & IA", st_cap))
    story.append(Paragraph("Dossier de Suivi & Justifications Techniques<br/>Robot Détecteur de Fumée & Feu — Groupe Depthinkers", st_title))
    story.append(Paragraph("<b>Encadrant :</b> M. Bilel Charfi &nbsp;|&nbsp; <b>Date :</b> 10 décembre 2026", st_body))
    story.append(Spacer(1, 0.3 * cm))

    def rl_table(data: list[list[str]], widths: list[float]) -> Table:
        hdr_st = ParagraphStyle("HdrCell", fontSize=8.3, leading=10.5, fontName="Helvetica-Bold", textColor=colors.white)
        cell_st = ParagraphStyle("Cell", fontSize=8.3, leading=10.5, textColor=colors.HexColor("#1E293B"))
        wrapped = [
            [Paragraph(str(c), hdr_st if r_i == 0 else cell_st) for c in row]
            for r_i, row in enumerate(data)
        ]
        t = Table(wrapped, colWidths=[w * cm for w in widths], repeatRows=1)
        t.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#F8FAFC"), colors.white]),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        return t

    story.append(rl_table([["Membre", "Pôle", "Responsabilités"]] + [[m, p, r] for m, p, r in TEAM_MEMBERS], [3.5, 4.5, 9.4]))
    story.append(Spacer(1, 0.3 * cm))

    story.append(Paragraph("A.1 Contexte, Problématique & Objectif", st_h1))
    story.append(Paragraph(
        "Un détecteur fixe classique reste aveugle et statique. <b>Objectif :</b> concevoir, simuler et déployer un robot "
        "mobile autonome combinant capteurs embarqués (MQ-2, Flamme IR, DHT22, 3× HC-SR04), vision YOLOv8n sur Raspberry Pi "
        "et Arbre de Décision pour la navigation sécurisée.",
        st_body,
    ))

    story.append(Paragraph("A.2 Exigences Prioritaires (Fonctionnelles & Non Fonctionnelles)", st_h1))
    story.append(rl_table(
        [
            ["Code", "Exigence", "Cible chiffrée", "Prio"],
            ["EF1–EF2", "Patrouille sans collision & détection fumée MQ-2", "Obstacle < 35 cm ; MQ-2 >= 54 % (550/1023)", "P0"],
            ["EF3–EF4", "Confirmation vision YOLOv8n & recul sur feu IR/T°", "Lissage 5/10 frames ; IR ou T >= 55 °C -> recul", "P0"],
            ["ENF1", "Performance vision D-Fire", "Recall danger >= 90 % ; FP <= 3 %", "P0"],
            ["ENF2–ENF4", "Réactivité & Sécurité", "Arbre < 1 ms ; alim séparée ; SafetyOverride", "P0"],
        ],
        [2.2, 6.2, 7.4, 1.6],
    ))

    story.append(PageBreak())
    story.append(Paragraph("A.3 Architecture Matérielle & Logicielle Double IA", st_h1))
    for fname, cap in [
        ("architecture_materielle.png", "Figure 1 — Architecture matérielle (Raspberry Pi + Arduino/ESP8266 + capteurs + alim séparée)."),
        ("architecture_logicielle_ia.png", "Figure 2 — Pipeline logiciel fusionnant YOLOv8n et capteurs vers l'Arbre de Décision."),
    ]:
        p = FIGURES_DIR / fname
        if p.exists():
            story.append(KeepTogether([
                RLImage(str(p), width=16.5 * cm, height=9.4 * cm, kind="proportional"),
                Paragraph(cap, st_cap),
            ]))

    story.append(PageBreak())
    story.append(Paragraph("A.4.1 Sources, Liens &amp; Analyse Exploratoire des Datasets", st_h1))
    story.append(Paragraph(
        "<b>• D-Fire officiel (Gaia) :</b> <a href=\"https://github.com/gaiasd/DFireDataset\" color=\"#0284C7\"><u>https://github.com/gaiasd/DFireDataset</u></a><br/>"
        "<b>• Distribution Kaggle YOLO :</b> <a href=\"https://www.kaggle.com/datasets/sayedgamal99/smoke-fire-detection-yolo\" color=\"#0284C7\"><u>https://www.kaggle.com/datasets/sayedgamal99/smoke-fire-detection-yolo</u></a><br/>"
        "<b>• Référence baseline YOLOv8n :</b> <a href=\"https://github.com/KrishSharma1903/fire-smoke-detection\" color=\"#0284C7\"><u>https://github.com/KrishSharma1903/fire-smoke-detection</u></a><br/>"
        "<b>• Dataset Capteurs+Vision (projet) :</b> <a href=\"https://github.com/Ellahemdana-cmyk/robotique\" color=\"#0284C7\"><u>https://github.com/Ellahemdana-cmyk/robotique</u></a> (<i>first version/data/robot_movement_dataset.csv</i>)",
        st_body,
    ))
    story.append(rl_table(
        [
            ["Split D-Fire", "Images (% total)", "Background / Sain", "Boîtes smoke (img)", "Boîtes fire (img)", "Manquants"],
            ["Train", "14 122 (65,6 %)", "6 458 (45,7 %)", "7 794 (6 894)", "9 638 (3 828)", "0"],
            ["Val", "3 099 (14,4 %)", "1 375 (44,4 %)", "1 756 (1 550)", "2 176 (879)", "0"],
            ["Test", "4 306 (20,0 %)", "2 005 (46,6 %)", "2 315 (2 081)", "2 878 (1 115)", "0"],
            ["Total", "21 527 (100 %)", "9 838 (45,7 %)", "11 865 (10 525)", "14 692 (5 822)", "0"],
        ],
        [2.0, 2.9, 2.9, 3.7, 3.7, 2.2],
    ))
    story.append(Spacer(1, 0.25 * cm))
    story.append(Paragraph(
        "<b>Constats EDA &amp; Prétraitements :</b> (1) <b>45,7 %</b> d'images négatives difficiles (nuages, soleil, décors) limitant les fausses alarmes à 1,55 % ; "
        "(2) <b>Déséquilibre fire/smoke</b> en train (27,1 % d'images feu, 2,52 boîtes/img) corrigé par <b>+1 914 images</b> de petits feux sur-échantillonnées en Stage 1 ; "
        "(3) <b>Sanitisation [0, 1]</b> appliquée sur train/val après détection de 4 labels hors-bornes sur test (ex. WEB10769.jpg [1.0297], test gardé intact) et <i>flipud=0.0</i>.<br/>"
        "<b>Dataset Capteurs+Vision (6 000 éch. × 10 col., 0 NaN) :</b> parfaitement équilibré (<b>1 000/classe</b> × 6 actions, split stratifié 80/20 + CV 5-fold), "
        "avec MQ-2 de 0 à 100 % (Q3 = 54,0 %, aligné sur le seuil 54 %), Temp 18,0–93,9 °C, Flamme IR à 9 % et HC-SR04 sur 4–296 cm.",
        st_body,
    ))
    story.append(Spacer(1, 0.2 * cm))
    story.append(KeepTogether([
        RLImage(str(FIGURES_DIR / "dataset_analysis.png"), width=16.8 * cm, height=5.8 * cm, kind="proportional"),
        Paragraph("Figure 3 — Analyse exploratoire des datasets D-Fire (21 527 images) et Capteurs+Vision (6 000 éch.).", st_cap),
    ]))

    story.append(PageBreak())
    dfire_win = metrics["dfire"]["test_box"]["winner"]
    dfire_img = next(r for r in metrics["dfire"]["test_image_comparison"] if r["model"] == "Stage 1" and r["profile"] == "baseline_tuned_0.30_0.35")
    yolo_loc = metrics["yolo_local"]
    dt_cm = metrics["dt"]["chosen_model"]

    story.append(Paragraph("A.4 &amp; B.8 Prototypes IA &amp; Justifications Chiffrées", st_h1))
    story.append(Paragraph(
        f"<b>IA #1 — YOLOv8n (Raspberry Pi, D-Fire) :</b> mAP@50 = {dfire_win['all_mAP50']*100:.2f} %, "
        f"Recall danger (0.30/0.35) = {dfire_img['hazard_recall']*100:.2f} %, Fausses alarmes = {dfire_img['false_alarms']*100:.2f} %. "
        f"Benchmark CPU local : {yolo_loc['mean_latency_ms']:.1f} ms ({yolo_loc['mean_fps_cpu']:.1f} FPS).",
        st_body,
    ))
    story.append(KeepTogether([
        RLImage(str(FIGURES_DIR / "yolo_prototype_grid.png"), width=16.0 * cm, height=10.3 * cm, kind="proportional"),
        Paragraph("Figure 4 — Détection YOLOv8n sur scènes test (Feu+Fumée, Fumée seule, Saine, Coucher de soleil).", st_cap),
    ]))

    story.append(Paragraph(
        f"<b>IA #2 — Arbre de Décision (max_depth={dt_cm['max_depth_limit']}) :</b> Accuracy = {dt_cm['test_accuracy']*100:.2f} %, "
        f"F1-macro = {dt_cm['test_f1_macro']:.4f}, Recall sécurité = {dt_cm['safety_recall_retreat_stop']*100:.2f} %, "
        f"{dt_cm['n_leaves']} feuilles, {dt_cm['model_size_kb']:.1f} Ko, ~{metrics['dt']['model_comparison'][0]['latency_us']:.0f} µs/prédiction (export C possible vers Arduino).",
        st_body,
    ))
    story.append(rl_table(
        [["Modèle comparé", "Accuracy Test", "CV 5-fold", "Recall Sécurité", "Latence", "Taille"]]
        + [
            [r["label_flat"], f"{r['test_accuracy']*100:.2f}%", f"{r['cv5_mean']*100:.2f}%", f"{r['safety_recall']*100:.2f}%", f"{r['latency_us']:.0f} µs", f"{r['size_kb']:.1f} Ko"]
            for r in metrics["dt"]["model_comparison"]
        ],
        [5.6, 2.3, 2.3, 2.6, 2.3, 2.3],
    ))
    story.append(Spacer(1, 0.25 * cm))
    story.append(KeepTogether([
        RLImage(str(FIGURES_DIR / "dt_model_comparison.png"), width=16.0 * cm, height=6.9 * cm, kind="proportional"),
        Paragraph("Figure 5 — Étude de profondeur et benchmark comparatif (Arbre vs MLP, Random Forest, KNN).", st_cap),
    ]))

    story.append(PageBreak())
    story.append(Paragraph("B.6 &amp; B.7 Simulation Pygame 2D + Wokwi (3 Scénarios Validés)", st_h1))
    story.append(Paragraph(
        "<b>Justification :</b> Pygame 2D permet de faire tourner en boucle fermée les vrais modèles YOLOv8n et Arbre de Décision "
        "avec diffusion 2D de fumée et 3× HC-SR04 ; Wokwi valide en parallèle le câblage Arduino, les tensions et les trames JSON 115200 bauds.",
        st_body,
    ))
    story.append(rl_table(
        [["Scénario", "Pas", "Capteurs", "YOLOv8n", "Décision finale", "Alarme"]]
        + [
            [f"S{s['scenario_id']}", str(s["steps_executed"]), f"MQ2={s['mq2_smoke_pct']}% IR={s['flame_ir']} T={s['temp_c']}°C", f"S={s['yolo_smoke_conf']} F={s['yolo_fire_conf']}", s["final_action"], "ON" if s["alarm_active"] else "OFF"]
            for s in metrics["sim"]
        ],
        [1.8, 1.4, 4.8, 3.6, 3.8, 2.0],
    ))
    story.append(Spacer(1, 0.2 * cm))
    for fn, cap in [
        ("sim_scenario2_smoke_alert.png", "Figure 6 — Scénario 2 : Fumée détectée (MQ-2 >= 54 %) + YOLOv8n (10/10) -> STOP_ALERT."),
        ("sim_scenario3_fire_retreat.png", "Figure 7 — Scénario 3 : Feu critique (Flamme IR + YOLOv8n Fire) -> RETREAT_SAFE."),
    ]:
        story.append(KeepTogether([
            RLImage(str(FIGURES_DIR / fn), width=14.6 * cm, height=8.0 * cm, kind="proportional"),
            Paragraph(cap, st_cap),
        ]))

    story.append(KeepTogether([
        Paragraph("C.9 &amp; C.10 Organisation Git, Équipe &amp; Soutenance", st_h1),
        Paragraph(
            "Le dépôt GitHub officiel (<a href=\"https://github.com/Ellahemdana-cmyk/robotique\" color=\"#0284C7\"><u>https://github.com/Ellahemdana-cmyk/robotique</u></a>, dossier <i>first version/</i>) est structuré par pôles (<i>notebooks/</i>, <i>ai_vision/</i>, <i>ai_movement/</i>, <i>simulation/</i>, <i>hardware/</i>, <i>docs/</i>). "
            "Chaque membre dispose du guide <i>docs/GUIDE_SOUTENANCE_EQUIPE.md</i> afin de pouvoir expliquer n'importe quelle brique lors du suivi.",
            st_body,
        ),
    ]))

    pdf.build(story)
    print(f"PDF généré via ReportLab : {OUT_PDF}")


def build_pptx(metrics: dict) -> None:
    """Construit la présentation 16:9 de 12 slides mappée à la grille de suivi."""
    prs = Presentation()
    prs.slide_width = PptxInches(13.333)
    prs.slide_height = PptxInches(7.5)
    blank_layout = prs.slide_layouts[6]

    C_NAVY = PptxRGB(15, 23, 42)
    C_BLUE = PptxRGB(2, 132, 199)
    C_ORANGE = PptxRGB(234, 88, 12)
    C_GREEN = PptxRGB(22, 163, 74)
    C_SLATE = PptxRGB(71, 85, 105)
    C_DARK = PptxRGB(30, 41, 59)
    C_BG = PptxRGB(248, 250, 252)
    C_WHITE = PptxRGB(255, 255, 255)

    def style_bg(slide, color=C_BG):
        bg = slide.background
        fill = bg.fill
        fill.solid()
        fill.fore_color.rgb = color

    def add_header(slide, title: str, tag: str):
        style_bg(slide)
        bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, PptxInches(0), PptxInches(0), PptxInches(13.333), PptxInches(0.95))
        bar.fill.solid()
        bar.fill.fore_color.rgb = C_NAVY
        bar.line.fill.background()

        tf = bar.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        p.text = f"  {title}"
        p.font.size = PptxPt(24)
        p.font.bold = True
        p.font.color.rgb = C_WHITE

        badge = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, PptxInches(10.6), PptxInches(0.20), PptxInches(2.45), PptxInches(0.52))
        badge.fill.solid()
        badge.fill.fore_color.rgb = C_BLUE
        badge.line.fill.background()
        btf = badge.text_frame
        bp = btf.paragraphs[0]
        bp.alignment = PP_ALIGN.CENTER
        bp.text = tag
        bp.font.size = PptxPt(13)
        bp.font.bold = True
        bp.font.color.rgb = C_WHITE

        ftr = slide.shapes.add_textbox(PptxInches(0.4), PptxInches(7.12), PptxInches(12.5), PptxInches(0.32))
        fp = ftr.text_frame.paragraphs[0]
        fp.text = "Groupe Depthinkers (G2 - 4IA4)  |  ESPRIT — Robotique et IA  |  Encadrant : M. Bilel Charfi"
        fp.font.size = PptxPt(10)
        fp.font.color.rgb = C_SLATE

    def add_card(slide, left: float, top: float, w: float, h: float, title: str, bullets: list[str], accent=C_BLUE):
        box = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, PptxInches(left), PptxInches(top), PptxInches(w), PptxInches(h))
        box.fill.solid()
        box.fill.fore_color.rgb = C_WHITE
        box.line.color.rgb = accent
        box.line.width = PptxPt(1.5)

        tb = slide.shapes.add_textbox(PptxInches(left + 0.18), PptxInches(top + 0.14), PptxInches(w - 0.36), PptxInches(h - 0.25))
        tf = tb.text_frame
        tf.word_wrap = True
        p0 = tf.paragraphs[0]
        p0.text = title
        p0.font.size = PptxPt(16)
        p0.font.bold = True
        p0.font.color.rgb = accent
        p0.space_after = PptxPt(6)

        for b in bullets:
            p = tf.add_paragraph()
            p.text = f"• {b}"
            p.font.size = PptxPt(13)
            p.font.color.rgb = C_DARK
            p.space_after = PptxPt(4)

    # Slide 1 : Titre
    s1 = prs.slides.add_slide(blank_layout)
    style_bg(s1, C_NAVY)
    acc = s1.shapes.add_shape(MSO_SHAPE.RECTANGLE, PptxInches(0), PptxInches(0), PptxInches(0.32), PptxInches(7.5))
    acc.fill.solid()
    acc.fill.fore_color.rgb = C_BLUE
    acc.line.fill.background()

    tb1 = s1.shapes.add_textbox(PptxInches(0.9), PptxInches(1.3), PptxInches(11.5), PptxInches(4.8))
    tf1 = tb1.text_frame
    tf1.word_wrap = True
    p = tf1.paragraphs[0]
    p.text = "ESPRIT — 4e Année IA (G2 - 4IA4)  ·  Module Robotique et IA"
    p.font.size = PptxPt(16)
    p.font.bold = True
    p.font.color.rgb = PptxRGB(56, 189, 248)
    p.space_after = PptxPt(18)

    p2 = tf1.add_paragraph()
    p2.text = "Robot Mobile Autonome de Détection de Fumée & Feu"
    p2.font.size = PptxPt(38)
    p2.font.bold = True
    p2.font.color.rgb = C_WHITE
    p2.space_after = PptxPt(16)

    p3 = tf1.add_paragraph()
    p3.text = "Capteurs Embarqués (MQ-2, Flamme IR, HC-SR04, DHT22)\n+ Vision YOLOv8n (Raspberry Pi) + Arbre de Décision (Navigation)"
    p3.font.size = PptxPt(20)
    p3.font.color.rgb = PptxRGB(203, 213, 225)
    p3.space_after = PptxPt(34)

    p4 = tf1.add_paragraph()
    p4.text = "Groupe Depthinkers : Khaoula Riahi, Eya Jallouli, Ella Hemdana, Ilyes Zaabouti, Iyed Rabhi, Ahmed Hbaieb\nEncadrant : M. Bilel Charfi   |   Point de suivi — 10 décembre 2026"
    p4.font.size = PptxPt(15)
    p4.font.color.rgb = PptxRGB(148, 163, 184)

    # Slide 2 : Contexte & Objectif
    s2 = prs.slides.add_slide(blank_layout)
    add_header(s2, "Contexte, Problématique & Objectif", "Critère A.1")
    add_card(s2, 0.55, 1.35, 5.9, 3.3, "Problème identifié", [
        "Les détecteurs fixes au plafond sont statiques : zones d'ombre dans les ateliers/entrepôts.",
        "Un seul capteur gaz souffre de fausses alertes (vapeur, poussière) sans confirmation visuelle.",
        "Aucune capacité d'approche prudente, de vérification ou d'évitement autonome.",
    ], accent=C_ORANGE)
    add_card(s2, 6.85, 1.35, 5.9, 3.3, "Utilisateurs & Bénéfices", [
        "Responsables sécurité bâtiment, techniciens de maintenance, laboratoires & dépôts.",
        "Double confirmation physique + caméra avant d'alerter.",
        "Alerte sonore locale hors ligne + JSON Wi-Fi temps réel sur smartphone/PC.",
    ], accent=C_BLUE)
    add_card(s2, 0.55, 4.95, 12.2, 1.8, "Objectif du projet en une phrase", [
        "Concevoir, simuler et déployer un robot mobile autonome patrouillant sans collision, détectant précocement "
        "fumée et feu via capteurs embarqués + YOLOv8n sur Raspberry Pi, et pilotant ses manœuvres sûres par Arbre de Décision."
    ], accent=C_GREEN)

    # Slide 3 : Exigences
    s3 = prs.slides.add_slide(blank_layout)
    add_header(s3, "Exigences Fonctionnelles & Non Fonctionnelles", "Critère A.2")
    add_card(s3, 0.55, 1.35, 6.0, 5.4, "Exigences Fonctionnelles (EF)", [
        "[P0] EF1 : Patrouille et évitement d'obstacles (< 35 cm) via 3× HC-SR04.",
        "[P0] EF2 : Détection gaz/fumée MQ-2 (seuil calibré 550/1023 ≈ 54 %).",
        "[P0] EF3 : Confirmation visuelle YOLOv8n avec lissage temporel 5/10 frames.",
        "[P0] EF4 : Détection flamme IR (D2 actif LOW) + DHT22 (>= 55 °C) -> recul.",
        "[P1] EF5 : Alarme locale Buzzer/LED + endpoint HTTP JSON /data.",
        "[P1] EF6 : Validation complète en simulation Pygame 2D + circuit Wokwi.",
    ], accent=C_BLUE)
    add_card(s3, 6.8, 1.35, 5.95, 5.4, "Exigences Non Fonctionnelles (ENF)", [
        "[P0] ENF1 Précision : Recall danger >= 90 % et fausses alarmes <= 3 %.",
        "[P0] ENF2 Temps réel : Arbre de Décision < 1 ms ; boucle complète < 150 ms.",
        "[P1] ENF3 Autonomie : >= 45 min avec alimentations logique & puissance séparées.",
        "[P0] ENF4 Sécurité : Couche SafetyOverride prioritaire si flamme proche (< 85 cm).",
        "[P1] ENF5 Maintenabilité : Règles décisionnelles auditables + dépôt Git structuré.",
    ], accent=C_GREEN)

    # Slide 4 : Architecture Matérielle
    s4 = prs.slides.add_slide(blank_layout)
    add_header(s4, "Architecture Matérielle & Capteurs Embarqués", "Critère A.3")
    s4.shapes.add_picture(str(FIGURES_DIR / "architecture_materielle.png"), PptxInches(0.45), PptxInches(1.12), width=PptxInches(9.15))
    add_card(s4, 9.75, 1.25, 3.25, 5.55, "Justifications clés", [
        "RPi 4/5 : seule à exécuter YOLOv8n en temps réel.",
        "Arduino/ESP8266 : ADC 10 bits pour MQ-2 + timing HC-SR04 + Wi-Fi AP.",
        "Alim séparée : protège la RPi des chutes de tension moteurs.",
        "Buzzer/LED : alerte immédiate même sans Wi-Fi.",
    ], accent=C_BLUE)

    # Slide 5 : Architecture Logicielle
    s5 = prs.slides.add_slide(blank_layout)
    add_header(s5, "Architecture Logicielle & Pipeline Double IA", "Critère A.3")
    s5.shapes.add_picture(str(FIGURES_DIR / "architecture_logicielle_ia.png"), PptxInches(0.45), PptxInches(1.12), width=PptxInches(9.15))
    add_card(s5, 9.75, 1.25, 3.25, 5.55, "Rôle des 2 modèles", [
        "IA #1 (YOLOv8n) : comprend la scène visuelle et localise le foyer (offset X).",
        "Lissage 5/10 : bloque les reflets/bruits isolés.",
        "IA #2 (Arbre) : fusionne 9 signaux (capteurs + vision) en 200 µs.",
        "SafetyOverride : garantit RETREAT_SAFE en urgence.",
    ], accent=C_ORANGE)

    # Slide 6 : Analyse & Sources des Datasets
    s6_ds = prs.slides.add_slide(blank_layout)
    add_header(s6_ds, "Analyse & Sources des Datasets (D-Fire & Capteurs)", "Critère A.4")
    s6_ds.shapes.add_picture(str(FIGURES_DIR / "dataset_analysis.png"), PptxInches(1.26), PptxInches(1.02), width=PptxInches(10.8))
    add_card(s6_ds, 0.45, 4.78, 6.05, 2.26, "Sources & Liens Officiels", [
        "D-Fire (Gaia) : github.com/gaiasd/DFireDataset",
        "Kaggle YOLO : kaggle.com/datasets/sayedgamal99/smoke-fire-detection-yolo",
        "Baseline : github.com/KrishSharma1903/fire-smoke-detection",
        "Capteurs CSV : github.com/Ellahemdana-cmyk/robotique (first version/)",
    ], accent=C_BLUE)
    add_card(s6_ds, 6.75, 4.78, 6.13, 2.26, "Constats EDA & Prétraitements", [
        "D-Fire : 21 527 img (14 122 / 3 099 / 4 306), 45,7 % background, 0 manquant.",
        "Fire sous-représenté (27,1 % train) -> +1 914 petits feux (Stage 1).",
        "Sanitisation boîtes [0, 1] sur train/val (test intact) + flipud=0.0.",
        "Capteurs : 6 000 éch. (1 000/classe), 0 NaN, MQ-2 Q3=54 %, split 80/20.",
    ], accent=C_GREEN)

    # Slide 7 : IA #1 YOLOv8n
    dfire_win = metrics["dfire"]["test_box"]["winner"]
    dfire_img = next(r for r in metrics["dfire"]["test_image_comparison"] if r["model"] == "Stage 1" and r["profile"] == "baseline_tuned_0.30_0.35")
    yolo_loc = metrics["yolo_local"]
    s6 = prs.slides.add_slide(blank_layout)
    add_header(s6, "Prototype IA #1 : Vision YOLOv8n (D-Fire)", "Critères A.4 / B.8")
    s6.shapes.add_picture(str(FIGURES_DIR / "yolo_prototype_grid.png"), PptxInches(0.4), PptxInches(1.12), width=PptxInches(8.2))
    add_card(s6, 8.8, 1.25, 4.2, 5.55, "Résultats mesurés", [
        f"Dataset D-Fire (test 4 306 images) :",
        f"mAP@50 global = {dfire_win['all_mAP50']*100:.2f} % (smoke 83.1 %, fire 72.0 %).",
        f"Recall danger (0.30/0.35) = {dfire_img['hazard_recall']*100:.2f} %.",
        f"Fausses alarmes vides = {dfire_img['false_alarms']*100:.2f} %.",
        f"Test CPU local : {yolo_loc['mean_latency_ms']:.1f} ms ({yolo_loc['mean_fps_cpu']:.1f} FPS).",
        "0 faux positif sur scène saine & coucher de soleil.",
        "Exporté en ONNX & NCNN pour Raspberry Pi.",
    ], accent=C_ORANGE)

    # Slide 7 : IA #2 Arbre de Décision
    dt_cm = metrics["dt"]["chosen_model"]
    dt_comp = metrics["dt"]["model_comparison"]
    s7 = prs.slides.add_slide(blank_layout)
    add_header(s7, "Prototype IA #2 : Arbre de Décision (Mouvement)", "Critères A.4 / B.8")
    s7.shapes.add_picture(str(FIGURES_DIR / "dt_model_comparison.png"), PptxInches(0.4), PptxInches(1.2), width=PptxInches(8.2))
    s7.shapes.add_picture(str(FIGURES_DIR / "dt_feature_importance.png"), PptxInches(8.75), PptxInches(1.2), width=PptxInches(4.25))
    add_card(s7, 0.4, 5.0, 12.6, 1.95, f"Pourquoi l'Arbre de Décision (depth={dt_cm['actual_depth']}, {dt_cm['n_leaves']} feuilles) plutôt que MLP / Random Forest ?", [
        f"Accuracy Test = {dt_cm['test_accuracy']*100:.2f} % | F1-macro = {dt_cm['test_f1_macro']:.4f} | Recall sécurité (Retreat/Stop) = {dt_cm['safety_recall_retreat_stop']*100:.2f} %.",
        f"Ultra-rapide ({dt_comp[0]['latency_us']:.1f} µs vs {dt_comp[1]['latency_us']:.0f} µs MLP et {dt_comp[2]['latency_us']:.0f} µs RF) et compact ({dt_cm['model_size_kb']:.1f} Ko), 100 % explicable et exporté en C pur."
    ], accent=C_GREEN)

    # Slide 8 : Choix Simulation
    s8 = prs.slides.add_slide(blank_layout)
    add_header(s8, "Choix Justifié de l'Outil de Simulation", "Critère B.6")
    add_card(s8, 0.55, 1.35, 4.0, 5.4, "Pygame 2D (Système complet)", [
        "Exécute nos vrais modèles YOLOv8n (.pt) et Arbre (.joblib) en boucle fermée.",
        "Simule diffusion de fumée 2D (MQ-2), ligne de vue Flamme IR, DHT22 et 3× HC-SR04.",
        "Démonstration interactive devant l'encadrant (souris + 3 scénarios).",
    ], accent=C_BLUE)
    add_card(s8, 4.75, 1.35, 4.0, 5.4, "Wokwi (Validation électronique)", [
        "Câblage exact Arduino Uno + MQ-2 + HC-SR04 + interrupteur IR + LED/Buzzer.",
        "Génère les trames JSON UART à 115200 bauds.",
        "Complément idéal à Pygame avant montage réel sur châssis.",
    ], accent=C_GREEN)
    add_card(s8, 8.95, 1.35, 3.85, 5.4, "Pourquoi pas Webots / Tinkercad seul ?", [
        "Tinkercad : pas de Python/YOLOv8n ni de robotique 2D multi-capteurs.",
        "Webots/Gazebo : lourd à configurer pour S4 et sans modèle fumée gaz léger.",
        "Le duo Pygame + Wokwi couvre 100 % du cahier des charges dès le suivi.",
    ], accent=C_SLATE)

    # Slide 9 : 3 Scénarios
    s9 = prs.slides.add_slide(blank_layout)
    add_header(s9, "Démonstration : 3 Scénarios Simulés Validés", "Critère B.7")
    figs = [
        ("sim_scenario1_patrol.png", f"S1 — Patrouille & Évitement\nAction : {metrics['sim'][0]['final_action']} | Alarme OFF"),
        ("sim_scenario2_smoke_alert.png", f"S2 — Fumée + YOLOv8n (10/10)\nMQ2={metrics['sim'][1]['mq2_smoke_pct']}% -> {metrics['sim'][1]['final_action']}"),
        ("sim_scenario3_fire_retreat.png", f"S3 — Feu Critique (IR + YOLO Fire)\nT={metrics['sim'][2]['temp_c']}°C -> {metrics['sim'][2]['final_action']}"),
    ]
    for idx, (fn, cap) in enumerate(figs):
        lx = 0.38 + idx * 4.25
        s9.shapes.add_picture(str(FIGURES_DIR / fn), PptxInches(lx), PptxInches(1.28), width=PptxInches(4.08))
        tb = s9.shapes.add_textbox(PptxInches(lx), PptxInches(3.95), PptxInches(4.08), PptxInches(1.0))
        tf = tb.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        p.text = cap
        p.font.size = PptxPt(13)
        p.font.bold = True
        p.font.color.rgb = C_NAVY
    add_card(s9, 0.38, 5.15, 12.58, 1.75, "Validation interactive en direct (simulation/robot_sim.py)", [
        "En démo : boutons S1/S2/S3, clic G/D (fumée/feu), pilotage manuel [8/2/4/6], [+ Upload Photo (U)] / glisser-déposer, "
        "et [Cam Tel (L)] pour analyser en direct la caméra du téléphone (DroidCam / IP Webcam) avec YOLOv8n + Arbre de Décision."
    ], accent=C_BLUE)

    # Slide 11 : Organisation Git & Équipe
    s10 = prs.slides.add_slide(blank_layout)
    add_header(s10, "Organisation Git & Répartition Depthinkers", "Critère C.9")
    add_card(s10, 0.5, 1.3, 6.2, 5.5, "Répartition des 6 membres (G2 - 4IA4)", [
        f"{m} ({p}) : {r}" for m, p, r in TEAM_MEMBERS
    ], accent=C_BLUE)
    add_card(s10, 6.95, 1.3, 5.85, 5.5, "Structure du dépôt Git & Qualité", [
        "GitHub : github.com/Ellahemdana-cmyk/robotique (first version/)",
        "notebooks/ : optimize_yolov8n_dfire.ipynb & movement_decision_tree.ipynb.",
        "ai_vision/ : poids (.pt, .onnx, ncnn), evaluate & noeud RPi.",
        "ai_movement/ : générateur 6 000 éch., benchmark, Arbre + C.",
        "simulation/ : simulateur Pygame 2D (Photo + Cam Tel) + Wokwi.",
        "hardware/ : BOM chiffrée + câblage ESP8266/Arduino.",
        "docs/ : cahier des charges, justifications, EDA & guide soutenance.",
    ], accent=C_GREEN)

    # Slide 11 : Feuille de route & Conclusion
    s11 = prs.slides.add_slide(blank_layout)
    add_header(s11, "Synthèse, Limites & Feuille de Route (S5 – S7)", "Critère C.10")
    add_card(s11, 0.55, 1.35, 5.9, 5.4, "Acquis validés à ce stade", [
        "Cahier des charges complet, exigences priorisées et schémas validés.",
        f"IA #1 YOLOv8n opérationnelle ({dfire_img['hazard_recall']*100:.2f} % rappel D-Fire).",
        f"IA #2 Arbre de Décision ({dt_cm['test_accuracy']*100:.2f} % Accuracy, {dt_cm['model_size_kb']:.1f} Ko).",
        "Simulateur Pygame 2D + circuit Wokwi exécutant les 3 scénarios.",
        "Guide croisé d'équipe pour maîtrise transversale.",
    ], accent=C_GREEN)
    add_card(s11, 6.8, 1.35, 5.95, 5.4, "Limites actuelles & Prochaines étapes", [
        "Limite : caméra simulée basée sur frames D-Fire + cinématique 2D.",
        "S5 : Assemblage châssis 2WD/4WD, câblage L298N + capteurs + alim séparée.",
        "S6 : Déploiement best_ncnn_640 sur Raspberry Pi + calibration MQ-2 en salle.",
        "S7 : Tests terrain complets + rapport final + vidéo secours.",
    ], accent=C_ORANGE)

    prs.save(str(OUT_PPTX))
    print(f"PPTX généré ({len(prs.slides)} slides) : {OUT_PPTX}")


def main() -> None:
    metrics = load_metrics()
    build_docx(metrics)
    convert_or_build_pdf(metrics)
    build_pptx(metrics)


if __name__ == "__main__":
    main()
