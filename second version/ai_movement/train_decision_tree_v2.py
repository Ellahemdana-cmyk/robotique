"""Entraînement et évaluation de l'Arbre de Décision Physics-Informed v2 (12 features).

Compare directement sur le même jeu de test (n = 1 200) :
- Baseline Arbre v1 (9 variables sans lois physiques)
- Arbre v2 Physics-Informed (12 variables : + ∇C Fick, dC/dt, q_rad Stefan-Boltzmann)
- MLP, Random Forest et KNN (12 variables)

Exporte `movement_tree_v2.joblib`, `tree_rules_v2.txt`, `tree_rules_arduino_v2.h`,
`decision_tree_v2_metrics.json` et 2 figures PNG haute résolution dans `docs/figures/`.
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
    accuracy_score,
    classification_report,
    f1_score,
    recall_score,
)
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
from sklearn.neighbors import KNeighborsClassifier
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import MinMaxScaler
from sklearn.tree import DecisionTreeClassifier, _tree, export_text

ROOT = Path(__file__).resolve().parents[1]
DATASET_CSV = ROOT / "data" / "robot_movement_dataset_v2.csv"
MODEL_PATH = ROOT / "ai_movement" / "models" / "movement_tree_v2.joblib"
RULES_TXT = ROOT / "ai_movement" / "models" / "tree_rules_v2.txt"
RULES_H = ROOT / "ai_movement" / "models" / "tree_rules_arduino_v2.h"
METRICS_JSON = ROOT / "data" / "decision_tree_v2_metrics.json"
FIGURES_DIR = ROOT / "docs" / "figures"

FEATURE_COLS_V1 = [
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

FEATURE_COLS_V2 = FEATURE_COLS_V1 + [
    "smoke_grad_mag",
    "smoke_rate_dt",
    "thermal_flux_kw_m2",
]

FEATURE_LABELS_FR = {
    "dist_front_cm": "Ultrason Avant (cm, Laplace)",
    "dist_left_cm": "Ultrason Gauche (cm, Laplace)",
    "dist_right_cm": "Ultrason Droite (cm, Laplace)",
    "mq2_smoke_pct": "Fumée MQ-2 (%)",
    "flame_ir": "Flamme IR (0/1)",
    "temp_c": "Température DHT22 (°C)",
    "yolo_smoke_conf": "Confiance YOLO Fumée",
    "yolo_fire_conf": "Confiance YOLO Feu",
    "yolo_offset_x": "Décalage X YOLO",
    "smoke_grad_mag": "Gradient Fick ||∇C|| (%/m)",
    "smoke_rate_dt": "Vitesse gaz dC/dt (%/s)",
    "thermal_flux_kw_m2": "Flux Stefan-Boltzmann (kW/m²)",
}

PHYSICS_FEATURES = {"smoke_grad_mag", "smoke_rate_dt", "thermal_flux_kw_m2"}

CLASS_ORDER = [
    "PATROL_FORWARD",
    "TURN_LEFT",
    "TURN_RIGHT",
    "APPROACH_SMOKE",
    "STOP_ALERT",
    "RETREAT_SAFE",
]


def benchmark_latency_us(estimator, x_sample: np.ndarray, repeats: int = 2000) -> float:
    for _ in range(50):
        estimator.predict(x_sample)
    t0 = time.perf_counter()
    for _ in range(repeats):
        estimator.predict(x_sample)
    return ((time.perf_counter() - t0) / repeats) * 1e6


def export_tree_to_c_header_v2(clf: DecisionTreeClassifier, feature_names: list[str], out_path: Path) -> None:
    tree_ = clf.tree_
    classes = [str(c) for c in clf.classes_]
    lines = [
        "/* Généré automatiquement par ai_movement/train_decision_tree_v2.py (Physics-Informed 12 variables) */",
        "#ifndef DEPTHINKERS_MOVEMENT_TREE_V2_H",
        "#define DEPTHINKERS_MOVEMENT_TREE_V2_H",
        "",
        "enum RobotActionV2 {",
    ]
    for i, cname in enumerate(classes):
        lines.append(f"  ACTION_{cname} = {i},")
    lines += [
        "};",
        "",
        "inline int predictMovementActionV2(",
        "    float dist_front_cm, float dist_left_cm, float dist_right_cm,",
        "    float mq2_smoke_pct, float flame_ir, float temp_c,",
        "    float yolo_smoke_conf, float yolo_fire_conf, float yolo_offset_x,",
        "    float smoke_grad_mag, float smoke_rate_dt, float thermal_flux_kw_m2) {",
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
    lines += ["}", "", "#endif  // DEPTHINKERS_MOVEMENT_TREE_V2_H", ""]
    out_path.write_text("\n".join(lines), encoding="utf-8")


def plot_feature_importance_v2(clf: DecisionTreeClassifier, out_path: Path) -> None:
    importances = pd.Series(
        clf.feature_importances_,
        index=[FEATURE_LABELS_FR[c] for c in FEATURE_COLS_V2],
    ).sort_values(ascending=True)

    cols = []
    for lbl in importances.index:
        raw_key = next(k for k, v in FEATURE_LABELS_FR.items() if v == lbl)
        if raw_key in PHYSICS_FEATURES:
            cols.append("#16A34A")  # Lois physiques : vert
        elif "yolo" in raw_key:
            cols.append("#EA580C")  # Vision YOLOv8n : orange
        else:
            cols.append("#0284C7")  # Capteurs : bleu

    fig, ax = plt.subplots(figsize=(10.2, 6.0), dpi=200)
    fig.patch.set_facecolor("#F8FAFC")
    ax.set_facecolor("#FFFFFF")
    bars = ax.barh(importances.index, importances.values * 100.0, color=cols, edgecolor="#1E293B", linewidth=0.7)
    for bar in bars:
        w = bar.get_width()
        ax.text(w + 0.5, bar.get_y() + bar.get_height() / 2.0, f"{w:.1f} %", va="center", fontsize=9.0, fontweight="bold")

    ax.set_xlim(0, max(importances.values * 100.0) * 1.18)
    ax.set_xlabel("Contribution à la décision (%)", fontweight="bold")
    ax.set_title(
        "Importance des 12 variables : Capteurs (bleu), Vision (orange), Physique (vert)",
        fontsize=10.2,
        fontweight="bold",
        color="#0F172A",
        pad=10,
    )
    ax.grid(axis="x", linestyle="--", alpha=0.4)
    plt.tight_layout()
    fig.savefig(out_path, dpi=200)
    plt.close(fig)


def plot_physics_impact_v2(v1_scores: dict, v2_scores: dict, comp_rows: list[dict], out_path: Path) -> None:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.0, 5.4), dpi=200)
    fig.patch.set_facecolor("#F8FAFC")

    # Panneau gauche : Gain direct v1 (9 features) -> v2 Physics-Informed (12 features)
    metrics_names = ["Accuracy\nTest (%)", "F1-Macro\n(%)", "Recall Sécurité\n(Retreat/Stop)", "Recall Approche\n(Fick ∇C)"]
    vals_v1 = [
        v1_scores["test_accuracy"] * 100.0,
        v1_scores["test_f1_macro"] * 100.0,
        v1_scores["safety_recall"] * 100.0,
        v1_scores["approach_recall"] * 100.0,
    ]
    vals_v2 = [
        v2_scores["test_accuracy"] * 100.0,
        v2_scores["test_f1_macro"] * 100.0,
        v2_scores["safety_recall"] * 100.0,
        v2_scores["approach_recall"] * 100.0,
    ]
    x = np.arange(len(metrics_names))
    w = 0.34
    b1 = ax1.bar(x - w / 2, vals_v1, width=w, label="Arbre v1 (9 variables sans lois physiques)", color="#94A3B8", edgecolor="#334155")
    b2 = ax1.bar(x + w / 2, vals_v2, width=w, label="Arbre v2 Physics-Informed (12 variables)", color="#16A34A", edgecolor="#14532D")

    for bars in (b1, b2):
        for bar in bars:
            h = bar.get_height()
            ax1.text(bar.get_x() + bar.get_width() / 2.0, h + 0.5, f"{h:.1f}%", ha="center", va="bottom", fontsize=8.5, fontweight="bold")

    ax1.set_xticks(x)
    ax1.set_xticklabels(metrics_names, fontsize=9.0, fontweight="bold")
    ax1.set_ylim(75, 106)
    ax1.set_ylabel("Score (%)", fontweight="bold")
    ax1.set_title("Impact mesuré des lois physiques sur l'Arbre (v1 vs v2)", fontsize=11.0, fontweight="bold")
    ax1.grid(axis="y", linestyle="--", alpha=0.4)
    ax1.legend(loc="lower right", fontsize=8.3)

    # Panneau droit : Benchmark algorithmes complets
    names = [r["name"] for r in comp_rows]
    accs = [r["test_accuracy"] * 100.0 for r in comp_rows]
    y_pos = np.arange(len(names))
    bar_cols = ["#16A34A" if n.startswith("Arbre v2") else ("#94A3B8" if n.startswith("Arbre v1") else "#334155") for n in names]
    bars = ax2.barh(y_pos, accs, color=bar_cols, height=0.55, edgecolor="#0F172A")
    ax2.set_yticks(y_pos)
    ax2.set_yticklabels(names, fontsize=8.8, fontweight="bold")
    ax2.set_xlim(75, 123)
    ax2.set_xlabel("Accuracy Test (%)", fontweight="bold")
    ax2.set_title("Benchmark complet (Accuracy | Latence µs | Poids)", fontsize=11.0, fontweight="bold")
    ax2.grid(axis="x", linestyle="--", alpha=0.4)

    for bar, r in zip(bars, comp_rows):
        ax2.text(
            r["test_accuracy"] * 100.0 + 0.4,
            bar.get_y() + bar.get_height() / 2.0,
            f"{r['test_accuracy']*100:.1f}% | {r['latency_us']:.0f} µs | {r['size_kb']:.1f} Ko",
            va="center",
            fontsize=8.2,
            fontweight="bold",
        )

    fig.suptitle(
        "IA #2 Physics-Informed : Gain chiffré grâce à Fick, Stefan-Boltzmann & Laplace",
        fontsize=13.0,
        fontweight="bold",
        color="#0F172A",
        y=0.98,
    )
    plt.tight_layout(rect=[0.01, 0.01, 0.99, 0.93])
    fig.savefig(out_path, dpi=200)
    plt.close(fig)


def main() -> None:
    if not DATASET_CSV.exists():
        raise FileNotFoundError(f"Dataset v2 introuvable : {DATASET_CSV}")

    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(DATASET_CSV)
    X_v2 = df[FEATURE_COLS_V2].to_numpy()
    X_v1 = df[FEATURE_COLS_V1].to_numpy()
    y_np = df["action"].to_numpy()

    idx = np.arange(len(df))
    idx_train, idx_test = train_test_split(idx, test_size=0.20, random_state=42, stratify=y_np)
    X_tr_v2, X_te_v2 = X_v2[idx_train], X_v2[idx_test]
    X_tr_v1, X_te_v1 = X_v1[idx_train], X_v1[idx_test]
    y_tr, y_te = y_np[idx_train], y_np[idx_test]

    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)

    # 1. Baseline Arbre v1 (sans les 3 lois physiques)
    tree_v1 = DecisionTreeClassifier(criterion="gini", max_depth=8, min_samples_leaf=8, random_state=42)
    tree_v1.fit(X_tr_v1, y_tr)
    pred_v1 = tree_v1.predict(X_te_v1)
    cv_v1 = cross_val_score(tree_v1, X_v1, y_np, cv=cv, scoring="accuracy")
    lat_v1 = benchmark_latency_us(tree_v1, X_te_v1[[0]])
    tmp_p = MODEL_PATH.parent / "_tmp_bench.joblib"
    joblib.dump(tree_v1, tmp_p)
    sz_v1 = tmp_p.stat().st_size / 1024.0
    tmp_p.unlink(missing_ok=True)

    v1_summary = {
        "name": "Arbre v1 (9 variables)",
        "label_flat": "Arbre v1 (9 var. sans physique)",
        "test_accuracy": round(float(accuracy_score(y_te, pred_v1)), 4),
        "test_f1_macro": round(float(f1_score(y_te, pred_v1, average="macro")), 4),
        "cv5_mean": round(float(np.mean(cv_v1)), 4),
        "safety_recall": round(float(recall_score(y_te, pred_v1, labels=["RETREAT_SAFE", "STOP_ALERT"], average="macro")), 4),
        "approach_recall": round(float(recall_score(y_te, pred_v1, labels=["APPROACH_SMOKE"], average="macro")), 4),
        "latency_us": round(float(lat_v1), 1),
        "size_kb": round(float(sz_v1), 2),
    }

    # 2. Arbre v2 Physics-Informed (12 variables) + MLP, RF, KNN
    tree_v2 = DecisionTreeClassifier(criterion="gini", max_depth=8, min_samples_leaf=8, random_state=42)
    tree_v2.fit(X_tr_v2, y_tr)

    candidates = [
        ("Arbre v2 Physics-Informed\n(12 var., depth=8)", tree_v2),
        (
            "MLP Physics-Informed\n(MinMaxScaler + 64-32)",
            Pipeline([("scaler", MinMaxScaler()), ("mlp", MLPClassifier(hidden_layer_sizes=(64, 32), max_iter=350, random_state=42))]),
        ),
        ("Random Forest v2\n(50 arbres, depth=8)", RandomForestClassifier(n_estimators=50, max_depth=8, min_samples_leaf=5, random_state=42)),
        ("KNN v2 (k=5)\n(MinMaxScaler)", Pipeline([("scaler", MinMaxScaler()), ("knn", KNeighborsClassifier(n_neighbors=5))])),
    ]

    comp_rows = [v1_summary]
    x_one_v2 = X_te_v2[[0]]
    for name, est in candidates:
        if not name.startswith("Arbre v2"):
            est.fit(X_tr_v2, y_tr)
        y_pred = est.predict(X_te_v2)
        cv_sc = cross_val_score(est, X_v2, y_np, cv=cv, scoring="accuracy")
        lat_us = benchmark_latency_us(est, x_one_v2)
        joblib.dump(est, tmp_p)
        sz_kb = tmp_p.stat().st_size / 1024.0
        tmp_p.unlink(missing_ok=True)
        comp_rows.append({
            "name": name,
            "label_flat": name.replace("\n", " "),
            "test_accuracy": round(float(accuracy_score(y_te, y_pred)), 4),
            "test_f1_macro": round(float(f1_score(y_te, y_pred, average="macro")), 4),
            "cv5_mean": round(float(np.mean(cv_sc)), 4),
            "safety_recall": round(float(recall_score(y_te, y_pred, labels=["RETREAT_SAFE", "STOP_ALERT"], average="macro")), 4),
            "approach_recall": round(float(recall_score(y_te, y_pred, labels=["APPROACH_SMOKE"], average="macro")), 4),
            "latency_us": round(float(lat_us), 1),
            "size_kb": round(float(sz_kb), 2),
        })

    v2_summary = comp_rows[1]
    y_te_pred = tree_v2.predict(X_te_v2)

    bundle = {
        "model": tree_v2,
        "features": FEATURE_COLS_V2,
        "classes": CLASS_ORDER,
        "depth": int(tree_v2.get_depth()),
        "n_leaves": int(tree_v2.get_n_leaves()),
        "version": "v2_physics",
    }
    joblib.dump(bundle, MODEL_PATH)
    RULES_TXT.write_text(export_text(tree_v2, feature_names=FEATURE_COLS_V2, decimals=2), encoding="utf-8")
    export_tree_to_c_header_v2(tree_v2, FEATURE_COLS_V2, RULES_H)

    plot_feature_importance_v2(tree_v2, FIGURES_DIR / "dt_v2_feature_importance.png")
    plot_physics_impact_v2(v1_summary, v2_summary, comp_rows, FIGURES_DIR / "dt_v2_physics_impact.png")

    feat_imp = {c: round(float(imp), 4) for c, imp in zip(FEATURE_COLS_V2, tree_v2.feature_importances_)}
    physics_share = round(sum(feat_imp[k] for k in PHYSICS_FEATURES) * 100.0, 2)

    payload = {
        "dataset_path": str(DATASET_CSV.relative_to(ROOT)).replace("\\", "/"),
        "n_samples": int(len(df)),
        "train_samples": int(len(idx_train)),
        "test_samples": int(len(idx_test)),
        "baseline_v1_9feat": v1_summary,
        "chosen_model": {
            "algorithm": "DecisionTreeClassifier",
            "version": "v2_physics",
            "max_depth_limit": 8,
            "actual_depth": int(tree_v2.get_depth()),
            "n_leaves": int(tree_v2.get_n_leaves()),
            "test_accuracy": v2_summary["test_accuracy"],
            "test_f1_macro": v2_summary["test_f1_macro"],
            "cv5_mean": v2_summary["cv5_mean"],
            "safety_recall_retreat_stop": v2_summary["safety_recall"],
            "approach_recall": v2_summary["approach_recall"],
            "accuracy_gain_pct_points": round((v2_summary["test_accuracy"] - v1_summary["test_accuracy"]) * 100.0, 2),
            "safety_recall_gain_pct_points": round((v2_summary["safety_recall"] - v1_summary["safety_recall"]) * 100.0, 2),
            "physics_features_importance_pct": physics_share,
            "model_size_kb": round(MODEL_PATH.stat().st_size / 1024.0, 2),
        },
        "feature_importances": feat_imp,
        "per_class_report": classification_report(y_te, y_te_pred, labels=CLASS_ORDER, output_dict=True),
        "model_comparison": comp_rows,
    }
    METRICS_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    print("=== Comparaison Directe IA #2 : v1 (9 variables) vs v2 Physics-Informed (12 variables) ===")
    print(f"Baseline v1 (9 var.) : Acc={v1_summary['test_accuracy']*100:.2f}% | Recall Séc={v1_summary['safety_recall']*100:.2f}% | Recall Approche={v1_summary['approach_recall']*100:.2f}%")
    print(f"Arbre v2   (12 var.) : Acc={v2_summary['test_accuracy']*100:.2f}% (+{payload['chosen_model']['accuracy_gain_pct_points']} pts) | Recall Séc={v2_summary['safety_recall']*100:.2f}% (+{payload['chosen_model']['safety_recall_gain_pct_points']} pts) | Part Physique={physics_share}%")


if __name__ == "__main__":
    main()
