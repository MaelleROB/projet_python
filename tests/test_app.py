"""Tests automatisés pour la base SQLite, le stockage de fichiers, le thème et l'UI.

Exécutés avec `pytest` : chaque fonction `test_*` vérifie un comportement précis
grâce au mot-clé `assert` (qui déclenche une erreur si la condition est fausse).
`tmp_path` est un dossier temporaire créé automatiquement par pytest et supprimé après le test.
"""
from __future__ import annotations

import sqlite3
import sys
from concurrent.futures import ThreadPoolExecutor  # Permet de simuler plusieurs threads en parallèle
from pathlib import Path

import flet as ft
import pytest

# On ajoute le dossier parent (`projet_python/`) au `sys.path` pour pouvoir importer les modules
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import config
import paths
import storage
import theme
import views
from database import DEFAULT_MATIERES, Cours, CoursRepository
from ui_components import AppContext, FilePickerBridge


def test_legacy_db_migration(tmp_path: Path) -> None:
    db = tmp_path / "legacy.db"
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE matieres (id INTEGER PRIMARY KEY AUTOINCREMENT, nom TEXT NOT NULL UNIQUE)")
    conn.execute(
        """
        CREATE TABLE cours (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            titre TEXT NOT NULL,
            matiere TEXT NOT NULL,
            type TEXT NOT NULL DEFAULT 'Notes',
            date TEXT NOT NULL DEFAULT '',
            statut TEXT NOT NULL DEFAULT 'À voir',
            tags TEXT NOT NULL DEFAULT '',
            lien TEXT NOT NULL DEFAULT '',
            notes TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute("INSERT INTO matieres (nom) VALUES ('Linux')")
    conn.execute(
        "INSERT INTO cours (titre, matiere, type, lien) VALUES ('Intro', 'Linux', 'CM', 'C:/docs/intro.pdf')"
    )
    conn.commit()
    conn.close()

    repo = CoursRepository(db)
    items = repo.search(matiere="Linux")
    assert len(items) == 1
    assert items[0].type == "Notes"
    assert items[0].fichier_nom == ""
    assert repo.matieres() == ["Linux"]


def test_default_matieres_and_multithread_safety(tmp_path: Path) -> None:
    repo = CoursRepository(tmp_path / "cours.db")
    assert tuple(repo.matieres()) == DEFAULT_MATIERES

    def worker(i: int) -> int:
        return repo.add(
            Cours(
                titre=f"Cours {i}",
                matiere="Python",
                type="TP",
                date="2026-11-29",
                statut="À voir",
                tags="test, python",
            )
        )

    with ThreadPoolExecutor(max_workers=10) as pool:
        ids = list(pool.map(worker, range(20)))

    assert len(set(ids)) == 20
    assert len(repo.search(matiere="Python")) == 20


def test_search_filters_sorting_and_exports(tmp_path: Path) -> None:
    repo = CoursRepository(tmp_path / "cours.db")
    id1 = repo.add(Cours(titre="100% Bash", matiere="Linux", type="Notes", date="2026-11-01", statut="Maîtrisé"))
    id2 = repo.add(Cours(titre="TP Pare-feu", matiere="Linux", type="TP", date="2026-11-15", statut="À réviser", tags="ufw"))

    assert [c.id for c in repo.search(text="100%", matiere="Linux")] == [id1]
    assert [c.id for c in repo.search(matiere="Linux", type_cours="TP")] == [id2]
    assert [c.id for c in repo.search(matiere="Linux", statut="Maîtrisé")] == [id1]
    assert [c.id for c in repo.search(matiere="Linux", sort_by="date_asc")] == [id1, id2]

    repo.update_statut(id2, "Maîtrisé")
    assert repo.get(id2).statut == "Maîtrisé"

    csv_file = tmp_path / "out.csv"
    md_file = tmp_path / "out.md"
    assert repo.export_csv(csv_file) == 2
    assert repo.export_markdown(md_file) == 2
    assert "100% Bash" in csv_file.read_text(encoding="utf-8-sig")
    assert "## Linux (2)" in md_file.read_text(encoding="utf-8")


def test_rename_and_delete_matiere(tmp_path: Path) -> None:
    repo = CoursRepository(tmp_path / "cours.db")
    assert not repo.add_matiere("linux")  # doublon insensible à la casse
    assert repo.add_matiere("Réseau")
    repo.add(Cours(titre="VLAN", matiere="Réseau", lien=str(tmp_path / "Réseaux" / "Notes" / "a.pdf")))

    assert repo.rename_matiere("Réseau", "Réseaux")
    assert "Réseaux" in repo.matieres()
    assert "Réseau" not in repo.matieres()
    assert len(repo.search(matiere="Réseaux")) == 1

    deleted = repo.delete_matiere("Réseaux")
    assert deleted == 1
    assert "Réseaux" not in repo.matieres()


def test_storage_attach_duplicates_and_relocate(tmp_path: Path) -> None:
    src_dir = tmp_path / "downloads"
    src_dir.mkdir()
    src = src_dir / "TP1_VLAN.pdf"
    src.write_bytes(b"pdf-content-1")

    storage_root = tmp_path / "Mes cours ASRBD"
    res1 = storage.attach_file(src, storage_root, "Linux", "TP", copy_to_storage=True)
    assert res1.copied is True
    assert res1.path == (storage_root / "Linux" / "TP" / "TP1_VLAN.pdf").resolve()
    assert res1.path.read_bytes() == b"pdf-content-1"

    # Second fichier même nom -> suffixe _2 sans écraser
    src.write_bytes(b"pdf-content-2")
    res2 = storage.attach_file(src, storage_root, "Linux", "TP", copy_to_storage=True)
    assert res2.copied is True
    assert res2.path.name == "TP1_VLAN_2.pdf"

    # Fichier déjà dans le dossier cible -> ne recopie pas
    res_same = storage.attach_file(res1.path, storage_root, "Linux", "TP", copy_to_storage=True)
    assert res_same.copied is False
    assert res_same.path == res1.path

    # Changement de type Notes -> Powerpoint déplace le fichier géré
    moved = storage.relocate_managed_file(str(res1.path), storage_root, "Linux", "Powerpoint")
    assert Path(moved) == (storage_root / "Linux" / "Powerpoint" / "TP1_VLAN.pdf").resolve()
    assert Path(moved).exists()
    assert not res1.path.exists()

    # Fichier externe hors storage_root -> jamais déplacé
    ext = src_dir / "externe.txt"
    ext.write_text("keep", encoding="utf-8")
    assert storage.relocate_managed_file(str(ext), storage_root, "SQL", "TD") == str(ext)
    assert ext.exists()


def test_sanitize_and_suggest_title() -> None:
    assert storage.sanitize_segment("CON") == "_CON"
    assert storage.sanitize_segment("Réseaux / Sécu:1*") == "Réseaux - Sécu-1-"
    assert storage.suggest_title_from_filename("02_TP_Docker_Compose.pdf") == "02 TP Docker Compose"


def test_theme_icons_and_fonts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(paths, "user_icons_dir", lambda: tmp_path / "user_icons")
    for matiere in DEFAULT_MATIERES:
        src = theme.icon_src(matiere)
        assert src is not None, f"Icône manquante pour {matiere}"
    assert theme.icon_src("Supervision") == "/icons/supervision.png"
    assert theme.icon_src("MSPR") == "/icons/MSPR.png"
    assert "Nova" in theme.registered_fonts()
    assert "Roboto" in theme.registered_fonts()


def test_settings_store_persistence_and_corrupt_recovery(tmp_path: Path) -> None:
    cfg_path = tmp_path / "settings.json"
    store = config.SettingsStore(cfg_path)
    s = store.load()
    assert s.etudiant == "Maëlle"
    s.etudiant = "Maëlle B."
    s.copy_files = False
    store.save(s)

    loaded = store.load()
    assert loaded.etudiant == "Maëlle B."
    assert loaded.copy_files is False

    cfg_path.write_text("{invalid json", encoding="utf-8")
    fallback = store.load()
    assert fallback.etudiant == "Maëlle"


def test_views_build_smoke(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(paths, "user_icons_dir", lambda: tmp_path / "user_icons")

    from flet.core.file_picker import FilePickerFile
    from ui_components import (
        open_batch_import_dialog,
        open_course_editor,
        open_profile_dialog,
        styled_dialog,
        styled_dropdown,
        styled_text_field,
    )

    app_theme = theme.build_theme()
    assert app_theme.dialog_theme is not None
    assert app_theme.dialog_theme.bgcolor == theme.CARD
    assert app_theme.color_scheme is not None
    assert app_theme.color_scheme.on_surface == theme.TEXT
    assert app_theme.color_scheme.surface == theme.CARD

    tf = styled_text_field(label="Test")
    dd = styled_dropdown(label="Test")
    dlg = styled_dialog("Test", tf, [])
    assert tf.color == theme.TEXT
    assert tf.fill_color == theme.CARD
    assert dd.color == theme.TEXT
    assert dd.fill_color == theme.CARD
    assert dlg.bgcolor == theme.CARD

    opened: list[ft.Control] = []

    class DummyPage:
        def __init__(self) -> None:
            self.overlay: list[ft.Control] = []
            self.views: list[ft.View] = []

        def open(self, control: ft.Control) -> None:
            opened.append(control)

        def close(self, control: ft.Control) -> None:
            pass

        def update(self) -> None:
            pass

        def go(self, route: str) -> None:
            pass

    page = DummyPage()
    repo = CoursRepository(tmp_path / "cours.db")
    cid = repo.add(Cours(titre="DHCP & DNS", matiere="Linux", type="Notes", date="2026-11-29"))
    cours_obj = repo.get(cid)
    store = config.SettingsStore(tmp_path / "settings.json")
    picker = FilePickerBridge(page)  # type: ignore[arg-type]
    ctx = AppContext(page, repo, store, picker)  # type: ignore[arg-type]

    hv = views.home_view(ctx, lambda: None)
    mv = views.matiere_view(ctx, "Linux")
    assert isinstance(hv, ft.View)
    assert isinstance(mv, ft.View)
    assert mv.route == "/matiere/Linux"

    open_course_editor(ctx, "Linux", None, on_saved=lambda: None)
    open_course_editor(ctx, "Linux", cours_obj, on_saved=lambda: None)
    open_profile_dialog(ctx, on_updated=lambda: None)
    sample = tmp_path / "sample.pdf"
    sample.write_bytes(b"abc")
    open_batch_import_dialog(
        ctx,
        "Linux",
        [FilePickerFile(name="sample.pdf", path=str(sample), size=3, id=1)],
        on_imported=lambda: None,
    )
    assert len(opened) == 4
