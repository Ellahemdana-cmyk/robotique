# Dossier de Suivi & Justifications Techniques — Groupe Depthinkers (`G2 - 4IA4`)

> **ESPRIT — 4e année Ingénierie IA | Module « Robotique et IA » | Encadrant : M. Bilel Charfi**
> **Date :** 10 décembre 2026 | **Dossier complet couvrant la grille d'évaluation A (10 pts), B (6 pts) et C (4 pts)**

---

## Section A — Cahier des charges : avancement (10 pts)

### A.1 Contexte et problématique (Critère #1)

Dans les locaux techniques, ateliers, laboratoires et petits entrepôts sans présence humaine permanente, un départ d'incendie commence souvent par un dégagement de fumée avant l'apparition de flammes vives. Les détecteurs classiques fixés au plafond présentent trois faiblesses :
1. **Immobilisme** : ils surveillent un point fixe et détectent tardivement un foyer éloigné ou cloisonné.
2. **Absence de vérification visuelle** : un capteur gaz isolé déclenche de fausses alertes (vapeur, aérosol, poussière) sans fournir de preuve image à l'opérateur.
3. **Passivité** : ils sonnent sans pouvoir s'approcher prudemment pour confirmer une suspicion ni reculer en sécurité face à une flamme active.

**Utilisateurs cibles :** responsables sécurité de locaux techniques/entrepôts, techniciens de maintenance et opérateurs recevant les alertes en direct via une alarme locale (buzzer/LED) et une interface Wi-Fi (application smartphone `ESP8266-FireGuard` ou poste PC).

> **Objectif principal (en une phrase claire) :**
> Concevoir, simuler et déployer un robot mobile autonome capable de patrouiller sans collision, de détecter précocement la fumée et le feu par fusion de capteurs embarqués (MQ-2, Flamme IR, DHT22, 3× HC-SR04) et de vision par ordinateur **YOLOv8n** sur **Raspberry Pi**, puis de piloter ses déplacements en sécurité à l'aide d'un **Arbre de Décision**.

---

### A.2 Besoins et exigences priorisés (Critère #2)

| Code | Exigence | Type | Métrique / Seuil cible | Priorité |
|---|---|---|---|---|
| **EF1** | Patrouille autonome & évitement d'obstacles | Fonctionnelle | 3× HC-SR04 ; rotation dès `dist_front < 35 cm` | **P0** |
| **EF2** | Détection précoce fumée / gaz combustibles | Fonctionnelle | MQ-2 `A0 >= 550/1023` (≈ `54 %`) -> alerte | **P0** |
| **EF3** | Confirmation visuelle par caméra embarquée | Fonctionnelle | YOLOv8n (`smoke >= 0.30`, `fire >= 0.35`) + lissage `>= 5/10` frames | **P0** |
| **EF4** | Détection flamme IR & chaleur critique | Fonctionnelle | Flamme IR (`D2 == LOW`) ou `DHT22 >= 55 °C` -> `RETREAT_SAFE` | **P0** |
| **EF5** | Alerte locale + transmission Wi-Fi temps réel | Fonctionnelle | Buzzer + LED rouge + JSON HTTP `/data` (`192.168.4.1`) | **P1** |
| **EF6** | Validation complète en simulation | Fonctionnelle | 3 scénarios Pygame 2D + circuit électronique Wokwi | **P1** |
| **ENF1** | Précision détection visuelle (D-Fire) | Précision | Rappel danger `>= 90 %` ; fausses alarmes `<= 3 %` | **P0** |
| **ENF2** | Réactivité temps réel | Temps de réponse | Décision Arbre `< 1 ms` ; boucle vision+capteurs `< 150 ms` | **P0** |
| **ENF3** | Autonomie & stabilité énergétique | Autonomie | `>= 45 min` ; séparation stricte rails 5 V logique / 7.4 V moteurs | **P1** |
| **ENF4** | Sûreté de fonctionnement du robot | Sécurité | Couche déterministe `SafetyOverride` + arrêt d'urgence physique | **P0** |
| **ENF5** | Explicabilité & traçabilité collaborative | Qualité | Arbre transpilable en C (`tree_rules_arduino.h`) + Git modulaire | **P1** |

---

### A.3 Architecture proposée & Place de l'IA (Critère #3)

#### Justification des choix matériels (voir aussi `hardware/BOM_et_Cablage.md`)

1. **Pourquoi un robot mobile plutôt qu'un nœud fixe ?** Un nœud fixe ne couvre qu'une seule zone et ne peut ni contourner un obstacle pour inspecter un panache douteux (`APPROACH_SMOKE`) ni reculer face à une source thermique (`RETREAT_SAFE`).
2. **Pourquoi la dualité Raspberry Pi 4/5 + Arduino Uno / ESP8266 ?**
   - La **Raspberry Pi 4/5** exécute Linux et dispose de la puissance CPU/RAM pour faire tourner **YOLOv8n** (~3,2 M paramètres, impossible sur un microcontrôleur Arduino à 2 Ko de RAM).
   - L'**Arduino Uno / ESP8266** compense deux absences de la Raspberry Pi : un **ADC 10 bits** natif pour lire la tension analogique du **MQ-2 (`A0`)**, un timing microseconde déterministe pour les impulsions `TRIG/ECHO` des **3× HC-SR04**, un *latch* logiciel `3,5 s` pour capturer les impulsions brèves de flamme IR (`D2`), et un point d'accès Wi-Fi autonome (`ESP8266-FireGuard` sur `192.168.4.1/data`).
3. **Pourquoi cette combinaison de capteurs ?**
   - **MQ-2 (fumée/gaz)** : détecte une combustion couvante avant même l'apparition de flammes visibles.
   - **Flamme IR (KY-026)** : réponse quasi instantanée (ms) au rayonnement infrarouge 760–1100 nm d'une flamme.
   - **DHT22 (température)** : confirme l'élévation thermique critique (`>= 55 °C`) pour protéger le châssis.
   - **3× HC-SR04 (Avant, Gauche -42°, Droite +42°)** : mesure fiable et économique (`2–300 cm`) pour l'évitement d'obstacles.
4. **Pourquoi deux alimentations séparées ?** Éviter que les appels de courant des moteurs DC via le driver **L298N** ne provoquent une chute de tension faisant redémarrer la Raspberry Pi (avec masse `GND` commune).

- **Schéma bloc matériel :** [architecture_materielle.png](file:///F:/ESPRIT/cycle%202/robotique/depthinkers-smoke-robot/docs/figures/architecture_materielle.png)
- **Schéma bloc logiciel & double IA :** [architecture_logicielle_ia.png](file:///F:/ESPRIT/cycle%202/robotique/depthinkers-smoke-robot/docs/figures/architecture_logicielle_ia.png)

---

### A.4 Choix des modèles d'IA, des données et métriques de réussite (Critère #4)

#### IA #1 — Vision par ordinateur sur Raspberry Pi : YOLOv8n (`D-Fire`)

- **Tâche identifiée :** Détection d'objets temps réel à 2 classes (`smoke`, `fire`). Contrairement à un simple classificateur (MobileNet/ResNet) qui n'attribue qu'une étiquette globale, **YOLOv8n** localise chaque panache/flamme par boîte englobante, ce qui permet de calculer le décalage horizontal `yolo_offset_x ∈ [-1, +1]` utilisé pour orienter le robot.
- **Source des données :** Jeu de données public **D-Fire** (> 21 000 images ; **4 306 images** dans le split de test officiel dont **2 005 scènes vides** sans danger pour évaluer les faux positifs).
- **Pourquoi YOLOv8n + calibration de seuils (`0.30` / `0.35`) + lissage `5/10` ?**
  - Modèle nano (~3,2 M paramètres, poids `.pt`, `.onnx` et `best_ncnn_640` pour Raspberry Pi) offrant le meilleur compromis embarqué entre rappel et latence CPU.
  - En sécurité incendie, un faux négatif est plus dangereux qu'une fausse alarme vérifiable. L'abaissement des seuils de `0.50` à `0.30` (fumée) / `0.35` (feu) augmente le rappel danger sur D-Fire de **86,09 % à 94,61 %**, tout en maintenant les fausses alarmes sur scènes vides à **1,55 %**, ensuite filtrées par la fenêtre temporelle glissante (`>= 5/10` frames positives).
- **Métriques mesurées (D-Fire & benchmark CPU local) :**
  - D-Fire (Stage 1, test `n = 4 306`) : `mAP@50` global = **77,52 %** (`smoke` **83,07 %**, `fire` **71,96 %**), `hazard_recall` = **94,61 %**, `exact_match` = **92,10 %**, `false_alarms` = **1,55 %**.
  - Benchmark CPU local (`ai_vision/evaluate_prototype.py`, 3 passes/image) : latence moyenne = **67,1 ms (14,9 FPS)** ; `fire_and_smoke.jpg` -> `smoke=0.59, fire=0.82` (`72,0 ms`) ; `smoke.jpg` -> `smoke=0.74` (`66,4 ms`) ; `no_fire.jpg` & `sunset_glare.jpg` -> **0 détection / 0 fausse alerte** (`67,6 ms` et `62,3 ms`).

#### IA #2 — Décision de mouvement : Arbre de Décision (`scikit-learn`) + `SafetyOverride`

- **Tâche identifiée :** Classification supervisée multi-classe à 6 actions (`PATROL_FORWARD`, `TURN_LEFT`, `TURN_RIGHT`, `APPROACH_SMOKE`, `STOP_ALERT`, `RETREAT_SAFE`) à partir d'un vecteur fusionné de **9 variables** (3× HC-SR04, MQ-2 %, Flamme IR, DHT22 °C, `yolo_smoke_conf`, `yolo_fire_conf`, `yolo_offset_x`).
- **Source des données :** Jeu de données physique simulé et bruité de **6 000 échantillons** (`data/robot_movement_dataset.csv`, 1 000 par classe, split stratifié 80/20 + CV 5-fold).
- **Benchmark comparatif justifiant l'Arbre de Décision (inspiré du TP2 du module) :**

| Modèle comparé | Accuracy Test | CV 5-fold | Recall Sécurité (`Retreat/Stop`) | Latence (1 éch.) | Taille |
|---|---:|---:|---:|---:|---:|
| **Arbre de Décision (`max_depth=8`, 46 feuilles)** | **98,42 %** | **98,17 %** | **96,50 %** | **198,9 µs** | **14,7 Ko** |
| MLP Réseau de Neurones (`MinMaxScaler` + 64-32) | 99,17 % | 98,90 % | 98,50 % | 363,4 µs | 106,6 Ko |
| Random Forest (50 arbres, `depth=8`) | 99,67 % | 99,30 % | 99,50 % | 3 646,0 µs | 976,2 Ko |
| KNN (`k=5`, `MinMaxScaler`) | 96,17 % | 95,17 % | 95,00 % | 1 330,4 µs | 796,4 Ko |

- **Pourquoi l'Arbre de Décision est retenu plutôt que MLP, Random Forest ou des règles figées à la main ?**
  - Par rapport au **MLP** (boîte noire à `106,6 Ko` exigeant `MinMaxScaler`), l'Arbre de Décision est **100 % interprétable** (`tree_rules.txt`), **1,8× plus rapide** (`198,9 µs`), **7× plus léger** (`14,7 Ko`), ne dépend d'aucune mise à l'échelle et s'exporte directement en pur C embarqué (`ai_movement/models/tree_rules_arduino.h`).
  - Par rapport à du **Reinforcement Learning**, il converge sans risque d'exploration dangereuse et se valide formellement sur toute la matrice de confusion (`F1-macro = 0,9841`).
  - Une couche déterministe **`SafetyOverride`** complète l'arbre pour imposer `RETREAT_SAFE` en cas de flamme IR proche (`< 85 cm`) ou de température `>= 55 °C`.

---

## Section B — Simulations : avancement (6 pts)

### B.6 Outil de simulation choisi et justifié (Critère #6)

Nous combinons **Pygame 2D (`simulation/robot_sim.py`)** + **Wokwi (`simulation/wokwi/`)** plutôt qu'un simulateur unique :
- **Pygame 2D** exécute en boucle fermée nos **vrais poids YOLOv8n (`best.pt`)** et notre **vrai Arbre de Décision (`movement_tree.joblib`)** avec un modèle physique 2D de diffusion de fumée (MQ-2), détection IR en ligne de vue, élévation thermique (DHT22) et 3 faisceaux ultrasons HC-SR04 par raycasting — ce que ni Tinkercad ni Wokwi ne peuvent faire.
- **Wokwi** valide séparément le câblage électrique Arduino Uno (MQ-2, HC-SR04, interrupteur flamme IR, LEDs, Buzzer) et l'émission des trames JSON à `115200 bauds`.
- **Webots / Gazebo** a été écarté pour cette phase intermédiaire car la mise en place d'un pont ROS2 + modélisation de diffusion gazeuse aurait ralenti l'itération sur les deux IA sans bénéfice immédiat pour le suivi.

### B.7 Scénarios simulés exécutés devant l'encadrant (Critère #7)

Trois scénarios pré-configurés sont jouables en direct (boutons cliquables `S1`/`S2`/`S3`, touches `F1`–`F3`, placement interactif de fumée/feu à la souris, plus prise de contrôle manuel **`8/2/4/6`**) et validés automatiquement par `--record-scenarios` (`data/simulation_scenarios_log.json`) :
1. **Scénario 1 — Patrouille & évitement :** Aucune fumée (`MQ-2 = 11,2 %`, `IR = 0`, `YOLO = 0/10`) → navigation autonome `PATROL_FORWARD` et rotation sans blocage, alarme `OFF`.
2. **Scénario 2 — Fumée + confirmation visuelle YOLOv8n :** Le robot approche la source, `MQ-2` atteint `54,3 %` (`ADC 556/1023`), YOLOv8n confirme `smoke = 0.743` sur `10/10` frames → transition vers `STOP_ALERT` et alarme `ON`.
3. **Scénario 3 — Feu critique :** Flamme IR active (`IR = 1`), `T = 62,2 °C`, `MQ-2 = 56,6 %` et YOLOv8n `fire = 0.821` (`10/10`) → déclenchement `RETREAT_SAFE` et alarme `ON`.

**Modes de test réels intégrés au simulateur :**
- **`+ Upload Photo (U)` & Glisser-Déposer :** permet d'importer n'importe quelle photo réelle de feu ou de fumée pour vérifier instantanément la détection YOLOv8n et la réaction motrice de l'Arbre de Décision.
- **`Cam Tel (L)` (`--camera <IP|0>`) :** connecte directement le simulateur en Wi-Fi au flux vidéo live d'un téléphone (**DroidCam** `:4747/video`, **IP Webcam** `:8080/video`) ou d'une webcam PC pour tester le modèle sur des scènes réelles filmées en direct devant le jury.

### B.8 Prototypes IA opérationnels et chiffrés (Critère #8)

- **IA #1 Vision :** `ai_vision/notebooks/optimize_yolov8n_dfire.ipynb`, `ai_vision/evaluate_prototype.py` et `ai_vision/rpi_robot_node.py` (résultats D-Fire et CPU documentés ci-dessus).
- **IA #2 Mouvement :** `ai_movement/generate_dataset.py` + `ai_movement/train_decision_tree.py` (`Accuracy = 98,42 %`, `F1-macro = 0,9841`, `Recall sécurité = 96,50 %`).

---

## Section C — Organisation et communication (4 pts)

### C.9 Dépôt Git structuré & Répartition des tâches (Critère #9)

| Membre (Groupe Depthinkers — G2-4IA4) | Pôle | Livrables & traces Git |
|---|---|---|
| **Khaoula Riahi** | Cheffe de projet & Intégration | Cahier des charges, matrice exigences, coordination suivi |
| **Eya Jallouli** | Données | Métriques D-Fire, dataset capteurs+vision (`robot_movement_dataset.csv`) |
| **Ella Hemdana** | Modèles IA | Calibration YOLOv8n (`0.30/0.35`), Arbre de Décision & benchmark TP2 |
| **Ilyes Zaabouti** | Embarqué & Hardware | Plan de câblage (`BOM_et_Cablage.md`), firmware ESP8266/Wokwi |
| **Iyed Rabhi** | MLOps & Git | Export ONNX/NCNN, `rpi_robot_node.py`, organisation dépôt Git |
| **Ahmed Hbaieb** | Simulation & Tests | Simulateur Pygame 2D (`robot_sim.py`), circuit Wokwi, validation 3 scénarios |

### C.10 Préparation soutenance & explication croisée (Critère #10)

Chaque membre du groupe dispose du guide [GUIDE_SOUTENANCE_EQUIPE.md](file:///F:/ESPRIT/cycle%202/robotique/depthinkers-smoke-robot/docs/GUIDE_SOUTENANCE_EQUIPE.md) résumant les 5 briques du projet en 30 secondes et les 12 questions probables du jury, garantissant qu'un membre tiré au sort puisse expliquer n'importe quelle composante.
