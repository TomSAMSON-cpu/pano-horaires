# pano-horaires

Horaires théoriques Irigo (Angers) pour **Pano** : un petit fichier par quai et par ligne,
par exemple `horaires/MONTAIG_07.txt` (Montaigne, ligne 07).

- `generer.py` télécharge le fichier officiel des horaires d'Irigo (GTFS, tous les arrêts,
  toutes les lignes) et écrit les fichiers de `horaires/`.
- `.github/workflows/horaires.yml` le lance **chaque nuit** sur GitHub et enregistre les
  changements. Les fichiers ne changent que quand Irigo publie de nouveaux horaires (et le
  1er de chaque mois).
- Pano télécharge le fichier de l'arrêt et de la ligne choisis sur sa page de réglages, une
  fois par jour quand le partage de connexion est actif, et le garde en mémoire.

Le fichier d'un arrêt est à l'adresse :
`https://raw.githubusercontent.com/TON_PSEUDO/pano-horaires/main/horaires/QUAI_LIGNE.txt`

Le dépôt doit rester **public** (Pano télécharge sans mot de passe).
Pour relancer à la main : onglet **Actions** > **Horaires Irigo** > **Run workflow**.
