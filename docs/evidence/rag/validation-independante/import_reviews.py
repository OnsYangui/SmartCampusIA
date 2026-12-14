"""Import completed review files (exported by the HTML forms) into the master files, with an append-only journal.

    python import_reviews.py pages     <revue-pages-REPONSES.csv>
    python import_reviews.py paired    <revue-reponses-appariees-REPONSES.csv>
    python import_reviews.py representative <revue-echantillon-REPONSES.csv>
    python import_reviews.py students  <formulaire-etudiants-REPONSES.csv>
    python import_reviews.py reviewers <fiche-relecteur-REPONSES.csv> --role 1|2
    python import_reviews.py valide    <fichier id;valide_pour_jeu;arbitre_si_desaccord;remarques>
Options: --dry-run (validate only), --force (overwrite a non-empty value; the old value is kept in the journal).
Nothing is ever filled automatically: a row that is incomplete or invalid is refused and journalled.
"""
import csv
import hashlib
import sys
from datetime import datetime, timezone
from pathlib import Path

H = Path(__file__).resolve().parent
PAGES, STU, JOURNAL = H / "revue-pages-probables.csv", H / "modele-questions-etudiants.csv", H / "journal" / "decisions.csv"
PAIRED, PAGES_ATT = H / "appariee" / "avis-relecteurs.csv", H / "appariee" / "avis-pages-attendues.csv"
ATT = "attestation_auteur_na_vu_ni_mapping_ni_resolveur_ni_questions_existantes(oui/non)"
DEC = "DECISION (confirmer/rejeter/corriger)"
PCOLS = ["pair_id", "relecteur", "date", "exact_A", "citation_A", "repond_A", "exact_B", "citation_B", "repond_B", "preference", "commentaire"]
ACOLS = ["id", "role", "relecteur", "date", "verdict", "url_page_attendue", "extrait_exact", "commentaire"]
ROLE = sys.argv[sys.argv.index("--role") + 1] if "--role" in sys.argv else ""
args = [a for a in sys.argv[1:] if not a.startswith("--") and a != ROLE]
FORCE, DRY = "--force" in sys.argv, "--dry-run" in sys.argv
now = lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")  # noqa: E731


def rd(p: Path) -> tuple[list[str], list[dict]]:
    with p.open(encoding="utf-8-sig", newline="") as f:
        head = f.readline()
        f.seek(0)
        r = csv.DictReader(f, delimiter=";" if head.count(";") >= head.count(",") else ",")  # Excel may re-save with commas
        return r.fieldnames or [], list(r)


nm = lambda s: " ".join(s.casefold().split())  # noqa: E731  (reviewer identity: case and spacing do not make a new person)


def wr(p: Path, cols: list[str], rows: list[dict]) -> None:
    with p.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=cols, delimiter=";", restval="")
        w.writeheader()
        w.writerows(rows)


class Run:
    def __init__(self, kind: str, src: Path):
        self.kind, self.src, self.sha, self.log, self.n_ok, self.n_ko = kind, src.name, hashlib.sha256(src.read_bytes()).hexdigest(), [], 0, 0

    def note(self, key, who, field, old, new, action):
        self.log.append({"ts_utc": now(), "source_file": self.src, "source_sha256": self.sha, "kind": self.kind, "key": key, "relecteur": who,
                         "field": field, "old": old, "new": new, "action": action})

    def refuse(self, key, who, why):
        self.n_ko += 1
        print(f"  REFUSÉ {key} : {why}")
        self.note(key, who, "*", "", "", f"refuse: {why}")

    def flush(self):
        if DRY or not self.log:
            return
        new = not JOURNAL.exists()
        with JOURNAL.open("a", newline="", encoding="utf-8-sig" if new else "utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(self.log[0]), delimiter=";")
            if new:
                w.writeheader()
            w.writerows(self.log)


def setall(run: Run, row: dict, key: str, who: str, upd: dict[str, str]) -> bool:
    """All-or-nothing: if any field already holds a different value (and no --force), nothing is written for this row."""
    clash = [f for f, v in upd.items() if row.get(f, "").strip() and row[f].strip() != v and not FORCE]
    if clash:
        run.refuse(key, who, f"déjà renseigné et différent : {clash} ; --force pour remplacer (l'ancienne valeur reste au journal)")
        return False
    return all([put(run, row, key, who, f, v) for f in upd for v in [upd[f]]])


def put(run: Run, row: dict, key: str, who: str, field: str, val: str) -> bool:
    old = row.get(field, "").strip()
    if old and old != val and not FORCE:
        run.refuse(key, who, f"« {field} » déjà renseigné ({old!r}) ; --force pour remplacer")
        return False
    run.note(key, who, field, old, val, "applique" if not old else "remplace(force)" if old != val else "inchange")
    row[field] = val
    return True


def main() -> int:
    if len(args) != 2 or args[0] not in ("pages", "paired", "representative", "students", "reviewers", "valide"):
        print(__doc__)
        return 2
    kind, src = args[0], Path(args[1])
    run = Run(kind, src)
    _, rows = rd(src)
    if kind == "pages":
        cols, master = rd(PAGES)
        idx = {r["url_page"]: r for r in master}
        for r in rows:
            k, who = r.get("url_page", ""), r.get("relecteur", "").strip()
            m = idx.get(k)
            if not m or not who:
                run.refuse(k, who, "page inconnue ou relecteur vide"); continue
            if r.get("decision") not in ("confirmer", "rejeter", "corriger"):
                run.refuse(k, who, "décision absente ou invalide"); continue
            if r["decision"] == "corriger" and not r.get("noeud_ou_relation_corrige", "").strip():
                run.refuse(k, who, "« corriger » sans correction indiquée"); continue
            upd = {DEC: r["decision"], "valide_par (nom+role)": who, "date": r.get("date", "")}
            upd |= {f: r[f].strip() for f in ("noeud_ou_relation_corrige", "url_officielle_verifiee", "commentaire") if r.get(f, "").strip()}
            run.n_ok += setall(run, m, k, who, upd)
        if not DRY:
            wr(PAGES, cols, master)
    elif kind == "paired":
        key = {r["pair_id"] for r in rd(H / "appariee" / "CLE-INTERNE-ne-pas-distribuer.csv")[1]}
        cur = rd(PAIRED)[1] if PAIRED.exists() else []
        have = {(r["pair_id"], r["relecteur"]) for r in cur}
        for r in rows:
            k, who = r.get("pair_id", ""), r.get("relecteur", "").strip()
            need = ["exact_A", "citation_A", "repond_A", "exact_B", "citation_B", "repond_B", "preference"]
            if k not in key or not who:
                run.refuse(k, who, "paire inconnue ou relecteur vide")
            elif any(not r.get(f, "").strip() for f in need):
                run.refuse(k, who, "avis incomplet")
            elif any(r[f] not in ("oui", "partiel", "non") for f in ("exact_A", "exact_B")) or any(r[f] not in ("oui", "non") for f in ("citation_A", "citation_B")) or any(r[f] not in ("oui", "partiellement", "non") for f in ("repond_A", "repond_B")) or r["preference"] not in ("A", "B", "egal"):
                run.refuse(k, who, "valeur invalide")
            elif any(r[f] not in ("oui",) for f in ("exact_A", "exact_B", "citation_A", "citation_B", "repond_A", "repond_B")) and not r.get("commentaire", "").strip():
                run.refuse(k, who, "commentaire obligatoire si un « oui » manque")
            elif (k, who) in have and not FORCE:
                run.refuse(k, who, "avis déjà importé pour ce relecteur ; --force pour remplacer")
            else:
                oldrow = next((c for c in cur if (c["pair_id"], c["relecteur"]) == (k, who)), {})
                cur = [c for c in cur if (c["pair_id"], c["relecteur"]) != (k, who)] + [{f: r.get(f, "") for f in PCOLS}]
                for f in PCOLS[3:]:
                    run.note(k, who, f, oldrow.get(f, ""), r.get(f, ""), "remplace(force)" if oldrow else "applique")
                run.n_ok += 1
        if not DRY and run.n_ok:
            PAIRED.parent.mkdir(exist_ok=True)
            wr(PAIRED, PCOLS, sorted(cur, key=lambda c: (c["pair_id"], c["relecteur"])))
    elif kind == "representative":
        key = {r["rep_id"] for r in rd(H / "appariee" / "CLE-INTERNE-echantillon-representatif.csv")[1] if r["type"] == "identique"}
        P = H / "appariee" / "avis-echantillon.csv"
        RC = ["rep_id", "relecteur", "date", "exact", "citation", "repond", "commentaire"]
        cur = rd(P)[1] if P.exists() else []
        have = {(r["rep_id"], r["relecteur"]) for r in cur}
        for r in rows:
            k, who = r.get("rep_id", ""), r.get("relecteur", "").strip()
            if k not in key or not who:
                run.refuse(k, who, "question inconnue ou relecteur vide")
            elif r.get("exact") not in ("oui", "partiel", "non") or r.get("citation") not in ("oui", "non") or r.get("repond") not in ("oui", "partiellement", "non"):
                run.refuse(k, who, "avis incomplet ou invalide")
            elif (r["exact"] != "oui" or r["citation"] != "oui" or r["repond"] != "oui") and not r.get("commentaire", "").strip():
                run.refuse(k, who, "commentaire obligatoire si un « oui » manque")
            elif (k, who) in have and not FORCE:
                run.refuse(k, who, "avis déjà importé pour ce relecteur ; --force pour remplacer")
            else:
                oldrow = next((c for c in cur if (c["rep_id"], c["relecteur"]) == (k, who)), {})
                cur = [c for c in cur if (c["rep_id"], c["relecteur"]) != (k, who)] + [{f: r.get(f, "") for f in RC}]
                for f in RC[3:]:
                    run.note(k, who, f, oldrow.get(f, ""), r.get(f, ""), "remplace(force)" if oldrow else "applique")
                run.n_ok += 1
        if not DRY and run.n_ok:
            wr(P, RC, sorted(cur, key=lambda c: (c["rep_id"], c["relecteur"])))
    elif kind == "students":
        cols, master = rd(STU)
        idx = {r["id"]: r for r in master}
        for r in rows:
            k, who = r.get("id", ""), r.get("relecteur", "").strip()
            m = idx.get(k)
            if not m or not r.get("question", "").strip():
                run.refuse(k, who, "identifiant inconnu ou question vide"); continue
            if r.get("attestation", "") != "oui":
                run.refuse(k, who, "attestation non cochée : question non retenue"); continue
            upd = {"question": r["question"].strip(), "auteur_etudiant_anonyme": who, ATT: "oui"}
            for src_f, dst in (("question_precedente", "question_precedente_si_suivi"), ("etablissement_nomme", "etablissement_nomme")):
                if r.get(src_f, "").strip() and r[src_f] != "aucun":
                    upd[dst] = r[src_f].strip()
            run.n_ok += setall(run, m, k, who, upd)
        if not DRY:
            wr(STU, cols, master)
    elif kind == "reviewers":
        if ROLE not in ("1", "2"):
            print("--role 1|2 obligatoire")
            return 2
        cols, master = rd(STU)
        idx = {r["id"]: r for r in master}
        cur = rd(PAGES_ATT)[1] if PAGES_ATT.exists() else []
        have = {(r["id"], r["role"]) for r in cur}
        other = {r["id"]: r["relecteur"] for r in cur if r["role"] != ROLE}
        for r in rows:
            k, who = r.get("id", ""), r.get("relecteur", "").strip()
            m = idx.get(k)
            if not m or not m["question"].strip() or not who:
                run.refuse(k, who, "question inconnue/non écrite ou relecteur vide")
            elif r.get("verdict") not in ("trouve", "absent_du_site", "autre_etablissement", "question_ambigue"):
                run.refuse(k, who, "résultat absent ou invalide")
            elif r["verdict"] == "trouve" and not (r.get("url_page_attendue", "").strip() and r.get("extrait_exact", "").strip()):
                run.refuse(k, who, "« trouve » sans URL ou sans extrait")
            elif nm(other.get(k, "")) == nm(who):
                run.refuse(k, who, "le relecteur 1 et le relecteur 2 doivent être deux personnes différentes")
            elif nm(m["auteur_etudiant_anonyme"]) == nm(who):
                run.refuse(k, who, "l'auteur de la question ne peut pas en être le relecteur")
            elif (k, ROLE) in have and not FORCE:
                run.refuse(k, who, "déjà importé pour ce rôle ; --force pour remplacer")
            else:
                cur = [c for c in cur if (c["id"], c["role"]) != (k, ROLE)] + [{"role": ROLE, **{f: r.get(f, "") for f in ACOLS if f != "role"}}]
                suf = "relecteur1_url_page_attendue" if ROLE == "1" else "relecteur2_url_page_attendue_en_aveugle"
                m[suf] = r.get("url_page_attendue", "")
                if ROLE == "1":
                    m["relecteur1_extrait_exact_du_site"] = r.get("extrait_exact", "")
                for f in ("verdict", "url_page_attendue", "extrait_exact"):
                    run.note(k, who, f"role{ROLE}.{f}", "", r.get(f, ""), "applique")
                run.n_ok += 1
        if not DRY and run.n_ok:
            wr(PAGES_ATT, ACOLS, sorted(cur, key=lambda c: (c["id"], c["role"])))
            wr(STU, cols, master)
    else:  # valide
        cols, master = rd(STU)
        idx = {r["id"]: r for r in master}
        for r in rows:
            k, who = r.get("id", ""), r.get("arbitre_si_desaccord", "").strip()
            m = idx.get(k)
            if not m or r.get("valide_pour_jeu") not in ("oui", "non") or not who:
                run.refuse(k, who, "id inconnu, valeur ≠ oui/non, ou arbitre vide"); continue
            upd = {"valide_pour_jeu(oui/non)": r["valide_pour_jeu"], "arbitre_si_desaccord": who}
            if r.get("remarques", "").strip():
                upd["remarques"] = r["remarques"].strip()
            if nm(who) in (nm(m["auteur_etudiant_anonyme"]), *(nm(a) for a in [x["relecteur"] for x in (rd(PAGES_ATT)[1] if PAGES_ATT.exists() else []) if x["id"] == k])):
                run.refuse(k, who, "l'arbitre ne peut être ni l'auteur ni l'un des deux relecteurs"); continue
            run.n_ok += setall(run, m, k, who, upd)
        if not DRY:
            wr(STU, cols, master)
    run.flush()
    print(f"{'(simulation) ' if DRY else ''}{kind} : {run.n_ok} ligne(s) importée(s), {run.n_ko} refusée(s). Journal : {JOURNAL.relative_to(H)}")
    return 1 if run.n_ko else 0


if __name__ == "__main__":
    sys.exit(main())
