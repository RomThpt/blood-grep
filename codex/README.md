# Recherche locale dans Codex

Le serveur MCP expose `code_search` sur l’entrée et la sortie standard. Il lance bgrep dans le répertoire demandé et renvoie des chemins relatifs à ce répertoire. Il refuse une recherche à la racine du système, sur tout le dossier personnel ou dans un dossier résolu hors du répertoire de lancement.

## Installer

Depuis la racine de ce dépôt, avec uv et Codex CLI sur macOS ou Linux, installer le serveur dans son propre environnement. Placer d’abord un binaire bgrep de confiance dans `~/.local/bin`. Adapter les chemins des exécutables si nécessaire.

```sh
base="$HOME/.local/share/blood-grep"
mkdir -p "$base"
uv venv --python 3.13 "$base/codex-env"
uv pip install --python "$base/codex-env/bin/python" mcp==1.30.0
install -m 600 codex/server.py "$base/codex-search.py"
codex mcp add bgrep --env "PATH=$HOME/.local/bin:/opt/homebrew/bin:$HOME/.cargo/bin:/usr/local/bin:/usr/bin:/bin" -- "$base/codex-env/bin/python" -IB "$base/codex-search.py"
codex mcp get bgrep
```

Dans `~/.codex/config.toml`, ajouter `tool_timeout_sec = 620` sous `[mcp_servers.bgrep]`, avant la section des variables d’environnement. Le premier calcul des vecteurs peut prendre plusieurs minutes. Pour les mises à jour du serveur, répéter la commande `install`. Ouvrir une nouvelle session Codex dans le projet.

## Utiliser

Dans les consignes globales de Codex, donner la priorité à `code_search` pour le texte, les expressions, les fichiers et les concepts. Garder la CLI bgrep si le serveur est indisponible. Depuis le dossier personnel, renseigner `directory` avec le répertoire du projet.

| Mode | Exemple |
| --- | --- |
| Texte exact | `{"mode":"literal","query":"load_settings"}` |
| Expression régulière | `{"mode":"regex","query":"^def","directory":"src"}` |
| Fichiers | `{"mode":"files","directory":"tests"}` |
| Sens | `{"mode":"semantic","query":"read settings","allow_index":true}` |

La recherche sémantique nécessite une version de bgrep avec `--sem` et le module bgrep-sem. Utiliser une courte phrase en anglais. Demander l’accord pour l’index avant de passer `allow_index`. Si le moteur sémantique manque, `allow_ck` permet le secours par ck avec un accord distinct pour son index. Ces paramètres indiquent au serveur qu’un accord a déjà été donné. Ils n’ouvrent pas de fenêtre de confirmation.

Les trois autres modes utilisent rg si bgrep manque. Une erreur de regex de code 2 déclenche aussi une tentative avec rg. Aucun résultat ne déclenche de nouvelle recherche. Les sorties sont limitées à 100 lignes et 12 000 caractères. Les recherches classiques ont un délai de 15 secondes par tentative, les recherches sémantiques 600 secondes.

Pour retirer le serveur, lancer `codex mcp remove bgrep` et retirer les consignes correspondantes.

## Vérifier

Avec les outils de recherche sur le PATH, lancer `"$base/codex-env/bin/python" -B -m unittest discover -s codex -v`. Le test de protocole ouvre un dossier temporaire et vérifie aussi la recherche sémantique si le module est installé.
