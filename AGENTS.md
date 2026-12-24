# Comparaison de bgrep et ripgrep

Ce projet applique un correctif à bgrep 0.1.9 dans Blood v0.0.22, puis compare les résultats à ripgrep 16. Lancer les commandes depuis la racine.

```sh
bash -n prepare.sh
bash prepare.sh
mypy --strict --cache-dir .local/mypy bench*.py test*.py
python3 -m unittest -v
python3 bench.py
python3 bench.py --scale 10
python3 bench_tree.py
```

Le script vérifie les sources attendues avant d’appliquer le correctif. Sur un nouveau clone, il compile d’abord le binaire amont dans `.local/bgrep-original`. Conserver cette référence intacte. La version corrigée est `./bgrep`. Les deux annoncent 0.1.9. Ne pas modifier le journal pour améliorer un score.

## Travailler sur les correctifs

Les sources de travail sous `.local/src` ne sont pas suivies. Reporter chaque changement dans `patches/bgrep.patch` par rapport à la révision indiquée dans `prepare.sh`. Vérifier que le patch se réapplique sur les sources originales et que le résultat correspond aux sources testées. Ne pas écraser de changements locaux si la révision diffère.

```sh
git apply --reverse --check --directory=.local/src patches/bgrep.patch
git apply --reverse --check --directory=.local/src patches/semantic.patch
(
  export PATH="$PWD/.local/blood/toolchains/v0.0.22:$PATH"
  export HOME="$PWD/.local/home"
  cd .local/src || exit 1
  blood lint apps/bgrep/
  blood check apps/bgrep/ && blood test apps/bgrep/
)
```

Le lint amont renvoie le code 1 pour `sleep_in_test` dans le test du cache. Vérifier tout nouveau diagnostic. Passer un chemin explicite à bgrep dans les scripts, sinon il peut lire l’entrée standard. Les tests de parcours comparent les résultats triés hors chronométrage. Ne pas ajouter `--sort` aux mesures parallèles, car cette option limite rg à un thread.

## Recherche sémantique

Conserver les modifications Blood de `--sem` dans `patches/semantic.patch`, après le correctif classique. Incrémenter `VERSION` dans `semantic.py` si le modèle, le découpage ou le schéma SQLite change. Lancer `bash -n setup-semantic.sh` puis `ruff check semantic.py test_semantic.py bench_semantic.py`. Pour vérifier les types, utiliser `mypy --strict --ignore-missing-imports semantic.py` dans un environnement avec les modules de calcul installés.

Les tests hors ligne invoquent la copie installée. Après une modification, réinstaller avec `bash setup-semantic.sh`, vérifier que `bgrep-sem` figure dans le PATH et relancer `python3 -m unittest -v`. Sans cette installation les deux tests du modèle sont ignorés. Consulter le README pour le corpus de comparaison.
