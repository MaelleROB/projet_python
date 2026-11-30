"""Écrans principaux : accueil (grille de matières + recherche globale) et page matière.

Chaque fonction `*_view` retourne un objet `ft.View`, qui correspond à une « page »
complète dans la navigation de Flet (ex: `/` pour l'accueil, `/matiere/Linux` pour une matière).
"""
from __future__ import annotations

import shutil
from typing import Callable
from urllib.parse import quote

import flet as ft

import storage
import theme
from database import SORT_OPTIONS, STATUTS, TYPES, MatiereStats
from ui_components import (
    AppContext,
    course_card,
    dropdown_options,
    header,
    hover_scale,
    open_batch_import_dialog,
    open_course_editor,
    open_profile_dialog,
    styled_dialog,
    styled_dropdown,
    styled_text_field,
)


def _matiere_card(ctx: AppContext, stats: MatiereStats) -> ft.Container:
    """Construit une carte cliquable pour une matière sur la page d'accueil."""
    src = theme.icon_src(stats.nom)
    if src:
        icon: ft.Control = ft.Image(src=src, width=54, height=54, fit=ft.ImageFit.CONTAIN)
    else:
        icon = ft.Icon(ft.Icons.MENU_BOOK_OUTLINED, size=44, color=theme.TEXT)

    if stats.total == 0:
        count_label = "Aucun cours"
    else:
        m_plural = "s" if stats.maitrise > 1 else ""
        count_label = f"{stats.total} cours · {stats.maitrise} maîtrisé{m_plural}"

    left_items: list[ft.Control] = [
        ft.Text(
            stats.nom,
            size=24,
            color=theme.TEXT,
            font_family=theme.TITLE_FONT,
            text_align=ft.TextAlign.CENTER,
            max_lines=1,
            overflow=ft.TextOverflow.ELLIPSIS,
        ),
        ft.Text(count_label, size=12, color=theme.TEXT),
    ]
    if stats.total > 0:
        left_items.append(
            ft.Container(
                width=140,
                padding=ft.padding.only(top=4),
                content=ft.ProgressBar(
                    value=stats.progression,
                    bar_height=4,
                    border_radius=4,
                    color=theme.STATUT_COLORS["Maîtrisé"],
                    bgcolor=theme.SURFACE_SOFT,
                ),
            )
        )

    return ft.Container(
        bgcolor=theme.CARD,
        border=ft.border.all(1, theme.CARD_BORDER),
        border_radius=24,
        padding=ft.padding.symmetric(horizontal=22, vertical=12),
        ink=True,
        scale=1,
        animate_scale=ft.Animation(120, ft.AnimationCurve.EASE_OUT),
        on_hover=hover_scale,
        on_click=lambda _: ctx.page.go(f"/matiere/{quote(stats.nom, safe='')}"),
        content=ft.Row(
            [
                ft.Column(
                    left_items,
                    spacing=2,
                    alignment=ft.MainAxisAlignment.CENTER,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    expand=True,
                ),
                icon,
            ],
            spacing=12,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
    )


def home_view(ctx: AppContext, on_changed: Callable[[], None]) -> ft.View:
    """Vue d'accueil (`/`): bandeau profil, barre de recherche globale et grille des matières."""
    stats_globales = ctx.repo.stats_globales()
    matieres_stats = ctx.repo.matieres_with_stats()

    global_search = styled_text_field(
        hint_text="Rechercher un cours dans toutes les matières (titre, tags, fichier, notes)…",
        prefix_icon=ft.Icons.SEARCH,
        border_radius=18,
        border_color=theme.CARD_BORDER,
        dense=True,
    )
    clear_search_btn = ft.IconButton(
        ft.Icons.CLEAR,
        icon_color=theme.TEXT,
        tooltip="Effacer la recherche",
        visible=False,
    )
    body_holder = ft.Container(expand=True)

    def _compute_subtitle(stats: dict[str, int]) -> str:
        text = f"{ctx.settings.etudiant} · {stats['total']} cours"
        if stats["total"] > 0:
            text += f" · {stats['maitrise']} maîtrisé(s)"
        return text

    subtitle_ref = ft.Ref[ft.Text]()
    hdr = header(
        ft.IconButton(
            ft.Icons.ACCOUNT_CIRCLE_OUTLINED,
            icon_size=42,
            icon_color=theme.TEXT,
            tooltip="Profil, statistiques & paramètres",
            on_click=lambda _: open_profile_dialog(ctx, on_updated=on_changed),
        ),
        title=f"Mes cours · {ctx.settings.formation}",
        subtitle=_compute_subtitle(stats_globales),
        right=ft.Container(),
        subtitle_ref=subtitle_ref,
    )

    def build_grid() -> ft.Control:
        if not matieres_stats:
            return ft.Container(
                alignment=ft.alignment.center,
                content=ft.Text(
                    "Aucune matière. Clique sur + en haut à droite pour en créer une.",
                    color=theme.TEXT,
                    size=15,
                ),
            )
        return ft.GridView(
            expand=True,
            runs_count=2,
            child_aspect_ratio=3.5,
            spacing=24,
            run_spacing=20,
            padding=ft.padding.only(top=8, bottom=24),
            controls=[_matiere_card(ctx, s) for s in matieres_stats],
        )

    def refresh_home_data() -> None:
        nonlocal stats_globales, matieres_stats
        stats_globales = ctx.repo.stats_globales()
        matieres_stats = ctx.repo.matieres_with_stats()
        if subtitle_ref.current is not None:
            subtitle_ref.current.value = _compute_subtitle(stats_globales)
        refresh_body(update=True)

    def refresh_body(update: bool = True) -> None:
        query = (global_search.value or "").strip()
        clear_search_btn.visible = bool(query)
        if not query:
            body_holder.content = build_grid()
        else:
            matches = ctx.repo.search(text=query, sort_by="date_desc")
            if matches:
                items = [
                    course_card(
                        ctx,
                        c,
                        show_matiere_badge=True,
                        on_edit=lambda course: open_course_editor(
                            ctx,
                            course.matiere,
                            course,
                            on_saved=refresh_home_data,
                        ),
                        on_changed=refresh_home_data,
                    )
                    for c in matches
                ]
                body_holder.content = ft.Column(
                    [
                        ft.Text(
                            f"{len(matches)} résultat(s) pour « {query} »",
                            size=13,
                            color=theme.TEXT,
                        ),
                        ft.ListView(
                            expand=True,
                            spacing=10,
                            padding=ft.padding.only(bottom=24),
                            controls=items,
                        ),
                    ],
                    expand=True,
                    spacing=10,
                )
            else:
                body_holder.content = ft.Container(
                    padding=32,
                    alignment=ft.alignment.top_center,
                    content=ft.Text(
                        f"Aucun cours trouvé pour « {query} ».",
                        color=theme.TEXT,
                        size=15,
                    ),
                )
        if update:
            ctx.page.update()

    global_search.on_change = lambda _: refresh_body()
    clear_search_btn.on_click = lambda _: (
        setattr(global_search, "value", ""),
        refresh_body(),
    )

    def open_add_matiere(_: ft.ControlEvent) -> None:
        champ = styled_text_field(label="Nom de la matière *", autofocus=True)
        chosen_icon_path: dict[str, str] = {"value": ""}
        icon_label = ft.Text("Aucune icône choisie (icône par défaut)", size=12, color=theme.TEXT)

        def on_icon_picked(e: ft.FilePickerResultEvent) -> None:
            if e.files and e.files[0].path:
                chosen_icon_path["value"] = e.files[0].path
                icon_label.value = f"Icône : {e.files[0].name}"
                dlg.update()

        def valider(_: ft.ControlEvent) -> None:
            nom = (champ.value or "").strip()
            if not nom:
                champ.error_text = "Le nom est obligatoire"
                champ.update()
                return
            if not ctx.repo.add_matiere(nom):
                champ.error_text = "Cette matière existe déjà"
                champ.update()
                return
            if chosen_icon_path["value"]:
                try:
                    theme.save_user_icon(chosen_icon_path["value"], nom)
                except (OSError, ValueError) as exc:
                    ctx.toast(f"Matière créée, mais icône ignorée : {exc}")
            ctx.page.close(dlg)
            on_changed()
            ctx.toast(f"Matière « {nom} » ajoutée.")

        champ.on_submit = valider
        dlg = styled_dialog(
            "Nouvelle matière",
            ft.Container(
                width=420,
                content=ft.Column(
                    [
                        champ,
                        ft.Row(
                            [
                                ft.OutlinedButton(
                                    "Choisir une icône",
                                    icon=ft.Icons.IMAGE_OUTLINED,
                                    on_click=lambda _: ctx.picker.pick_file(
                                        on_icon_picked,
                                        dialog_title="Choisir une icône (.png, .svg, .jpg)",
                                        allowed_extensions=["png", "svg", "webp", "jpg", "jpeg"],
                                    ),
                                ),
                                ft.Container(icon_label, expand=True),
                            ],
                            spacing=10,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                    ],
                    tight=True,
                    spacing=12,
                ),
            ),
            [
                ft.TextButton("Annuler", on_click=lambda _: ctx.page.close(dlg)),
                ft.FilledButton(
                    "Ajouter",
                    bgcolor=theme.ACCENT,
                    color=ft.Colors.WHITE,
                    on_click=valider,
                ),
            ],
        )
        ctx.page.open(dlg)

    refresh_body(update=False)

    ajouter = ft.IconButton(
        ft.Icons.ADD_CIRCLE_OUTLINE,
        icon_size=36,
        icon_color=theme.TEXT,
        tooltip="Ajouter une matière",
        on_click=open_add_matiere,
    )
    hdr.content.controls[2] = ajouter
    corps = ft.Container(
        expand=True,
        padding=ft.padding.symmetric(horizontal=40, vertical=18),
        content=ft.Column(
            [
                ft.Row([ft.Container(global_search, expand=True), clear_search_btn], spacing=4),
                body_holder,
            ],
            expand=True,
            spacing=14,
        ),
    )
    return ft.View(
        "/",
        [hdr, corps],
        padding=0,
        bgcolor=theme.BG,
    )


def matiere_view(ctx: AppContext, nom: str) -> ft.View:
    """Vue détaillée d'une matière (`/matiere/<nom>`) : filtres, progression et liste des cours."""
    search = styled_text_field(
        hint_text="Rechercher (titre, tags, notes, fichier)…",
        prefix_icon=ft.Icons.SEARCH,
        expand=True,
        border_radius=16,
        border_color=theme.CARD_BORDER,
        dense=True,
    )
    type_filter = styled_dropdown(
        options=dropdown_options(["Tous", *TYPES]),
        value="Tous",
        width=145,
        border_radius=16,
        border_color=theme.CARD_BORDER,
        dense=True,
    )
    statut_filter = styled_dropdown(
        options=dropdown_options(["Tous", *STATUTS]),
        value="Tous",
        width=155,
        border_radius=16,
        border_color=theme.CARD_BORDER,
        dense=True,
    )
    sort_filter = styled_dropdown(
        options=dropdown_options(list(SORT_OPTIONS.items())),
        value="date_desc",
        width=155,
        border_radius=16,
        border_color=theme.CARD_BORDER,
        dense=True,
    )

    progress_label = ft.Text("", size=12, color=theme.TEXT)
    progress_bar = ft.ProgressBar(
        value=0,
        bar_height=5,
        border_radius=4,
        color=theme.STATUT_COLORS["Maîtrisé"],
        bgcolor=theme.SURFACE_SOFT,
    )
    progress_block = ft.Column([progress_bar, progress_label], spacing=4, visible=False)
    liste = ft.ListView(expand=True, spacing=10, padding=ft.padding.only(bottom=24))

    def refresh(update: bool = True) -> None:
        all_for_matiere = ctx.repo.search(matiere=nom)
        total_matiere = len(all_for_matiere)
        maitrise_count = sum(1 for c in all_for_matiere if c.statut == "Maîtrisé")

        if total_matiere > 0:
            progress_block.visible = True
            progress_bar.value = maitrise_count / total_matiere
            progress_label.value = (
                f"{total_matiere} cours au total · {maitrise_count} maîtrisé(s) "
                f"({int((maitrise_count / total_matiere) * 100)} %)"
            )
        else:
            progress_block.visible = False

        t_val = type_filter.value
        s_val = statut_filter.value
        cours = ctx.repo.search(
            text=(search.value or "").strip(),
            matiere=nom,
            statut=None if s_val in (None, "Tous") else s_val,
            type_cours=None if t_val in (None, "Tous") else t_val,
            sort_by=sort_filter.value or "date_desc",
        )
        if cours:
            liste.controls = [
                course_card(
                    ctx,
                    c,
                    on_edit=lambda course: open_course_editor(
                        ctx,
                        nom,
                        course,
                        on_saved=refresh,
                    ),
                    on_changed=refresh,
                )
                for c in cours
            ]
        else:
            if total_matiere == 0:
                empty_msg = "Aucun cours enregistré pour cette matière."
                empty_actions = ft.Row(
                    [
                        ft.FilledButton(
                            "Ajouter un cours",
                            icon=ft.Icons.ADD,
                            bgcolor=theme.ACCENT,
                            color=ft.Colors.WHITE,
                            on_click=lambda _: open_course_editor(
                                ctx, nom, None, on_saved=refresh
                            ),
                        ),
                        ft.OutlinedButton(
                            "Importer des fichiers",
                            icon=ft.Icons.UPLOAD_FILE_OUTLINED,
                            on_click=start_batch_import,
                        ),
                    ],
                    alignment=ft.MainAxisAlignment.CENTER,
                    spacing=10,
                )
            else:
                empty_msg = "Aucun cours ne correspond aux filtres actuels."
                empty_actions = ft.Container()

            liste.controls = [
                ft.Container(
                    padding=36,
                    alignment=ft.alignment.center,
                    content=ft.Column(
                        [
                            ft.Text(empty_msg, color=theme.TEXT, size=15),
                            empty_actions,
                        ],
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=12,
                    ),
                )
            ]

        if update:
            ctx.page.update()

    def start_batch_import(_: ft.ControlEvent) -> None:
        ctx.picker.pick_files(
            lambda e: (
                open_batch_import_dialog(ctx, nom, e.files, on_imported=refresh)
                if e.files
                else None
            ),
            dialog_title=f"Importer plusieurs fichiers dans {nom}",
        )

    def open_matiere_folder(_: ft.ControlEvent) -> None:
        folder = ctx.settings.storage_path / storage.sanitize_segment(nom, "Divers")
        folder.mkdir(parents=True, exist_ok=True)
        ctx.open_link(str(folder))

    def rename_matiere_dialog(_: ft.ControlEvent) -> None:
        champ = styled_text_field(label="Nouveau nom de la matière", value=nom, autofocus=True)

        def valider(_: ft.ControlEvent) -> None:
            new_nom = (champ.value or "").strip()
            if not new_nom or new_nom == nom:
                ctx.page.close(dlg)
                return
            if not ctx.repo.rename_matiere(nom, new_nom):
                champ.error_text = "Ce nom existe déjà ou est invalide"
                champ.update()
                return

            # Renommer le dossier de fichiers associés s'il existe et ne rentre pas en conflit
            old_dir = ctx.settings.storage_path / storage.sanitize_segment(nom, "Divers")
            new_dir = ctx.settings.storage_path / storage.sanitize_segment(new_nom, "Divers")
            if old_dir.exists() and old_dir != new_dir and not new_dir.exists():
                try:
                    shutil.move(str(old_dir), str(new_dir))
                    ctx.repo.rebind_links_prefix(old_dir, new_dir)
                except OSError:
                    pass

            ctx.page.close(dlg)
            ctx.toast(f"Matière renommée en « {new_nom} ».")
            ctx.page.go(f"/matiere/{quote(new_nom, safe='')}")

        champ.on_submit = valider
        dlg = styled_dialog(
            f"Renommer « {nom} »",
            champ,
            [
                ft.TextButton("Annuler", on_click=lambda _: ctx.page.close(dlg)),
                ft.FilledButton(
                    "Renommer",
                    bgcolor=theme.ACCENT,
                    color=ft.Colors.WHITE,
                    on_click=valider,
                ),
            ],
        )
        ctx.page.open(dlg)

    def change_icon_dialog(_: ft.ControlEvent) -> None:
        def on_picked(e: ft.FilePickerResultEvent) -> None:
            if not e.files or not e.files[0].path:
                return
            try:
                theme.save_user_icon(e.files[0].path, nom)
                ctx.toast(f"Icône mise à jour pour « {nom} ».")
            except (OSError, ValueError) as exc:
                ctx.toast(str(exc))

        ctx.picker.pick_file(
            on_picked,
            dialog_title=f"Choisir une icône pour {nom}",
            allowed_extensions=["png", "svg", "webp", "jpg", "jpeg"],
        )

    def delete_matiere_dialog(_: ft.ControlEvent) -> None:
        nb_cours = len(ctx.repo.search(matiere=nom))

        def confirm(_: ft.ControlEvent) -> None:
            ctx.repo.delete_matiere(nom)
            ctx.page.close(dlg)
            ctx.toast(f"Matière « {nom} » supprimée.")
            ctx.page.go("/")

        dlg = styled_dialog(
            f"Supprimer « {nom} » ?",
            ft.Text(
                f"Cette action supprimera la matière et ses {nb_cours} fiche(s) de cours "
                "dans l'application.\n(Les fichiers sur ton disque dur sont conservés.)",
                color=theme.TEXT,
            ),
            [
                ft.TextButton("Annuler", on_click=lambda _: ctx.page.close(dlg)),
                ft.FilledButton(
                    "Supprimer",
                    bgcolor=ft.Colors.RED_700,
                    color=ft.Colors.WHITE,
                    on_click=confirm,
                ),
            ],
        )
        ctx.page.open(dlg)

    search.on_change = lambda _: refresh()
    type_filter.on_change = lambda _: refresh()
    statut_filter.on_change = lambda _: refresh()
    sort_filter.on_change = lambda _: refresh()

    refresh(update=False)

    retour = ft.IconButton(
        ft.Icons.ARROW_BACK,
        icon_size=30,
        icon_color=theme.TEXT,
        tooltip="Retour aux matières",
        on_click=lambda _: ctx.page.go("/"),
    )

    def _menu_item(icon: ft.Icons, label: str, handler: Callable[[ft.ControlEvent], None], *, danger: bool = False) -> ft.PopupMenuItem:
        icon_color = ft.Colors.RED_700 if danger else theme.TEXT
        return ft.PopupMenuItem(
            content=ft.Row(
                [
                    ft.Icon(icon, size=18, color=icon_color),
                    ft.Text(label, size=14, color=theme.TEXT),
                ],
                spacing=10,
            ),
            on_click=handler,
        )

    menu = ft.PopupMenuButton(
        icon=ft.Icons.MORE_VERT,
        icon_color=theme.TEXT,
        bgcolor=theme.CARD,
        tooltip="Options de la matière",
        items=[
            _menu_item(ft.Icons.FOLDER_OPEN_OUTLINED, "Ouvrir le dossier sur le PC", open_matiere_folder),
            _menu_item(ft.Icons.DRIVE_FILE_RENAME_OUTLINE, "Renommer la matière", rename_matiere_dialog),
            _menu_item(ft.Icons.IMAGE_OUTLINED, "Changer l'icône", change_icon_dialog),
            ft.PopupMenuItem(),
            _menu_item(ft.Icons.DELETE_OUTLINE, "Supprimer la matière", delete_matiere_dialog, danger=True),
        ],
    )
    right_controls = ft.Row(
        [
            ft.IconButton(
                ft.Icons.FOLDER_OPEN_OUTLINED,
                icon_color=theme.TEXT,
                tooltip="Ouvrir le dossier de la matière",
                on_click=open_matiere_folder,
            ),
            ft.OutlinedButton(
                "Importer",
                icon=ft.Icons.UPLOAD_FILE_OUTLINED,
                on_click=start_batch_import,
            ),
            ft.FilledButton(
                "Nouveau cours",
                icon=ft.Icons.ADD,
                bgcolor=theme.ACCENT,
                color=ft.Colors.WHITE,
                on_click=lambda _: open_course_editor(ctx, nom, None, on_saved=refresh),
            ),
            menu,
        ],
        spacing=8,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )

    corps = ft.Container(
        expand=True,
        padding=ft.padding.symmetric(horizontal=40, vertical=18),
        content=ft.Column(
            [
                progress_block,
                ft.Row([search, type_filter, statut_filter, sort_filter], spacing=10),
                liste,
            ],
            expand=True,
            spacing=14,
        ),
    )
    return ft.View(
        f"/matiere/{quote(nom, safe='')}",
        [header(retour, title=nom, right=right_controls), corps],
        padding=0,
        bgcolor=theme.BG,
    )
