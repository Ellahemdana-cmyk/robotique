# Depthinkers v2 — Robot Détecteur de Fumée & Feu (Approche *Physics-Informed*)

> **ESPRIT — 4e Année IA (`G2 - 4IA4`) | Module : Robotique et IA | Encadrant : M. Bilel Charfi**
> Cette seconde version enrichit le projet avec **5 modèles de lois physiques réelles** (Fick 2D, Stefan–Boltzmann/Newton, Laplace, Newton/Potentiels, Loi d'Ohm/LiPo) tout en réutilisant le même environnement Python `.venv` situé à la racine du dépôt (`first version/` reste inchangé).

---

## Les 5 lois physiques intégrées et leur gain prouvé (`benchmark_physics_ab.py`)

1. **Loi de Fick 2D (`FickAdvectionDiffusion2D`) + Chimiotaxie $\nabla C$ :** diffusion–advection avec conditions de **Neumann** ($\partial C/\partial n = 0$) sur les murs/cloisons → permet de découvrir un **foyer caché derrière une cloison (`S4`) en `46` pas** avec YOLOv8n (vs échec complet en mode v1 sans gradient).
2. **Rayonnement de Stefan–Boltzmann & Refroidissement de Newton (`ThermalRadiationModel`) :** calcule $q_{\text{rad}}\;[\text{kW/m}^2]$ et $r_{\text{crit}} = 0.75\;\text{m}$, déclenchant `RETREAT_SAFE` avant la surchauffe (`Tmax = 53,24 °C` vs `60,32 °C`, **`-7,08 °C`**).
3. **Acoustique des ultrasons HC-SR04 (`UltrasonicAcousticsModel` — Loi de Laplace) :** compense $c(T) = 331.3 + 0.606\,T$ dans l'air chaud d'incendie → erreur à `70 °C` réduite de **`9,73 cm` (`8,11 %`) à `0,0 cm` (`0,0 %`)**.
4. **Dynamique de Newton & Champs de Potentiels ($1/d^2$) (`NewtonDynamicsAndPotentialField`) :** évitement fluide et freinage $v^2/(2a_{\max})$ → **`0` choc mur** sur 450 pas (vs `6` chocs en v1).
5. **Loi d'Ohm / Moteur DC & Énergie LiPo (`ElectromechanicalPowerModel`) :** réduction des pics de courant d'inversion → **`-20,1 %` courant crête** (`5.67 A → 4.53 A`) et **`-20,7 %` d'énergie** (`85.6 → 67.9 mWh`).
6. **IA #2 Physics-Informed (`12` variables) :** en ajoutant $\|\nabla C\|$, $\frac{dC}{dt}$ et $q_{\text{rad}}$ aux 9 capteurs+YOLO, l'Arbre de Décision passe de **`94,25 %` à `98,75 %` d'Accuracy (`+4,50 pts`)** et **`99,50 %` de Recall Sécurité (`+5,25 pts`)** avec seulement `24` feuilles (`8,5 Ko`).

---

## Démarrage rapide (avec le `.venv` existant)

Depuis la racine `F:\ESPRIT\cycle 2\robotique\depthinkers-smoke-robot\` :

### 1. Lancer le simulateur interactif v2
```powershell
.\.venv\Scripts\python.exe "second version\simulation\robot_sim_v2.py"
```

**Commandes interactives en direct :**
- **`S1:Patrouille`**, **`S2:Fumée`**, **`S3:Feu`**, **`S4:Caché 2D`** (ou touches `F1`..`F4`, `1`..`4` en mode Auto)
- **`Phys: ON/OFF` (`P`)** : basculer instantanément entre le modèle **Physics-Informed v2** et le comportement **v1 naïf** devant l'encadrant
- **`Vent: ON/OFF` (`V`)** : activer/couper l'advection du panache de fumée
- **`+ Upload Photo (U)`** / **Glisser-Déposer**, **`Cam Tel (L)`** (**DroidCam** `:4747/video` ou `--camera <IP|0>`), **`Cam 2D (C)`**
- **`8` / `2` / `4` / `6`** (ou Flèches) : prise en main manuelle (`M` pour revenir en Auto)

### 2. Reproduire le benchmark A/B, l'entraînement IA v2 et la documentation
```powershell
.\.venv\Scripts\python.exe "second version\ai_movement\generate_dataset_v2.py"
.\.venv\Scripts\python.exe "second version\ai_movement\train_decision_tree_v2.py"
.\.venv\Scripts\python.exe "second version\simulation\robot_sim_v2.py" --record-scenarios
.\.venv\Scripts\python.exe "second version\simulation\benchmark_physics_ab.py"
.\.venv\Scripts\python.exe "second version\docs\generate_diagrams_v2.py"
.\.venv\Scripts\python.exe "second version\docs\build_deliverables_v2.py"
.\.venv\Scripts\python.exe "second version\docs\build_comparison_doc.py"
```

---

## Livrables & Notebooks de la seconde version (`second version/`)

- `physics/physical_laws.py` : implémentation autonome des 5 lois physiques
- `notebooks/movement_decision_tree_v2_physics.ipynb` : notebook complet exécuté (EDA, v1 vs v2, parité `100 %`, benchmark A/B) + `notebooks/optimize_yolov8n_dfire.ipynb`
- `docs/Dossier_Physique_V2_Depthinkers.md` / `.docx` / `.pdf` : dossier technique complet v2
- `docs/Comparaison_V1_vs_V2_Optimisations_Depthinkers.md` / `.docx` / `.pdf` : document dédié comparant `first version/` vs `second version/` et tout ce qui a été optimisé
- `docs/Presentation_V2_Physique_Depthinkers.pptx` : présentation 10 slides prête pour soutenance
