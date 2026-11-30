"""Gestion centralisée des chemins (mode développement Python et mode .exe PyInstaller).

Quand on lance `python main.py`, les fichiers sont lus depuis le dossier du projet.
Quand l'application est compilée en `.exe`, PyInstaller décompresse les ressources
dans un dossier temporaire (`sys._MEIPASS`), tandis que les données utilisateur
(`cours.db`, `settings.json`) doivent rester dans un dossier permanent et accessible en écriture.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

APP_DIR_NAME = "MesCoursASRBD"
DEFAULT_STORAGE_DIR_NAME = "Mes cours ASRBD"


def is_frozen() -> bool:
    """True lorsque l'application tourne en exécutable PyInstaller (.exe)."""
    # `getattr(obj, "attr", False)` évite une erreur si l'attribut n'existe pas
    return bool(getattr(sys, "frozen", False))


def bundle_dir() -> Path:
    """Dossier contenant les ressources embarquées (lecture seule en .exe)."""
    if is_frozen() and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    # `__file__` désigne le chemin du fichier `.py` courant ; `.parent` donne son dossier
    return Path(__file__).resolve().parent


def app_dir() -> Path:
    """Dossier où se trouve le script principal ou le fichier .exe."""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def assets_dir() -> Path:
    """Dossier assets/ embarqué (icônes et polices par défaut).
    L'opérateur `/` sur un objet `Path` assemble des chemins proprement (ex: dossier / "assets").
    """
    return bundle_dir() / "assets"


def data_dir() -> Path:
    """Dossier persistant et accessible en écriture pour la base et la config.

    - En mode script Python : dossier du projet (compatibilité directe).
    - En mode .exe :
      * mode portable si `cours.db` ou `portable.txt` se trouve à côté du .exe,
      * sinon `%LOCALAPPDATA%\\MesCoursASRBD` (garanti sans problème de droits).
    """
    local_app = app_dir()
    if not is_frozen():
        return local_app

    if (local_app / "cours.db").exists() or (local_app / "portable.txt").exists():
        return local_app

    base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
    target = Path(base) / APP_DIR_NAME if base else Path.home() / f".{APP_DIR_NAME.lower()}"
    target.mkdir(parents=True, exist_ok=True)
    return target


def db_path() -> Path:
    return data_dir() / "cours.db"


def settings_path() -> Path:
    return data_dir() / "settings.json"


def user_icons_dir() -> Path:
    path = data_dir() / "user_icons"
    path.mkdir(parents=True, exist_ok=True)
    return path


def default_storage_dir() -> Path:
    """Dossier racine proposé par défaut pour ranger les fichiers de cours joints."""
    docs = Path.home() / "Documents"
    if docs.exists():
        return docs / DEFAULT_STORAGE_DIR_NAME
    return Path.home() / DEFAULT_STORAGE_DIR_NAME
