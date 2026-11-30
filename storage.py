"""Gestion des fichiers joints : copie organisée sur disque et ouverture native.

Ce module s'occupe du côté « système de fichiers » :
- nettoyer les noms de dossiers pour Windows (caractères interdits, noms réservés),
- copier les fichiers joints dans `<racine>/<Matière>/<Type>/` sans écraser les doublons,
- ouvrir un fichier/URL avec le programme par défaut du PC.
"""
from __future__ import annotations

import os
import re          # Expressions régulières (regex) pour nettoyer du texte
import shutil      # Fonctions de haut niveau pour copier/déplacer des fichiers
import subprocess  # Pour lancer des programmes externes (Explorateur, xdg-open...)
import sys
import webbrowser  # Pour ouvrir une URL dans le navigateur par défaut
from dataclasses import dataclass
from pathlib import Path

# Regex des caractères interdits dans un nom de fichier/dossier sous Windows
_INVALID_WIN_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
# Noms réservés par Windows qu'on ne peut pas utiliser comme nom de dossier (CON, PRN, COM1...)
_RESERVED_WIN_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


@dataclass(frozen=True)  # `frozen=True` rend l'objet immuable (non modifiable après création)
class AttachedFile:
    path: Path
    filename: str
    copied: bool


def is_web_url(value: str | None) -> bool:
    v = (value or "").strip().lower()
    return v.startswith(("http://", "https://"))


def sanitize_segment(name: str, fallback: str = "Autre") -> str:
    """Rend un nom de matière/type sûr comme nom de dossier Windows."""
    cleaned = _INVALID_WIN_CHARS.sub("-", (name or "").strip())
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")
    if not cleaned:
        return fallback
    if cleaned.upper() in _RESERVED_WIN_NAMES:
        return f"_{cleaned}"
    return cleaned


def suggest_title_from_filename(filename: str) -> str:
    """Propose un titre lisible à partir d'un nom de fichier."""
    stem = Path(filename).stem
    pretty = re.sub(r"[_\s]+", " ", stem).strip()
    return pretty or filename


def format_size(size_bytes: int) -> str:
    if size_bytes < 1024:
        return f"{size_bytes} o"
    if size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.0f} Ko"
    if size_bytes < 1024 * 1024 * 1024:
        return f"{size_bytes / (1024 * 1024):.1f} Mo"
    return f"{size_bytes / (1024 * 1024 * 1024):.2f} Go"


def target_folder(storage_root: Path, matiere: str, type_cours: str) -> Path:
    return (
        storage_root.expanduser()
        / sanitize_segment(matiere, "Divers")
        / sanitize_segment(type_cours, "Notes")
    )


def unique_dest_path(dest_dir: Path, filename: str) -> Path:
    """Retourne un chemin disponible dans `dest_dir` sans écraser de fichier existant."""
    candidate = dest_dir / filename
    if not candidate.exists():
        return candidate
    stem = Path(filename).stem
    suffix = Path(filename).suffix
    index = 2
    while True:
        candidate = dest_dir / f"{stem}_{index}{suffix}"
        if not candidate.exists():
            return candidate
        index += 1


def is_inside(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except (ValueError, OSError):
        return False


def attach_file(
    source: str | Path,
    storage_root: Path,
    matiere: str,
    type_cours: str,
    copy_to_storage: bool = True,
) -> AttachedFile:
    """Joint un fichier local à un cours et le classe dans `<racine>/<Matière>/<Type>/`."""
    src = Path(source).expanduser()
    if not src.exists() or not src.is_file():
        raise FileNotFoundError(f"Fichier introuvable : {src}")

    if not copy_to_storage:
        return AttachedFile(path=src.resolve(), filename=src.name, copied=False)

    dest_dir = target_folder(storage_root, matiere, type_cours)
    dest_dir.mkdir(parents=True, exist_ok=True)

    # Si le fichier est déjà dans le dossier cible exact, inutile de le dupliquer.
    if src.resolve().parent == dest_dir.resolve():
        return AttachedFile(path=src.resolve(), filename=src.name, copied=False)

    dest = unique_dest_path(dest_dir, src.name)
    shutil.copy2(src, dest)
    return AttachedFile(path=dest.resolve(), filename=src.name, copied=True)


def relocate_managed_file(
    current_link: str,
    storage_root: Path,
    new_matiere: str,
    new_type: str,
) -> str:
    """Déplace un fichier déjà géré dans `storage_root` si sa matière ou son type change."""
    link = (current_link or "").strip()
    if not link or is_web_url(link):
        return link
    src = Path(link).expanduser()
    if not src.exists() or not src.is_file():
        return link
    if not is_inside(src, storage_root):
        return link

    dest_dir = target_folder(storage_root, new_matiere, new_type)
    if src.resolve().parent == dest_dir.resolve():
        return str(src.resolve())

    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = unique_dest_path(dest_dir, src.name)
    old_parent = src.parent
    shutil.move(str(src), str(dest))
    _prune_empty_dirs(old_parent, stop_at=storage_root)
    return str(dest.resolve())


def _prune_empty_dirs(folder: Path, stop_at: Path) -> None:
    """Supprime les sous-dossiers vides jusqu'à `stop_at` (exclu)."""
    try:
        stop_resolved = stop_at.resolve()
        current = folder.resolve()
        while current != stop_resolved and is_inside(current, stop_resolved):
            if any(current.iterdir()):
                break
            current.rmdir()
            current = current.parent
    except OSError:
        pass


def open_target(target: str | None) -> tuple[bool, str]:
    """Ouvre une URL dans le navigateur ou un fichier/dossier avec l'app par défaut."""
    value = (target or "").strip()
    if not value:
        return False, "Aucun fichier ou lien renseigné."

    if is_web_url(value):
        webbrowser.open(value)
        return True, ""

    path = Path(value).expanduser()
    if not path.exists():
        return False, f"Chemin introuvable : {path}"

    try:
        if sys.platform.startswith("win"):
            os.startfile(str(path))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
        return True, ""
    except OSError as exc:
        return False, f"Impossible d'ouvrir {path.name} : {exc}"


def reveal_in_explorer(target: str | None) -> tuple[bool, str]:
    """Ouvre l'Explorateur sur le fichier (ou son dossier parent)."""
    value = (target or "").strip()
    if not value or is_web_url(value):
        return False, "Aucun fichier local sélectionné."
    path = Path(value).expanduser()
    if path.exists() and path.is_file():
        if sys.platform.startswith("win"):
            subprocess.Popen(["explorer", "/select,", str(path.resolve())])
            return True, ""
        return open_target(str(path.parent))
    if path.parent.exists():
        return open_target(str(path.parent))
    return False, f"Dossier introuvable : {path.parent}"
