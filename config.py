"""Configuration utilisateur persistée en JSON (profil, dossier de classement).

Ce module sauvegarde les préférences de l'étudiant dans un fichier `settings.json`
afin de les retrouver d'une ouverture à l'autre.
"""
from __future__ import annotations

import json  # Module standard Python pour lire/écrire du JSON
import os
from dataclasses import asdict, dataclass  # `@dataclass` génère automatiquement __init__, etc.
from pathlib import Path

import paths


# Une `dataclass` est une classe Python dédiée au stockage de données (comme une struct).
@dataclass
class AppSettings:
    etudiant: str = "Maëlle"
    formation: str = "Bac+3 ASRBD"
    storage_root: str = ""
    copy_files: bool = True

    def __post_init__(self) -> None:
        """Méthode spéciale appelée juste après la création de l'objet."""
        if not self.storage_root:
            self.storage_root = str(paths.default_storage_dir())

    @property  # Permet d'accéder à `settings.storage_path` comme à un attribut, sans `()`
    def storage_path(self) -> Path:
        return Path(self.storage_root).expanduser()  # Remplace `~` par le dossier utilisateur


class SettingsStore:
    """Classe chargée de lire et d'écrire les paramètres dans un fichier JSON."""

    def __init__(self, path: Path | str | None = None) -> None:
        self.path = Path(path) if path is not None else paths.settings_path()

    def load(self) -> AppSettings:
        """Charge `settings.json`, ou crée les paramètres par défaut s'il n'existe pas."""
        if not self.path.exists():
            settings = AppSettings()
            self.save(settings)
            return settings
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                return AppSettings()
            return AppSettings(
                etudiant=str(raw.get("etudiant") or "Maëlle"),
                formation=str(raw.get("formation") or "Bac+3 ASRBD"),
                storage_root=str(raw.get("storage_root") or paths.default_storage_dir()),
                copy_files=bool(raw.get("copy_files", True)),
            )
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            # Si le fichier JSON est corrompu, on repart proprement sur les valeurs par défaut
            return AppSettings()

    def save(self, settings: AppSettings) -> None:
        """Enregistre les paramètres sur disque de façon sûre (écriture temporaire puis remplacement)."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        # `asdict()` convertit la dataclass en dictionnaire Python pour pouvoir l'exporter en JSON
        tmp.write_text(
            json.dumps(asdict(settings), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        os.replace(tmp, self.path)  # Remplacement atomique : évite un fichier cassé en cas de crash
