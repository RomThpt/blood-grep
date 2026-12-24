# bgrep face à ripgrep

Cette version de **bgrep 0.1.9** corrige trois écarts avec ripgrep 16 et accélère le comptage des lignes commençant par un texte fixe. Sur un journal de 503 Mo, compter les lignes qui commencent par `2026-` prend **35,43 ms**, contre 251,70 ms avec la version d’origine et 129,58 ms avec ripgrep.

Le [correctif Blood](patches/bgrep.patch) s’applique à [Blood v0.0.22](https://github.com/anomalyco/blood/tree/0d07ddcf89721ce27cff19f8a346029fc0f28937). Il s’agit d’une variante locale. Les deux binaires conservent le numéro de version amont.

## Compiler et tester

Prévoir Python 3.10 ou plus récent, ripgrep 16, Git, la CLI GitHub authentifiée (`gh`), Bash, tar et les [outils de compilation de Blood](https://github.com/anomalyco/blood/tree/v0.0.22#get-started). Réserver environ 4 Go d’espace libre pour les sources, les caches et les tests.

```sh
gh repo clone RomThpt/blood-grep
cd blood-grep
bash prepare.sh
python3 -m unittest -v
./bgrep -n -m 5 '^2026-' log50m.txt
```

Le script vérifie l’archive du compilateur avec les sommes publiées, compile la référence dans `.local/bgrep-original`, applique le correctif et exécute les tests de bgrep avant de produire `./bgrep`. Le générateur écrit `log50m.txt`. Aucune installation globale n’est nécessaire. La procédure a été vérifiée sur macOS Apple Silicon. Les cibles Linux restent à tester.

## Recherche sémantique locale

Quand le nom d’une fonction est inconnu, utiliser une courte description en anglais. Le premier argument `--sem` lance un module Python isolé depuis Blood. La recherche classique reste entièrement native.

```sh
# Après la compilation, avec uv installé
bash setup-semantic.sh
export PATH="$PWD:$HOME/.local/bin:$PATH"
bgrep --sem --index .local/src/apps/bgrep
bgrep --sem "search compressed files" .local/src/apps/bgrep
bgrep --sem "smart case" .local/src/apps/bgrep --json --limit 3
```

L’installation crée `~/.local/bin/bgrep-sem` et un environnement Python 3.13 sous `~/.local/share/blood-grep`. Elle récupère [Jina Embeddings v2 Base Code](https://huggingface.co/jinaai/jina-embeddings-v2-base-code/tree/516f4baf13dec4ddddda8631e019b5737c8bc250) au format ONNX quantifié, vérifie les empreintes SHA-256 du modèle et du tokenizer, puis exécute les recherches hors ligne sur CPU. Pour réutiliser les deux fichiers déjà téléchargés, passer leur dossier à `bash setup-semantic.sh`. Relancer le script après modification de `semantic.py`.

Chaque requête vérifie le contenu des fichiers et ne recalcule que les vecteurs des fichiers nouveaux ou modifiés. `--index` permet de préparer le cache et de lire les compteurs. Les fichiers supprimés ou devenus ignorés sont retirés. Les bases SQLite se trouvent sous `$XDG_CACHE_HOME/bgrep` ou `~/.cache/bgrep`, une par répertoire résolu et version du modèle. Elles contiennent des chemins, des noms de symboles, des lignes de début et de fin, des empreintes et des vecteurs. Le code source complet n’y est pas copié.

Le parcours suit `bgrep --files` avec les exclusions Git, y compris hors dépôt. Il retient les fichiers UTF-8 reconnus par [la liste des extensions](semantic.py) jusqu’à 1 Mio, sans suivre les liens symboliques. Le découpage utilise des déclarations et des fenêtres de 24 lignes. Seuls les 160 premiers jetons de chaque entrée sont encodés. Plusieurs fenêtres peuvent appartenir à la même fonction.

Le classement combine similarité cosinus et recouvrement des mots du symbole. Le score peut dépasser 1. Les cinq premiers résultats par défaut indiquent le chemin relatif, les lignes inclusives, le symbole détecté et le score. `--json` écrit un objet par ligne. `--limit` accepte 1 à 100. Utiliser `--` avant une requête commençant par un tiret.

### Essai sur les sources de bgrep

Pour chaque requête, une réussite exige que **la ligne de déclaration attendue** apparaisse dans l’un des cinq premiers résultats du bon fichier. [Le script](bench_semantic.py) contient les six cibles et leurs trois formulations.

| Moteur | Anglais court | Anglais long | Français | Médiane en anglais court |
| --- | ---: | ---: | ---: | ---: |
| bgrep avec Jina Code | 6/6 | 5/6 | 1/6 | 333 ms |
| ck 0.7.11 avec bge-small, `--sem` | 4/6 | 0/6 | 0/6 | 146 ms |
| ck 0.7.11 avec bge-small, `--hybrid` | 4/6 | 0/6 | 0/6 | 150 ms |

Mesure locale sur macOS Apple Silicon, 61 fichiers identiques avant application de `semantic.patch`, une exécution par requête après échauffement, lancement du processus inclus. L’indexation initiale a pris 106 s avec bgrep et 131 s avec ck. La seconde indexation bgrep a réutilisé les 61 fichiers en 0,44 s. Ce petit échantillon favorise les requêtes proches des noms anglais. Les modèles et les découpages diffèrent. Ces résultats ne prédisent pas ceux d’autres dépôts.

Pour reproduire sur une copie de travail neuve, conserver le `PATH` ci-dessus. Les deux dernières commandes supposent que ck et son modèle sont installés et créent un index ck sur la copie.

```sh
sample=$(mktemp -d .local/sample.XXXXXXXX)
cp -R .local/src/apps/bgrep "$sample/source"
git apply -R -p3 --directory="$sample/source" patches/semantic.patch
python3 bench_semantic.py bgrep "$sample/source"
python3 bench_semantic.py sem "$sample/source"
python3 bench_semantic.py hybrid "$sample/source"
```

## Comparer les recherches

```sh
python3 bench.py
python3 bench.py --scale 10
python3 bench_tree.py
```

Mesures locales du 24 décembre 2026 sur macOS arm64. Les temps sont des médianes en millisecondes. Pour chaque taille, la première colonne correspond à la variante corrigée et la seconde à ripgrep 16.0.0.

| Recherche | bgrep 50 Mo | rg 50 Mo | bgrep 503 Mo | rg 503 Mo |
|---|---:|---:|---:|---:|
| Regex de Blood, lignes complètes | 13,12 | 33,08 | 104,71 | 293,98 |
| Même regex, comptage | 13,18 | 31,42 | 107,48 | 276,91 |
| Texte rare `-F NEEDLE_A` | 5,82 | 7,25 | 33,33 | 41,88 |
| Comptage `-c ERROR` | 6,73 | 7,69 | 44,35 | 47,11 |
| Début de ligne `-c '^2026-'` | 5,78 | 16,04 | 35,43 | 129,58 |
| Même texte sans ancre `-c '2026-'` | 13,96 | 14,32 | 116,83 | 113,11 |

Le [benchmark initial](https://github.com/RomThpt/blood-grep/tree/f35391bf05c0dd2d543e0f0125026c32a021ed9d) et ces mesures proviennent de sessions distinctes. Le nouveau compteur repère les sauts de ligne par blocs de 64 octets avec des instructions SIMD et vérifie le préfixe à chaque début de ligne possible. Il traite séparément la première ligne et la fin du bloc. Les recherches qui demandent des positions, un maximum de résultats ou une comparaison insensible à la casse gardent le parcours général.

### Parcours parallèle et fichiers ignorés

Le test crée 10 000 fichiers de données et des règles imbriquées qui en laissent passer 8 200. Pour chaque commande, les trois outils reçoivent le même nombre de threads. Le script trie leurs sorties après la mesure et compare toutes les lignes, doublons compris. Il effectue deux tours de chauffe par outil et dix mesures dans un ordre alterné.

| Commande | Original | Corrigé | rg |
|---|---:|---:|---:|
| `--files -j1` | 18,19 | 18,14 | 21,06 |
| `--files -j8` | 11,85 | 11,55 | 16,46 |
| `-c NEEDLE_A -j1` | 106,87 | 108,07 | 208,76 |
| `-c NEEDLE_A -j8` | 61,97 | 61,81 | 128,54 |

Chaque worker des deux parcours parallèles non triés conserve une copie des règles héritées, identifiée par la clé du gestionnaire de règles. Un dossier qui définit ses propres règles reprend le chemin habituel. Le gain est faible ici. Sur une seconde arborescence de 16 000 fichiers et 500 règles inspirée de [#2554](https://github.com/anomalyco/blood/issues/2554), la médiane de `--files -j12` est passée de 19,58 à 17,59 ms. Le parcours trié reste inchangé.

### Protocole et limites

- Le [jeu de référence](https://github.com/anomalyco/blood-benchmarks/blob/a093f1b164ce82a11b5e2d418816631dace3a19e/results/v0.0.17/cli-suite.json) correspond à `corpus_log_regex_1t_pipe`. Le script vérifie le SHA-256 des 50 347 177 octets du journal. L’option `--scale 10` concatène dix copies dans un fichier temporaire. Elle augmente la taille sans diversifier les données.
- Les deux outils reçoivent `--no-config -j1`. Une exécution de référence de rg précède deux passages de chauffe par outil et vingt passages mesurés dans l’ordre bgrep, rg, rg, bgrep. Chaque sortie est comparée octet par octet à la référence. Pour `-c`, seul le nombre est comparé.
- Le temps inclut la création du processus et la lecture de sa sortie par Python. Les fichiers sont en cache. Les processeurs ne sont pas réservés et les petits écarts peuvent provenir du bruit de mesure. Voir les [limites du protocole](https://github.com/anomalyco/blood/issues/2183) et la [comparaison du parallélisme](https://github.com/anomalyco/blood/issues/2595).

## Compatibilité et attribution

Les [tests différentiels](test_bgrep.py) vérifient les cas suivants avec le binaire local et rg 16. Ils ne garantissent pas la parité sur toutes les options.

- [#2756](https://github.com/anomalyco/blood/issues/2756#issuecomment-8018881837) reprend le correctif de liqdmetal pour distinguer les littéraux des noms de propriétés Unicode avec `-S`.
- [#2758](https://github.com/anomalyco/blood/issues/2758#issuecomment-8018883633) adapte le correctif de liqdmetal pour séparer les enregistrements JSON par ligne quand aucune correspondance ne traverse la séparation. Un test supplémentaire vérifie les remplacements gourmands entre lignes vides.
- [#2700](https://github.com/anomalyco/blood/issues/2700) adapte le [correctif de cz-aldabra](https://github.com/cz-aldabra/blood/commit/4c6ec844e892d0ea4c203d454efa05d034ee9771) pour appliquer les remplacements avant de calculer les colonnes de `--vimgrep`. Les correspondances vides en début de ligne sont aussi testées pour [#2759](https://github.com/anomalyco/blood/issues/2759).

Les sources amont de [bgrep](https://github.com/anomalyco/blood/tree/v0.0.22/apps/bgrep) et du [générateur](https://github.com/anomalyco/blood/blob/v0.0.22/apps/bdev/bench/cli/corpus.blood) sont distribuées sous [licence MIT](patches/LICENSE).
