# Depthinkers — Robot Mobile Autonome de Détection de Fumée & Feu

> **ESPRIT — 4e année IA (`G2 - 4IA4`) | Module : Robotique et IA | Encadrant : M. Bilel Charfi**

Projet de robot mobile combinant **capteurs physiques embarqués** (MQ-2, Flamme IR, 3× HC-SR04, DHT22), **vision par ordinateur YOLOv8n** sur Raspberry Pi et **Arbre de Décision** (`scikit-learn`) pour la navigation autonome sécurisée.

---

## Structure du dépôt

```text
depthinkers-smoke-robot/
├── ai_vision/
│   ├── notebooks/             # Notebooks d'entraînement & optimisation YOLOv8n D-Fire
│   ├── weights/               # Poids YOLOv8n entraînés sur D-Fire (best.pt, best_640.onnx, best_ncnn_640)
│   ├── samples/               # Images de test (fire_and_smoke, smoke, no_fire, sunset_glare)
│   ├── evaluate_prototype.py  # Benchmark CPU local & planche annotée YOLOv8n
│   └── rpi_robot_node.py      # Noeud d'intégration embarqué Raspberry Pi (Vision + Capteurs + Arbre + Safety)
├── ai_movement/
│   ├── models/                # movement_tree.joblib, tree_rules.txt, tree_rules_arduino.h
│   ├── generate_dataset.py    # Génération du dataset capteurs + vision (6 000 échantillons, 6 actions)
│   └── train_decision_tree.py # Entraînement, étude de profondeur, benchmark (vs MLP, RF, KNN) & figures
├── simulation/
│   ├── robot_sim.py           # Simulateur 2D Pygame (capteurs physiques + vrais modèles YOLOv8n & Arbre)
│   └── wokwi/                 # Circuit électronique Arduino Uno + MQ-2 + HC-SR04 + Flamme IR + Alarme
├── hardware/
│   └── BOM_et_Cablage.md      # Nomenclature matérielle, plan de câblage ESP8266/Arduino & alimentation
├── data/
│   ├── yolo_dfire_metrics/    # Métriques officielles D-Fire (metrics_summary.json, comparison_*.csv)
│   ├── robot_movement_dataset.csv
│   ├── yolo_local_benchmark.json
│   ├── decision_tree_metrics.json
│   └── simulation_scenarios_log.json
├── docs/
│   ├── figures/               # Schémas d'architecture, courbes IA, captures des 3 scénarios
│   ├── generate_diagrams.py
│   ├── build_deliverables.py  # Génère DOCX, PDF et PPTX
│   ├── Dossier_Suivi_Depthinkers.md / .docx / .pdf
│   ├── Presentation_Suivi_Depthinkers.pptx
│   └── GUIDE_SOUTENANCE_EQUIPE.md
├── requirements.txt
└── README.md
```

---

## Démarrage rapide

### 1. Lancer la simulation interactive 2D (recommandé pour la démo)

```powershell
.\.venv\Scripts\python.exe simulation\robot_sim.py
```

**Commandes pendant la démonstration :**
- Boutons **`S1 : Patrouille`**, **`S2 : Fumée`**, **`S3 : Feu`** (ou `F1`/`F2`/`F3`, ou `1`/`2`/`3` en mode Auto) : charger les 3 scénarios
- **`U`** ou bouton **`Photo (U)`** : importer une photo depuis le PC pour obtenir en direct la prédiction YOLOv8n et la réaction de l'Arbre de Décision (**`C`** / **`Cam 2D (C)`** pour revenir)
- **`8` / `2` / `4` / `6`** (ou Flèches `↑ ↓ ← →`) : prendre le contrôle manuel du robot (Avancer / Reculer / Gauche / Droite)
- `M` : basculer entre pilotage **Autonome (Arbre de Décision)** et **Manuel**
- `Clic gauche` : placer / déplacer une source de fumée | `Clic droit` : activer / désactiver un foyer de flamme
- `Y` : forcer une inférence live chronométrée YOLOv8n | `Espace` : pause | `R` : réinitialiser | `S` : capture PNG

Pour exécuter et capturer automatiquement les 3 scénarios en mode sans fenêtre :

```powershell
.\.venv\Scripts\python.exe simulation\robot_sim.py --record-scenarios
```

### 2. Reproduire les benchmarks IA & générer les livrables

```powershell
.\.venv\Scripts\python.exe ai_vision\evaluate_prototype.py
.\.venv\Scripts\python.exe ai_movement\generate_dataset.py
.\.venv\Scripts\python.exe ai_movement\train_decision_tree.py
.\.venv\Scripts\python.exe docs\generate_diagrams.py
.\.venv\Scripts\python.exe docs\build_deliverables.py
```

### 3. Tester le noeud Raspberry Pi sans matériel physique

```powershell
.\.venv\Scripts\python.exe ai_vision\rpi_robot_node.py --source ai_vision\samples\fire_and_smoke.jpg --mock-sensors --headless --max-frames 5
```

---

## Équipe Depthinkers (`G2 - 4IA4`)

| Membre | Pôle principal |
|---|---|
| **Khaoula Riahi** | Cheffe de projet, Cahier des charges & Intégration système |
| **Eya Jallouli** | Préparation des données (D-Fire & dataset navigation capteurs) |
| **Ella Hemdana** | Modèles d'IA (YOLOv8n Vision & Arbre de Décision Mouvement) |
| **Ilyes Zaabouti** | Embarqué & Capteurs (Raspberry Pi, Arduino/ESP8266, câblage) |
| **Iyed Rabhi** | MLOps, Optimisation Edge (ONNX/NCNN) & Dépôt Git |
| **Ahmed Hbaieb** | Simulation (Pygame 2D + Wokwi) & Tests des scénarios |

> *Note : les prénoms/noms repris de l'ébauche précédente peuvent être ajustés librement selon la composition finale du groupe.*
