"""Entraînement, benchmark comparatif et export de l'Arbre de Décision (mouvement).

Étapes :
1. Charge `data/robot_movement_dataset.csv` (6 000 échantillons, 9 features, 6 actions).
2. Split stratifié 80/20 + validation croisée 5-fold (`StratifiedKFold`).
3. Étudie la profondeur `max_depth` ∈ {3, 4, 5, 6, 7, 8, 10, None}.
4. Compare le modèle retenu (`DecisionTreeClassifier(max_depth=7, min_samples_leaf=8)`)
   face au `MLPClassifier` (avec `MinMaxScaler`, référence TP2 du cours),
   `RandomForestClassifier(n_estimators=50)` et `KNeighborsClassifier(n_neighbors=5)`.
5. Exporte :
   - `ai_movement/models/movement_tree.joblib`
   - `ai_movement/models/tree_rules.txt`
   - `ai_movement/models/tree_rules_arduino.h` (code C embarqué généré automatiquement)
   - `data/decision_tree_metrics.json`
   - 4 graphiques PNG 200 DPI dans `docs/figures/`.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import joblib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    ConfusionMatrixDisplay,
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    recall_score,
)
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
from sklearn.neighbors import KNeighborsClassifier
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import MinMaxScaler
from sklearn.tree import DecisionTreeClassifier, _tree, export_text, plot_tree

ROOT = Path(__file__).resolve().parents[1]
DATASET_CSV = ROOT / "data" / "robot_movement_dataset.csv"
MODEL_PATH = ROOT / "ai_movement" / "models" / "movement_tree.joblib"
RULES_TXT = ROOT / "ai_movement" / "models" / "tree_rules.txt"
RULES_H = ROOT / "ai_movement" / "models" / "tree_rules_arduino.h"
METRICS_JSON = ROOT / "data" / "decision_tree_metrics.json"
FIGURES_DIR = ROOT / "docs" / "figures"

FEATURE_COLS = [
    "dist_front_cm",
    "dist_left_cm",
    "dist_right_cm",
    "mq2_smoke_pct",
    "flame_ir",
    "temp_c",
    "yolo_smoke_conf",
    "yolo_fire_conf",
    "yolo_offset_x",
]

FEATURE_LABELS_FR = {
    "dist_front_cm": "Ultrason Avant (cm)",
    "dist_left_cm": "Ultrason Gauche (cm)",
    "dist_right_cm": "Ultrason Droite (cm)",
    "mq2_smoke_pct": "Fumée MQ-2 (%)",
    "flame_ir": "Flamme IR (0/1)",
    "temp_c": "Température DHT22 (°C)",
    "yolo_smoke_conf": "Confiance YOLO Fumée",
    "yolo_fire_conf": "Confiance YOLO Feu",
    "yolo_offset_x": "Décalage X YOLO",
}

CLASS_ORDER = [
    "PATROL_FORWARD",
    "TURN_LEFT",
    "TURN_RIGHT",
    "APPROACH_SMOKE",
    "STOP_ALERT",
    "RETREAT_SAFE",
]


def benchmark_single_sample_latency_us(estimator, x_sample: np.ndarray, repeats: int = 2000) -> float:
    """Mesure la latence moyenne d'inférence sur un seul échantillon (µs)."""
    # Warm-up
    for _ in range(50):
        estimator.predict(x_sample)
    t0 = time.perf_counter()
    for _ in range(repeats):
        estimator.predict(x_sample)
    elapsed_s = time.perf_counter() - t0
    return (elapsed_s / repeats) * 1e6


def export_tree_to_c_header(clf: DecisionTreeClassifier, feature_names: list[str], out_path: Path) -> None:
    """Transpile l'Arbre de Décision en fonction C pure sans dépendances pour Arduino."""
    tree_ = clf.tree_
    classes = [str(c) for c in clf.classes_]
    lines = [
        "/* Généré automatiquement par ai_movement/train_decision_tree.py */",
        "#ifndef DEPTHINKERS_MOVEMENT_TREE_H",
        "#define DEPTHINKERS_MOVEMENT_TREE_H",
        "",
        "enum RobotAction {",
    ]
    for i, cname in enumerate(classes):
        lines.append(f"  ACTION_{cname} = {i},")
    lines += [
        "};",
        "",
        "inline const char* actionName(int idx) {",
        "  static const char* NAMES[] = {" + ", ".join(f'"{c}"' for c in classes) + "};",
        "  return (idx >= 0 && idx < " + str(len(classes)) + ") ? NAMES[idx] : \"STOP_ALERT\";",
        "}",
        "",
        "inline int predictMovementAction(",
        "    float dist_front_cm, float dist_left_cm, float dist_right_cm,",
        "    float mq2_smoke_pct, float flame_ir, float temp_c,",
        "    float yolo_smoke_conf, float yolo_fire_conf, float yolo_offset_x) {",
    ]

    def recurse(node: int, depth: int) -> None:
        indent = "  " * depth
        if tree_.feature[node] != _tree.TREE_UNDEFINED:
            fname = feature_names[tree_.feature[node]]
            thr = tree_.threshold[node]
            lines.append(f"{indent}if ({fname} <= {thr:.4f}f) {{")
            recurse(tree_.children_left[node], depth + 1)
            lines.append(f"{indent}}} else {{")
            recurse(tree_.children_right[node], depth + 1)
            lines.append(f"{indent}}}")
        else:
            cls_idx = int(np.argmax(tree_.value[node][0]))
            lines.append(f"{indent}return ACTION_{classes[cls_idx]};")

    recurse(0, 1)
    lines += ["}", "", "#endif  // DEPTHINKERS_MOVEMENT_TREE_H", ""]
    out_path.write_text("\n".join(lines), encoding="utf-8")


def plot_tree_figure(clf: DecisionTreeClassifier, out_path: Path) -> None:
    """Visualise les premiers niveaux de l'Arbre de Décision pour le dossier."""
    fig, ax = plt.subplots(figsize=(16, 8.2), dpi=200)
    fig.patch.set_facecolor("#F8FAFC")
    plot_tree(
        clf,
        max_depth=2,
        feature_names=[FEATURE_LABELS_FR[c] for c in FEATURE_COLS],
        class_names=[str(c) for c in clf.classes_],
        filled=True,
        rounded=True,
        impurity=False,
        proportion=True,
        fontsize=9,
        ax=ax,
    )
    ax.set_title(
        f"Structure de l'Arbre de Décision retenu (niveaux 0–2 affichés / profondeur totale = {clf.get_depth()}, "
        f"{clf.get_n_leaves()} feuilles)",
        fontsize=13,
        fontweight="bold",
        color="#0F172A",
        pad=14,
    )
    plt.tight_layout()
    fig.savefig(out_path, dpi=200)
    plt.close(fig)


def plot_confusion_figure(y_test: pd.Series, y_pred: np.ndarray, out_path: Path) -> None:
    """Trace la matrice de confusion sur le jeu de test."""
    cm = confusion_matrix(y_test, y_pred, labels=CLASS_ORDER)
    fig, ax = plt.subplots(figsize=(9.5, 7.6), dpi=200)
    fig.patch.set_facecolor("#F8FAFC")
    disp = ConfusionMatrixDisplay(confusion_matrix=cm, display_labels=CLASS_ORDER)
    disp.plot(ax=ax, cmap="Blues", colorbar=True, values_format="d")
    ax.set_title(
        "Matrice de confusion — Arbre de Décision (Test stratifié 20 %, n = 1 200)",
        fontsize=12.5,
        fontweight="bold",
        color="#0F172A",
        pad=12,
    )
    ax.set_xlabel("Action prédite par le modèle", fontsize=11, fontweight="bold")
    ax.set_ylabel("Action réelle attendue", fontsize=11, fontweight="bold")
    plt.setp(ax.get_xticklabels(), rotation=28, ha="right", fontsize=9)
    plt.setp(ax.get_yticklabels(), fontsize=9)
    plt.tight_layout()
    fig.savefig(out_path, dpi=200)
    plt.close(fig)


def plot_feature_importance(clf: DecisionTreeClassifier, out_path: Path) -> None:
    """Trace l'importance des 9 variables d'entrée (capteurs + vision)."""
    importances = pd.Series(clf.feature_importances_, index=[FEATURE_LABELS_FR[c] for c in FEATURE_COLS])
    importances = importances.sort_values(ascending=True)

    colors = ["#0284C7" if "YOLO" not in idx else "#EA580C" for idx in importances.index]
    fig, ax = plt.subplots(figsize=(9.6, 5.8), dpi=200)
    fig.patch.set_facecolor("#F8FAFC")
    ax.set_facecolor("#FFFFFF")
    bars = ax.barh(importances.index, importances.values * 100.0, color=colors, edgecolor="#1E293B", linewidth=0.7)
    for bar in bars:
        w = bar.get_width()
        ax.text(w + 0.6, bar.get_y() + bar.get_height() / 2.0, f"{w:.1f} %", va="center", fontsize=9.5, fontweight="bold")

    ax.set_xlim(0, max(importances.values * 100.0) * 1.18)
    ax.set_xlabel("Contribution relative à la décision (%)", fontsize=10.5, fontweight="bold")
    ax.set_title(
        "Importance des 9 variables : Capteurs (bleu) vs Vision YOLOv8n (orange)",
        fontsize=11.5,
        fontweight="bold",
        color="#0F172A",
        pad=12,
    )
    ax.grid(axis="x", linestyle="--", alpha=0.45)
    plt.tight_layout()
    fig.savefig(out_path, dpi=200)
    plt.close(fig)


def plot_model_comparison(depth_rows: list[dict], comp_rows: list[dict], out_path: Path) -> None:
    """Trace l'étude de profondeur (gauche) et le benchmark modèles (droite)."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.5, 5.6), dpi=200)
    fig.patch.set_facecolor("#F8FAFC")

    # Gauche : sensibilité à max_depth
    labels_d = [str(r["max_depth"]) if r["max_depth"] is not None else "Max" for r in depth_rows]
    acc_train = [r["train_accuracy"] * 100.0 for r in depth_rows]
    acc_test = [r["test_accuracy"] * 100.0 for r in depth_rows]
    rec_safe = [r["safety_recall"] * 100.0 for r in depth_rows]

    x = np.arange(len(labels_d))
    ax1.plot(x, acc_train, marker="o", label="Accuracy Train (%)", color="#64748B", linestyle="--")
    ax1.plot(x, acc_test, marker="s", linewidth=2.2, label="Accuracy Test (%)", color="#0284C7")
    ax1.plot(x, rec_safe, marker="^", linewidth=2.2, label="Rappel Sécurité (Retreat/Stop) %", color="#DC2626")
    ax1.axvline(x=labels_d.index("8"), color="#16A34A", linestyle=":", linewidth=2.0, label="Profondeur retenue (8)")
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels_d)
    ax1.set_xlabel("Profondeur maximale (max_depth)", fontsize=10, fontweight="bold")
    ax1.set_ylabel("Score (%)", fontsize=10, fontweight="bold")
    ax1.set_ylim(75, 102)
    ax1.set_title("Choix de la profondeur de l'Arbre", fontsize=11.5, fontweight="bold")
    ax1.grid(True, linestyle="--", alpha=0.4)
    ax1.legend(loc="lower right", fontsize=8.5)

    # Droite : comparaison algorithmes (Accuracy vs Latence)
    names = [r["name"] for r in comp_rows]
    accs = [r["test_accuracy"] * 100.0 for r in comp_rows]
    lats = [r["latency_us"] for r in comp_rows]

    y_pos = np.arange(len(names))
    bar_cols = ["#16A34A" if "Arbre" in n else "#334155" for n in names]
    bars = ax2.barh(y_pos, accs, color=bar_cols, height=0.52, edgecolor="#0F172A")
    ax2.set_yticks(y_pos)
    ax2.set_yticklabels(names, fontsize=9.5, fontweight="bold")
    ax2.set_xlim(80, 121)
    ax2.set_xlabel("Accuracy Test (%)", fontsize=10, fontweight="bold")
    ax2.set_title("Benchmark modèles (Justesse & Latence 1 échantillon)", fontsize=11.5, fontweight="bold")
    ax2.grid(axis="x", linestyle="--", alpha=0.4)

    for bar, acc, lat, sz in zip(bars, accs, lats, [r["size_kb"] for r in comp_rows]):
        ax2.text(
            acc + 0.4,
            bar.get_y() + bar.get_height() / 2.0,
            f"{acc:.1f}% | {lat:.0f} µs | {sz:.1f} Ko",
            va="center",
            fontsize=8.5,
            fontweight="bold",
            color="#0F172A",
        )

    fig.suptitle(
        "Prototype IA #2 : Justification quantitative de l'Arbre de Décision (Mouvement)",
        fontsize=13.5,
        fontweight="bold",
        color="#0F172A",
        y=0.98,
    )
    plt.tight_layout(rect=[0.01, 0.01, 0.99, 0.93])
    fig.savefig(out_path, dpi=200)
    plt.close(fig)


def main() -> None:
    if not DATASET_CSV.exists():
        raise FileNotFoundError(f"Dataset introuvable : {DATASET_CSV}")

    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(DATASET_CSV)
    X_np = df[FEATURE_COLS].to_numpy()
    y_np = df["action"].to_numpy()

    X_train, X_test, y_train, y_test = train_test_split(
        X_np, y_np, test_size=0.20, random_state=42, stratify=y_np
    )
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)

    # 1. Balayage de profondeur pour justifier max_depth=7
    depth_rows: list[dict] = []
    for d in [3, 4, 5, 6, 7, 8, 10, None]:
        dt = DecisionTreeClassifier(
            criterion="gini", max_depth=d, min_samples_leaf=8, random_state=42
        )
        dt.fit(X_train, y_train)
        pred_tr = dt.predict(X_train)
        pred_te = dt.predict(X_test)
        safety_rec = recall_score(
            y_test, pred_te, labels=["RETREAT_SAFE", "STOP_ALERT"], average="macro"
        )
        depth_rows.append(
            {
                "max_depth": d,
                "actual_depth": int(dt.get_depth()),
                "n_leaves": int(dt.get_n_leaves()),
                "train_accuracy": round(float(accuracy_score(y_train, pred_tr)), 4),
                "test_accuracy": round(float(accuracy_score(y_test, pred_te)), 4),
                "test_f1_macro": round(float(f1_score(y_test, pred_te, average="macro")), 4),
                "safety_recall": round(float(safety_rec), 4),
            }
        )

    # 2. Modèle retenu (léger, interprétable, performant, rappel sécurité > 96 %)
    chosen_tree = DecisionTreeClassifier(
        criterion="gini", max_depth=8, min_samples_leaf=8, random_state=42
    )
    chosen_tree.fit(X_train, y_train)

    # 3. Benchmark face à MLP (TP2), Random Forest et KNN
    candidates = [
        ("Arbre de Décision\n(max_depth=8)", chosen_tree),
        (
            "MLP Réseau de Neurones\n(MinMaxScaler + 64-32)",
            Pipeline(
                [
                    ("scaler", MinMaxScaler()),
                    ("mlp", MLPClassifier(hidden_layer_sizes=(64, 32), max_iter=350, random_state=42)),
                ]
            ),
        ),
        (
            "Random Forest\n(50 arbres, depth=8)",
            RandomForestClassifier(n_estimators=50, max_depth=8, min_samples_leaf=5, random_state=42),
        ),
        (
            "KNN (k=5)\n(MinMaxScaler)",
            Pipeline([("scaler", MinMaxScaler()), ("knn", KNeighborsClassifier(n_neighbors=5))]),
        ),
    ]

    x_one = X_test[[0]]
    comp_rows: list[dict] = []
    for name, est in candidates:
        if name.startswith("Arbre"):
            fitted = est
        else:
            est.fit(X_train, y_train)
            fitted = est

        y_pred = fitted.predict(X_test)
        cv_scores = cross_val_score(fitted, X_np, y_np, cv=cv, scoring="accuracy")
        safety_rec = recall_score(
            y_test, y_pred, labels=["RETREAT_SAFE", "STOP_ALERT"], average="macro"
        )
        lat_us = benchmark_single_sample_latency_us(fitted, x_one)
        tmp_path = MODEL_PATH.parent / "_tmp_bench.joblib"
        joblib.dump(fitted, tmp_path)
        size_kb = tmp_path.stat().st_size / 1024.0
        tmp_path.unlink(missing_ok=True)

        comp_rows.append(
            {
                "name": name,
                "label_flat": name.replace("\n", " "),
                "test_accuracy": round(float(accuracy_score(y_test, y_pred)), 4),
                "test_f1_macro": round(float(f1_score(y_test, y_pred, average="macro")), 4),
                "cv5_mean": round(float(np.mean(cv_scores)), 4),
                "cv5_std": round(float(np.std(cv_scores)), 4),
                "safety_recall": round(float(safety_rec), 4),
                "latency_us": round(float(lat_us), 1),
                "size_kb": round(float(size_kb), 2),
            }
        )

    runtime_tree = chosen_tree
    y_test_pred = runtime_tree.predict(X_test)

    bundle = {
        "model": runtime_tree,
        "features": FEATURE_COLS,
        "classes": CLASS_ORDER,
        "depth": int(runtime_tree.get_depth()),
        "n_leaves": int(runtime_tree.get_n_leaves()),
    }
    joblib.dump(bundle, MODEL_PATH)

    # Export règles lisibles + en-tête C Arduino
    rules_str = export_text(runtime_tree, feature_names=FEATURE_COLS, decimals=2)
    RULES_TXT.write_text(rules_str, encoding="utf-8")
    export_tree_to_c_header(runtime_tree, FEATURE_COLS, RULES_H)

    # Génération des 4 figures
    plot_tree_figure(chosen_tree, FIGURES_DIR / "dt_tree_structure.png")
    plot_confusion_figure(y_test, y_test_pred, FIGURES_DIR / "dt_confusion_matrix.png")
    plot_feature_importance(chosen_tree, FIGURES_DIR / "dt_feature_importance.png")
    plot_model_comparison(depth_rows, comp_rows, FIGURES_DIR / "dt_model_comparison.png")

    report_dict = classification_report(
        y_test, y_test_pred, labels=CLASS_ORDER, output_dict=True
    )
    feature_imp = {
        col: round(float(imp), 4)
        for col, imp in zip(FEATURE_COLS, runtime_tree.feature_importances_)
    }

    metrics_payload = {
        "dataset_path": str(DATASET_CSV.relative_to(ROOT)).replace("\\", "/"),
        "n_samples": int(len(df)),
        "train_samples": int(len(X_train)),
        "test_samples": int(len(X_test)),
        "chosen_model": {
            "algorithm": "DecisionTreeClassifier",
            "criterion": "gini",
            "max_depth_limit": 8,
            "actual_depth": int(runtime_tree.get_depth()),
            "n_leaves": int(runtime_tree.get_n_leaves()),
            "test_accuracy": round(float(accuracy_score(y_test, y_test_pred)), 4),
            "test_f1_macro": round(float(f1_score(y_test, y_test_pred, average="macro")), 4),
            "safety_recall_retreat_stop": round(
                float(
                    recall_score(
                        y_test,
                        y_test_pred,
                        labels=["RETREAT_SAFE", "STOP_ALERT"],
                        average="macro",
                    )
                ),
                4,
            ),
            "model_size_kb": round(MODEL_PATH.stat().st_size / 1024.0, 2),
        },
        "per_class_report": report_dict,
        "feature_importances": feature_imp,
        "depth_study": depth_rows,
        "model_comparison": comp_rows,
    }
    METRICS_JSON.write_text(json.dumps(metrics_payload, indent=2, ensure_ascii=False), encoding="utf-8")

    print("=== Résultats Arbre de Décision (max_depth=8) ===")
    cm = metrics_payload["chosen_model"]
    print(
        f"Accuracy Test = {cm['test_accuracy']*100:.2f}% | F1-macro = {cm['test_f1_macro']:.4f} "
        f"| Recall Sécurité = {cm['safety_recall_retreat_stop']*100:.2f}% | Feuilles = {cm['n_leaves']}"
    )
    for r in comp_rows:
        print(
            f"  - {r['label_flat']:42s} | Acc={r['test_accuracy']*100:5.2f}% "
            f"| CV5={r['cv5_mean']*100:5.2f}% | {r['latency_us']:6.1f} µs | {r['size_kb']:5.1f} Ko"
        )


if __name__ == "__main__":
    main()
