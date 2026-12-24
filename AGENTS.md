# Essai de bgrep

Ce projet compare bgrep 0.1.9 compilé depuis les sources de Blood v0.0.22 à la version locale de ripgrep. Depuis la racine du projet, lancer les commandes suivantes.

```sh
bash prepare.sh
python3 -m unittest -v
./bgrep -n -m 5 'svc-(0[0-9]|1[0-5]).*ms=[89][0-9]{2}' log50m.txt
python3 bench.py
python3 bench.py --scale 10
```

Le script vérifie le SHA-256 du corpus et la sortie complète à chaque passage. Chaque outil effectue deux recherches de chauffe, puis vingt recherches mesurées en ordre alterné ABBA. Le temps inclut le démarrage du processus et la lecture de sa sortie par Python. La regex et le fichier proviennent du [résultat publié](https://github.com/anomalyco/blood-benchmarks/blob/a093f1b164ce82a11b5e2d418816631dace3a19e/results/v0.0.17/cli-suite.json) pour `corpus_log_regex_1t_pipe`. Les deux autres mesures servent de comparaison locale.

## Compiler et tester

Après la préparation initiale, vérifier les modifications depuis la racine. Garder la version locale du compilateur et les caches du projet dans le sous-shell. Ne pas modifier le code amont pour obtenir un meilleur score.

```sh
(
  set -e
  export PATH="$PWD/.local/blood/toolchains/v0.0.22:$PATH"
  export HOME="$PWD/.local/home"
  cd .local/src
  blood load .
  blood build --release bgrep.main -o ../../bgrep
  blood lint apps/bgrep/ || echo "Vérifier les diagnostics du code amont"
  blood check apps/bgrep/
  blood test apps/bgrep/
  cd ../../corpus
  blood load .
  blood lint .
  blood check .
  blood test .
  blood build --release bdev.main -o ../.local/generate
  cd ..
  .local/generate
)
```

Le lint amont signale notamment `sleep_in_test` dans le test du cache. Le générateur dans `corpus/generator.blood` reprend la partie journal du [générateur MIT d’Anomaly](https://github.com/anomalyco/blood/blob/v0.0.22/apps/bdev/bench/cli/corpus.blood). Le lanceur local écrit uniquement `log50m.txt`. Conserver cette référence intacte pour les comparaisons.

Toujours passer un chemin à bgrep dans un script, sinon il peut lire l’entrée standard. Pour examiner le moteur, commencer par [la recherche](https://github.com/anomalyco/blood/blob/v0.0.22/apps/bgrep/engine.blood) et [le traitement des fichiers](https://github.com/anomalyco/blood/blob/v0.0.22/apps/bgrep/file.blood).
