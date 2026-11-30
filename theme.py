"""Couleurs, icônes, polices et thème clair contrasté (fidèles à la maquette de Maëlle).

En Python, ce fichier sert de module de configuration visuelle : les autres
fichiers font `import theme` puis utilisent `theme.BG`, `theme.TEXT`, etc.
"""
from __future__ import annotations  # Permet d'écrire des types modernes comme `str | None`

import re
import shutil
import unicodedata
from pathlib import Path  # Objet moderne pour manipuler les chemins de fichiers

import flet as ft  # Bibliothèque d'interface graphique (aliasée en `ft` par convention)

import paths

ASSETS_DIR = paths.assets_dir()

# Palette de couleurs (constantes en MAJUSCULES par convention en Python)
BG = "#EAE2CC"          # fond beige
HEADER = "#DED5BC"      # bandeau du haut
CARD = "#F8F7F2"        # cartes, modales et champs
CARD_BORDER = "#DDD4BD"
BORDER_STRONG = "#B5AA92"
SURFACE_SOFT = "#EFE9D8"
TEXT = "#000000"        # noir pur pour toute la police d'écriture
MUTED = "#5C5649"       # utilisé uniquement pour les éléments graphiques secondaires (bordures/icônes)
ACCENT = "#2F2A20"      # boutons principaux sobres accordés au thème

# Dictionnaires Python (équivalent des Map / HashMap) associant un nom à une couleur
STATUT_COLORS = {
    "À voir": "#8A8577",
    "À réviser": "#E0902F",
    "Maîtrisé": "#4F9D5F",
}

TYPE_COLORS = {
    "Notes": "#5F6C7B",
    "TD": "#3B7A9E",
    "TP": "#765D9B",
    "Powerpoint": "#C46B39",
}

# Alias historiques utilisés uniquement en secours si le fichier slug n'existe pas
ICON_ALIASES = {
    "Supervision": "graphs",
    "MSPR": "document",
}

# Tuple (liste non modifiable) des extensions d'images acceptées
_ICON_EXTS = (".png", ".svg", ".webp", ".jpg", ".jpeg")


def slug(nom: str) -> str:
    """Transforme un nom lisible en nom de fichier simple.
    Exemple : 'Anglais' -> 'anglais', 'Réseaux & Sécu' -> 'reseaux-secu'.
    """
    ascii_nom = unicodedata.normalize("NFKD", nom).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_nom.lower()).strip("-")


def _match_icon_in_dir(directory: Path, stem_target: str) -> Path | None:
    """Cherche une image dans `directory` dont le nom (sans extension) vaut `stem_target`.
    Le `_` au début du nom de fonction indique par convention qu'elle est privée à ce fichier.
    """
    if not directory.exists():
        return None
    target_lower = stem_target.lower()
    # Compréhension de liste : façon concise en Python de filtrer et construire une liste
    files = [
        item
        for item in sorted(directory.iterdir())
        if item.is_file() and item.suffix.lower() in _ICON_EXTS
    ]
    for item in files:
        if item.stem == stem_target:
            return item
    for item in files:
        if item.stem.lower() == target_lower:
            return item
    return None


def icon_src(nom: str) -> str | None:
    """Source Flet de l'icône d'une matière (asset embarqué ou fichier utilisateur)."""
    candidates = [slug(nom)]
    alias = ICON_ALIASES.get(nom)
    if alias and alias not in candidates:
        candidates.append(alias)

    user_dir = paths.user_icons_dir()
    for candidate in candidates:
        found = _match_icon_in_dir(user_dir, candidate)
        if found is not None:
            return str(found)

    bundled_dir = paths.assets_dir() / "icons"
    for candidate in candidates:
        found = _match_icon_in_dir(bundled_dir, candidate)
        if found is not None:
            return f"/icons/{found.name}"
    return None


def document_icon_src() -> str | None:
    """Icône de document (MSPR.png ou document.*) utilisée sur les cartes de cours."""
    return icon_src("MSPR")


def save_user_icon(source_path: str | Path, matiere_nom: str) -> Path:
    """Copie une icône personnalisée dans le dossier utilisateur sous le slug de la matière."""
    src = Path(source_path).expanduser()
    if not src.exists() or not src.is_file():
        raise FileNotFoundError(f"Icône introuvable : {src}")
    ext = src.suffix.lower()
    if ext not in _ICON_EXTS:
        raise ValueError("Formats d'icône supportés : PNG, SVG, WEBP, JPG.")

    user_dir = paths.user_icons_dir()
    target_stem = slug(matiere_nom) or "matiere"
    for existing_ext in _ICON_EXTS:
        old = user_dir / f"{target_stem}{existing_ext}"
        if old.exists():
            old.unlink(missing_ok=True)
    dest = user_dir / f"{target_stem}{ext}"
    shutil.copy2(src, dest)
    return dest


def _find_font(prefix: str) -> str | None:
    """Premier fichier .ttf/.otf de assets/fonts/ dont le nom commence par `prefix`."""
    fonts_dir = paths.assets_dir() / "fonts"
    if fonts_dir.exists():
        for f in sorted(fonts_dir.iterdir()):
            if f.suffix.lower() in (".ttf", ".otf") and f.name.lower().startswith(prefix):
                return f"/fonts/{f.name}"
    return None


NOVA_FILE = _find_font("nova")
ROBOTO_FILE = _find_font("roboto")

TITLE_FONT = "Nova" if NOVA_FILE else None
BODY_FONT = "Roboto" if ROBOTO_FILE else None


def registered_fonts() -> dict[str, str]:
    fonts: dict[str, str] = {}
    if NOVA_FILE:
        fonts["Nova"] = NOVA_FILE
    if ROBOTO_FILE:
        fonts["Roboto"] = ROBOTO_FILE
    return fonts


def build_theme() -> ft.Theme:
    """Construit un thème clair explicite, indépendant du thème sombre/clair de Windows.
    Toutes les couleurs de texte par défaut sont forcées en noir (`TEXT = '#000000'`).
    """
    color_scheme = ft.ColorScheme(
        primary=ACCENT,
        on_primary="#FFFFFF",
        primary_container=HEADER,
        on_primary_container=TEXT,
        secondary=MUTED,
        on_secondary="#FFFFFF",
        secondary_container=SURFACE_SOFT,
        on_secondary_container=TEXT,
        background=BG,
        on_background=TEXT,
        surface=CARD,
        on_surface=TEXT,
        surface_variant=SURFACE_SOFT,
        on_surface_variant=TEXT,
        surface_bright=CARD,
        surface_dim=HEADER,
        surface_container_lowest="#FFFFFF",
        surface_container_low=SURFACE_SOFT,
        surface_container=CARD,
        surface_container_high=CARD,
        outline=BORDER_STRONG,
        outline_variant=CARD_BORDER,
        surface_tint=ft.Colors.TRANSPARENT,
        error="#B3261E",
        on_error="#FFFFFF",
    )
    return ft.Theme(
        font_family=BODY_FONT,
        use_material3=True,
        color_scheme=color_scheme,
        scaffold_bgcolor=BG,
        card_color=CARD,
        divider_color=CARD_BORDER,
        hint_color=TEXT,
        icon_theme=ft.IconTheme(color=TEXT),
        text_theme=ft.TextTheme(
            body_large=ft.TextStyle(color=TEXT),
            body_medium=ft.TextStyle(color=TEXT),
            body_small=ft.TextStyle(color=TEXT),
            title_large=ft.TextStyle(color=TEXT),
            title_medium=ft.TextStyle(color=TEXT),
            title_small=ft.TextStyle(color=TEXT),
            label_large=ft.TextStyle(color=TEXT),
        ),
        dialog_theme=ft.DialogTheme(
            bgcolor=CARD,
            surface_tint_color=ft.Colors.TRANSPARENT,
            title_text_style=ft.TextStyle(color=TEXT, size=20, weight=ft.FontWeight.W_600),
            content_text_style=ft.TextStyle(color=TEXT, size=14),
        ),
        text_button_theme=ft.TextButtonTheme(
            foreground_color=TEXT,
            icon_color=TEXT,
        ),
        outlined_button_theme=ft.OutlinedButtonTheme(
            bgcolor=CARD,
            foreground_color=TEXT,
            icon_color=TEXT,
            border_side=ft.BorderSide(1, BORDER_STRONG),
        ),
        filled_button_theme=ft.FilledButtonTheme(
            bgcolor=ACCENT,
            foreground_color="#FFFFFF",
            icon_color="#FFFFFF",
        ),
        switch_theme=ft.SwitchTheme(
            thumb_color={
                ft.ControlState.SELECTED: "#FFFFFF",
                ft.ControlState.DEFAULT: MUTED,
            },
            track_color={
                ft.ControlState.SELECTED: ACCENT,
                ft.ControlState.DEFAULT: HEADER,
            },
            track_outline_color=BORDER_STRONG,
        ),
        snackbar_theme=ft.SnackBarTheme(
            bgcolor=ACCENT,
            content_text_style=ft.TextStyle(color="#FFFFFF", size=14),
        ),
    )
