# ruff: noqa: F811, E501
"""E3-B4b — Préparation du nettoyage des PDF d'équivalence après le retrait du consentement.

Rien n'est supprimé par l'application : le module inspecte (simulation) et ne retire un fichier
que par une fonction fournie par l'appelant, jamais par défaut. Les règles de conservation ne
sont pas décidées (voir le document E3) : aucun appelant de production ne fournit cette fonction.
"""

import inspect
import os
import re
import uuid
from pathlib import Path

import pytest
from sqlalchemy import Connection, text
from sqlalchemy.orm import Session

from app.services import equivalence_file_cleanup as cleanup
from tests.factories import insert
from tests.test_equivalence_consent import withdraw_consent


@pytest.fixture
def session(conn: Connection):
    with Session(bind=conn, join_transaction_mode="create_savepoint") as session:
        yield session


def person(conn: Connection, root: Path, files: int = 2, *, withdrawn: bool = False) -> dict:
    """A candidate with a request and `files` stored PDFs (rows + files on disk)."""
    user = insert(conn, "users", email=f"{uuid.uuid4()}@example.com", password_hash="x", role="candidate")  # fmt: skip
    candidate = insert(conn, "candidates", user_id=user, session_id_hash=uuid.uuid4().hex * 2)
    request = insert(conn, "equivalence_requests", candidate_id=candidate, status="draft")
    paths = []
    for _ in range(files):
        relative = f"{candidate}/{uuid.uuid4()}.pdf"
        (root / str(candidate)).mkdir(exist_ok=True)
        (root / relative).write_bytes(b"%PDF-1.4 fictional")
        insert(conn, "equivalence_files", request_id=request, kind="transcript", original_name="x.pdf", storage_uri=relative, content_hash="a" * 64, size_bytes=18)  # fmt: skip
        paths.append(root / relative)
    if withdrawn:
        withdraw_consent(conn, user)
    return {"user": user, "candidate": candidate, "request": request, "paths": paths}


class Recorder:
    """A remover that deletes nothing but records what it was asked to remove."""

    def __init__(self, *, fail: set[Path] | None = None, really: bool = False) -> None:
        self.calls: list[Path] = []
        self.fail = fail or set()
        self.really = really

    def __call__(self, path: Path) -> None:
        self.calls.append(path)
        if path in self.fail:
            raise PermissionError("locked")
        if self.really:
            path.unlink()  # a temporary file of the test only


# --- path validation -----------------------------------------------------------------------


GOOD = f"{uuid.uuid4()}/{uuid.uuid4()}.pdf"


@pytest.mark.parametrize(
    "relative",
    ["", "../x.pdf", f"../{GOOD}", f"{GOOD}/../../x", "/etc/passwd", "C:/x.pdf", f"{uuid.uuid4()}\\x.pdf", f"{uuid.uuid4()}/x.pdf", "a/b.pdf", f"{GOOD}\0", f"{uuid.uuid4()}/{uuid.uuid4()}.pdf/extra", str(uuid.uuid4())],
)  # fmt: skip
def test_un_chemin_hors_forme_est_refuse(tmp_path: Path, relative: str) -> None:
    with pytest.raises(cleanup.UnsafePath):
        cleanup.safe_path(tmp_path, relative)


def test_un_chemin_conforme_est_accepte(tmp_path: Path) -> None:
    assert cleanup.safe_path(tmp_path, GOOD) == tmp_path / GOOD


def link(target: Path, source: Path, *, directory: bool) -> None:
    try:
        os.symlink(target, source, target_is_directory=directory)
    except OSError:
        pytest.skip("symbolic links are not allowed on this machine")


def test_un_dossier_lien_symbolique_est_refuse(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    root = tmp_path / "root"
    root.mkdir()
    (outside / f"{GOOD.split('/')[1]}").write_bytes(b"%PDF-")
    folder = GOOD.split("/")[0]
    link(outside, root / folder, directory=True)

    with pytest.raises(cleanup.UnsafePath):
        cleanup.safe_path(root, GOOD)


def test_un_fichier_lien_symbolique_est_refuse(tmp_path: Path) -> None:
    root = tmp_path / "root"
    folder = root / GOOD.split("/")[0]
    folder.mkdir(parents=True)
    secret = tmp_path / "secret.pdf"
    secret.write_bytes(b"%PDF-")
    link(secret, root / GOOD, directory=False)

    with pytest.raises(cleanup.UnsafePath):
        cleanup.safe_path(root, GOOD)


# --- inspection (dry run) ------------------------------------------------------------------


def test_la_simulation_compte_sans_rien_modifier(conn, session, tmp_path: Path) -> None:
    me = person(conn, tmp_path, 3, withdrawn=True)
    me["paths"][0].unlink()  # crash after an earlier removal: the row remains
    (tmp_path / str(me["candidate"]) / f"{uuid.uuid4()}.pdf").write_bytes(b"%PDF-")  # an orphan
    before = sorted(p.name for p in tmp_path.rglob("*"))

    found = cleanup.inspect(session, tmp_path, me["candidate"])

    assert (found.withdrawn, len(found.present), found.missing, found.unsafe, len(found.extra)) == (
        True,
        2,
        1,
        0,
        1,
    )
    assert sorted(p.name for p in tmp_path.rglob("*")) == before


def test_une_ligne_au_chemin_dangereux_est_comptee_et_jamais_retiree(
    conn, session, tmp_path: Path
) -> None:
    me = person(conn, tmp_path, 1, withdrawn=True)
    me["paths"][0].unlink()  # the file of the row is replaced by the unsafe path below
    outside = tmp_path.parent / "elsewhere.pdf"
    outside.write_bytes(b"%PDF-")
    conn.execute(text("UPDATE equivalence_files SET storage_uri = '../elsewhere.pdf' WHERE request_id = :r"), {"r": me["request"]})  # fmt: skip
    recorder = Recorder()

    outcome = cleanup.purge(session, tmp_path, me["candidate"], remove=recorder)

    assert (outcome.skipped_unsafe, outcome.removed) == (1, 0) and recorder.calls == []
    assert outside.exists()


# --- purge: only withdrawn, only their files ---------------------------------------------------------


def test_un_candidat_actif_n_est_jamais_nettoye(conn, session, tmp_path: Path) -> None:
    me = person(conn, tmp_path, 2)
    recorder = Recorder()

    with pytest.raises(cleanup.NotWithdrawn):
        cleanup.purge(session, tmp_path, me["candidate"], remove=recorder)

    assert recorder.calls == [] and all(p.exists() for p in me["paths"])


def test_seuls_les_fichiers_du_candidat_retire_sont_vises(conn, session, tmp_path: Path) -> None:
    me = person(conn, tmp_path, 2, withdrawn=True)
    orphan = tmp_path / str(me["candidate"]) / f"{uuid.uuid4()}.pdf"
    orphan.write_bytes(b"%PDF-")
    other = person(conn, tmp_path, 2, withdrawn=True)  # withdrawn too, but not the one asked
    active = person(conn, tmp_path, 2)
    recorder = Recorder(really=True)

    outcome = cleanup.purge(session, tmp_path, me["candidate"], remove=recorder)

    assert outcome.removed == 3 and sorted(recorder.calls) == sorted([*me["paths"], orphan])
    assert all(p.exists() for p in [*other["paths"], *active["paths"]])
    assert (
        conn.execute(text("SELECT count(*) FROM equivalence_files")).scalar_one() == 6
    )  # rows untouched


def test_un_echec_de_suppression_est_compte_puis_repris(conn, session, tmp_path: Path) -> None:
    me = person(conn, tmp_path, 3, withdrawn=True)
    locked = me["paths"][1]

    first = cleanup.purge(
        session, tmp_path, me["candidate"], remove=Recorder(fail={locked}, really=True)
    )
    assert (first.removed, first.failed) == (2, 1) and locked.exists()

    retry = cleanup.purge(session, tmp_path, me["candidate"], remove=Recorder(really=True))
    assert (retry.removed, retry.failed, retry.already_gone) == (1, 0, 2)

    again = Recorder(really=True)
    last = cleanup.purge(session, tmp_path, me["candidate"], remove=again)
    assert (last.removed, last.already_gone) == (0, 3) and again.calls == []


def test_un_fichier_retire_entre_temps_par_un_autre_nettoyage_n_est_pas_une_erreur(
    conn, session, tmp_path: Path
) -> None:
    me = person(conn, tmp_path, 2, withdrawn=True)

    def other_run_was_faster(path: Path) -> None:
        path.unlink()
        raise FileNotFoundError(path)

    outcome = cleanup.purge(session, tmp_path, me["candidate"], remove=other_run_was_faster)

    assert (outcome.failed, outcome.already_gone) == (0, 2)


def test_le_nettoyage_ne_touche_pas_a_la_base(conn, session, tmp_path: Path) -> None:
    me = person(conn, tmp_path, 2, withdrawn=True)
    rows = "SELECT id, storage_uri, original_name, content_hash FROM equivalence_files ORDER BY id"
    before = conn.execute(text(rows)).all()

    cleanup.purge(session, tmp_path, me["candidate"], remove=Recorder(really=True))

    assert conn.execute(text(rows)).all() == before


# --- report and guarantees ----------------------------------------------------------------------------


def test_le_rapport_ne_liste_que_les_candidats_retires_et_des_nombres(
    conn, session, tmp_path: Path
) -> None:
    person(conn, tmp_path, 2)  # active: out of the report
    mine = person(conn, tmp_path, 2, withdrawn=True)

    report = cleanup.report(session, tmp_path)

    assert report == {"candidates": 1, "present": 2, "missing": 0, "unsafe": 0, "extra": 0}
    assert all(p.exists() for p in mine["paths"])
    assert all(isinstance(v, int) for v in report.values())  # counts only: no name, no path


def test_aucun_chemin_de_production_ne_supprime_un_fichier() -> None:
    """The module never removes anything by itself: only the caller's function does."""
    source = inspect.getsource(cleanup)
    assert not re.search(r"\.unlink\(|\bos\.remove|\brmtree|\bos\.unlink|\.rmdir\(", source)
    assert "remove" in inspect.signature(cleanup.purge).parameters
    assert inspect.signature(cleanup.purge).parameters["remove"].default is inspect.Parameter.empty


def test_apres_le_retrait_aucun_depot_ne_recree_de_fichier(conn, session, tmp_path: Path) -> None:
    from io import BytesIO

    from app.core.config import get_settings
    from app.core.errors import ConflictError
    from app.models import EquivalenceRequest
    from app.services import equivalences

    me = person(conn, tmp_path, 0, withdrawn=True)
    request = session.get_one(EquivalenceRequest, me["request"])
    settings = get_settings().model_copy(update={"equivalences_dir": tmp_path})

    with pytest.raises(ConflictError):
        equivalences.add_file(session, settings, request, upload=BytesIO(b"%PDF-1.4 x"), filename="a.pdf", kind="transcript")  # fmt: skip

    assert list(tmp_path.rglob("*.pdf")) == []
