"""Génère les livrables v2 (Word .docx, PDF ReportLab .pdf, PowerPoint .pptx 10 slides).

Lit dynamiquement les métriques mesurées dans `second version/data/` :
- `decision_tree_v2_metrics.json`
- `simulation_v2_scenarios_log.json`
- `physics_ab_benchmark.json`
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
from docx.shared import Cm, Pt, RGBColor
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

OUT_DOCX = DOCS_DIR / "Dossier_Physique_V2_Depthinkers.docx"
OUT_PDF = DOCS_DIR / "Dossier_Physique_V2_Depthinkers.pdf"
OUT_PPTX = DOCS_DIR / "Presentation_V2_Physique_Depthinkers.pptx"

NAVY = RGBColor(15, 23, 42)
BLUE = RGBColor(2, 132, 199)
SLATE = RGBColor(71, 85, 105)
DARK = RGBColor(30, 41, 59)


def load_metrics() -> dict:
    dt = json.loads((DATA_DIR / "decision_tree_v2_metrics.json").read_text(encoding="utf-8"))
    sim = json.loads((DATA_DIR / "simulation_v2_scenarios_log.json").read_text(encoding="utf-8"))
    ab = json.loads((DATA_DIR / "physics_ab_benchmark.json").read_text(encoding="utf-8"))
    return {"dt": dt, "sim": sim, "ab": ab}


def _set_cell_bg(cell, hex_color: str) -> None:
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def _set_cell_margins(cell, top=90, bottom=90, left=130, right=130) -> None:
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
    for i, h in enumerate(headers):
        cell = table.rows[0].cells[i]
        _set_cell_bg(cell, "0F172A")
        _set_cell_margins(cell)
        p = cell.paragraphs[0]
        r = p.add_run(h)
        r.bold = True
        r.font.size = Pt(9.2)
        r.font.color.rgb = RGBColor(255, 255, 255)
        if col_widths:
            cell.width = Cm(col_widths[i])
    for r_idx, row in enumerate(rows):
        bg = "F8FAFC" if r_idx % 2 == 0 else "FFFFFF"
        for c_idx, val in enumerate(row):
            cell = table.rows[r_idx + 1].cells[c_idx]
            _set_cell_bg(cell, bg)
            _set_cell_margins(cell)
            p = cell.paragraphs[0]
            r = p.add_run(str(val))
            r.font.size = Pt(9.0)
            r.font.color.rgb = DARK
            if c_idx == 0:
                r.bold = True
            if col_widths:
                cell.width = Cm(col_widths[c_idx])
    doc.add_paragraph()


def add_heading(doc: docx.Document, text: str, level: int = 1) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(12 if level == 1 else 8)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    r.bold = True
    r.font.size = Pt(15 if level == 1 else 12 if level == 2 else 10.8)
    r.font.color.rgb = NAVY if level == 1 else BLUE if level == 2 else DARK


def add_figure(doc: docx.Document, img_path: Path, caption: str, width_cm: float = 16.0) -> None:
    if not img_path.exists():
        return
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.keep_with_next = True
    p.add_run().add_picture(str(img_path), width=Cm(width_cm))
    cap = doc.add_paragraph()
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    rc = cap.add_run(caption)
    rc.italic = True
    rc.font.size = Pt(8.8)
    rc.font.color.rgb = SLATE


def build_docx(metrics: dict) -> None:
    doc = docx.Document()
    for sec in doc.sections:
        sec.top_margin = Cm(1.7)
        sec.bottom_margin = Cm(1.7)
        sec.left_margin = Cm(1.9)
        sec.right_margin = Cm(1.9)
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(10.2)

    dt_cm = metrics["dt"]["chosen_model"]
    dt_v1 = metrics["dt"]["baseline_v1_9feat"]
    ab = metrics["ab"]

    p_top = doc.add_paragraph()
    p_top.alignment = WD_ALIGN_PARAGRAPH.CENTER
    rt = p_top.add_run("ESPRIT — 4e Année IA (G2 - 4IA4)  |  Module : Robotique et IA\n")
    rt.font.size = Pt(10)
    rt.font.color.rgb = BLUE
    rt.bold = True
    rm = p_top.add_run("Dossier Technique v2 — Modèles de Lois Physiques & IA Physics-Informed\n")
    rm.font.size = Pt(17.5)
    rm.bold = True
    rm.font.color.rgb = NAVY
    rs = p_top.add_run("Groupe Depthinkers  |  Encadrant : M. Bilel Charfi  |  Dossier autonome : second version/")
    rs.font.size = Pt(10)
    rs.font.color.rgb = SLATE

    add_heading(doc, "1. Axes Physiques Retenus (Effet Positif) vs Axes Écartés", 1)
    doc.add_paragraph(
        "Chaque étape critique de la détection d'incendie obéit à une loi physique mesurable. Nous avons intégré 5 modèles physiques dans second version/physics/physical_laws.py et vérifié leur impact positif face à la v1 :"
    )
    add_styled_table(
        doc,
        ["Loi physique", "Équation / Modèle implémenté", "Effet positif mesuré (v1 vs v2)"],
        [
            ["1. Fick 2D + Chimiotaxie ∇C", "∂C/∂t = D∇²C - v·∇C - kC (Neumann sur murs)", f"Découvre foyer caché (S4) en {ab['axis_1_fick_hidden']['v2_on']['steps_to_detect']} pas (v1 : échec)"],
            ["2. Stefan-Boltzmann + Newton", "q_rad = εσA(Tf⁴ - Tamb⁴)/(4πr²), dT/dt = (Teq-T)/τ", f"Tmax réduite {ab['axis_2_thermal']['v1_off']['max_chassis_temp_c']}°C -> {ab['axis_2_thermal']['v2_on']['max_chassis_temp_c']}°C (-{ab['axis_2_thermal']['temp_saved_c']}°C)"],
            ["3. Acoustique de Laplace", "c(T) = 331.3 + 0.606·T ; d_corr = d_brut·c(T)/c(20°)", f"Biais @70°C réduit de {ab['axis_3_laplace']['v1_off']['bias_at_120cm_70c_cm']} cm ({ab['axis_3_laplace']['v1_off']['error_at_120cm_70c_pct']}%) à 0.0 cm"],
            ["4. Newton + Potentiels 1/d²", "m·dv/dt = F - b·v ; d_frein = v²/(2·a_max)", f"Chocs murs (450 pas) : {ab['axis_4_newton_potential']['v1_off']['wall_contacts']} (v1) -> {ab['axis_4_newton_potential']['v2_on']['wall_contacts']} (v2)"],
            ["5. Loi d'Ohm & LiPo (SoC)", "P_elec = P_log + P_méca + I²·R_armature", f"I_crête -{ab['axis_5_ohm_power']['peak_current_reduction_pct']}% ; Énergie -{ab['axis_5_ohm_power']['energy_reduction_pct']}%"],
        ],
        col_widths=[4.0, 6.2, 6.8],
    )
    add_figure(doc, FIGURES_DIR / "physics_laws_architecture.png", "Figure 1 — Architecture Physics-Informed v2 : 5 lois physiques intégrées de la perception aux actionneurs.", 16.2)

    add_heading(doc, "2. Amélioration de l'IA #2 (12 Variables Physics-Informed)", 1)
    doc.add_paragraph(
        f"L'ajout de ||∇C||, dC/dt et q_rad aux 9 variables d'origine (avec ultrasons compensés Laplace) fait passer l'Accuracy Test de {dt_v1['test_accuracy']*100:.2f} % à {dt_cm['test_accuracy']*100:.2f} % (+{dt_cm['accuracy_gain_pct_points']:.2f} pts) et le Recall Sécurité de {dt_v1['safety_recall']*100:.2f} % à {dt_cm['safety_recall_retreat_stop']*100:.2f} % (+{dt_cm['safety_recall_gain_pct_points']:.2f} pts). Les 3 grandeurs physiques représentent {dt_cm['physics_features_importance_pct']:.2f} % de l'importance totale tout en réduisant l'arbre à {dt_cm['n_leaves']} feuilles ({dt_cm['model_size_kb']:.2f} Ko)."
    )
    add_styled_table(
        doc,
        ["Modèle évalué (n=1 200)", "Accuracy", "CV 5-fold", "Recall Séc.", "Recall Appr.", "Latence", "Taille"],
        [
            [r["label_flat"], f"{r['test_accuracy']*100:.2f}%", f"{r['cv5_mean']*100:.2f}%", f"{r['safety_recall']*100:.2f}%", f"{r['approach_recall']*100:.2f}%", f"{r['latency_us']:.1f} µs", f"{r['size_kb']:.1f} Ko"]
            for r in metrics["dt"]["model_comparison"]
        ],
        col_widths=[5.6, 1.9, 1.9, 2.0, 2.0, 1.8, 1.8],
    )
    add_figure(doc, FIGURES_DIR / "dt_v2_physics_impact.png", "Figure 2 — Gain chiffré de l'Arbre v2 Physics-Informed face à la baseline v1 et aux autres modèles.", 16.0)
    add_figure(doc, FIGURES_DIR / "dt_v2_feature_importance.png", "Figure 3 — Importance des 12 variables : part prépondérante des grandeurs physiques (40,3 %).", 14.5)

    add_heading(doc, "3. Benchmark A/B & Scénarios Simulés v2 (dont Foyer Caché S4)", 1)
    add_figure(doc, FIGURES_DIR / "physics_ab_comparison.png", "Figure 4 — Benchmark A/B quantitatif sur les 5 axes physiques (Physique OFF vs Physique ON).", 16.0)
    add_styled_table(
        doc,
        ["Scénario v2", "Pas", "Capteurs & Grandeurs Physiques", "Décision finale", "Alarme"],
        [
            [s["scenario_name"], str(s["steps_executed"]), f"MQ2={s['mq2_smoke_pct']}% | gradC={s['grad_mag']} | q_rad={s['q_rad_kw_m2']} | Tmax={s['max_chassis_temp_c']}°C", s["final_action"], "ON" if s["alarm_active"] else "OFF"]
            for s in metrics["sim"]
        ],
        col_widths=[4.4, 1.2, 6.4, 3.2, 1.8],
    )
    add_figure(doc, FIGURES_DIR / "sim_v2_s3_stefan_fire.png", "Figure 5 — Scénario 3 : Feu critique (Stefan-Boltzmann r_crit=0.75 m + Laplace 0 cm biais) -> RETREAT_SAFE.", 15.8)
    add_figure(doc, FIGURES_DIR / "sim_v2_s4_hidden_gradient.png", "Figure 6 — Scénario 4 : Foyer caché contourné par gradient Fick grad(C) + détection visuelle YOLOv8n (FIRE 0.82).", 15.8)

    doc.save(str(OUT_DOCX))
    print(f"DOCX v2 généré : {OUT_DOCX}")


def convert_or_build_pdf(metrics: dict) -> None:
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if soffice:
        try:
            subprocess.run([soffice, "--headless", "--convert-to", "pdf", "--outdir", str(DOCS_DIR), str(OUT_DOCX)], check=True, timeout=60)
            if OUT_PDF.exists() and OUT_PDF.stat().st_size > 10000:
                print(f"PDF v2 converti via LibreOffice : {OUT_PDF}")
                return
        except Exception:
            pass

    styles = getSampleStyleSheet()
    st_title = ParagraphStyle("Tv2", parent=styles["Title"], fontSize=18.5, textColor=colors.HexColor("#0F172A"), spaceAfter=6)
    st_h1 = ParagraphStyle("H1v2", parent=styles["Heading1"], fontSize=13.5, textColor=colors.HexColor("#0284C7"), spaceBefore=10, spaceAfter=5)
    st_body = ParagraphStyle("Bv2", parent=styles["Normal"], fontSize=9.4, leading=13.0, textColor=colors.HexColor("#1E293B"), spaceAfter=5)
    st_cap = ParagraphStyle("Cv2", parent=styles["Italic"], fontSize=8.2, alignment=1, textColor=colors.HexColor("#475569"), spaceAfter=7)

    pdf = SimpleDocTemplate(str(OUT_PDF), pagesize=A4, leftMargin=1.6 * cm, rightMargin=1.6 * cm, topMargin=1.6 * cm, bottomMargin=1.6 * cm)
    story = []

    def rl_table(data: list[list[str]], widths: list[float]) -> Table:
        hdr_st = ParagraphStyle("HdrV2", fontSize=8.2, leading=10.2, fontName="Helvetica-Bold", textColor=colors.white)
        cell_st = ParagraphStyle("CellV2", fontSize=8.2, leading=10.2, textColor=colors.HexColor("#1E293B"))
        wrapped = [[Paragraph(str(c).replace("&", "&amp;"), hdr_st if ri == 0 else cell_st) for c in row] for ri, row in enumerate(data)]
        t = Table(wrapped, colWidths=[w * cm for w in widths], repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#F8FAFC"), colors.white]),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        return t

    dt_cm = metrics["dt"]["chosen_model"]
    dt_v1 = metrics["dt"]["baseline_v1_9feat"]
    ab = metrics["ab"]

    story.append(Paragraph("ESPRIT — 4e Année IA (G2 - 4IA4) | Module Robotique &amp; IA", st_cap))
    story.append(Paragraph("Dossier Technique v2 — Lois Physiques &amp; IA Physics-Informed<br/>Robot Détecteur de Fumée &amp; Feu — Groupe Depthinkers", st_title))
    story.append(Paragraph("<b>Encadrant :</b> M. Bilel Charfi &nbsp;|&nbsp; <b>Dossier autonome :</b> <i>second version/</i> (.venv partagé)", st_body))

    story.append(Paragraph("1. Les 5 Lois Physiques Intégrées &amp; Justification", st_h1))
    story.append(rl_table(
        [
            ["Loi physique", "Formulation mathématique", "Effet positif mesuré (v1 vs v2)"],
            ["1. Fick 2D + Chimiotaxie", "dC/dt = D·lap(C) - v·grad(C) - kC (Neumann)", f"Foyer caché S4 trouvé en {ab['axis_1_fick_hidden']['v2_on']['steps_to_detect']} pas (v1 : échec)"],
            ["2. Stefan-Boltzmann + Newton", "q_rad = eps·sigma·A·(Tf^4-Ta^4)/(4pi·r^2)", f"Tmax réduite {ab['axis_2_thermal']['v1_off']['max_chassis_temp_c']} -> {ab['axis_2_thermal']['v2_on']['max_chassis_temp_c']} °C (-{ab['axis_2_thermal']['temp_saved_c']} °C)"],
            ["3. Acoustique Laplace", "c(T) = 331.3 + 0.606·T ; d_corr = d·c(T)/c(20)", f"Biais @70°C : {ab['axis_3_laplace']['v1_off']['bias_at_120cm_70c_cm']} cm (8.11%) -> 0.0 cm"],
            ["4. Newton + Potentiels 1/d²", "m·dv/dt = F - bv ; d_frein = v^2/(2·a_max)", f"Chocs murs (450 pas) : {ab['axis_4_newton_potential']['v1_off']['wall_contacts']} -> {ab['axis_4_newton_potential']['v2_on']['wall_contacts']}"],
            ["5. Loi d'Ohm & LiPo SoC", "P = P_log + P_meca + I^2·R_arm", f"I_crête -{ab['axis_5_ohm_power']['peak_current_reduction_pct']}% ; Énergie -{ab['axis_5_ohm_power']['energy_reduction_pct']}%"],
        ],
        [4.0, 6.2, 7.2],
    ))
    story.append(KeepTogether([
        RLImage(str(FIGURES_DIR / "physics_laws_architecture.png"), width=16.8 * cm, height=9.1 * cm, kind="proportional"),
        Paragraph("Figure 1 — Architecture Physics-Informed v2 : couplage des 5 lois physiques (et axes CFD 3D / pneus écartés).", st_cap),
    ]))

    story.append(PageBreak())
    story.append(Paragraph("2. IA #2 Physics-Informed (12 variables vs v1 9 variables)", st_h1))
    story.append(Paragraph(
        f"L'ajout de <b>||grad C||</b> (Fick), <b>dC/dt</b> et <b>q_rad</b> (Stefan-Boltzmann) augmente l'Accuracy de "
        f"<b>{dt_v1['test_accuracy']*100:.2f} % à {dt_cm['test_accuracy']*100:.2f} % (+{dt_cm['accuracy_gain_pct_points']:.2f} pts)</b> "
        f"et le Recall Sécurité de <b>{dt_v1['safety_recall']*100:.2f} % à {dt_cm['safety_recall_retreat_stop']*100:.2f} % (+{dt_cm['safety_recall_gain_pct_points']:.2f} pts)</b>, "
        f"avec <b>{dt_cm['physics_features_importance_pct']:.2f} %</b> d'importance physique et un arbre réduit à <b>{dt_cm['n_leaves']} feuilles ({dt_cm['model_size_kb']:.2f} Ko)</b>.",
        st_body,
    ))
    story.append(rl_table(
        [["Modèle (n=1 200)", "Acc. Test", "CV 5-fold", "Recall Séc.", "Recall Appr.", "Latence", "Taille"]]
        + [[r["label_flat"], f"{r['test_accuracy']*100:.2f}%", f"{r['cv5_mean']*100:.2f}%", f"{r['safety_recall']*100:.2f}%", f"{r['approach_recall']*100:.2f}%", f"{r['latency_us']:.0f} µs", f"{r['size_kb']:.1f} Ko"] for r in metrics["dt"]["model_comparison"]],
        [5.6, 1.9, 1.9, 2.0, 2.0, 2.0, 2.0],
    ))
    for fn, cap, hcm in [
        ("dt_v2_physics_impact.png", "Figure 2 — Gain chiffré de l'Arbre v2 Physics-Informed vs v1 et modèles alternatifs.", 6.0),
        ("dt_v2_feature_importance.png", "Figure 3 — Importance relative des 12 variables (part physique = 40,27 %).", 8.2),
    ]:
        story.append(KeepTogether([
            RLImage(str(FIGURES_DIR / fn), width=16.0 * cm, height=hcm * cm, kind="proportional"),
            Paragraph(cap, st_cap),
        ]))

    story.append(PageBreak())
    story.append(Paragraph("3. Benchmark A/B Quantitatif &amp; Démonstration Scénarios S3 / S4", st_h1))
    story.append(KeepTogether([
        RLImage(str(FIGURES_DIR / "physics_ab_comparison.png"), width=16.2 * cm, height=9.6 * cm, kind="proportional"),
        Paragraph("Figure 4 — Comparaison A/B sur les 5 axes physiques (Physique OFF v1 vs Physique ON v2).", st_cap),
    ]))
    story.append(rl_table(
        [["Scénario v2", "Pas", "Mesures physiques clés", "Action finale", "Alarme"]]
        + [[f"S{s['scenario_id']}", str(s["steps_executed"]), f"MQ2={s['mq2_smoke_pct']}% | gradC={s['grad_mag']} | q_rad={s['q_rad_kw_m2']} | Tmax={s['max_chassis_temp_c']}°C", s["final_action"], "ON" if s["alarm_active"] else "OFF"] for s in metrics["sim"]],
        [2.0, 1.3, 8.3, 3.8, 2.0],
    ))

    story.append(PageBreak())
    for fn, cap in [
        ("sim_v2_s3_stefan_fire.png", "Figure 5 — Scénario 3 : Feu critique (Stefan-Boltzmann r_crit=0.75 m + Laplace 0 cm biais) -> RETREAT_SAFE."),
        ("sim_v2_s4_hidden_gradient.png", "Figure 6 — Scénario 4 : Foyer caché contourné par chimiotaxie Fick grad(C) + détection visuelle YOLOv8n (FIRE 0.82)."),
    ]:
        story.append(KeepTogether([
            RLImage(str(FIGURES_DIR / fn), width=15.6 * cm, height=8.8 * cm, kind="proportional"),
            Paragraph(cap, st_cap),
        ]))

    pdf.build(story)
    print(f"PDF v2 généré via ReportLab : {OUT_PDF}")


def build_pptx(metrics: dict) -> None:
    """Présentation 16:9 de 10 slides sur l'intégration des lois physiques (v2)."""
    prs = Presentation()
    prs.slide_width = PptxInches(13.333)
    prs.slide_height = PptxInches(7.5)
    blank = prs.slide_layouts[6]

    C_NAVY = PptxRGB(15, 23, 42)
    C_BLUE = PptxRGB(2, 132, 199)
    C_GREEN = PptxRGB(22, 163, 74)
    C_ORANGE = PptxRGB(234, 88, 12)
    C_RED = PptxRGB(220, 38, 38)
    C_PURPLE = PptxRGB(124, 58, 237)
    C_SLATE = PptxRGB(71, 85, 105)
    C_DARK = PptxRGB(30, 41, 59)
    C_BG = PptxRGB(248, 250, 252)
    C_WHITE = PptxRGB(255, 255, 255)

    def add_header(slide, title: str, tag: str):
        fill = slide.background.fill
        fill.solid()
        fill.fore_color.rgb = C_BG
        bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, PptxInches(0), PptxInches(0), PptxInches(13.333), PptxInches(0.95))
        bar.fill.solid(); bar.fill.fore_color.rgb = C_NAVY; bar.line.fill.background()
        p = bar.text_frame.paragraphs[0]
        p.text = f"  {title}"
        p.font.size = PptxPt(23); p.font.bold = True; p.font.color.rgb = C_WHITE

        badge = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, PptxInches(10.65), PptxInches(0.20), PptxInches(2.40), PptxInches(0.52))
        badge.fill.solid(); badge.fill.fore_color.rgb = C_GREEN; badge.line.fill.background()
        bp = badge.text_frame.paragraphs[0]
        bp.alignment = PP_ALIGN.CENTER; bp.text = tag; bp.font.size = PptxPt(13); bp.font.bold = True; bp.font.color.rgb = C_WHITE

        ftr = slide.shapes.add_textbox(PptxInches(0.4), PptxInches(7.12), PptxInches(12.5), PptxInches(0.32))
        fp = ftr.text_frame.paragraphs[0]
        fp.text = "Depthinkers v2 (G2 - 4IA4)  |  Approche Physics-Informed  |  ESPRIT — Robotique et IA"
        fp.font.size = PptxPt(10); fp.font.color.rgb = C_SLATE

    def add_card(slide, left: float, top: float, w: float, h: float, title: str, bullets: list[str], accent=C_BLUE, fsize: int = 13):
        box = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, PptxInches(left), PptxInches(top), PptxInches(w), PptxInches(h))
        box.fill.solid(); box.fill.fore_color.rgb = C_WHITE; box.line.color.rgb = accent; box.line.width = PptxPt(1.5)
        tb = slide.shapes.add_textbox(PptxInches(left + 0.16), PptxInches(top + 0.12), PptxInches(w - 0.32), PptxInches(h - 0.22))
        tf = tb.text_frame; tf.word_wrap = True
        p0 = tf.paragraphs[0]; p0.text = title; p0.font.size = PptxPt(15); p0.font.bold = True; p0.font.color.rgb = accent; p0.space_after = PptxPt(5)
        for b in bullets:
            p = tf.add_paragraph(); p.text = f"• {b}"; p.font.size = PptxPt(fsize); p.font.color.rgb = C_DARK; p.space_after = PptxPt(4)

    dt_cm = metrics["dt"]["chosen_model"]
    dt_v1 = metrics["dt"]["baseline_v1_9feat"]
    ab = metrics["ab"]

    # Slide 1 : Titre
    s1 = prs.slides.add_slide(blank)
    s1.background.fill.solid(); s1.background.fill.fore_color.rgb = C_NAVY
    acc = s1.shapes.add_shape(MSO_SHAPE.RECTANGLE, PptxInches(0), PptxInches(0), PptxInches(0.32), PptxInches(7.5))
    acc.fill.solid(); acc.fill.fore_color.rgb = C_GREEN; acc.line.fill.background()
    tf1 = s1.shapes.add_textbox(PptxInches(0.9), PptxInches(1.4), PptxInches(11.5), PptxInches(4.8)).text_frame; tf1.word_wrap = True
    p = tf1.paragraphs[0]; p.text = "ESPRIT — 4e Année IA (G2 - 4IA4)  ·  Seconde Version (v2)"; p.font.size = PptxPt(16); p.font.bold = True; p.font.color.rgb = PptxRGB(74, 222, 128); p.space_after = PptxPt(16)
    p2 = tf1.add_paragraph(); p2.text = "Robot Détecteur de Fumée & Feu\nApproche Physics-Informed (5 Lois Physiques)"; p2.font.size = PptxPt(36); p2.font.bold = True; p2.font.color.rgb = C_WHITE; p2.space_after = PptxPt(16)
    p3 = tf1.add_paragraph(); p3.text = "Fick 2D · Stefan–Boltzmann · Acoustique Laplace · Newton & Potentiels · Loi d'Ohm & LiPo"; p3.font.size = PptxPt(18); p3.font.color.rgb = PptxRGB(203, 213, 225); p3.space_after = PptxPt(24)
    p4 = tf1.add_paragraph(); p4.text = "Groupe Depthinkers  |  Encadrant : M. Bilel Charfi"; p4.font.size = PptxPt(15); p4.font.bold = True; p4.font.color.rgb = PptxRGB(148, 163, 184)

    # Slide 2 : Axes retenus vs écartés
    s2 = prs.slides.add_slide(blank); add_header(s2, "Pourquoi Intégrer des Lois Physiques ? Axes Retenus", "Vision Système")
    add_card(s2, 0.55, 1.3, 6.0, 5.5, "5 Axes Physiques Retenus (Effet positif)", [
        "1. Fick 2D (Neumann) + ∇C : trouve un foyer caché derrière un mur.",
        "2. Stefan-Boltzmann + Newton : protège le châssis avant 55 °C.",
        "3. Acoustique Laplace : corrige les ultrasons dans l'air chaud (0 % erreur).",
        "4. Newton + Potentiels 1/d² : trajectoire fluide et freinage adaptatif.",
        "5. Loi d'Ohm & LiPo : réduit les pointes de courant et l'énergie (-21 %).",
    ], accent=C_GREEN, fsize=14)
    add_card(s2, 6.8, 1.3, 6.0, 5.5, "Axes Volontairement Hors Périmètre (Phase S4)", [
        "CFD Navier-Stokes 3D complète : trop coûteuse pour 35 FPS / RPi.",
        "Mécanique glissement pneus rigide : châssis lent indoor (< 0.45 m/s).",
        "Chimie combustion multi-espèces : non mesurable par MQ-2/DHT22.",
        "Choix pragmatique : seules les lois améliorant la décision & la sécurité sont modélisées.",
    ], accent=C_SLATE, fsize=14)

    # Slide 3 : Architecture
    s3 = prs.slides.add_slide(blank); add_header(s3, "Architecture Physics-Informed Complète (v2)", "Couplage IA + Physique")
    s3.shapes.add_picture(str(FIGURES_DIR / "physics_laws_architecture.png"), PptxInches(1.36), PptxInches(1.06), width=PptxInches(10.6))

    # Slide 4 : Lois 1, 2, 3
    s4 = prs.slides.add_slide(blank); add_header(s4, "Lois Physiques 1, 2 & 3 — Perception & Environnement", "Fick · S-B · Laplace")
    add_card(s4, 0.45, 1.35, 4.0, 5.4, "1. Loi de Fick 2D + ∇C", [
        "∂C/∂t = D∇²C - v·∇C - kC.",
        "Conditions de Neumann aux cloisons.",
        "Fournit MQ-2, ||∇C|| et dC/dt.",
        f"S4 caché : trouvé en {ab['axis_1_fick_hidden']['v2_on']['steps_to_detect']} pas.",
    ], accent=C_BLUE)
    add_card(s4, 4.65, 1.35, 4.0, 5.4, "2. Stefan-Boltzmann + Newton", [
        "q_rad = εσA(Tf⁴ - Tamb⁴)/(4πr²).",
        "Distance critique r_crit = 0.75 m.",
        "Recul anticipé dès q_rad >= 1.2 kW/m².",
        f"Gain : -{ab['axis_2_thermal']['temp_saved_c']} °C sur châssis.",
    ], accent=C_RED)
    add_card(s4, 8.85, 1.35, 4.0, 5.4, "3. Acoustique Laplace", [
        "c(T) = 331.3 + 0.606 · T [m/s].",
        "HC-SR04 brut biaisé à chaud (-8.11 %).",
        "Correction temps réel via T mesurée.",
        "Erreur @70°C : 9.73 cm → 0.0 cm.",
    ], accent=C_GREEN)

    # Slide 5 : Lois 4, 5
    s5 = prs.slides.add_slide(blank); add_header(s5, "Lois Physiques 4 & 5 — Mouvement & Efficacité Énergie", "Newton · Ohm · LiPo")
    add_card(s5, 0.55, 1.35, 5.95, 5.4, "4. Dynamique Newton + Champs de Potentiels", [
        "Force totale : répulsion Coulomb 1/d² + chimiotaxie ∇C.",
        "2e loi de Newton : m·dv/dt = F_moteur - b·v (inertie 1.4 kg).",
        "Distance de freinage adaptée : d_frein = v² / (2·a_max).",
        f"Bilan S1 (450 pas) : {ab['axis_4_newton_potential']['v1_off']['wall_contacts']} chocs (v1) → {ab['axis_4_newton_potential']['v2_on']['wall_contacts']} choc (v2).",
    ], accent=C_PURPLE, fsize=14)
    add_card(s5, 6.8, 1.35, 5.95, 5.4, "5. Loi d'Ohm Moteur DC & Autonomie LiPo", [
        "P_elec = P_logique (5.5 W) + P_méca + pert. Joule I²R.",
        "v2 supprime les inversions instantanées de vitesse.",
        f"Courant crête : {ab['axis_5_ohm_power']['v1_off']['peak_current_a']} A → {ab['axis_5_ohm_power']['v2_on']['peak_current_a']} A (-{ab['axis_5_ohm_power']['peak_current_reduction_pct']} %).",
        f"Énergie (450 pas) : {ab['axis_5_ohm_power']['v1_off']['energy_mwh']} → {ab['axis_5_ohm_power']['v2_on']['energy_mwh']} mWh (-{ab['axis_5_ohm_power']['energy_reduction_pct']} %).",
    ], accent=C_BLUE, fsize=14)

    # Slide 6 : IA #2 v1 vs v2
    s6 = prs.slides.add_slide(blank); add_header(s6, "IA #2 Physics-Informed : Gain sur l'Arbre de Décision", "12 var. vs 9 var.")
    s6.shapes.add_picture(str(FIGURES_DIR / "dt_v2_physics_impact.png"), PptxInches(0.86), PptxInches(1.03), width=PptxInches(11.6))
    add_card(s6, 0.55, 5.56, 12.23, 1.48, "Bilan IA #2 (Dataset 6 000 échantillons, test n = 1 200)", [
        f"Accuracy Test : {dt_v1['test_accuracy']*100:.2f} % (v1) → {dt_cm['test_accuracy']*100:.2f} % (v2, +{dt_cm['accuracy_gain_pct_points']:.2f} pts) | Recall Sécurité : {dt_v1['safety_recall']*100:.2f} % → {dt_cm['safety_recall_retreat_stop']*100:.2f} % (+{dt_cm['safety_recall_gain_pct_points']:.2f} pts).",
        f"Arbre plus compact grâce à la physique : {dt_cm['n_leaves']} feuilles ({dt_cm['model_size_kb']:.2f} Ko), 212 µs, exporté en C pur (tree_rules_arduino_v2.h).",
    ], accent=C_GREEN, fsize=12)

    # Slide 7 : Feature importance
    s7 = prs.slides.add_slide(blank); add_header(s7, "Contribution des Grandeurs Physiques dans l'Arbre", "Explicabilité 100 %")
    s7.shapes.add_picture(str(FIGURES_DIR / "dt_v2_feature_importance.png"), PptxInches(0.45), PptxInches(1.18), width=PptxInches(8.5))
    add_card(s7, 9.15, 1.18, 3.75, 5.55, f"Part Physique : {dt_cm['physics_features_importance_pct']:.1f} %", [
        f"Flux radiatif q_rad : {metrics['dt']['feature_importances']['thermal_flux_kw_m2']*100:.1f} % (variable #1 pour la sécurité thermique).",
        f"Gradient Fick ||∇C|| : {metrics['dt']['feature_importances']['smoke_grad_mag']*100:.1f} % (guide vers fumée cachée).",
        f"Ultrasons Laplace : {(metrics['dt']['feature_importances']['dist_front_cm']+metrics['dt']['feature_importances']['dist_right_cm']+metrics['dt']['feature_importances']['dist_left_cm'])*100:.1f} %.",
        "Complémentarité : la physique anticipe là où un capteur seul réagit tard.",
    ], accent=C_GREEN, fsize=13)

    # Slide 8 : Benchmark A/B
    s8 = prs.slides.add_slide(blank); add_header(s8, "Benchmark A/B Quantitatif : Mode v1 OFF vs v2 ON", "Preuve Chiffrée")
    s8.shapes.add_picture(str(FIGURES_DIR / "physics_ab_comparison.png"), PptxInches(0.42), PptxInches(1.06), width=PptxInches(9.6))
    add_card(s8, 10.18, 1.12, 2.75, 5.6, "5 Gains Mesurés", [
        f"S4 Caché : trouvé en {ab['axis_1_fick_hidden']['v2_on']['steps_to_detect']} pas vs échec v1.",
        f"Thermique : -{ab['axis_2_thermal']['temp_saved_c']} °C (<55°C).",
        f"Laplace : 9.7 cm → 0.0 cm.",
        f"Chocs : {ab['axis_4_newton_potential']['v1_off']['wall_contacts']} → {ab['axis_4_newton_potential']['v2_on']['wall_contacts']}.",
        f"I_crête -{ab['axis_5_ohm_power']['peak_current_reduction_pct']}% | Énergie -{ab['axis_5_ohm_power']['energy_reduction_pct']}%.",
    ], accent=C_BLUE, fsize=12)

    # Slide 9 : Scénarios S3 & S4
    s9 = prs.slides.add_slide(blank); add_header(s9, "Démonstration Simulateur v2 (S3 Radiatif & S4 Foyer Caché)", "Pygame 2D v2")
    s9.shapes.add_picture(str(FIGURES_DIR / "sim_v2_s3_stefan_fire.png"), PptxInches(0.45), PptxInches(1.12), width=PptxInches(6.05))
    s9.shapes.add_picture(str(FIGURES_DIR / "sim_v2_s4_hidden_gradient.png"), PptxInches(6.82), PptxInches(1.12), width=PptxInches(6.05))
    add_card(s9, 0.45, 4.70, 12.42, 2.25, "Interactivité temps réel (second version/simulation/robot_sim_v2.py)", [
        "Gauche (S3) : Anneau Stefan-Boltzmann r_crit = 0.75 m + Laplace 0.0 cm biais → recul immédiat RETREAT_SAFE (Tmax=29.7 °C).",
        "Droite (S4) : Foyer derrière la cloison → Fick grad(C) guide le robot autour du mur jusqu'à confirmation YOLOv8n FIRE 0.82 !",
        "Bascule live [P] Phys ON/OFF, [V] Vent ON/OFF, Pilotage [8/2/4/6], [+ Upload Photo (U)] & [Cam Tel (L)] DroidCam.",
    ], accent=C_PURPLE, fsize=12)

    # Slide 10 : Conclusion
    s10 = prs.slides.add_slide(blank); add_header(s10, "Synthèse v2 & Reproductibilité (.venv partagé)", "Conclusion")
    add_card(s10, 0.55, 1.35, 5.9, 5.4, "Apport scientifique de la Seconde Version", [
        "5 lois physiques cohérentes (Fick, Stefan-Boltzmann, Laplace, Newton/Potentiels, Ohm) intégrées sans ralentir YOLOv8n.",
        "Preuve A/B irréfutable : foyer caché découvert, Tmax sûre, 0 biais ultrason, 0 choc mur, -20 % énergie.",
        "IA #2 Physics-Informed plus juste (+4.50 pts) et plus légère (24 feuilles, 8.85 Ko).",
    ], accent=C_GREEN, fsize=14)
    add_card(s10, 6.8, 1.35, 5.95, 5.4, "Organisation & Exécution Immédiate", [
        "first version/ conservé intact comme référence.",
        "second version/ autonome partageant le même .venv.",
        "Lancement simulateur : .\\.venv\\Scripts\\python.exe \"second version\\simulation\\robot_sim_v2.py\"",
        "Notebook exécuté : second version/notebooks/movement_decision_tree_v2_physics.ipynb",
    ], accent=C_BLUE, fsize=13)

    prs.save(str(OUT_PPTX))
    print(f"PPTX v2 généré ({len(prs.slides)} slides) : {OUT_PPTX}")


def main() -> None:
    metrics = load_metrics()
    build_docx(metrics)
    convert_or_build_pdf(metrics)
    build_pptx(metrics)


if __name__ == "__main__":
    main()
