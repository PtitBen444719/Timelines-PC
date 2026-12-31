[README_Timeline.txt](https://github.com/user-attachments/files/37049313/README_Timeline.txt)
================================================================================
                                   TIMELINES
================================================================================

--------------------------------------------------------------------------------
1. PRÉREQUIS ET INSTALLATION DES DÉPENDANCES
--------------------------------------------------------------------------------

Timelines nécessite :
  - Python 3.10 ou supérieur
  - PySide6 (binding officiel Qt6, incluant QtPdf pour l'aperçu des PDF)

Remarque sur l'environnement virtuel (OPTIONNEL) :
  La création d'un environnement virtuel (venv) n'est pas obligatoire pour faire
  fonctionner Timelines, mais elle est recommandée pour isoler les dépendances.
  Note : sur les distributions Linux récentes (Linux Mint 22, Ubuntu 24.04+,
  Debian 12+), pip bloque par défaut l'installation globale (PEP 668) ;
  l'utilisation d'un environnement virtuel y est donc vivement conseillée.


>>> LINUX (Ubuntu / Linux Mint 22 / Debian)
-------------------------------------------
1. Installer Python 3, pip et les bibliothèques système requises par Qt6 :

   sudo apt update
   sudo apt install -y python3 python3-pip python3-venv \
       libegl1 libgl1 libxcb-cursor0 libxcb-icccm4 libxcb-image0 \
       libxcb-keysyms1 libxcb-randr0 libxcb-render-util0 libxcb-shape0 \
       libxcb-xfixes0 libxcb-xinerama0 libxkbcommon-x11-0 libdbus-1-3 \
       libfontconfig1 libfreetype6

2. Installer PySide6 :

   - Installation directe (si autorisée par votre distribution) :
     pip3 install PySide6

   - [OPTIONNEL — recommandé sur Mint 22 / Ubuntu 24.04+] Via environnement virtuel :
     python3 -m venv .venv
     source .venv/bin/activate
     pip install --upgrade pip
     pip install PySide6

3. Lancer l'application :
   python3 timelines.py
   (ou .venv/bin/python timelines.py si vous utilisez un environnement virtuel)


>>> WINDOWS (Windows 10 / 11)
-----------------------------
1. Installer Python 3 depuis https://www.python.org/downloads/
   (Cochez impérativement "Add Python to PATH" lors de l'installation).

2. Ouvrir l'Invite de commandes (cmd) ou PowerShell dans le dossier de Timelines.

3. Installer PySide6 :

   - Installation directe :
     pip install PySide6

   - [OPTIONNEL] Via environnement virtuel :
     python -m venv .venv
     .venv\Scripts\activate
     pip install --upgrade pip
     pip install PySide6

4. Lancer l'application :
   python timelines.py


>>> macOS (Intel et Apple Silicon)
----------------------------------
1. Installer Python 3 depuis https://www.python.org/downloads/
   ou via Homebrew :
     brew install python

2. Ouvrir le Terminal dans le dossier de Timelines.

3. Installer PySide6 :

   - Installation directe :
     pip3 install PySide6

   - [OPTIONNEL] Via environnement virtuel :
     python3 -m venv .venv
     source .venv/bin/activate
     pip install --upgrade pip
     pip install PySide6

4. Lancer l'application :
   python3 timelines.py


--------------------------------------------------------------------------------
2. DESCRIPTIF DE L'APPLICATION
--------------------------------------------------------------------------------

Timelines est une application de bureau développée en Python 3 et Qt6 (PySide6)
permettant de créer, organiser et exporter des fiches visuelles structurées
combinant un titre, un média (image ou PDF) et une grille de cases de texte.

FONCTIONNALITÉS PRINCIPALES :

- Gestion multi-documents par onglets :
  Ouvrez plusieurs projets simultanément dans des onglets déplaçables et
  fermables. Lors de l'ouverture ou de la création d'un document, vous pouvez
  choisir de l'ouvrir dans un nouvel onglet ou de fermer les onglets précédents.
  La fermeture du dernier onglet quitte automatiquement l'application.

- Titre et importation de média :
  Saisissez un titre en haut de la fiche et importez un fichier .jpg, .jpeg,
  .png ou .pdf (aperçu haute résolution de la première page) par glisser-déposer
  ou via le sélecteur de fichiers.

- Recadrage (Crop) non destructif :
  Recadrez l'image ou le PDF importé via le clic droit sur l'aperçu ou depuis le
  menu Édition (Ctrl+R). La fenêtre de recadrage propose 4 poignées aux coins
  pour ajuster le cadre, le déplacement du cadre complet, et la possibilité de
  réinitialiser le recadrage à tout moment.

- Grille de cases de texte :
  * Cases presque carrées disposées sur 8 colonnes par ligne.
  * Texte en gras, centré, calibré pour 12 caractères maximum par ligne avec
    retour à la ligne automatique et compteur de mots.
  * Bouton "+ Ajouter une case" placé dynamiquement après la dernière case
    (automatiquement exclu des exports et sauvegardes).

- Menu contextuel (clic droit sur une case) :
  * Associer une couleur et un nom à une case ; la palette ainsi créée est
    propre au fichier et immédiatement réutilisable sur les autres cases.
  * Insérer une case avant ou après la case sélectionnée.
  * Supprimer la case.

- Sauvegarde, préférences et sécurité :
  * Sauvegarde et ouverture au format .tml (structure JSON) avec liste des
    fichiers récemment ouverts.
  * Dossier de sauvegarde par défaut configurable (./images/timelines par
    défaut) via Fichier > Préférences ou Édition > Définir le chemin par défaut.
  * Historique Annuler (Ctrl+Z) et Refaire (Ctrl+Y) indépendant par onglet.
  * Confirmation de sauvegarde à la fermeture d'un onglet ou de l'application
    uniquement si le document contient des modifications non enregistrées.

- Exportation A4 vertical (300 DPI) :
  Exportez la fiche finale au format A4 portrait en PDF, PNG ou JPEG (Ctrl+E)
  avec mise à jour automatique de l'extension lors du choix du format.
