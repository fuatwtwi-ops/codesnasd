# Streamlabs Scene Switcher CLI

Ce dépôt contient un petit script Python (`deneme.py`) qui se connecte à
l'API OBS WebSocket (compatible Streamlabs Desktop) pour lister et
changer vos scènes.

## Prérequis

1. Activez le serveur OBS WebSocket dans Streamlabs Desktop ou OBS.
   - Port par défaut : `4455`
   - Notez le mot de passe configuré.
2. Installez les dépendances Python :

   ```bash
   pip install -r requirements.txt
   ```

## Utilisation

```bash
python deneme.py --host 127.0.0.1 --port 4455 --password VOTRE_MOT_DE_PASSE
```

Si vous omettez `--password`, le script vous demandera de le saisir de
manière sécurisée. Après connexion, la liste des scènes est affichée et
vous pouvez sélectionner celle à activer en entrant son numéro.

Tapez `q` pour quitter l'interface.
