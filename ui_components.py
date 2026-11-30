"""Composants UI réutilisables, pont FilePicker et dialogues partagés.

Ce fichier regroupe les morceaux d'interface (widgets) utilisés à plusieurs
endroits : cartes de cours, barre du haut, champs stylisés et fenêtres modales.
"""
from __future__ import annotations

import shutil
import threading  # Pour protéger l'accès aux variables partagées entre threads
from datetime import date
from pathlib import Path
from typing import Callable  # Type représentant une fonction passée en paramètre (callback)

import flet as ft

import paths
import storage
import theme
from config import AppSettings, SettingsStore
from database import STATUTS, TYPES, Cours, CoursRepository


class FilePickerBridge:
    """Gère un unique `ft.FilePicker` dans `page.overlay` sans accumulation.

    En Flet, l'explorateur de fichiers fonctionne de manière asynchrone :
    on lance l'ouverture, puis une fonction de rappel (`callback`) est exécutée
    quand l'utilisateur a choisi son fichier.
    """

    def __init__(self, page: ft.Page) -> None:
        self._page = page
        self._lock = threading.Lock()
        self._callback: Callable[[ft.FilePickerResultEvent], None] | None = None
        self.control = ft.FilePicker(on_result=self._handle_result)
        page.overlay.append(self.control)

    def _handle_result(self, e: ft.FilePickerResultEvent) -> None:
        with self._lock:
            cb = self._callback
            self._callback = None
        if cb is not None:
            cb(e)

    def _set_callback(self, callback: Callable[[ft.FilePickerResultEvent], None]) -> None:
        with self._lock:
            self._callback = callback

    def pick_file(
        self,
        callback: Callable[[ft.FilePickerResultEvent], None],
        *,
        dialog_title: str = "Choisir un fichier",
        allowed_extensions: list[str] | None = None,
        initial_directory: str | None = None,
    ) -> None:
        self._set_callback(callback)
        file_type = (
            ft.FilePickerFileType.CUSTOM
            if allowed_extensions
            else ft.FilePickerFileType.ANY
        )
        self.control.pick_files(
            dialog_title=dialog_title,
            initial_directory=initial_directory,
            file_type=file_type,
            allowed_extensions=allowed_extensions,
            allow_multiple=False,
        )

    def pick_files(
        self,
        callback: Callable[[ft.FilePickerResultEvent], None],
        *,
        dialog_title: str = "Importer des fichiers",
        initial_directory: str | None = None,
    ) -> None:
        self._set_callback(callback)
        self.control.pick_files(
            dialog_title=dialog_title,
            initial_directory=initial_directory,
            file_type=ft.FilePickerFileType.ANY,
            allow_multiple=True,
        )

    def pick_directory(
        self,
        callback: Callable[[ft.FilePickerResultEvent], None],
        *,
        dialog_title: str = "Choisir un dossier",
        initial_directory: str | None = None,
    ) -> None:
        self._set_callback(callback)
        self.control.get_directory_path(
            dialog_title=dialog_title,
            initial_directory=initial_directory,
        )

    def save_file(
        self,
        callback: Callable[[ft.FilePickerResultEvent], None],
        *,
        dialog_title: str = "Enregistrer sous",
        file_name: str = "export.txt",
        allowed_extensions: list[str] | None = None,
    ) -> None:
        self._set_callback(callback)
        file_type = (
            ft.FilePickerFileType.CUSTOM
            if allowed_extensions
            else ft.FilePickerFileType.ANY
        )
        self.control.save_file(
            dialog_title=dialog_title,
            file_name=file_name,
            file_type=file_type,
            allowed_extensions=allowed_extensions,
        )


class AppContext:
    """Contexte applicatif partagé entre toutes les vues et modales.

    Évite de passer 4 paramètres séparés (`page`, `repo`, `settings_store`, `picker`)
    à chaque fonction : on regroupe tout dans un seul objet `ctx`.
    """

    def __init__(
        self,
        page: ft.Page,
        repo: CoursRepository,
        settings_store: SettingsStore,
        picker: FilePickerBridge,
    ) -> None:
        self.page = page
        self.repo = repo
        self.settings_store = settings_store
        self.settings: AppSettings = settings_store.load()
        self.picker = picker
        self._snack_text = ft.Text("", color=ft.Colors.WHITE)
        self._snack = ft.SnackBar(self._snack_text, bgcolor=theme.ACCENT, duration=3000)

    def toast(self, message: str) -> None:
        self._snack_text.value = message
        self.page.open(self._snack)

    def save_settings(self, settings: AppSettings) -> None:
        self.settings = settings
        self.settings_store.save(settings)

    def open_link(self, lien: str | None) -> None:
        ok, err = storage.open_target(lien)
        if not ok and err:
            self.toast(err)

    def reveal_link(self, lien: str | None) -> None:
        ok, err = storage.reveal_in_explorer(lien)
        if not ok and err:
            self.toast(err)


def styled_text_field(**kwargs: object) -> ft.TextField:
    """Champ texte sobre à contraste garanti quel que soit le thème Windows.

    `**kwargs` permet d'accepter n'importe quels arguments nommés (label, value, etc.)
    et de les transmettre au `ft.TextField` tout en gardant nos valeurs par défaut.
    """
    defaults: dict[str, object] = {
        "color": theme.TEXT,
        "bgcolor": theme.CARD,
        "filled": True,
        "fill_color": theme.CARD,
        "border_color": theme.BORDER_STRONG,
        "focused_border_color": theme.ACCENT,
        "cursor_color": theme.ACCENT,
        "border_radius": 12,
        "text_style": ft.TextStyle(color=theme.TEXT, size=14),
        "label_style": ft.TextStyle(color=theme.TEXT, size=13),
        "hint_style": ft.TextStyle(color=theme.TEXT, size=13),
    }
    defaults.update(kwargs)  # Les arguments passés à la fonction écrasent les valeurs par défaut
    return ft.TextField(**defaults)  # type: ignore[arg-type]


def dropdown_options(items: list[tuple[str, str]] | tuple[str, ...] | list[str]) -> list[ft.dropdown.Option]:
    """Construit des options de Dropdown avec couleur de texte noire explicite."""
    result: list[ft.dropdown.Option] = []
    style = ft.ButtonStyle(color=theme.TEXT, bgcolor=theme.CARD)
    for item in items:
        if isinstance(item, tuple):
            key, label = item
            result.append(ft.dropdown.Option(key=key, text=label, style=style))
        else:
            result.append(ft.dropdown.Option(key=item, text=item, style=style))
    return result


def styled_dropdown(**kwargs: object) -> ft.Dropdown:
    """Liste déroulante sobre à contraste garanti quel que soit le thème Windows."""
    defaults: dict[str, object] = {
        "color": theme.TEXT,
        "bgcolor": theme.CARD,
        "filled": True,
        "fill_color": theme.CARD,
        "border_color": theme.BORDER_STRONG,
        "focused_border_color": theme.ACCENT,
        "border_radius": 12,
        "text_style": ft.TextStyle(color=theme.TEXT, size=14),
        "label_style": ft.TextStyle(color=theme.TEXT, size=13),
    }
    defaults.update(kwargs)
    return ft.Dropdown(**defaults)  # type: ignore[arg-type]


def styled_dialog(
    title: str,
    content: ft.Control,
    actions: list[ft.Control],
    *,
    actions_alignment: ft.MainAxisAlignment = ft.MainAxisAlignment.END,
) -> ft.AlertDialog:
    """Boîte de dialogue claire et sobre fidèle à la charte de l'application."""
    return ft.AlertDialog(
        modal=True,
        bgcolor=theme.CARD,
        surface_tint_color=ft.Colors.TRANSPARENT,
        title=ft.Text(title, color=theme.TEXT, weight=ft.FontWeight.W_600),
        title_text_style=ft.TextStyle(color=theme.TEXT, size=20, weight=ft.FontWeight.W_600),
        content_text_style=ft.TextStyle(color=theme.TEXT, size=14),
        content=content,
        actions=actions,
        actions_alignment=actions_alignment,
    )


def hover_scale(e: ft.ControlEvent) -> None:
    e.control.scale = 1.02 if e.data == "true" else 1
    e.control.update()


def next_statut(current: str) -> str:
    try:
        idx = STATUTS.index(current)
    except ValueError:
        return STATUTS[0]
    return STATUTS[(idx + 1) % len(STATUTS)]


def header(
    left: ft.Control,
    title: str = "",
    subtitle: str = "",
    right: ft.Control | None = None,
    subtitle_ref: ft.Ref[ft.Text] | None = None,
) -> ft.Container:
    """Bandeau du haut fidèle à la maquette beige."""
    title_col: list[ft.Control] = [
        ft.Text(
            title,
            size=25,
            weight=ft.FontWeight.W_600,
            color=theme.TEXT,
            font_family=theme.TITLE_FONT,
            no_wrap=True,
            overflow=ft.TextOverflow.ELLIPSIS,
        )
    ]
    if subtitle or subtitle_ref is not None:
        title_col.append(ft.Text(subtitle, size=12, color=theme.TEXT, ref=subtitle_ref))

    return ft.Container(
        height=88,
        bgcolor=theme.HEADER,
        padding=ft.padding.symmetric(horizontal=24),
        content=ft.Row(
            [
                left,
                ft.Column(
                    title_col,
                    spacing=1,
                    alignment=ft.MainAxisAlignment.CENTER,
                    expand=True,
                ),
                right or ft.Container(),
            ],
            spacing=12,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
    )


def document_icon(size: int = 34) -> ft.Control:
    src = theme.document_icon_src()
    if src:
        return ft.Image(src=src, width=size, height=size, fit=ft.ImageFit.CONTAIN)
    return ft.Icon(ft.Icons.DESCRIPTION_OUTLINED, size=size - 2, color=theme.TEXT)


def confirm_delete_course(
    ctx: AppContext,
    cours: Cours,
    on_deleted: Callable[[], None],
    parent_dlg: ft.AlertDialog | None = None,
) -> None:
    """Demande confirmation avant de supprimer un cours de la base."""

    def confirm(_: ft.ControlEvent) -> None:
        if cours.id is not None:
            ctx.repo.delete(cours.id)
        ctx.page.close(confirm_dlg)
        if parent_dlg is not None:
            ctx.page.close(parent_dlg)
        on_deleted()
        ctx.toast(f"Cours « {cours.titre} » supprimé.")

    confirm_dlg = styled_dialog(
        "Supprimer ce cours ?",
        ft.Text(
            f"« {cours.titre} » sera retiré de l'application.\n"
            "(Les fichiers présents sur le disque ne sont pas effacés.)",
            color=theme.TEXT,
        ),
        [
            ft.TextButton("Annuler", on_click=lambda _: ctx.page.close(confirm_dlg)),
            ft.FilledButton(
                "Supprimer",
                bgcolor=ft.Colors.RED_700,
                color=ft.Colors.WHITE,
                on_click=confirm,
            ),
        ],
    )
    ctx.page.open(confirm_dlg)


def course_card(
    ctx: AppContext,
    c: Cours,
    *,
    on_edit: Callable[[Cours], None],
    on_changed: Callable[[], None],
    show_matiere_badge: bool = False,
) -> ft.Container:
    """Carte de cours respectant l'ordre de Maëlle : infos → icône document → corbeille → statut."""
    raw_link = (c.lien or "").strip()
    has_link = bool(raw_link)
    is_url = storage.is_web_url(raw_link)
    local_path = Path(raw_link).expanduser() if (has_link and not is_url) else None
    file_missing = bool(local_path is not None and not local_path.exists())

    def open_file(_: ft.ControlEvent) -> None:
        if has_link:
            ctx.open_link(raw_link)
        else:
            ctx.toast("Aucun fichier lié : modifie le cours pour joindre un fichier.")

    def cycle_statut(_: ft.ControlEvent) -> None:
        if c.id is None:
            return
        new_st = next_statut(c.statut)
        ctx.repo.update_statut(c.id, new_st)
        on_changed()

    # Ligne 1 : Titre + badge Type (+ badge Matière en recherche globale)
    title_row_controls: list[ft.Control] = [
        ft.Text(
            c.titre,
            size=17,
            weight=ft.FontWeight.W_600,
            color=theme.TEXT,
            overflow=ft.TextOverflow.ELLIPSIS,
            max_lines=1,
            expand=True,
        ),
        ft.Container(
            ft.Text(c.type, size=11, weight=ft.FontWeight.W_500, color=ft.Colors.WHITE),
            bgcolor=theme.TYPE_COLORS.get(c.type, theme.MUTED),
            border_radius=10,
            padding=ft.padding.symmetric(horizontal=9, vertical=3),
        ),
    ]
    if show_matiere_badge:
        title_row_controls.append(
            ft.Container(
                ft.Text(c.matiere, size=11, weight=ft.FontWeight.W_600, color=theme.TEXT),
                bgcolor=theme.HEADER,
                border_radius=10,
                padding=ft.padding.symmetric(horizontal=9, vertical=3),
            )
        )

    # Ligne 2 : Date · Tags
    meta_parts = [p for p in (c.date, c.tags) if p]
    info_controls: list[ft.Control] = [ft.Row(title_row_controls, spacing=8)]
    if meta_parts:
        info_controls.append(
            ft.Text(" · ".join(meta_parts), size=13, color=theme.TEXT, max_lines=1,
                    overflow=ft.TextOverflow.ELLIPSIS)
        )

    # Ligne 3 : Indicateur de fichier joint / lien
    if has_link:
        label = c.fichier_nom or (raw_link if is_url else Path(raw_link).name)
        link_icon_color = ft.Colors.ORANGE_800 if file_missing else theme.TEXT
        link_icon = (
            ft.Icons.WARNING_AMBER_ROUNDED
            if file_missing
            else (ft.Icons.LINK if is_url else ft.Icons.ATTACH_FILE)
        )
        suffix = " (fichier introuvable)" if file_missing else ""
        info_controls.append(
            ft.Row(
                [
                    ft.Icon(link_icon, size=14, color=link_icon_color),
                    ft.Text(
                        f"{label}{suffix}",
                        size=12,
                        color=theme.TEXT,
                        max_lines=1,
                        overflow=ft.TextOverflow.ELLIPSIS,
                        expand=True,
                    ),
                ],
                spacing=4,
            )
        )

    open_btn = ft.Container(
        content=document_icon(size=34),
        padding=6,
        border_radius=10,
        ink=True,
        opacity=1 if has_link else 0.28,
        tooltip="Ouvrir le fichier / lien" if has_link else "Aucun fichier joint",
        on_click=open_file,
    )
    delete_btn = ft.IconButton(
        ft.Icons.DELETE_OUTLINE,
        icon_color=ft.Colors.RED_700,
        icon_size=24,
        tooltip="Supprimer",
        on_click=lambda _: confirm_delete_course(ctx, c, on_changed),
    )
    statut_chip = ft.Container(
        ft.Text(c.statut, size=13, weight=ft.FontWeight.W_500, color=ft.Colors.WHITE),
        bgcolor=theme.STATUT_COLORS.get(c.statut, theme.MUTED),
        border_radius=12,
        padding=ft.padding.symmetric(horizontal=12, vertical=5),
        ink=True,
        tooltip="Cliquer pour changer le statut",
        on_click=cycle_statut,
    )

    return ft.Container(
        bgcolor=theme.CARD,
        border=ft.border.all(1, theme.CARD_BORDER),
        border_radius=18,
        padding=ft.padding.symmetric(horizontal=18, vertical=12),
        ink=True,
        on_click=lambda _: on_edit(c),
        content=ft.Row(
            [
                ft.Column(info_controls, spacing=4, expand=True),
                open_btn,
                delete_btn,
                statut_chip,
            ],
            spacing=8,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
    )


def open_course_editor(
    ctx: AppContext,
    default_matiere: str,
    c: Cours | None,
    *,
    on_saved: Callable[[], None],
) -> None:
    """Modale de création / édition de cours avec joint de fichier et classement auto."""
    matieres = ctx.repo.matieres()
    if default_matiere not in matieres:
        matieres.append(default_matiere)

    old_link = (c.lien if c else "").strip()
    old_filename = c.fichier_nom if c else ""
    selected_filename = old_filename

    f_titre = styled_text_field(
        label="Titre *",
        value=c.titre if c else "",
        autofocus=c is None,
    )
    f_matiere = styled_dropdown(
        label="Matière",
        expand=True,
        options=dropdown_options(matieres),
        value=c.matiere if (c and c.matiere in matieres) else default_matiere,
    )
    f_type = styled_dropdown(
        label="Type",
        expand=True,
        options=dropdown_options(TYPES),
        value=c.type if (c and c.type in TYPES) else TYPES[0],
    )
    f_statut = styled_dropdown(
        label="Statut",
        expand=True,
        options=dropdown_options(STATUTS),
        value=c.statut if (c and c.statut in STATUTS) else STATUTS[0],
    )
    f_date = styled_text_field(
        label="Date (AAAA-MM-JJ)",
        value=c.date if c else date.today().isoformat(),
        expand=True,
    )
    f_tags = styled_text_field(
        label="Tags",
        hint_text="réseau, vlan, docker…",
        value=c.tags if c else "",
    )
    f_lien = styled_text_field(
        label="Fichier joint ou URL",
        hint_text="Chemin local ou https://…",
        value=old_link,
        expand=True,
    )
    f_notes = styled_text_field(
        label="Notes",
        multiline=True,
        min_lines=3,
        max_lines=6,
        value=c.notes if c else "",
    )
    file_status_text = ft.Text("", size=12, color=theme.TEXT)
    file_status_icon = ft.Icon(ft.Icons.ATTACH_FILE, size=16, color=theme.MUTED)

    def refresh_file_preview(update_ui: bool = True) -> None:
        val = (f_lien.value or "").strip()
        mat = f_matiere.value or default_matiere
        typ = f_type.value or TYPES[0]
        if not val:
            file_status_icon.name = ft.Icons.ATTACH_FILE
            file_status_icon.color = theme.MUTED
            file_status_text.value = (
                "Aucun fichier joint. Clique sur « Joindre un fichier » pour classer "
                f"un document dans {storage.sanitize_segment(mat)}/{storage.sanitize_segment(typ)}/."
                if ctx.settings.copy_files
                else "Aucun fichier joint. Clique sur « Joindre un fichier » pour lier un fichier."
            )
            file_status_text.color = theme.TEXT
        elif storage.is_web_url(val):
            file_status_icon.name = ft.Icons.LINK
            file_status_icon.color = theme.ACCENT
            file_status_text.value = "Lien web détecté (s'ouvrira dans le navigateur)."
            file_status_text.color = theme.TEXT
        else:
            p = Path(val).expanduser()
            if not p.exists():
                file_status_icon.name = ft.Icons.WARNING_AMBER_ROUNDED
                file_status_icon.color = ft.Colors.ORANGE_800
                file_status_text.value = f"Fichier introuvable sur le disque : {p.name}"
                file_status_text.color = theme.TEXT
            else:
                size_str = storage.format_size(p.stat().st_size)
                dest_dir = storage.target_folder(ctx.settings.storage_path, mat, typ)
                if not ctx.settings.copy_files:
                    file_status_icon.name = ft.Icons.CHECK_CIRCLE_OUTLINE
                    file_status_icon.color = theme.STATUT_COLORS["Maîtrisé"]
                    file_status_text.value = f"Fichier lié ({size_str}) : {p.name}"
                    file_status_text.color = theme.TEXT
                elif p.resolve().parent == dest_dir.resolve():
                    file_status_icon.name = ft.Icons.CHECK_CIRCLE_OUTLINE
                    file_status_icon.color = theme.STATUT_COLORS["Maîtrisé"]
                    file_status_text.value = (
                        f"Classé dans {storage.sanitize_segment(mat)}/{storage.sanitize_segment(typ)} "
                        f"({size_str})"
                    )
                    file_status_text.color = theme.TEXT
                else:
                    action_verb = (
                        "Sera déplacé"
                        if (old_link and val == old_link and storage.is_inside(p, ctx.settings.storage_path))
                        else "Sera copié et rangé"
                    )
                    file_status_icon.name = ft.Icons.FOLDER_OPEN_OUTLINED
                    file_status_icon.color = theme.ACCENT
                    file_status_text.value = (
                        f"{action_verb} dans {storage.sanitize_segment(mat)}/{storage.sanitize_segment(typ)}/ "
                        f"({size_str}) à l'enregistrement"
                    )
                    file_status_text.color = theme.TEXT
        if update_ui:
            dlg.update()

    def on_pick_file_result(e: ft.FilePickerResultEvent) -> None:
        nonlocal selected_filename
        if not e.files:
            return
        picked = e.files[0]
        if not picked.path:
            ctx.toast("Chemin du fichier indisponible.")
            return
        selected_filename = picked.name
        f_lien.value = picked.path
        if not (f_titre.value or "").strip():
            f_titre.value = storage.suggest_title_from_filename(picked.name)
            f_titre.error_text = None
        refresh_file_preview()

    def attach_clicked(_: ft.ControlEvent) -> None:
        ctx.picker.pick_file(
            on_pick_file_result,
            dialog_title="Joindre un document de cours",
        )

    def clear_file(_: ft.ControlEvent) -> None:
        nonlocal selected_filename
        selected_filename = ""
        f_lien.value = ""
        refresh_file_preview()

    f_lien.on_change = lambda _: refresh_file_preview()
    f_matiere.on_change = lambda _: refresh_file_preview()
    f_type.on_change = lambda _: refresh_file_preview()

    def set_today(_: ft.ControlEvent) -> None:
        f_date.value = date.today().isoformat()
        f_date.error_text = None
        f_date.update()

    def save(_: ft.ControlEvent) -> None:
        titre = (f_titre.value or "").strip()
        if not titre:
            f_titre.error_text = "Le titre est obligatoire"
            f_titre.update()
            return

        day = (f_date.value or "").strip()
        if day:
            try:
                date.fromisoformat(day)
            except ValueError:
                f_date.error_text = "Format attendu : AAAA-MM-JJ"
                f_date.update()
                return

        mat = f_matiere.value or default_matiere
        typ = f_type.value or TYPES[0]
        raw_lien = (f_lien.value or "").strip()
        final_lien = raw_lien
        final_filename = selected_filename
        toast_msg = "Cours enregistré."

        if raw_lien and not storage.is_web_url(raw_lien):
            src = Path(raw_lien).expanduser()
            if src.exists() and src.is_file():
                final_filename = final_filename or src.name
                try:
                    if ctx.settings.copy_files:
                        if (
                            old_link
                            and raw_lien == old_link
                            and storage.is_inside(src, ctx.settings.storage_path)
                        ):
                            moved = storage.relocate_managed_file(
                                raw_lien, ctx.settings.storage_path, mat, typ
                            )
                            if moved != raw_lien:
                                toast_msg = (
                                    f"Cours enregistré et fichier déplacé dans "
                                    f"{storage.sanitize_segment(mat)}/{storage.sanitize_segment(typ)}."
                                )
                            final_lien = moved
                        else:
                            attached = storage.attach_file(
                                src,
                                ctx.settings.storage_path,
                                mat,
                                typ,
                                copy_to_storage=True,
                            )
                            final_lien = str(attached.path)
                            final_filename = attached.filename
                            if attached.copied:
                                toast_msg = (
                                    f"Cours enregistré et fichier classé dans "
                                    f"{storage.sanitize_segment(mat)}/{storage.sanitize_segment(typ)}."
                                )
                    else:
                        final_lien = str(src.resolve())
                except OSError as exc:
                    ctx.toast(f"Erreur lors du classement du fichier : {exc}")
                    return
            else:
                final_filename = final_filename or src.name
        elif not raw_lien:
            final_filename = ""

        cours = Cours(
            titre=titre,
            matiere=mat,
            type=typ,
            date=day,
            statut=f_statut.value or STATUTS[0],
            tags=(f_tags.value or "").strip(),
            lien=final_lien,
            notes=(f_notes.value or "").strip(),
            fichier_nom=final_filename,
            created_at=c.created_at if c else "",
            id=c.id if c else None,
        )
        if c is None:
            ctx.repo.add(cours)
        else:
            ctx.repo.update(cours)

        ctx.page.close(dlg)
        on_saved()
        ctx.toast(toast_msg)

    actions: list[ft.Control] = []
    if c is not None:
        actions.append(
            ft.TextButton(
                "Supprimer",
                icon=ft.Icons.DELETE_OUTLINE,
                icon_color=ft.Colors.RED_700,
                style=ft.ButtonStyle(color=theme.TEXT),
                on_click=lambda _: confirm_delete_course(ctx, c, on_saved, dlg),
            )
        )
    actions.extend(
        [
            ft.TextButton("Annuler", on_click=lambda _: ctx.page.close(dlg)),
            ft.FilledButton(
                "Enregistrer",
                bgcolor=theme.ACCENT,
                color=ft.Colors.WHITE,
                on_click=save,
            ),
        ]
    )

    attachment_box = ft.Container(
        bgcolor=theme.SURFACE_SOFT,
        border=ft.border.all(1, theme.CARD_BORDER),
        border_radius=12,
        padding=12,
        content=ft.Column(
            [
                ft.Row([f_lien], spacing=8),
                ft.Row(
                    [
                        ft.FilledButton(
                            "Joindre un fichier",
                            icon=ft.Icons.ATTACH_FILE,
                            bgcolor=theme.ACCENT,
                            color=ft.Colors.WHITE,
                            on_click=attach_clicked,
                        ),
                        ft.OutlinedButton(
                            "Ouvrir",
                            icon=ft.Icons.OPEN_IN_NEW,
                            on_click=lambda _: ctx.open_link(f_lien.value),
                        ),
                        ft.OutlinedButton(
                            "Dossier",
                            icon=ft.Icons.FOLDER_OPEN,
                            on_click=lambda _: ctx.reveal_link(f_lien.value),
                        ),
                        ft.IconButton(
                            ft.Icons.CLEAR,
                            icon_color=theme.TEXT,
                            tooltip="Retirer le fichier/lien",
                            on_click=clear_file,
                        ),
                    ],
                    wrap=True,
                    spacing=8,
                ),
                ft.Row(
                    [
                        file_status_icon,
                        ft.Container(file_status_text, expand=True),
                    ],
                    spacing=6,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
            ],
            spacing=8,
        ),
    )

    dlg = styled_dialog(
        "Modifier le cours" if c else "Nouveau cours",
        ft.Container(
            width=560,
            content=ft.Column(
                [
                    f_titre,
                    ft.Row([f_matiere, f_type, f_statut], spacing=8),
                    ft.Row(
                        [
                            f_date,
                            ft.IconButton(
                                ft.Icons.TODAY_OUTLINED,
                                icon_color=theme.TEXT,
                                tooltip="Date d'aujourd'hui",
                                on_click=set_today,
                            ),
                        ],
                        spacing=4,
                    ),
                    f_tags,
                    attachment_box,
                    f_notes,
                ],
                tight=True,
                spacing=12,
                scroll=ft.ScrollMode.AUTO,
            ),
        ),
        actions,
    )
    refresh_file_preview(update_ui=False)
    ctx.page.open(dlg)


def open_batch_import_dialog(
    ctx: AppContext,
    matiere: str,
    files: list[ft.FilePickerFile],
    *,
    on_imported: Callable[[], None],
) -> None:
    """Importe et classe plusieurs fichiers d'un coup dans une matière."""
    valid_files = [f for f in files if f.path]
    if not valid_files:
        ctx.toast("Aucun fichier valide sélectionné.")
        return

    f_type = styled_dropdown(
        label="Type pour ce lot",
        expand=True,
        options=dropdown_options(TYPES),
        value=TYPES[0],
    )
    f_statut = styled_dropdown(
        label="Statut initial",
        expand=True,
        options=dropdown_options(STATUTS),
        value=STATUTS[0],
    )
    dest_preview = ft.Text("", size=12, color=theme.TEXT)

    def update_preview(_=None) -> None:
        typ = f_type.value or TYPES[0]
        if ctx.settings.copy_files:
            dest_preview.value = (
                f"Les fichiers seront copiés dans : "
                f"{ctx.settings.storage_path / storage.sanitize_segment(matiere) / storage.sanitize_segment(typ)}"
            )
        else:
            dest_preview.value = "Les fichiers seront liés à leur emplacement d'origine."

    update_preview()
    f_type.on_change = lambda e: (update_preview(e), dlg.update())

    file_list = ft.ListView(
        height=min(180, 28 * len(valid_files) + 12),
        spacing=4,
        controls=[
            ft.Row(
                [
                    ft.Icon(ft.Icons.ATTACH_FILE, size=15, color=theme.MUTED),
                    ft.Text(
                        f.name,
                        size=13,
                        color=theme.TEXT,
                        expand=True,
                        overflow=ft.TextOverflow.ELLIPSIS,
                    ),
                    ft.Text(storage.format_size(f.size), size=12, color=theme.TEXT),
                ],
                spacing=6,
            )
            for f in valid_files
        ],
    )

    def run_import(_: ft.ControlEvent) -> None:
        typ = f_type.value or TYPES[0]
        statut = f_statut.value or STATUTS[0]
        today = date.today().isoformat()
        added = 0
        errors = 0
        for f in valid_files:
            try:
                attached = storage.attach_file(
                    f.path,
                    ctx.settings.storage_path,
                    matiere,
                    typ,
                    copy_to_storage=ctx.settings.copy_files,
                )
                ctx.repo.add(
                    Cours(
                        titre=storage.suggest_title_from_filename(f.name),
                        matiere=matiere,
                        type=typ,
                        date=today,
                        statut=statut,
                        lien=str(attached.path),
                        fichier_nom=attached.filename,
                    )
                )
                added += 1
            except OSError:
                errors += 1
        ctx.page.close(dlg)
        on_imported()
        if errors:
            ctx.toast(f"{added} fichier(s) importé(s), {errors} erreur(s).")
        else:
            ctx.toast(f"{added} cours importé(s) et classé(s) dans {matiere}/{typ}.")

    dlg = styled_dialog(
        f"Importer {len(valid_files)} fichier(s) dans {matiere}",
        ft.Container(
            width=520,
            content=ft.Column(
                [
                    ft.Row([f_type, f_statut], spacing=10),
                    dest_preview,
                    ft.Container(
                        bgcolor=theme.SURFACE_SOFT,
                        border=ft.border.all(1, theme.CARD_BORDER),
                        border_radius=12,
                        padding=10,
                        content=file_list,
                    ),
                ],
                tight=True,
                spacing=12,
            ),
        ),
        [
            ft.TextButton("Annuler", on_click=lambda _: ctx.page.close(dlg)),
            ft.FilledButton(
                f"Importer ({len(valid_files)})",
                bgcolor=theme.ACCENT,
                color=ft.Colors.WHITE,
                on_click=run_import,
            ),
        ],
    )
    ctx.page.open(dlg)


def open_profile_dialog(ctx: AppContext, *, on_updated: Callable[[], None]) -> None:
    """Fenêtre Profil, statistiques globales, dossier de classement et exports."""
    stats = ctx.repo.stats_globales()
    total = stats["total"]
    ratio = (stats["maitrise"] / total) if total else 0.0

    f_etudiant = styled_text_field(
        label="Prénom / Nom",
        value=ctx.settings.etudiant,
        expand=True,
    )
    f_formation = styled_text_field(
        label="Formation",
        value=ctx.settings.formation,
        expand=True,
    )
    f_storage = styled_text_field(
        label="Dossier racine de rangement des fichiers",
        value=ctx.settings.storage_root,
        expand=True,
    )
    f_copy = ft.Switch(
        label="Copier et ranger automatiquement les fichiers dans <Matière>/<Type>/",
        label_style=ft.TextStyle(color=theme.TEXT, size=13),
        value=ctx.settings.copy_files,
    )

    def on_dir_picked(e: ft.FilePickerResultEvent) -> None:
        if e.path:
            f_storage.value = e.path
            dlg.update()

    def on_export_csv(e: ft.FilePickerResultEvent) -> None:
        if e.path:
            count = ctx.repo.export_csv(e.path)
            ctx.toast(f"Export CSV terminé ({count} cours).")

    def on_export_md(e: ft.FilePickerResultEvent) -> None:
        if e.path:
            count = ctx.repo.export_markdown(e.path)
            ctx.toast(f"Export Markdown terminé ({count} cours).")

    def on_backup_db(e: ft.FilePickerResultEvent) -> None:
        if e.path:
            shutil.copy2(ctx.repo.path, e.path)
            ctx.toast("Sauvegarde de cours.db enregistrée.")

    def save_profile(_: ft.ControlEvent) -> None:
        new_settings = AppSettings(
            etudiant=(f_etudiant.value or "").strip() or "Maëlle",
            formation=(f_formation.value or "").strip() or "Bac+3 ASRBD",
            storage_root=(f_storage.value or "").strip() or str(paths.default_storage_dir()),
            copy_files=bool(f_copy.value),
        )
        ctx.save_settings(new_settings)
        ctx.page.close(dlg)
        on_updated()
        ctx.toast("Paramètres enregistrés.")

    def open_storage_dir(_: ft.ControlEvent) -> None:
        target = Path((f_storage.value or "").strip() or str(paths.default_storage_dir()))
        target.mkdir(parents=True, exist_ok=True)
        ctx.open_link(str(target))

    def stat_badge(label: str, count: int, color: str) -> ft.Container:
        return ft.Container(
            bgcolor=theme.SURFACE_SOFT,
            border_radius=12,
            padding=ft.padding.symmetric(horizontal=12, vertical=8),
            expand=True,
            content=ft.Column(
                [
                    ft.Text(str(count), size=20, weight=ft.FontWeight.W_700, color=theme.TEXT),
                    ft.Text(label, size=12, color=theme.TEXT),
                ],
                spacing=2,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        )

    dlg = styled_dialog(
        "Profil & Paramètres",
        ft.Container(
            width=580,
            content=ft.Column(
                [
                    ft.Text("Progression globale", size=14, weight=ft.FontWeight.W_600, color=theme.TEXT),
                    ft.Row(
                        [
                            stat_badge("Total", total, theme.TEXT),
                            stat_badge("Maîtrisés", stats["maitrise"], theme.STATUT_COLORS["Maîtrisé"]),
                            stat_badge("À réviser", stats["a_reviser"], theme.STATUT_COLORS["À réviser"]),
                            stat_badge("À voir", stats["a_voir"], theme.STATUT_COLORS["À voir"]),
                        ],
                        spacing=8,
                    ),
                    ft.Column(
                        [
                            ft.ProgressBar(
                                value=ratio,
                                bar_height=8,
                                border_radius=6,
                                color=theme.STATUT_COLORS["Maîtrisé"],
                                bgcolor=theme.SURFACE_SOFT,
                            ),
                            ft.Text(
                                f"{int(ratio * 100)} % maîtrisés · {stats['avec_fichier']} cours avec fichier/lien",
                                size=12,
                                color=theme.TEXT,
                            ),
                        ],
                        spacing=4,
                    ),
                    ft.Divider(height=12, color=theme.CARD_BORDER),
                    ft.Text("Identité & Classement", size=14, weight=ft.FontWeight.W_600, color=theme.TEXT),
                    ft.Row([f_etudiant, f_formation], spacing=10),
                    ft.Row(
                        [
                            f_storage,
                            ft.OutlinedButton(
                                "Parcourir",
                                icon=ft.Icons.FOLDER_OPEN_OUTLINED,
                                on_click=lambda _: ctx.picker.pick_directory(
                                    on_dir_picked,
                                    dialog_title="Choisir le dossier racine des cours",
                                    initial_directory=f_storage.value or None,
                                ),
                            ),
                            ft.IconButton(
                                ft.Icons.OPEN_IN_NEW,
                                icon_color=theme.TEXT,
                                tooltip="Ouvrir ce dossier",
                                on_click=open_storage_dir,
                            ),
                        ],
                        spacing=6,
                    ),
                    f_copy,
                    ft.Divider(height=12, color=theme.CARD_BORDER),
                    ft.Text("Exports & Sauvegarde", size=14, weight=ft.FontWeight.W_600, color=theme.TEXT),
                    ft.Row(
                        [
                            ft.OutlinedButton(
                                "Exporter CSV",
                                icon=ft.Icons.DOWNLOAD_OUTLINED,
                                on_click=lambda _: ctx.picker.save_file(
                                    on_export_csv,
                                    dialog_title="Exporter les cours en CSV",
                                    file_name="mes_cours.csv",
                                    allowed_extensions=["csv"],
                                ),
                            ),
                            ft.OutlinedButton(
                                "Exporter Markdown",
                                icon=ft.Icons.DESCRIPTION_OUTLINED,
                                on_click=lambda _: ctx.picker.save_file(
                                    on_export_md,
                                    dialog_title="Exporter les cours en Markdown",
                                    file_name="mes_cours.md",
                                    allowed_extensions=["md"],
                                ),
                            ),
                            ft.OutlinedButton(
                                "Sauvegarder la base",
                                icon=ft.Icons.SAVE_OUTLINED,
                                on_click=lambda _: ctx.picker.save_file(
                                    on_backup_db,
                                    dialog_title="Sauvegarder la base SQLite",
                                    file_name="cours_backup.db",
                                    allowed_extensions=["db"],
                                ),
                            ),
                        ],
                        wrap=True,
                        spacing=8,
                    ),
                    ft.Text(
                        f"Base de données : {ctx.repo.path}",
                        size=11,
                        color=theme.TEXT,
                        selectable=True,
                    ),
                ],
                tight=True,
                spacing=10,
                scroll=ft.ScrollMode.AUTO,
            ),
        ),
        [
            ft.TextButton("Fermer", on_click=lambda _: ctx.page.close(dlg)),
            ft.FilledButton(
                "Enregistrer",
                bgcolor=theme.ACCENT,
                color=ft.Colors.WHITE,
                on_click=save_profile,
            ),
        ],
    )
    ctx.page.open(dlg)
