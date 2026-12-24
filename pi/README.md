# Recherche de code dans Pi

L’extension ajoute `code_search` et demande à Pi de l’utiliser en premier. Les outils intégrés de Pi restent disponibles. La version testée est Pi 1.11.0.

Depuis la racine du dépôt, essayer l’extension pour une session avec le binaire du projet.

```sh
export PATH="$PWD:$HOME/.local/bin:$PATH"
pi -e "$PWD/pi/bgrep.js"
```

Pour la conserver, ajouter le chemin absolu de `pi/bgrep.js` à la liste `extensions` des paramètres Pi, puis ouvrir une nouvelle session. Un profil qui charge déjà ce fichier n’a besoin d’aucune entrée supplémentaire. Pi fournit `typebox` au chargement.

| Mode | Exemple de paramètres | Comportement |
| --- | --- | --- |
| Texte | `{"mode":"literal","query":"parse_config_bytes"}` | `bgrep -n -F` |
| Expression | `{"mode":"regex","query":"^pub fn","directory":"src"}` | `bgrep -n`, puis `rg` si le premier renvoie le code 2 |
| Fichiers | `{"mode":"files"}` | `bgrep --files` |
| Sens | `{"mode":"semantic","query":"read config file"}` | `bgrep --sem`, cinq extraits au maximum |

Le répertoire par défaut est celui de la session. Si `bgrep` manque, les trois premiers modes utilisent `rg`. Un résultat vide ne déclenche aucune autre recherche. La réponse est limitée à 100 lignes et 12 000 caractères.

Le mode sémantique nécessite une version de bgrep avec `--sem` et son module local. Il met à jour un index. Privilégier une courte requête en anglais. Avec `"allowCk":true`, Pi peut utiliser `ck --sem` si le moteur manque. Demander l’accord pour cet index distinct avant d’activer l’option.

Les tests hors ligne utilisent `node --test pi/bgrep.test.js`. Ils vérifient les arguments, les erreurs, les moteurs de secours, les limites de sortie et l’annulation.
