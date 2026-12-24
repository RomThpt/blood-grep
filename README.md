# bgrep face à ripgrep

Sur un journal de 50 Mo, **bgrep trouve les 28 166 lignes de la regex de Blood en 13,07 ms**, contre 32,58 ms pour ripgrep. Le classement s’inverse pour compter les lignes commençant par `2026-`. Ce dépôt permet de rejouer les deux recherches avec les mêmes données et de vérifier les résultats avant de comparer les temps.

## Reproduire les mesures

Prévoir Python 3.10 ou plus récent, ripgrep (`rg`), la CLI GitHub authentifiée (`gh`), Bash, tar et les [outils de compilation de Blood](https://github.com/anomalyco/blood/tree/v0.0.22#get-started). Environ 4 Go d’espace libre sont nécessaires sur macOS avec les caches de compilation et les tests.

```sh
gh repo clone RomThpt/blood-grep
cd blood-grep
bash prepare.sh
python3 -m unittest -v
python3 bench.py
python3 bench.py --scale 10
```

La préparation télécharge [Blood v0.0.22](https://github.com/anomalyco/blood/tree/0d07ddcf89721ce27cff19f8a346029fc0f28937), vérifie l’archive du compilateur avec les sommes publiées, compile `bgrep` en mode release et génère le journal en Blood. Le compilateur reste dans `.local/`. La procédure a été testée sur macOS Apple Silicon. Les cibles Linux du script restent à vérifier.

Pour voir les cinq premières correspondances de la recherche publiée par Blood, lancer la commande suivante.

```sh
./bgrep --no-config -j1 -m 5 'svc-(0[0-9]|1[0-5]).*ms=[89][0-9]{2}' log50m.txt
```

## Résultats du 24 décembre 2026

Mesures locales sur macOS arm64, bgrep 0.1.9 et ripgrep 16.0.0. Les colonnes donnent les médianes en millisecondes. Une valeur plus basse indique une recherche plus rapide.

| Recherche | bgrep 50 Mo | rg 50 Mo | bgrep 503 Mo | rg 503 Mo |
|---|---:|---:|---:|---:|
| Regex de Blood, lignes complètes | **13,07** | 32,58 | **102,88** | 292,42 |
| Même regex, comptage | **13,25** | 31,59 | **106,89** | 274,43 |
| Texte rare `-F NEEDLE_A` | **5,46** | 6,49 | **31,97** | 40,20 |
| Comptage `-c ERROR` | **6,50** | 7,01 | **42,92** | 45,61 |
| Début de ligne `-c '^2026-'` | 27,39 | **15,65** | 251,70 | **130,70** |
| Même texte sans ancre `-c '2026-'` | 13,84 | 13,85 | 117,23 | 113,00 |

Le gain sur la regex reste visible quand on ne demande que le nombre de correspondances. Les deux dernières lignes isolent un autre comportement. Toutes les lignes commencent par `2026-`, donc retirer `^` conserve le résultat. Sur 503 Mo, le temps de bgrep passe de 251,70 à 117,23 ms. Une piste consiste à profiler [le traitement des préfixes ancrés](https://github.com/anomalyco/blood/blob/v0.0.22/apps/bgrep/search.blood#L286-L325) et à comparer le coût par ligne. Ces mesures seules ne permettent pas d’attribuer l’écart à une fonction précise.

## Protocole et limites

- Le [jeu de référence](https://github.com/anomalyco/blood-benchmarks/blob/a093f1b164ce82a11b5e2d418816631dace3a19e/results/v0.0.17/cli-suite.json) correspond à `corpus_log_regex_1t_pipe`. Le script vérifie le SHA-256 des 50 347 177 octets du journal. L’option `--scale 10` concatène dix copies dans un fichier temporaire. Elle augmente la taille sans diversifier les données.
- Les deux outils reçoivent `--no-config -j1`. Une exécution de référence de rg précède deux passages de chauffe par outil et vingt passages mesurés dans l’ordre bgrep, rg, rg, bgrep. Chaque sortie est comparée octet par octet à la référence. Un résultat inattendu interrompt la mesure. Pour `-c`, seul le nombre est comparé.
- Le temps inclut la création du processus et la lecture de sa sortie par Python. Les fichiers sont en cache. Les processeurs ne sont pas réservés et les petits écarts peuvent provenir du bruit de mesure. Le [protocole amont](https://github.com/anomalyco/blood-benchmarks/blob/main/METHODOLOGY.md) et les versions utilisées diffèrent. Ces chiffres comparent deux exécutables sur ces recherches.

## Compatibilité et pistes de travail

Trois écarts avec rg 16 ont été reproduits sur bgrep 0.1.9. Les six recherches chronométrées ne les déclenchent pas.

| Issue Blood | Observation locale |
|---|---|
| [#2756](https://github.com/anomalyco/blood/issues/2756) | Avec `-S` et `\p{Ll}`, bgrep renvoie six lignes et rg quatre sur l’exemple de l’issue. |
| [#2758](https://github.com/anomalyco/blood/issues/2758) | Avec `-U --json`, bgrep regroupe deux lignes dans un seul enregistrement de correspondance. |
| [#2700](https://github.com/anomalyco/blood/issues/2700) | Avec `-U --vimgrep -r`, bgrep affiche la première ligne originale et omet le remplacement multiligne. |

La prochaine comparaison utile porterait sur une arborescence réelle, avec le même nombre de threads et des sorties triées après la mesure. Voir [#2183 sur la durée des mesures](https://github.com/anomalyco/blood/issues/2183), [#2595 sur le parallélisme](https://github.com/anomalyco/blood/issues/2595) et [#2554 sur les fichiers .gitignore imbriqués](https://github.com/anomalyco/blood/issues/2554).

Le générateur du journal provient de [Blood](https://github.com/anomalyco/blood/blob/v0.0.22/apps/bdev/bench/cli/corpus.blood), sous [licence MIT](corpus/LICENSE).
