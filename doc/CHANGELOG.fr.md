# Journal des modifications

[中文](CHANGELOG.md) | Français

Ce fichier recense les principales évolutions de chaque version de MapChecker, la plus récente en premier. Le format s'inspire de [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/). Les numéros de version correspondent aux tags git du dépôt. Les changements marqués **Incompatible** imposent de modifier l'utilisation, la configuration ou le code des extensions.

## [Non publié]

### Ajouté

- **Comparaison de deux résultats** (`compare_results.py`) : compare par `key` le GeoJSON de deux exécutions et donne les problèmes nouveaux, corrigés et toujours présents. La fenêtre a la même présentation que celle de la carte de chaleur : on y choisit les résultats avant et après parmi les dernières exécutions de `log.dir` (ou n'importe quel fichier avec `…`) ; sur la carte, les nouveaux problèmes en rouge, les corrigés en vert, ceux toujours présents en gris ; liste par statut et par code, détails avec le message avant et après d'un problème toujours présent ; note si les deux exécutions n'ont pas les mêmes vérifications ou paramètres. `--text` affiche un rapport texte, code de sortie 1 s'il y a de nouveaux problèmes, utilisable en CI. Voir le [README](../README.md#comparer-deux-résultats-compare_resultspy).
- **Sortie GeoJSON** (`json.enabled`, false par défaut, activée dans la configuration du dépôt ; en ligne de commande `--[no-]json`) : les problèmes sont aussi écrits à côté du log dans `map_check_YYYYmmdd_HHMMSS.geojson`, pour les programmes (comparer des versions de carte, ne faire échouer la CI que sur les problèmes nouveaux, statistiques, fusion avec les résultats d'autres outils comme autoware_lanelet2_map_validator) ; JOSM / QGIS l'ouvrent comme une couche de points. Un point par problème affiché (à la même position que sur la carte de chaleur, lon/lat par le même ajustement local que le masque), avec le code, le niveau, le message, les id concernés par type d'élément, les coordonnées locales, p, et une `key` (code + id triés) qui identifie le problème d'une version de la carte à l'autre ; le membre `mapchecker` de la FeatureCollection décrit l'exécution (carte, `map_version`, vérifications, paramètres, comptes par code). Voir le [README](../README.md#sortie-geojson-json).
- **Codes de problème** : chaque type de problème a un code fixe `<vérification>.<problème>`, affiché sous la forme `[WARNING stopline.polyline] ...` et enregistré avec son niveau, un titre et une description : ceux des vérifications 1 à 3 dans le nouveau fichier [config/issue_codes.yaml](../config/issue_codes.yaml) (paramètre `issue_codes_file`), ceux de chaque extension dans son propre `ext/<nom>/config/issue_codes.yaml` (clés réduites au nom du problème) :
  - `severity` fixe le niveau : `error` / `warning` le change, `off` ne signale plus ce type de problème (le Summary indique combien n'ont pas été signalés).
  - Le Summary compte les problèmes par code (`issues by code`).
  - `config/ignore.yaml` accepte un code comme clé, pour n'ignorer que ce type de problème sur ces lanelets (par exemple `stopline.polyline: [52]`).
  - Les tests vérifient les codes ; le nouveau `tests/test_issue_codes.py` vérifie, fichier par fichier, que les codes du code source et ceux des fichiers correspondent.
  - Les données d'entraînement (`train_model.py`) ne dépendent pas des `severity` choisis.

  La liste des codes et de leurs conditions se trouve dans [checkinglist.fr.md](checkinglist.fr.md), l'utilisation dans le [README](../README.md#codes-de-problème-issue_codesyaml).
- **Extension `stopline` : références des éléments de régulation traffic_sign / road_marking à leur ligne d'arrêt**, avec les mêmes exigences que `regulatory_element_details_for_traffic_signs` et `road_markings` d'autoware_lanelet2_map_validator :
  - traffic_sign : `refers` est le panneau, `ref_line` la ligne d'arrêt. Un panneau stop sans `ref_line` donne une ERROR (le module stop_line d'Autoware s'arrête devant le `ref_line`, le véhicule ne s'y arrête pas) ; si la ligne d'arrêt a été mise dans `refers`, le message indique de changer son rôle.
  - road_marking : exactement un `refers`, de `type=stop_line` ; sinon Autoware ne l'utilise pas comme ligne d'arrêt (par exemple ligne d'arrêt d'intersection).
  - Trouvé sur les cartes existantes : le traffic_sign 51096 de lanelet2_map a sa ligne d'arrêt dans `refers` et pas de `ref_line` ; 2 road_marking de lanelet2_map et 4 de buc référencent une ligne `type=line_thin`.

  Voir [ext/stopline/README.md](../ext/stopline/README.md#引用).
- **Extension `centerline` : les lignes centrales le long desquelles Autoware planifie sont-elles utilisables**. La ligne centrale de chaque lanelet véhicule est obtenue comme dans Autoware : sa ligne centrale explicite s'il y en a une, sinon `generateFineCenterline` reproduite à l'identique (même résultat que `autoware_lanelet2_extension_python` sur 20 cartes et 5000 lanelets aléatoires, NaN compris). Quatre types de problème :
  - `centerline.fold` (ERROR) : angle relatif calculé comme planning_validator, au-delà de `relative_angle` (2.0 rad) dans une lanelet ou à la jonction avec un successeur. Une telle trajectoire fait signaler par planning_validator l'ERROR `trajectory_validation_relative_angle` (« relative angle is too large »).
  - `centerline.custom_end_offset` (WARNING) : ligne centrale explicite dont le début ou la fin est à plus de `max_end_offset` du bord de début ou de fin de la lanelet.
  - `centerline.invalid` (ERROR) : ligne centrale générée par Autoware contenant des NaN, par exemple quand une bordure commence par deux points confondus.
  - `centerline.zero_segment` (WARNING) : points voisins confondus sur une bordure ; au début ou à la fin de la bordure, lanelet2 ne peut pas la décaler vers la gauche (« Fail to expand lanelet »).
  - Trouvé sur les cartes existantes : dans BUC v28, la lanelet 29292 a été coupée en 29292 et 42788 mais garde la ligne centrale de 45.9 m d'avant la coupe, le chemin fait demi-tour (180°) en 29292 → 42788 et planning_validator signale une ERROR en continu quand le véhicule est près du feu 39828 ; la bordure droite de la lanelet 39430 commence par deux nœuds confondus (42795, 42328), le premier point de sa ligne centrale est NaN. La lanelet 12088 de cern a le même problème : ligne centrale de 55.1 m pour une lanelet de 15 m, demi-tour de 171° en 12088 → 7888.

  Voir [ext/centerline/README.md](../ext/centerline/README.md).

### Modifié

- **Fenêtre de la carte de chaleur : détails dans une colonne à l'extrême droite** : quand un problème, une zone ou une lanelet est sélectionné, les détails s'ouvrent dans une colonne à droite du panneau latéral, sur toute la hauteur de la fenêtre, au lieu d'être sous la liste ; la carte se rétrécit en gardant la sélection visible. La colonne se ferme quand la sélection est effacée (Échap, clic dans le vide) ou avec son ✕, et la liste des problèmes prend toute la hauteur restante du panneau. De même dans la fenêtre de comparaison.
- **Incompatible** : chaque extension doit avoir un `config/issue_codes.yaml`, sans lui elle ne peut pas s'exécuter. `out.warn(text, ...)` / `out.error(text, ...)` des extensions deviennent `out.issue(name, text, ids=(), pos=None)` : `name` est le nom du problème dans le `config/issue_codes.yaml` de l'extension, dont le `severity` donne le niveau ; un nom non enregistré fait signaler `ext.crashed` pour l'extension ; la méthode renvoie la ligne affichée (`None` si rien n'est affiché). Nouveau `out.total` (WARNING + ERROR). `Printer.warn()` / `error()` deviennent `Printer.issue(category, code, ...)`, et `Printer.is_ignored()` prend un paramètre `code`. Voir [ext/README.md](../ext/README.md#oututilsprinterscopedprinter).
- Le préfixe des lignes passe de `[WARNING]` / `[ERROR]` / `[WARNING p=0.77]` à `[WARNING code]` / `[ERROR code]` / `[WARNING code p=0.77]`.
- Dans `utils.validate_autoware_map.Result`, chaque problème de `load` et `traffic_light` porte son code : `[(code, message)]` / `[(code, message, ids de lanelet)]`.
- `out.ignored` des extensions compte désormais les problèmes (auparavant les id ignorés : un problème concernant plusieurs id ignorés était compté plusieurs fois).
- Chaque exécution écrit désormais tous ses fichiers de sortie (log, carte de chaleur, masque, fichiers des extensions comme la courbe d'altitude) dans un nouveau répertoire `map_check_YYYYmmdd_HHMMSS/` de `log.dir`, sous les mêmes noms qu'avant (par exemple `logs/map_check_20261106_141000/map_check_20261106_141000.log`) ; des exécutions lancées dans la même seconde reçoivent un suffixe `_2`, `_3`… et ne s'écrasent plus. `ctx.output_prefix` désigne en conséquence les fichiers de ce répertoire.

### Corrigé

- Extension `stopline` : une ligne d'arrêt référencée par le `refers` d'un road_marking était listée comme « not referenced by any regulatory element », et ses messages n'indiquaient pas les lanelets qui la référencent (20 des 21 cas de lanelet2_map). Elle compte désormais comme référencée.
- Dans la liste des éléments ignorés en fin de rapport, un id d'élément de régulation qui a bien masqué des problèmes (par exemple l'id d'un élément de régulation pour stopline / trafficlight) est affiché `reg_elem <id> ... N issue(s) suppressed`, et non plus à tort `not found in map`.

## [3.3.0] - 2026-11-04

### Ajouté

- **Masque de ralentissement** (`masque.enabled`, false par défaut, en ligne de commande `--[no-]masque`) : avec la carte de chaleur, chaque zone des Hotspots est écrite comme une `detection_area` (le plus petit rectangle contenant ses problèmes, agrandi de `margin`) dans `<nom du log>_masque.osm` du répertoire des logs, au même format que `masque_lanelet2.osm` (`subtype`, `area=yes`, `height`, `slow_down_speed`, nœuds avec lat/lon, `local_x` / `local_y`, `ele`). Voir le [README](../README.md#masque-de-ralentissement-masque).
- **`map_min_p`** (0 par défaut, en ligne de commande `--map-min-p`) : avec `Using_LR`, les alertes notées dont le p est inférieur ne sont pas affichées sur la carte de chaleur (points, coloration, zones, fenêtre) ; le rapport et le log les listent toujours ; les Hotspots et le titre de la figure indiquent combien sont masquées.
- **Extension `border_sharing`** : vérifie que des lanelets véhicule côte à côte partagent la bordure entre elles. Si les deux bordures en vis-à-vis coïncident (distance ≤ `max_distance`, sur ≥ `min_fraction` de la plus courte) mais sont des ways différents, WARNING avec l'interstice ou le chevauchement entre les voies : dans le même sens, elles ne sont pas adjacentes dans le graphe de routage et le changement de voie est impossible ; en sens opposés, elles devraient partager une seule ligne centrale. Des voies opposées dessinées chacune avec sa propre ligne centrale et qui se chevauchent sont justement à l'origine d'une partie des « crossing overlap without right_of_way » de la vérification 2 (par exemple 5353/9684 dans cern). Voir [ext/border_sharing/README.md](../ext/border_sharing/README.md).
- **Extension `trafficlight`** : vérifie les éléments de régulation `subtype=traffic_light` tels que les utilisent le module traffic_light d'Autoware et l'appariement caméra (`milla_traffic_light_matching`) : feu dessiné à l'envers ou derrière la ligne d'arrêt, si bien qu'aucun feu n'est reconnu sur la voie (le véhicule ne repart jamais au vert) ; ligne d'arrêt qui ne traverse pas la voie (pas d'arrêt au rouge) ; feu appartenant à plusieurs éléments de régulation ; ligne d'arrêt qui, prolongée de `stop_line_extend_length` à chaque bout, traverse une autre voie de même sens (arrêt sur une autre voie) ; hauteur du feu et position des ampoules. À l'origine : un problème en véhicule réel sur la carte de velizy le 2026-10-29. Voir [ext/trafficlight/README.md](../ext/trafficlight/README.md).

### Modifié

- **Fenêtre de la carte de chaleur en interface graphique** (`isShow`) : la fenêtre est construite avec Tk, la carte à gauche et un panneau latéral à droite (nombre de problèmes, échelle de couleurs, couches, aller à une lanelet par son numéro, liste des problèmes, détails de la sélection). La carte garde une échelle 1:1 et remplit sa zone : redimensionner la fenêtre ne la repousse plus sur un côté, et l'échelle de couleurs et la légende ne s'en détachent plus ni ne la recouvrent. Glisser pour déplacer, molette pour zoomer ; pendant un glisser, la carte déjà dessinée est déplacée au lieu d'être redessinée. La liste des problèmes (clic ou ↑ / ↓) remplace le clic sur la légende pour aller d'un problème à l'autre, et le panneau de détails remplace les lignes du log affichées dans le terminal. Les fenêtres pyplot des extensions (par exemple `isShow` d'altitude) utilisent alors le backend TkAgg et s'affichent avec la fenêtre de la carte de chaleur. L'interface est faite de cartes sur fond clair (les couleurs des graphiques) : barre de titre, chiffres clés, légende repliable (un clic sur une couche la masque / l'affiche), liste et détails (lignes du log en police à chasse fixe, seul le préfixe `[WARNING]` / `[ERROR]` en couleur). Le `.png` enregistré ne change pas. Voir le [README](../README.md#carte-de-chaleur-des-problèmes-heatmap).
- **Modèle de notation réentraîné** (`config/model.yaml`, 2026-10-30, 12 dépôts de cartes) : AUC leave-one-map-out de 0.73 pour turn_direction et 0.65 pour right_of_way. Depuis l'exclusion des voies parallèles, le coefficient de `log_overlap_length` (longueur de chevauchement) est à 0 et ne baisse plus p. Voir le [README](../README.md#notation-des-alertes-using_lr).

## [3.2.0] - 2026-10-23

### Ajouté

- **Navigation par la légende dans la fenêtre de la carte de chaleur** : un clic sur une entrée de la légende (une vérification, `ERROR` ou `hotspot`) déplace la vue sur le problème suivant de cette catégorie et affiche ses informations ; chaque clic passe au suivant, en boucle ; le bouton précédent de la barre d'outils revient à la vue précédente. Remplacée en 3.3.0 par la liste des problèmes de la fenêtre.
- **Extension `stopline`** : vérifie qu'une ligne d'arrêt (way avec `type=stop_line`) n'est formée que de deux points ; au-delà de 2 points (ligne brisée), WARNING avec la distance du point intermédiaire à la droite reliant les deux extrémités ; moins de 2 points ou nœud inexistant : ERROR. Voir [ext/stopline/README.md](../ext/stopline/README.md).

### Modifié

- Carte de chaleur : les ERROR de toutes les vérifications (extensions comprises) sont marquées par des points rouges, dessinés au-dessus des points de WARNING, avec leur nombre dans la légende.
- Le README est désormais en français par défaut (`README.md`), la version chinoise est déplacée dans [doc/README.zh.md](README.zh.md).
- **Les voies parallèles ne comptent pas comme chevauchement** (`parallel_min_length` 10 m par défaut, `parallel_min_gap` 1.5 m par défaut, en ligne de commande `--parallel-min-length` / `--parallel-min-gap`) : deux lanelets toutes deux droites, ou de sens opposés (par exemple les deux sens d'une route dans un virage), qui se chevauchent sur une longueur ≥ `parallel_min_length` et dont les lignes centrales restent à ≥ `parallel_min_gap` l'une de l'autre le long du chevauchement ne comptent plus comme chevauchement. Les voies qui se chevauchent le long d'une route étroite ou qui se rétrécit (par exemple des voies opposées dessinées trop larges) étaient auparavant signalées par la vérification 2 comme « crossing overlap without right_of_way », avec un p plutôt élevé à cause de leur grande surface, et par la vérification 1 comme « intersects other lanes » ; elles ne sont plus signalées par aucune des deux. Les convergences / croisements dont les lignes centrales se rejoignent, ainsi que les virages de même sens qui longent une voie voisine, ne sont pas concernés. Le modèle de notation a été réentraîné avec la nouvelle règle.

### Corrigé

- Dans la liste des éléments ignorés en fin de rapport, un id qui n'est pas une lanelet mais qui a bien masqué des problèmes (par exemple le way d'une ligne d'arrêt pour stopline) est affiché `way <id> ... N issue(s) suppressed`, et non plus `not found in map`.
- Carte de chaleur : un problème sans coordonnées était placé à la position moyenne des milieux des lanelets concernées, ce qui tombait dans un endroit sans rapport lorsqu'elles sont très éloignées, par exemple au milieu de la carte pour un right_of_way qui référence une lanelet d'une autre intersection. Au-delà de `heatmap.radius`, la position de la première lanelet est désormais utilisée ; le « do not overlap at all » de la vérification 2 est placé sur la lanelet qui référence l'élément de régulation.

## [3.1.0] - 2026-10-21

### Ajouté

- **Extension `altitude`** : détecte les points anormaux de l'altitude `ele` sur les bordures de voie (sauts, pics, dévers excessif, absence de `ele`) et génère dans le répertoire des logs un graphique d'évolution de l'altitude `<nom du log>_altitude.png`, voir [ext/altitude/README.md](../ext/altitude/README.md).
- **Fenêtre interactive d'altitude** : avec `isShow: true` dans la configuration, une fenêtre indépendante montrant l'altitude en vue de dessus s'ouvre à la fin du rapport ; un clic sur un point anormal ou sur une lanelet affiche son profil en long et ses détails dans une seconde petite fenêtre.
- **Toutes les informations de la carte** : `ctx.nodes` / `ctx.ways` / `ctx.relations` / `ctx.map` donnent accès à tous les nœuds, ways et relations du fichier de carte (tous les tags, attributs XML et membres) ainsi qu'à `MetaInfo` ; une nouvelle extension n'a pas besoin de modifier le code de lecture de la carte, voir [ext/README.md](../ext/README.md).
- **Fichiers de sortie et fenêtres des extensions** : `ctx.output_prefix` est le préfixe de chemin du log, les fichiers générés par une extension portent le même nom que le log ; les fenêtres qu'une extension crée avec pyplot s'ouvrent à la fin du rapport, en même temps que celle de la carte de chaleur.

### Modifié

- Les lanelets à la structure incomplète (pas exactement une bordure gauche et une bordure droite, ou référence à un way / nœud inexistant) étaient auparavant ignorées silencieusement ou faisaient planter le programme ; elles sont désormais listées au début du rapport : `Lanelets not loaded (incomplete, not checked): ...`.
- **Incompatible** : `utils.lanelet_map.load_map()` renvoie un `LaneletMap` (auparavant `(lanelets, reg_elems, aois)`), et les paramètres de `MapContext(lanelet_map, opts, ...)` changent en conséquence ; `utils.heatmap.show_heatmap()` est renommée `show_windows()`. Les vérifications et extensions qui n'accèdent à la carte que via `ctx` ne sont pas concernées.

## [3.0.0] - 2026-10-21

Nouveau framework de vérifications par extension : il suffit de créer un répertoire sous `ext/` pour ajouter une vérification.

### Ajouté

- **Extensions `ext/<nom>/`** : chaque extension a son propre script, sa propre configuration et son README.md.
  - Les extensions avec `enable: true` dans leur configuration s'exécutent après les vérifications 1 à 3.
  - Leurs résultats sont écrits dans la même sortie et le même log, et comptent dans le Summary et le code de sortie.
  - La liste d'ignorés, l'AOI et la carte de chaleur sont traitées comme pour les vérifications 1 à 3.
  - Pour en écrire une, voir [ext/README.md](../ext/README.md).
- **Extension `crosswalk`** : mesure de combien chaque extrémité d'un passage piéton dépasse latéralement de la route, et émet un WARNING au-delà de `max_extension`, voir [ext/crosswalk/README.md](../ext/crosswalk/README.md).
- **Modèle `ext/_template/`** : à copier pour créer une extension. C'est aussi un exemple exécutable (il vérifie les tags obligatoires des lanelets véhicule), qui ne s'exécute pas automatiquement.
- **Interface des extensions** : une extension n'a besoin que d'une fonction `check(ctx, cfg, out)`.
  - `ctx` (`MapContext` dans [utils/context.py](../utils/context.py)) fournit la carte ainsi que des résultats de calcul partagés : chevauchements de lanelets, relations prédécesseur / successeur, filtrage AOI, présélection spatiale, etc. Ces résultats sont communs avec les vérifications 1 et 2 et ne sont calculés qu'une fois.
  - Les alertes émises via `out` sont automatiquement rattachées à cette vérification.
  - Un `DEFAULT_CONFIG` optionnel donne les valeurs par défaut des paramètres ; s'il est défini, un nom de paramètre mal orthographié dans la configuration provoque une erreur.
  - Une fonction optionnelle `configure(cfg)` permet de valider les paramètres.
  - Les modules auxiliaires de `script/` peuvent être importés en relatif.
- **Options de ligne de commande** :

  | Option | Effet |
  |---|---|
  | `--ext NAME[,NAME...]` | Exécute les extensions indiquées, quelle que soit la valeur de `enable` |
  | `--only-ext NAME[,NAME...]` | N'exécute que les extensions indiquées, sans les vérifications 1 à 3 |
  | `--no-ext` | N'exécute aucune extension |
  | `--set NAME.KEY=VALUE` | Remplace un paramètre de la configuration d'une extension, répétable |
  | `--list-ext` | Liste toutes les extensions et indique si elles sont activées |

- **Isolation des erreurs** : si une extension lève une exception, `[ERROR] extension <nom> crashed` est affiché avec la traceback, et les autres vérifications se poursuivent normalement.
- **Carte de chaleur** : les problèmes des extensions sont marqués par des points verts, une forme par extension. Ils n'interviennent ni dans la coloration ni dans la détermination des zones, et leur nombre est indiqué à part dans les Hotspots.
- **Liste d'ignorés** : dans `config/ignore.yaml`, le nom d'une extension peut servir de clé pour lister les lanelets ignorées uniquement par cette extension, par exemple `crosswalk: [19942]`.
- **Tests** : `python3 -m unittest discover -s tests` charge automatiquement chaque extension de `ext/` et l'exécute une fois sur une carte synthétique.

### Modifié

- Le déroulement des vérifications 1 à 3 passe de `check_lanelet_map.py` à [utils/checks.py](../utils/checks.py). `utils/build_dataset.py` et `train_model.py` n'importent plus le script d'entrée.
- Dans la section Ignored lanelets en fin de rapport, les entrées des vérifications qui n'ont pas été exécutées sont marquées `check not run`.

### Corrigé

- La liste d'ignorés accepte désormais les id de lanelet négatifs (éléments créés par des éditeurs comme JOSM).
- Une liste d'ignorés écrite `all: 614` (et non une liste) produit maintenant un message d'erreur et le code de sortie 2, au lieu d'un plantage.
- Une liste d'ignorés écrite sous forme de mapping `{614: raison}` ne perd plus la raison.

## [2.1.1] - 2026-10-19

### Ajouté

- **`install.sh`** : installe en une fois toutes les dépendances sauf ROS / Autoware (Ubuntu 22.04).
  - apt installe `python3-pip`, `python3-tk` (pour la fenêtre de la carte de chaleur) et `git`.
  - pip installe numpy, PyYAML, matplotlib, scipy et scikit-learn dans le répertoire `libs/` du projet, sans toucher au système ni au répertoire utilisateur.
  - numpy est limité à `< 2` pour rester compatible avec ROS 2 Humble.
- Au démarrage, `check_lanelet_map.py` et `train_model.py` placent `libs/` en tête de `sys.path`.

## [2.1.0] - 2026-10-19

### Ajouté

- **Fenêtre de la carte de chaleur interactive** :
  - Clic sur un point de problème : affiche le numéro de lanelet, la vérification et le p des problèmes à cet endroit, entoure en orange les lanelets concernées, et affiche dans le terminal les lignes correspondantes du log.
  - Clic ailleurs : affiche le numéro de la lanelet à cet endroit.
  - Le clic fonctionne aussi en mode zoom / déplacement.
- `train_model.py --skip-build` : entraîne directement sur les données existantes de `data/`, sans les régénérer.

### Modifié

- **Incompatible** : `train_model.py` effectue désormais en une seule fois la génération des données d'entraînement et l'entraînement.
  - L'ancien `build_dataset.py` est déplacé dans [utils/build_dataset.py](../utils/build_dataset.py) et ne s'exécute plus seul.
  - La partie entraînement est déplacée dans [utils/tranning.py](../utils/tranning.py).
  - `train_model.py` prend `config/dataset.yaml` avec `-c` ; l'option `--data` est supprimée.
- `sqy_map_planning` est temporairement retiré de `config/dataset.yaml`.

## [2.0.0] - 2026-10-16

### Ajouté

- **Vérification 3 : Autoware** (`autoware_checking: true`, nécessite de sourcer ROS).
  - Exécute [utils/validate_autoware_map.py](../utils/validate_autoware_map.py), version Python de `autoware_lanelet2_validation`.
  - Vérifie les erreurs de chargement de la carte, `format_version`, l'altitude `ele` des nœuds et les feux de circulation.
  - Ses résultats `turn_direction` sont fusionnés dans la vérification 1 ; une même lanelet n'est signalée qu'une fois.
  - Ligne de commande : `--[no-]autoware-checking`.
- **Notation des alertes** (`Using_LR: true`) : une régression logistique attribue un score aux alertes des vérifications 1 et 2 signalant un `turn_direction` / `right_of_way` manquant.
  - Affiche `[WARNING p=…]`, trié par p décroissant. Le Summary indique le nombre d'alertes avec p < 0.5.
  - Le modèle `config/model.yaml` est entraîné par `train_model.py` à partir de l'historique git des dépôts de cartes ; la liste des dépôts et les règles d'étiquetage sont dans `config/dataset.yaml`.
  - La notation n'utilise que les nombres du modèle et ne nécessite pas scikit-learn.
  - Ligne de commande : `--[no-]using-lr`, `--model-file`.
- **Carte de chaleur des problèmes** (`heatmap.enabled: true`) :
  - Liste en fin de rapport les zones à forte concentration de problèmes (Hotspots) et génère un `.png` du même nom dans le répertoire des logs.
  - Pondérée par p lorsque `Using_LR` est activé.
  - Avec `isShow: true`, la fenêtre de la carte de chaleur s'ouvre à la fin du rapport.
  - Ligne de commande : `--[no-]heatmap`, `--[no-]show-heatmap`.
- README.md.

### Modifié

- **Incompatible** : `validate_autoware_map.py` passe de la racine à `utils/` et peut toujours être exécuté seul : `python3 utils/validate_autoware_map.py lanelet2_map.osm`.
- **Incompatible** : avec `only_check_AOI: true` et aucune AOI dans la carte, plus aucune vérification n'est effectuée (auparavant, toute la carte était vérifiée).
- Les réglages par défaut de `config/config.yaml` dans le dépôt deviennent :
  - `only_check_AOI` et `autoware_checking` désactivés ;
  - `heatmap`, `Using_LR` et `isShow` activés.

## [1.0.0] - 2026-10-15

Première version.

### Ajouté

- **`check_lanelet_map.py`** : lit une carte Lanelet2 au format OSM, en coordonnées locales si `local_x` / `local_y` sont présents, sinon en projetant la latitude / longitude. Ne dépend que de numpy et PyYAML.
- **Vérification 1 : turn_direction** :
  - Vérifie que les virages (variation de cap ≥ `turn_angle` sur `turn_window` mètres) ont un `turn_direction`.
  - Vérifie que les lanelets en ligne droite qui croisent d'autres voies ou convergent avec elles ont un `turn_direction`.
  - Options associées : `ignore_isolated_turns`, `straight_as_turn_light`.
- **Vérification 2 : right_of_way** :
  - Vérifie que les paires de lanelets qui se croisent / convergent (surface de chevauchement ≥ `min_overlap_area`) ont un élément de régulation `right_of_way` ; la sortie est groupée par zone (en général une intersection).
  - Vérifie que les `right_of_way` existants sont référencés par la lanelet prioritaire.
  - Vérifie que les deux lanelets se chevauchent réellement ; émet une ERROR si elles ne se chevauchent pas du tout.
- **`only_check_AOI`** : ne vérifie que les lanelets entièrement situées dans les AOI de la carte.
- **Liste d'ignorés `config/ignore.yaml`** : la portée peut être `all`, `turn_direction` ou `right_of_way`. La fin du rapport indique combien de problèmes chaque entrée a masqués.
- **Configuration et sortie** :
  - Le fichier de configuration est `config/config.yaml` ; les options de ligne de commande sont prioritaires.
  - Sortie colorée dans le terminal, écrite aussi dans le log `logs/map_check_YYYYmmdd_HHMMSS.log`.
  - Code de sortie : `0` aucun problème, `1` des problèmes.
- **`validate_autoware_map.py`** : version Python de `autoware_lanelet2_validation`, nécessite ROS, exécutable seul.

[Non publié]: https://github.com/Edouard-ZHOU-fr/MapChecker/compare/3.3.0...HEAD
[3.3.0]: https://github.com/Edouard-ZHOU-fr/MapChecker/compare/3.2.0...3.3.0
[3.2.0]: https://github.com/Edouard-ZHOU-fr/MapChecker/compare/3.1.0...3.2.0
[3.1.0]: https://github.com/Edouard-ZHOU-fr/MapChecker/compare/3.0.0...3.1.0
[3.0.0]: https://github.com/Edouard-ZHOU-fr/MapChecker/compare/2.1.1...3.0.0
[2.1.1]: https://github.com/Edouard-ZHOU-fr/MapChecker/compare/2.1.0...2.1.1
[2.1.0]: https://github.com/Edouard-ZHOU-fr/MapChecker/compare/2.0.0...2.1.0
[2.0.0]: https://github.com/Edouard-ZHOU-fr/MapChecker/compare/1.0.0...2.0.0
[1.0.0]: https://github.com/Edouard-ZHOU-fr/MapChecker/releases/tag/1.0.0
