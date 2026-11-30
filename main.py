"""Point d'entrée de l'application : python main.py (ou exécutable Windows).

C'est ce fichier qui est exécuté en premier au lancement du programme.
Il prépare la fenêtre principale, charge la configuration et la base de données,
puis gère la navigation entre l'écran d'accueil (`/`) et les pages de matières (`/matiere/...`).
"""
from __future__ import annotations

from urllib.parse import unquote  # Décode les caractères spéciaux d'une URL (ex: %20 -> espace)

import flet as ft  # Framework Python pour créer des interfaces graphiques

# Imports des autres modules (fichiers .py) de notre projet
import paths
import theme
import views
from config import SettingsStore
from database import CoursRepository
from ui_components import AppContext, FilePickerBridge


def main(page: ft.Page) -> None:
    """Fonction principale appelée par Flet quand la fenêtre démarre.
    `page` représente toute la fenêtre de l'application.
    """
    # On initialise les services partagés : base SQLite, paramètres JSON et sélecteur de fichiers
    repo = CoursRepository()
    settings_store = SettingsStore()
    picker = FilePickerBridge(page)
    ctx = AppContext(page=page, repo=repo, settings_store=settings_store, picker=picker)

    # Configuration générale de la fenêtre Windows
    page.title = "Mes cours – Bac+3 ASRBD"
    page.bgcolor = theme.BG
    page.padding = 0
    page.window.width = 980
    page.window.height = 680
    page.window.min_width = 760
    page.window.min_height = 520

    # Chargement des polices et application du thème clair (texte noir)
    page.fonts = theme.registered_fonts()
    app_theme = theme.build_theme()
    page.theme_mode = ft.ThemeMode.LIGHT
    page.theme = app_theme
    page.dark_theme = app_theme

    # `route_change` est appelée automatiquement à chaque changement d'écran (`page.go(...)`).
    def route_change(_=None) -> None:
        current_route = page.route or "/"
        page.views.clear()
        # L'écran d'accueil est toujours en bas de la pile de navigation
        page.views.append(views.home_view(ctx, route_change))
        route = ft.TemplateRoute(current_route)
        # Si l'URL ressemble à "/matiere/Linux", on empile la vue de cette matière par-dessus
        if route.match("/matiere/:nom"):
            page.views.append(views.matiere_view(ctx, unquote(route.nom)))
        page.update()  # Redessine l'interface à l'écran

    def view_pop(_) -> None:
        """Gère le bouton Retour : retire la vue du dessus et revient à la précédente."""
        if len(page.views) > 1:
            page.views.pop()
            page.go(page.views[-1].route)  # `[-1]` désigne le dernier élément d'une liste en Python

    # On branche nos fonctions sur les événements de navigation de Flet
    page.on_route_change = route_change
    page.on_view_pop = view_pop
    page.go(page.route or "/")


# En Python, ce bloc garantit que `ft.app(...)` ne se lance que si on exécute
# directement `main.py` (et pas si un autre fichier importe `main.py`).
if __name__ == "__main__":
    ft.app(target=main, assets_dir=str(paths.assets_dir()))
