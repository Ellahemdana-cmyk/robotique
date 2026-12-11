# Depthinkers — Robot Mobile Autonome de Détection de Fumée & Feu

> **ESPRIT — 4e année IA (`G2 - 4IA4`) | Module : Robotique et IA | Encadrant : M. Bilel Charfi**

Projet de robot mobile combinant **capteurs physiques embarqués** (MQ-2, Flamme IR, 3× HC-SR04, DHT22), **vision par ordinateur YOLOv8n** sur Raspberry Pi et **Arbre de Décision** (`scikit-learn`) pour la navigation autonome sécurisée.

---

## Structure du dépôt

```text
depthinkers-smoke-robot/first version/
├── notebooks/
│   ├── optimize_yolov8n_dfire.ipynb  # Entraînement & optimisation YOLOv8n D-Fire (version retenue)
│   ├── movement_decision_tree.ipynb  # EDA, benchmark & Arbre de Décision mouvement (exécuté)
│   └── fire_smoke_detection.ipynb    # Référence baseline YOLOv8n + calibration seuils
├── ai_vision/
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
│   ├── build_cahier_des_charges_v1.py # Génère le Cahier des Charges V1 PDF
│   ├── Cahier_des_Charges_V1_Depthinkers.pdf
│   ├── Dossier_Suivi_Depthinkers.md / .docx / .pdf
│   ├── Presentation_Suivi_Depthinkers.pptx
│   └── GUIDE_SOUTENANCE_EQUIPE.md
├── requirements.txt
└── README.md
```

---

## Datasets & Sources (EDA)

| Dataset | Source / Lien officiel | Volume & Répartition | Analyse exploratoire & Prétraitements |
|---|---|---|---|
| **D-Fire (Vision YOLOv8n)** | [GitHub `gaiasd/DFireDataset`](https://github.com/gaiasd/DFireDataset) / [Kaggle YOLO](https://www.kaggle.com/datasets/sayedgamal99/smoke-fire-detection-yolo) ([Baseline](https://github.com/KrishSharma1903/fire-smoke-detection)) | **21 527 images** (`0` label manquant) :<br>• Train : `14 122` (`65,6 %`)<br>• Val : `3 099` (`14,4 %`)<br>• Test : `4 306` (`20,0 %`) | • `45,7 %` d'images vides (*hard negatives*, `9 838`) limitant les fausses alarmes à `1,55 %`.<br>• Déséquilibre `fire` (`27,1 %` train, `2,52` boîtes/img) → **+1 914** images petits feux sur-échantillonnées (Stage 1).<br>• Sanitisation `[0, 1]` des boîtes hors-bornes sur `train`/`val` (`test` gardé intact) + `flipud=0.0`. |
| **Capteurs+Vision (Arbre)** | [`data/robot_movement_dataset.csv`](https://github.com/Ellahemdana-cmyk/robotique) (`ai_movement/generate_dataset.py`) | **6 000 échantillons × 10 col.** (`0` NaN) :<br>• **1 000 éch./classe** (`6` classes)<br>• Split stratifié `80 %` / `20 %` + CV 5-fold | • `MQ-2` : `0–100 %` (Q3 = `54,0 %`, aligné sur seuil `54 %`).<br>• `HC-SR04` : `4–296,5 cm` ; `Temp` : `18,0–93,9 °C` ; `Flamme IR` : `9 %` actif ; `YOLO` smoke/fire + `offset_x`. |

> Visualisation synthétique générée dans `docs/figures/dataset_analysis.png`.

---

## Démarrage rapide

### 1. Lancer la simulation interactive 2D (recommandé pour la démo)

```powershell
.\.venv\Scripts\python.exe simulation\robot_sim.py
```

**Commandes pendant la démonstration :**
- Boutons **`S1 : Patrouille`**, **`S2 : Fumée`**, **`S3 : Feu`** (ou `F1`/`F2`/`F3`, ou `1`/`2`/`3` en mode Auto) : charger les 3 scénarios
- **`+ Upload Photo (U)`** ou **glisser-déposer une image** sur la fenêtre : analyse instantanée YOLOv8n + réaction de l'Arbre de Décision
- **`Cam Tel (L)`** (ou `--camera <IP|0>`) : flux vidéo **temps réel** depuis votre téléphone (**DroidCam** `:4747/video`, **IP Webcam** `:8080/video`) ou webcam PC
- **`Cam 2D (C)`** : revenir à la caméra simulée du robot
- **`8` / `2` / `4` / `6`** (ou Flèches `↑ ↓ ← →`) : prendre le contrôle manuel du robot (Avancer / Reculer / Gauche / Droite)
- `M` : basculer entre pilotage **Autonome (Arbre de Décision)** et **Manuel**
- `Clic gauche` : placer / déplacer une source de fumée | `Clic droit` : activer / désactiver un foyer de flamme
- `Y` : forcer une inférence live chronométrée YOLOv8n | `Espace` : pause | `R` : réinitialiser | `S` : capture PNG

### Connexion rapide à la caméra de votre téléphone (DroidCam)
1. Installez **DroidCam** sur votre téléphone (Android / iPhone) et connectez votre PC et votre téléphone au **même Wi-Fi** (ou activez le **Partage de connexion** du téléphone).
2. Ouvrez DroidCam sur le téléphone : notez l'adresse IP affichée (ex. `192.168.1.25`, port `4747`).
3. Dans le simulateur, cliquez sur **`Cam Tel (L)`** (ou appuyez sur `L`), tapez simplement l'IP (ex. `192.168.1.25`) et appuyez sur **Entrée** — ou lancez directement :
   ```powershell
   .\.venv\Scripts\python.exe simulation\robot_sim.py --camera 192.168.1.25
   ```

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
.\.venv\Scripts\python.exe docs\build_cahier_des_charges_v1.py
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
