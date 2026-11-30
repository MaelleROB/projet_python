"""Accès aux données : modèle Cours + dépôt SQLite (cours et matières).

SQLite est une base de données relationnelle stockée dans un seul fichier (`cours.db`).
Flet exécute les gestionnaires d'événements dans plusieurs threads : chaque
méthode ouvre une connexion courte dédiée via `_db` pour rester thread-safe.
"""
from __future__ import annotations

import csv
import sqlite3  # Pilote SQLite inclus d'office dans la bibliothèque standard Python
from contextlib import contextmanager  # Permet de créer des blocs `with ...:`
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterator

import paths

# Tuples des valeurs autorisées pour les types et statuts de cours
TYPES = ("Notes", "TD", "TP", "Powerpoint")
STATUTS = ("À voir", "À réviser", "Maîtrisé")

DEFAULT_MATIERES = (
    "Linux",
    "SQL",
    "Windows",
    "Anglais",
    "Docker",
    "Supervision",
    "Python",
    "MSPR",
)

SORT_OPTIONS = {
    "date_desc": "Plus récents",
    "date_asc": "Plus anciens",
    "titre_asc": "Titre (A → Z)",
    "statut": "Statut",
}

_ORDER_BY_SQL = {
    "date_desc": "date DESC, id DESC, titre COLLATE NOCASE",
    "date_asc": "CASE WHEN date = '' THEN 1 ELSE 0 END, date ASC, titre COLLATE NOCASE",
    "titre_asc": "titre COLLATE NOCASE ASC, date DESC",
    "statut": (
        "CASE statut WHEN 'À voir' THEN 1 WHEN 'À réviser' THEN 2 "
        "WHEN 'Maîtrisé' THEN 3 ELSE 4 END, date DESC, titre COLLATE NOCASE"
    ),
}


def _now_iso() -> str:
    """Retourne la date/heure actuelle au format texte ISO (ex: '2026-11-30T00:30:00')."""
    return datetime.now().isoformat(timespec="seconds")


def _escape_like(text: str) -> str:
    """Échappe les caractères jokers (`%`, `_`) pour une requête SQL LIKE sécurisée."""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


@dataclass
class Cours:
    """Représente une fiche de cours (une ligne de la table `cours`)."""
    titre: str
    matiere: str
    type: str = "Notes"
    date: str = ""          # format AAAA-MM-JJ
    statut: str = "À voir"
    tags: str = ""          # séparés par des virgules
    lien: str = ""          # URL ou chemin vers le fichier
    notes: str = ""
    fichier_nom: str = ""   # nom d'origine du fichier joint
    created_at: str = ""
    updated_at: str = ""
    id: int | None = None


@dataclass(frozen=True)
class MatiereStats:
    """Statistiques agrégées pour une matière (affichées sur la grille d'accueil)."""
    nom: str
    total: int = 0
    a_voir: int = 0
    a_reviser: int = 0
    maitrise: int = 0

    @property
    def progression(self) -> float:
        """Ratio entre 0.0 et 1.0 pour la barre de progression."""
        return (self.maitrise / self.total) if self.total else 0.0


class CoursRepository:
    """Patron 'Repository' : centralise toutes les requêtes SQL sur `cours.db`."""

    def __init__(self, path: Path | str | None = None) -> None:
        self.path = str(path if path is not None else paths.db_path())
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _db(self) -> Iterator[sqlite3.Connection]:
        """Connexion dédiée à l'appel : commit/rollback automatique puis fermeture.
        S'utilise avec `with self._db() as conn:` pour garantir la fermeture même en cas d'erreur.
        """
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row  # Permet d'accéder aux colonnes par leur nom (`row["titre"]`)
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 5000")
        try:
            with conn:
                yield conn  # Prête la connexion au bloc `with` appelant
        finally:
            conn.close()

    def _ensure_column(
        self, conn: sqlite3.Connection, table: str, column: str, definition: str
    ) -> None:
        cols = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
        if column not in cols:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")

    def _init_schema(self) -> None:
        with self._db() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS matieres (
                    id    INTEGER PRIMARY KEY AUTOINCREMENT,
                    nom   TEXT NOT NULL UNIQUE,
                    ordre INTEGER NOT NULL DEFAULT 0
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS cours (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    titre       TEXT NOT NULL,
                    matiere     TEXT NOT NULL,
                    type        TEXT NOT NULL DEFAULT 'Notes',
                    date        TEXT NOT NULL DEFAULT '',
                    statut      TEXT NOT NULL DEFAULT 'À voir',
                    tags        TEXT NOT NULL DEFAULT '',
                    lien        TEXT NOT NULL DEFAULT '',
                    notes       TEXT NOT NULL DEFAULT '',
                    fichier_nom TEXT NOT NULL DEFAULT '',
                    created_at  TEXT NOT NULL DEFAULT '',
                    updated_at  TEXT NOT NULL DEFAULT ''
                )
                """
            )
            # Migrations douces depuis les versions antérieures de cours.db
            self._ensure_column(conn, "matieres", "ordre", "INTEGER NOT NULL DEFAULT 0")
            self._ensure_column(conn, "cours", "fichier_nom", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column(conn, "cours", "created_at", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column(conn, "cours", "updated_at", "TEXT NOT NULL DEFAULT ''")

            conn.execute("CREATE INDEX IF NOT EXISTS idx_cours_matiere ON cours(matiere)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_cours_statut ON cours(statut)")

            # Migration historique : « CM » devient « Notes »
            conn.execute("UPDATE cours SET type = 'Notes' WHERE type = 'CM'")

            count = conn.execute("SELECT COUNT(*) FROM matieres").fetchone()[0]
            if count == 0:
                conn.executemany(
                    "INSERT INTO matieres (nom, ordre) VALUES (?, ?)",
                    [(m, idx) for idx, m in enumerate(DEFAULT_MATIERES)],
                )
            else:
                conn.execute("UPDATE matieres SET ordre = id WHERE ordre = 0")

    # --- Matières -----------------------------------------------------
    def matieres(self) -> list[str]:
        with self._db() as conn:
            rows = conn.execute(
                "SELECT nom FROM matieres ORDER BY ordre ASC, id ASC"
            ).fetchall()
        return [r["nom"] for r in rows]

    def matieres_with_stats(self) -> list[MatiereStats]:
        with self._db() as conn:
            rows = conn.execute(
                """
                SELECT
                    m.nom AS nom,
                    COUNT(c.id) AS total,
                    SUM(CASE WHEN c.statut = 'À voir' THEN 1 ELSE 0 END) AS a_voir,
                    SUM(CASE WHEN c.statut = 'À réviser' THEN 1 ELSE 0 END) AS a_reviser,
                    SUM(CASE WHEN c.statut = 'Maîtrisé' THEN 1 ELSE 0 END) AS maitrise
                FROM matieres m
                LEFT JOIN cours c ON c.matiere = m.nom
                GROUP BY m.id, m.nom
                ORDER BY m.ordre ASC, m.id ASC
                """
            ).fetchall()
        return [
            MatiereStats(
                nom=r["nom"],
                total=r["total"] or 0,
                a_voir=r["a_voir"] or 0,
                a_reviser=r["a_reviser"] or 0,
                maitrise=r["maitrise"] or 0,
            )
            for r in rows
        ]

    def add_matiere(self, nom: str) -> bool:
        clean = nom.strip()
        if not clean:
            return False
        with self._db() as conn:
            exists = conn.execute(
                "SELECT 1 FROM matieres WHERE LOWER(nom) = LOWER(?)", (clean,)
            ).fetchone()
            if exists:
                return False
            next_order = (
                conn.execute("SELECT COALESCE(MAX(ordre), 0) + 1 FROM matieres").fetchone()[0]
            )
            conn.execute(
                "INSERT INTO matieres (nom, ordre) VALUES (?, ?)", (clean, next_order)
            )
            return True

    def rename_matiere(self, old_nom: str, new_nom: str) -> bool:
        clean = new_nom.strip()
        if not clean or clean == old_nom:
            return False
        with self._db() as conn:
            conflict = conn.execute(
                "SELECT 1 FROM matieres WHERE LOWER(nom) = LOWER(?) AND nom != ?",
                (clean, old_nom),
            ).fetchone()
            if conflict:
                return False
            cur = conn.execute(
                "UPDATE matieres SET nom = ? WHERE nom = ?", (clean, old_nom)
            )
            if cur.rowcount == 0:
                return False
            conn.execute(
                "UPDATE cours SET matiere = ?, updated_at = ? WHERE matiere = ?",
                (clean, _now_iso(), old_nom),
            )
            return True

    def delete_matiere(self, nom: str) -> int:
        """Supprime une matière et tous ses cours associés. Retourne le nombre de cours supprimés."""
        with self._db() as conn:
            cur = conn.execute("DELETE FROM cours WHERE matiere = ?", (nom,))
            conn.execute("DELETE FROM matieres WHERE nom = ?", (nom,))
            return cur.rowcount

    def rebind_links_prefix(self, old_dir: Path, new_dir: Path) -> None:
        """Met à jour les chemins stockés si le dossier d'une matière est renommé."""
        old_prefix = str(old_dir.resolve())
        with self._db() as conn:
            rows = conn.execute("SELECT id, lien FROM cours WHERE lien != ''").fetchall()
            for r in rows:
                lien = r["lien"]
                try:
                    rel = Path(lien).resolve().relative_to(old_prefix)
                except (ValueError, OSError):
                    continue
                new_lien = str((new_dir / rel).resolve())
                conn.execute(
                    "UPDATE cours SET lien = ?, updated_at = ? WHERE id = ?",
                    (new_lien, _now_iso(), r["id"]),
                )

    # --- Cours (CRUD) -------------------------------------------------
    def add(self, c: Cours) -> int:
        now = _now_iso()
        data = asdict(c)
        data.pop("id")
        data["created_at"] = data["created_at"] or now
        data["updated_at"] = now
        if not data["fichier_nom"] and data["lien"] and not data["lien"].startswith(("http://", "https://")):
            data["fichier_nom"] = Path(data["lien"]).name
        with self._db() as conn:
            cur = conn.execute(
                """
                INSERT INTO cours
                    (titre, matiere, type, date, statut, tags, lien, notes, fichier_nom, created_at, updated_at)
                VALUES
                    (:titre, :matiere, :type, :date, :statut, :tags, :lien, :notes, :fichier_nom, :created_at, :updated_at)
                """,
                data,
            )
            return int(cur.lastrowid)

    def update(self, c: Cours) -> None:
        if c.id is None:
            raise ValueError("Impossible de mettre à jour un cours sans id.")
        data = asdict(c)
        data["updated_at"] = _now_iso()
        if not data["fichier_nom"] and data["lien"] and not data["lien"].startswith(("http://", "https://")):
            data["fichier_nom"] = Path(data["lien"]).name
        with self._db() as conn:
            conn.execute(
                """
                UPDATE cours
                   SET titre=:titre, matiere=:matiere, type=:type, date=:date,
                       statut=:statut, tags=:tags, lien=:lien, notes=:notes,
                       fichier_nom=:fichier_nom, updated_at=:updated_at
                 WHERE id=:id
                """,
                data,
            )

    def update_statut(self, cours_id: int, statut: str) -> None:
        if statut not in STATUTS:
            raise ValueError(f"Statut invalide : {statut}")
        with self._db() as conn:
            conn.execute(
                "UPDATE cours SET statut = ?, updated_at = ? WHERE id = ?",
                (statut, _now_iso(), cours_id),
            )

    def delete(self, cours_id: int) -> None:
        with self._db() as conn:
            conn.execute("DELETE FROM cours WHERE id = ?", (cours_id,))

    def get(self, cours_id: int) -> Cours | None:
        with self._db() as conn:
            row = conn.execute("SELECT * FROM cours WHERE id = ?", (cours_id,)).fetchone()
        return Cours(**dict(row)) if row else None

    # --- Recherche & statistiques -------------------------------------
    def search(
        self,
        text: str = "",
        matiere: str | None = None,
        statut: str | None = None,
        type_cours: str | None = None,
        sort_by: str = "date_desc",
    ) -> list[Cours]:
        sql = "SELECT * FROM cours WHERE 1=1"
        params: list[str] = []
        if text:
            pattern = f"%{_escape_like(text)}%"
            sql += (
                " AND (titre LIKE ? ESCAPE '\\'"
                " OR tags LIKE ? ESCAPE '\\'"
                " OR notes LIKE ? ESCAPE '\\'"
                " OR fichier_nom LIKE ? ESCAPE '\\'"
                " OR matiere LIKE ? ESCAPE '\\')"
            )
            params.extend([pattern] * 5)
        if matiere:
            sql += " AND matiere = ?"
            params.append(matiere)
        if statut:
            sql += " AND statut = ?"
            params.append(statut)
        if type_cours:
            sql += " AND type = ?"
            params.append(type_cours)

        order_clause = _ORDER_BY_SQL.get(sort_by, _ORDER_BY_SQL["date_desc"])
        sql += f" ORDER BY {order_clause}"
        with self._db() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [Cours(**dict(r)) for r in rows]

    def stats_globales(self) -> dict[str, int]:
        with self._db() as conn:
            row = conn.execute(
                """
                SELECT
                    COUNT(*) AS total,
                    SUM(CASE WHEN statut = 'À voir' THEN 1 ELSE 0 END) AS a_voir,
                    SUM(CASE WHEN statut = 'À réviser' THEN 1 ELSE 0 END) AS a_reviser,
                    SUM(CASE WHEN statut = 'Maîtrisé' THEN 1 ELSE 0 END) AS maitrise,
                    SUM(CASE WHEN lien != '' THEN 1 ELSE 0 END) AS avec_fichier
                FROM cours
                """
            ).fetchone()
            nb_matieres = conn.execute("SELECT COUNT(*) FROM matieres").fetchone()[0]
        return {
            "matieres": int(nb_matieres or 0),
            "total": int(row["total"] or 0),
            "a_voir": int(row["a_voir"] or 0),
            "a_reviser": int(row["a_reviser"] or 0),
            "maitrise": int(row["maitrise"] or 0),
            "avec_fichier": int(row["avec_fichier"] or 0),
        }

    # --- Exports ------------------------------------------------------
    def export_csv(self, dest_path: Path | str) -> int:
        cours = self.search(sort_by="date_desc")
        dest = Path(dest_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        fields = ["id", "matiere", "titre", "type", "statut", "date", "tags", "fichier_nom", "lien", "notes"]
        with dest.open("w", newline="", encoding="utf-8-sig") as fh:
            writer = csv.DictWriter(fh, fieldnames=fields, delimiter=";")
            writer.writeheader()
            for c in cours:
                row = asdict(c)
                writer.writerow({k: row[k] for k in fields})
        return len(cours)

    def export_markdown(self, dest_path: Path | str) -> int:
        matieres = self.matieres()
        all_cours = self.search(sort_by="date_desc")
        by_matiere: dict[str, list[Cours]] = {m: [] for m in matieres}
        for c in all_cours:
            by_matiere.setdefault(c.matiere, []).append(c)

        lines = ["# Mes cours – Bac+3 ASRBD", ""]
        stats = self.stats_globales()
        lines.append(
            f"- **Total** : {stats['total']} cours "
            f"({stats['maitrise']} maîtrisés, {stats['a_reviser']} à réviser, {stats['a_voir']} à voir)"
        )
        lines.append("")

        for matiere, items in by_matiere.items():
            lines.append(f"## {matiere} ({len(items)})")
            if not items:
                lines.append("_Aucun cours enregistré._")
                lines.append("")
                continue
            for c in items:
                meta = " · ".join(p for p in (c.type, c.statut, c.date, c.tags) if p)
                lines.append(f"- **{c.titre}** ({meta})")
                if c.lien:
                    lines.append(f"  - Fichier / Lien : `{c.lien}`")
                if c.notes:
                    lines.append(f"  - Notes : {c.notes.replace(chr(10), ' ')}")
            lines.append("")

        dest = Path(dest_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text("\n".join(lines), encoding="utf-8")
        return len(all_cours)
