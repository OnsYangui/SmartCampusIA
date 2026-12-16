"""E3-B4b — Préparation du nettoyage des PDF d'équivalence après un retrait de consentement.

NON DESTRUCTIF : ce module inspecte (simulation) et prépare ; il ne supprime jamais rien de
lui-même. Un fichier n'est retiré que par la fonction `remove` que l'appelant fournit, et aucun
appelant de production n'en fournit : le sort des pièces (conservation pour un recours, durée,
suppression) n'est pas décidé, et SA-11 / SA-13 / SA-14 ne couvrent pas les équivalences (voir le
document E3).

Sûreté prévue pour le jour où la décision sera prise :
- seuls les chemins de la forme `<uuid candidat>/<uuid>.pdf` sont acceptés (ni `..`, ni chemin
  absolu, ni antislash, ni lecteur), sans lien symbolique ni jonction sur le trajet ;
- le chemin résolu doit rester dans le dossier de stockage ;
- seuls les candidats au consentement retiré sont concernés : les écritures sur leurs dossiers sont
  déjà refusées (E3-B4a), aucune opération en cours ne peut recréer un fichier ;
- reprise après incident : l'état est relu à chaque passage (le fichier, pas la ligne, fait foi),
  un fichier déjà absent n'est pas une erreur, un échec est compté puis repris au passage suivant ;
- la base n'est jamais modifiée (lignes et empreintes restent) ;
- ni nom ni chemin dans les journaux ni dans les rapports : des nombres seulement.
"""

import logging
import os
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from app.models import Consent, EquivalenceFile, EquivalenceRequest

logger = logging.getLogger(__name__)


class UnsafePath(ValueError):
    """Le chemin n'a pas la forme attendue ou sort du dossier de stockage."""


class NotWithdrawn(Exception):
    """Le consentement du candidat n'est pas retiré : rien ne doit être nettoyé."""


def _uuid(text: str) -> bool:
    try:
        return str(uuid.UUID(text)) == text
    except ValueError:
        return False


def _is_link(path: Path) -> bool:
    return os.path.islink(path) or path.is_junction()


def safe_path(root: Path, relative: str) -> Path:
    """The file `<candidate uuid>/<uuid>.pdf` under `root`, or UnsafePath."""
    parts = relative.split("/")
    if len(parts) != 2 or not _uuid(parts[0]) or not parts[1].endswith(".pdf"):
        raise UnsafePath("forme de chemin inattendue")
    if not _uuid(parts[1][: -len(".pdf")]):
        raise UnsafePath("forme de chemin inattendue")
    path = root / parts[0] / parts[1]
    for part in (root / parts[0], path):  # no link (symbolic or junction) on the way
        if part.exists() and _is_link(part):
            raise UnsafePath("lien symbolique")
    if path.exists() and not path.resolve().is_relative_to(root.resolve()):
        raise UnsafePath("hors du dossier de stockage")
    return path


@dataclass
class Inspection:
    withdrawn: bool
    present: list[Path] = field(default_factory=list)  # referenced by a row, on disk, safe
    missing: int = 0  # referenced by a row, already gone
    unsafe: int = 0  # unsafe path, link or unexpected entry: never removed
    extra: list[Path] = field(default_factory=list)  # in the candidate's folder, no row (orphan)


@dataclass
class Outcome:
    removed: int = 0
    already_gone: int = 0
    failed: int = 0
    skipped_unsafe: int = 0


def _withdrawn(session: Session, candidate_id: uuid.UUID) -> bool:
    return bool(
        session.scalar(
            select(
                exists().where(
                    Consent.candidate_id == candidate_id, Consent.withdrawn_at.is_not(None)
                )
            )
        )
    )


def inspect(session: Session, root: Path, candidate_id: uuid.UUID) -> Inspection:
    """What is stored for the candidate; changes nothing (database or disk)."""
    found = Inspection(withdrawn=_withdrawn(session, candidate_id))
    uris = set(
        session.scalars(
            select(EquivalenceFile.storage_uri)
            .join(EquivalenceRequest, EquivalenceRequest.id == EquivalenceFile.request_id)
            .where(EquivalenceRequest.candidate_id == candidate_id)
        )
    )
    referenced: set[Path] = set()
    for uri in sorted(uris):
        try:
            path = safe_path(root, uri)
        except UnsafePath:
            found.unsafe += 1
            continue
        referenced.add(path)
        if path.is_file():
            found.present.append(path)
        else:
            found.missing += 1
    folder = root / str(candidate_id)
    if folder.exists() and _is_link(folder):
        found.unsafe += 1
    elif folder.is_dir():
        for entry in sorted(folder.iterdir()):
            if entry in referenced:
                continue
            try:
                path = safe_path(root, f"{candidate_id}/{entry.name}")
            except UnsafePath:
                found.unsafe += 1
                continue
            if path.is_file():
                found.extra.append(path)
            else:
                found.unsafe += 1
    return found


def purge(
    session: Session,
    root: Path,
    candidate_id: uuid.UUID,
    *,
    remove: Callable[[Path], None],
) -> Outcome:
    """Asks `remove` to remove each safe file of a withdrawn candidate; idempotent, retryable.

    `remove` has no default on purpose: this module never deletes by itself. A refusal of the
    function (OSError) is counted and retried by the next pass; a missing file is not an error.
    """
    found = inspect(session, root, candidate_id)
    if not found.withdrawn:
        raise NotWithdrawn
    outcome = Outcome(already_gone=found.missing, skipped_unsafe=found.unsafe)
    for path in [*found.present, *found.extra]:
        try:
            remove(path)
        except FileNotFoundError:
            outcome.already_gone += 1
        except OSError:
            outcome.failed += 1  # no path in the log
        else:
            outcome.removed += 1
    logger.info(
        "Equivalence files cleanup: removed=%d gone=%d failed=%d unsafe=%d",
        outcome.removed,
        outcome.already_gone,
        outcome.failed,
        outcome.skipped_unsafe,
    )
    return outcome


def report(session: Session, root: Path) -> dict[str, int]:
    """Numbers for the candidates who withdrew and still have equivalence files (dry run)."""
    withdrawn = select(Consent.candidate_id).where(Consent.withdrawn_at.is_not(None))
    with_files = (
        select(EquivalenceRequest.candidate_id)
        .join(EquivalenceFile, EquivalenceFile.request_id == EquivalenceRequest.id)
        .where(EquivalenceRequest.candidate_id.in_(withdrawn))
        .distinct()
    )
    total = {"candidates": 0, "present": 0, "missing": 0, "unsafe": 0, "extra": 0}
    for candidate_id in session.scalars(with_files):
        found = inspect(session, root, candidate_id)
        total["candidates"] += 1
        total["present"] += len(found.present)
        total["missing"] += found.missing
        total["unsafe"] += found.unsafe
        total["extra"] += len(found.extra)
    return total
