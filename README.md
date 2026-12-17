# RuneApp

Outil de bureau pour comparer des runes de Paladium à partir de captures d’écran. L’application lit les statistiques avec Tesseract, normalise les nombres et utilise aussi la couleur du texte pour retrouver la rareté. La grille permet de trier et de conserver les résultats.

## Lancement sous Windows

Installer Python avec Tkinter et Tesseract OCR avec les données anglaises. Ajouter Tesseract au PATH ou placer sa distribution complète dans un dossier local `tesseract` à côté de `main.py`.

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

Cliquer sur « Capturer la rune » puis placer la souris sur l’objet dans les deux secondes. Vérifier les chiffres avant de conserver le résultat. Si la capture est décalée, ajuster la zone des statistiques dans `capture_rune` et les valeurs de `RARITY_OFFSETS` selon la résolution et l’échelle de l’interface.

## Données locales

Au premier démarrage, le programme génère des illustrations de remplacement dans `runes/`. Les listes sont conservées dans `data/config/`. Les dernières captures de diagnostic sont écrites dans `data/debug/` et peuvent contenir une partie de l’écran. Ces dossiers sont exclus du suivi Git.
