# Guide de Soutenance & Préparation Équipe — Groupe Depthinkers (`G2 - 4IA4`)

> **Objectif du critère #10 (Grille de suivi — 4 pts)** :
> *« Présentation claire dans le temps ; un membre choisi au hasard explique une partie qu'il n'a pas faite. »*
> Ce guide permet à **chaque membre du groupe Depthinkers** (Khaoula, Eya, Ella, Ilyes, Iyed, Ahmed) de maîtriser l'ensemble du projet en moins de 15 minutes de lecture.

---

## 1. Résumé express des 5 briques du projet (en 30 secondes chacune)

### Brique 1 — Problématique & Architecture Matérielle
- **Problème** : Un détecteur de fumée fixe au plafond sonne tardivement et reste aveugle (ne distingue pas une vraie fumée d'une vapeur/coucher de soleil, et ne peut pas explorer d'autres pièces).
- **Solution** : Un **robot mobile autonome** équipé de capteurs physiques rapides (**MQ-2** gaz/fumée, **Flamme IR**, **DHT22** température, **3× HC-SR04** ultrasons) et d'une **caméra sur Raspberry Pi 4/5** exécutant **YOLOv8n** pour confirmer visuellement le danger, piloté par un **Arbre de Décision** léger.
- **Séparation des cartes** : L'Arduino/ESP8266 gère l'acquisition temps réel (`A0`, `D2`, PWM, Wi-Fi `/data`) tandis que la Raspberry Pi exécute l'IA vision et l'Arbre de Décision, reliées par liaison série UART `115200 bauds` (ou HTTP JSON). Deux batteries séparées évitent que les pics de courant moteurs fassent redémarrer la Raspberry Pi.

### Brique 2 — Capteurs embarqués & Sécurité
- **MQ-2 (`A0` analogique + `D1` numérique)** : Détecte fumée, GPL et CO. Seuil calibré dans le firmware à `550/1023` (≈ **54 %**), car l'air pur se situe entre ~305 (à chaud) et ~485 (à froid).
- **Flamme IR (`D2`, actif à `LOW`)** : Photodiode infrarouge 760–1100 nm qui détecte instantanément une flamme. Le firmware mémorise l'impulsion pendant `3,5 s` (*latch*) pour ne manquer aucun éclair bref.
- **3× HC-SR04 (Gauche -42°, Avant 0°, Droite +42°)** : Mesurent la distance aux obstacles de 2 à 300 cm ; en dessous de 35 cm devant, le robot tourne vers le côté le plus dégagé.
- **DHT22** : Mesure la température ambiante ; au-delà de `55 °C`, le robot déclenche un recul d'urgence.

### Brique 3 — IA #1 : Vision par ordinateur YOLOv8n (Raspberry Pi)
- **Tâche** : Détection d'objets à 2 classes (`smoke` et `fire`) sur flux vidéo `640×480`.
- **Modèle & Données** : **YOLOv8n** (~3,2 M paramètres) entraîné sur **D-Fire** ([GitHub Gaia](https://github.com/gaiasd/DFireDataset) / [Kaggle YOLO](https://www.kaggle.com/datasets/sayedgamal99/smoke-fire-detection-yolo)) : **21 527 images** au total (**Train** `14 122`, **Val** `3 099`, **Test** `4 306`, `0` label manquant), dont **45,7 % d'images background** (`9 838`). Prétraitements EDA : **+1 914 images** de petits feux sur-échantillonnées en Stage 1 (car `fire` n'est présent que dans 27,1 % du train) et **sanitisation `[0, 1]`** des boîtes hors-bornes sur `train`/`val` (`test` gardé intact).
- **Résultats clés** : Sur le jeu de test D-Fire avec seuils optimisés (`smoke >= 0.30`, `fire >= 0.35`), le modèle retenu atteint **94,61 % de rappel danger** (`hazard_recall`), **mAP@50 = 77,52 %** (`smoke` 83,07 %, `fire` 71,96 %) et seulement **1,55 % de fausses alarmes** sur scènes vides.
- **Lissage temporel** : L'alerte visuelle n'est validée que si fumée ou flamme apparaît dans **au moins 5 des 10 dernières frames**, ce qui élimine les faux positifs ponctuels.

### Brique 4 — IA #2 : Arbre de Décision (Mouvement) + `SafetyOverride`
- **Entrées (9 variables)** : `dist_front_cm` (`4–296,5 cm`), `dist_left_cm`/`dist_right_cm` (`5,8–296,4 cm`), `mq2_smoke_pct` (`0–100 %`, Q3 = `54,0 %`), `flame_ir` (`9 %` actif), `temp_c` (`18,0–93,9 °C`), `yolo_smoke_conf`, `yolo_fire_conf`, `yolo_offset_x` — jeu de **6 000 échantillons** (`0` NaN, parfaitement équilibré : **1 000 éch./classe**, split stratifié `80/20`).
- **Sorties (6 actions)** : `PATROL_FORWARD`, `TURN_LEFT`, `TURN_RIGHT`, `APPROACH_SMOKE`, `STOP_ALERT`, `RETREAT_SAFE`.
- **Pourquoi l'Arbre de Décision (`max_depth=8`) ?** : Sur 6 000 échantillons réalistes, il obtient **98,42 % d'Accuracy** (et **96,50 % de rappel sécurité**) pour une taille de **14,7 Ko** (`46` feuilles) et **198,9 µs** par prédiction — il est 100 % interprétable, exportable en pur C (`tree_rules_arduino.h`) et plus léger/rapide qu'un MLP (106,6 Ko, 363,4 µs) ou un Random Forest (976,2 Ko, 3 646 µs).
- **Couche `SafetyOverride`** : Filet de sécurité déterministe qui force `RETREAT_SAFE` si `flame_ir == 1` à moins de `85 cm` ou si `temp_c >= 55 °C`, même si un capteur est bruité.

### Brique 5 — Simulation Pygame 2D + Wokwi
- **Pourquoi Pygame + Wokwi ?** : Wokwi simule fidèlement l'électronique Arduino (MQ-2, HC-SR04, LED, Buzzer, trames JSON) mais ne peut pas simuler la navigation 2D, la diffusion physique de fumée ni exécuter YOLOv8n. Inversement, Gazebo/ROS2 est trop lourd pour un premier suivi rapide. Le couple **Pygame 2D + Wokwi** valide à la fois la logique IA complète en boucle fermée et le câblage bas niveau.

---

## 2. Top 12 Questions de l'encadrant & Réponses courtes (30 s)

1. **« Pourquoi utiliser DEUX modèles d'IA (YOLOv8n + Arbre de Décision) au lieu d'un seul ou de simples `if/else` écrits à la main ? »**
   > Les capteurs simples ne suffisent pas pour analyser une scène complexe (distinguer une vraie fumée d'une variation d'humidité ou localiser la direction du panache dans la pièce) : c'est le rôle de **YOLOv8n**. Inversement, faire du Deep Learning pour décider de tourner à gauche ou reculer est inutilement lourd : un **Arbre de Décision** fusionne les 9 signaux capteurs + vision en 200 µs tout en restant totalement explicable.

2. **« Pourquoi YOLOv8n plutôt que YOLOv8m, Faster R-CNN ou ResNet ? »**
   > Une Raspberry Pi 4/5 sans GPU dédié ne peut pas faire tourner un détecteur lourd en temps réel. **YOLOv8n** (nano) offre le meilleur compromis embarqué : ~67 ms en moyenne en évaluation CPU locale (~15 FPS sur PC, exporté en NCNN/ONNX pour la RPi) avec 94,61 % de rappel danger sur D-Fire. De plus, un détecteur localise les boîtes (`offset_x` pour orienter le robot), contrairement à un simple classificateur d'image.

3. **« Comment évitez-vous les fausses alarmes (soleil, vapeur, reflet) ? »**
   > Par une **triple barrière** : (1) seuils calibrés sur D-Fire (`0.30`/`0.35`), testés sur 2 005 scènes vides (`1,55 %` de faux positifs) et sur `sunset_glare.jpg` (`0` détection) ; (2) **lissage temporel 5/10 frames** ; (3) **confirmation croisée avec le MQ-2** : si seule la vision ou seul le MQ-2 monte modérément, le robot passe en `APPROACH_SMOKE` pour vérifier avant de déclencher `STOP_ALERT`.

4. **« Pourquoi `0.30` et `0.35` comme seuils YOLO au lieu du `0.50` par défaut ? »**
   > En sécurité incendie, manquer un vrai feu (faux négatif) est beaucoup plus grave qu'une fausse alerte vérifiable. En abaissant les seuils de `0.50` à `0.30/0.35`, le rappel danger passe de **86,09 % à 94,61 %** sur D-Fire, tout en gardant les faux positifs à **1,55 %** (et filtrés par la fenêtre `5/10`).

5. **« Pourquoi un Arbre de Décision et pas un MLP (réseau de neurones) ou du Reinforcement Learning ? »**
   > Dans notre benchmark comparatif (inspiré du TP2), le MLP atteint 99,17 % mais pèse 106,6 Ko, demande une normalisation `MinMaxScaler`, reste une boîte noire et prend 363,4 µs. L'Arbre de Décision (`max_depth=8`) atteint **98,42 %** en **14,7 Ko** et **198,9 µs**, sans normalisation, et nous avons même généré automatiquement son équivalent en pur C (`tree_rules_arduino.h`) directement auditable.

6. **« Que se passe-t-il si l'Arbre de Décision fait une erreur sur un cas limite critique ? »**
   > Nous avons ajouté une couche déterministe **`SafetyOverride`** juste après la prédiction de l'arbre : si le capteur flamme IR détecte une flamme à moins de 85 cm ou si la température DHT22 atteint ≥ 55 °C, le robot passe obligatoirement en `RETREAT_SAFE`, quel que soit le vote du modèle.

7. **« À quoi sert l'ESP8266 ou l'Arduino s'il y a déjà une Raspberry Pi ? »**
   > La Raspberry Pi exécute Linux et ne possède pas d'entrée analogique (ADC) native pour lire le capteur **MQ-2**, ni de timing microseconde fiable pour plusieurs capteurs **HC-SR04**. L'Arduino/ESP8266 assure l'acquisition déterministe des capteurs et sert de point d'accès Wi-Fi de secours (`192.168.4.1/data`) vers l'application smartphone.

8. **« Comment est simulée la fumée dans Pygame ? Est-ce réaliste ? »**
   > La fumée est modélisée par un champ de diffusion radial gaussien 2D avec atténuation à travers les cloisons, lu par le MQ-2 simulé. Lorsqu'un panache ou foyer entre dans le cône caméra sans mur opaque, le simulateur appelle le **vrai modèle YOLOv8n (`best.pt`)** et applique le vrai lissage `5/10` frames, puis envoie les 9 valeurs au **vrai Arbre de Décision (`movement_tree.joblib`)**.

9. **« Quelle est la limite actuelle de votre simulation ? »**
   > La simulation 2D utilise des images de référence du dataset D-Fire lorsque le cône caméra voit le foyer, et la dynamique moteurs reste cinématique (sans glissement de roues ni inertie 3D). Le circuit Wokwi valide séparément la partie électronique. L'étape suivante (S5-S6) consiste à assembler et calibrer le robot physique.

10. **« Pourquoi deux alimentations séparées sur le robot ? »**
    > Les appels de courant des moteurs DC au démarrage provoquent des chutes de tension qui font redémarrer la Raspberry Pi. Un Powerbank 5 V / 3 A dédié alimente uniquement la logique et les capteurs, tandis que la batterie LiPo alimente le driver L298N et les moteurs (avec masse commune).

11. **« Que montrent les capteurs dans le scénario 2 vs le scénario 3 ? »**
    > Dans le **scénario 2** (fumée sans flamme), le MQ-2 dépasse 54 %, la vision détecte `smoke` (`~0.74`), la température reste modérée et `flame_ir == 0` → le robot approche puis passe en `STOP_ALERT`. Dans le **scénario 3** (feu critique), `flame_ir` passe à `1`, la température grimpe et YOLOv8n détecte `fire` (`0.82`) → le robot déclenche `RETREAT_SAFE` tout en maintenant l'alarme.

12. **« Comment est organisé le travail et le dépôt Git dans l'équipe ? »**
    > Le dépôt est structuré par pôles (`notebooks/`, `ai_vision/`, `ai_movement/`, `simulation/`, `hardware/`, `docs/`, `data/`) avec une répartition claire des responsabilités entre les 6 membres de Depthinkers (matrice RACI dans le cahier des charges) et un historique de commits par fonctionnalité.

---

## 3. Script de démonstration en 5 minutes devant l'encadrant

1. **(0:00 – 1:00) Problématique & Architecture** : Présenter les slides 2 à 5 (besoin, exigences, schémas matériel/logiciel).
2. **(1:00 – 2:00) Prototypes IA chiffrés** : Montrer `yolo_prototype_grid.png` (94,61 % rappel D-Fire, 0 faux positif sur soleil) et `dt_model_comparison.png` (98,42 % Accuracy, 198,9 µs, 14,7 Ko vs MLP/RF/KNN).
3. **(2:00 – 4:15) Démonstration live Pygame** : Lancer `python simulation/robot_sim.py` :
   - Cliquer `S1 : Patrouille` : laisser le robot éviter les obstacles (`PATROL_FORWARD` / `TURN_LEFT`), et montrer le pilotage manuel (`8/2/4/6`) puis le retour en `Auto` (`M`).
   - Cliquer `S2 : Fumée` : montrer la montée MQ-2, la boîte `SMOKE` dans le HUD caméra YOLOv8n, le compteur `10/10` et le passage en `STOP_ALERT` + alarme.
   - Cliquer `S3 : Feu` : montrer `FLAMME IR : DÉTECTÉE`, `FIRE 0.82` et le recul `RETREAT_SAFE`.
   - Bonus direct : cliquer **`+ Upload Photo (U)`** (ou **`Cam Tel (L)`** via DroidCam) pour analyser une vraie photo/scène filmée en direct devant l'encadrant !
4. **(4:15 – 5:00) Notebooks & Git** : Montrer `notebooks/optimize_yolov8n_dfire.ipynb` et `notebooks/movement_decision_tree.ipynb`, le montage complémentaire `simulation/wokwi/`, et `git log --oneline` + répartition de l'équipe.
