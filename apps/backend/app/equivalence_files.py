"""E3-B4b — Simulation du nettoyage des PDF d'équivalence (commande de maintenance, lecture seule).

    uv run python -m app.equivalence_files

Compte, pour les candidats qui ont retiré leur consentement, les fichiers présents, déjà absents,
au chemin dangereux et orphelins. Ne supprime rien et n'a pas d'option pour le faire : la
conservation des pièces n'est pas décidée. N'affiche que des nombres.
"""

from app.core.config import get_settings
from app.services import equivalence_file_cleanup as cleanup


def main() -> None:
    from app.core.db import SessionLocal

    with SessionLocal() as session:
        counts = cleanup.report(session, get_settings().equivalences_dir)
    print("Simulation (rien n'est supprimé) : " + ", ".join(f"{k}={v}" for k, v in counts.items()))


if __name__ == "__main__":
    main()
