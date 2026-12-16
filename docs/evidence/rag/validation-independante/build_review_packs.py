"""Build the human-review packs from EXISTING frozen results. No benchmark, no model call, no DB write, no Git.

    python build_review_packs.py          # first run: originals copied, packs built (masters never overwritten)
    python build_review_packs.py --html   # rebuild only the HTML forms (e.g. after students' questions are imported)
Responses shown to reviewers are copied unchanged from ../comparison/results/{B0-r1,HSA-probable-v2}.json.
Newly generated material = only the A/B randomisation (seed 42), the neutral ids P01.. and the HTML forms.
"""
import csv
import hashlib
import html
import json
import random
import shutil
import sys
from pathlib import Path

H = Path(__file__).resolve().parent
CMP = H.parent / "comparison"
D, APP, ORIG = H / "distribution", H / "appariee", H / "originaux"
rd = lambda p: list(csv.DictReader(p.open(encoding="utf-8-sig"), delimiter=";"))  # noqa: E731


def wr(p: Path, rows: list[dict], cols: list[str]) -> None:
    with p.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=cols, delimiter=";", restval="")
        w.writeheader()
        w.writerows(rows)


def url(slug: str) -> str:
    return "https://" + slug.replace("__", "/") + "/"


def link(u: str) -> str:
    return f'<a href="{html.escape(u)}" target="_blank" rel="noopener">{html.escape(u)}</a>'


STYLE = """<style>body{font:15px/1.5 system-ui,sans-serif;max-width:900px;margin:1em auto;padding:0 1em;color:#222}
.card{border:1px solid #bbb;border-radius:8px;padding:12px;margin:14px 0}.card h3{margin:.2em 0}
.ans{white-space:pre-wrap;background:#f6f6f6;padding:8px;border-radius:6px}.cols{display:grid;grid-template-columns:1fr 1fr;gap:10px}
label{display:block;margin:6px 0 2px;font-weight:600}input,select,textarea{width:100%;font:inherit;padding:4px;box-sizing:border-box}
button{font:inherit;padding:8px 16px;margin:8px 4px 8px 0}.top{position:sticky;top:0;background:#fff;padding:6px 0;border-bottom:1px solid #ddd}
.warn{background:#fff4d6;padding:8px;border-radius:6px}@media(max-width:700px){.cols{grid-template-columns:1fr}}</style>"""
JS = """<script>
const F=__FIELDS__,K='__KEY__',SK='sc-__TITLE__';
const cards=[...document.querySelectorAll('.card')];
function get(c,n){const e=c.querySelector('[data-f="'+n+'"]');return e?(e.type==='checkbox'?(e.checked?'oui':''):e.value):''}
function save(){const o={who:document.getElementById('who').value};cards.forEach(c=>{F.forEach(f=>{o[c.id+'|'+f[0]]=get(c,f[0])})});localStorage.setItem(SK,JSON.stringify(o))}
function load(){const o=JSON.parse(localStorage.getItem(SK)||'{}');document.getElementById('who').value=o.who||'';
cards.forEach(c=>F.forEach(f=>{const e=c.querySelector('[data-f="'+f[0]+'"]'),v=o[c.id+'|'+f[0]];if(e&&v){if(e.type==='checkbox')e.checked=true;else e.value=v}}))}
document.addEventListener('input',save);load();
function q(v){return '"'+String(v).replace(/"/g,'""')+'"'}
function exp(){const who=document.getElementById('who').value.trim();if(!who){alert('Renseigne ton nom (ou code) en haut de page.');return}
const d=new Date().toISOString().slice(0,10),h=[K,'relecteur','date',...F.map(f=>f[0])],rows=[h.map(q).join(';')];
cards.forEach(c=>{const v=F.map(f=>get(c,f[0]));if(v.some(x=>x!==''))rows.push([c.id,who,d,...v].map(q).join(';'))});
const b=new Blob(['\\ufeff'+rows.join('\\r\\n')],{type:'text/csv;charset=utf-8'}),a=document.createElement('a');
a.href=URL.createObjectURL(b);a.download='__OUT__';a.click();alert((rows.length-1)+' ligne(s) exportée(s). Envoie le fichier téléchargé.')}
</script>"""


def field_html(f) -> str:
    name, label, kind, opts = f
    if kind == "select":
        o = "".join(f"<option>{html.escape(x)}</option>" for x in [""] + opts)
        return f'<label>{html.escape(label)}</label><select data-f="{name}">{o}</select>'
    if kind == "check":
        return f'<label><input type="checkbox" data-f="{name}" style="width:auto"> {html.escape(label)}</label>'
    tag = "textarea rows=3" if kind == "textarea" else 'input type="text"'
    return f'<label>{html.escape(label)}</label><{tag} data-f="{name}" dir="auto"></{"textarea" if kind == "textarea" else "input"}>'.replace("></input>", ">")


def page(out: str, title: str, intro: str, key: str, cards: list[tuple[str, str]], fields: list, who_label="Ton nom ou code") -> None:
    body = "".join(f'<div class="card" id="{html.escape(k)}">{b}{"".join(field_html(f) for f in fields)}</div>' for k, b in cards)
    js = JS.replace("__FIELDS__", json.dumps(fields)).replace("__KEY__", key).replace("__TITLE__", out).replace("__OUT__", out.replace(".html", "-REPONSES.csv"))
    (D / out).write_text(
        f'<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<title>{html.escape(title)}</title>{STYLE}</head><body><div class="top"><h1>{html.escape(title)}</h1>'
        f'<label>{who_label}</label><input id="who"><button onclick="exp()">Exporter mes réponses (CSV)</button></div>{intro}{body}'
        f'<button onclick="exp()">Exporter mes réponses (CSV)</button>{js}</body></html>', encoding="utf-8")


def sheets_pages() -> None:
    nodes = {r["noeud"]: r for r in rd(H.parent / "mapping" / "mapping-nodes.csv")}
    cards = []
    for i, r in enumerate(rd(H / "revue-pages-probables.csv"), 1):
        n = nodes.get(r["noeud_propose"], {})
        par = nodes.get(r["parent_propose"], {}).get("nom", r["parent_propose"])
        prog = f'{n["nom"]} (niveau : {n["niveau"]})' if n else "<i>aucun programme proposé</i>"
        rel = (f'doublon / version de {link(r["page_doublon_propose"])}' if r["page_doublon_propose"]
               else f'rattaché à « {html.escape(par)} »' if par else "programme autonome" if n else "—")
        src = " ".join(link(s.strip()) for s in r["sources_officielles_a_consulter"].split(";"))
        body = (f'<h3>{i}/16 · {html.escape(r["etablissement"])} · {html.escape(r["statut_actuel"])}</h3><p><b>Page à vérifier :</b> {link(r["url_page"])}<br>'
                f'<b>Titre :</b> {html.escape(r["titre_page"])}</p><p><b>Programme proposé :</b> {prog}<br><b>Relation proposée :</b> {rel}</p>'
                f'<p><b>Preuve actuelle :</b> {html.escape(r["preuve_actuelle"])}</p>'
                + (f'<p class="warn"><b>Ambiguïté non résolue :</b> {html.escape(r["ambiguite_non_resolue"])}</p>' if r["ambiguite_non_resolue"] else "")
                + f'<p><b>Sources officielles :</b> {src}</p>')
        cards.append((r["url_page"], body))
    page("revue-pages.html", "Validation de 16 pages (rattachement aux programmes)",
         "<p>Pour chaque carte : ouvre la page et les sources officielles, puis choisis <b>confirmer</b> (le programme et la relation proposés sont corrects), "
         "<b>rejeter</b> (faux) ou <b>corriger</b> (indique la bonne relation). En cas de doute, écris-le en commentaire : ne devine pas.</p>", "url_page", cards,
         [("decision", "Décision", "select", ["confirmer", "rejeter", "corriger"]), ("noeud_ou_relation_corrige", "Si « corriger » : programme / relation correcte", "text", []),
          ("url_officielle_verifiee", "URL officielle qui prouve ta décision", "text", []), ("commentaire", "Commentaire", "textarea", [])],
         "Ton nom et rôle (ex. : Prénom Nom, responsable pédagogique)")


def build_pairs() -> None:
    f = APP / "CLE-INTERNE-ne-pas-distribuer.csv"
    if f.exists():
        return
    L = lambda a: {r["id"]: r for r in json.loads((CMP / "results" / f"{a}.json").read_text("utf-8"))["rows"]}  # noqa: E731
    B, X = L("B0-r1"), L("HSA-probable-v2")
    ok = [q for q in B if B[q]["expect"] == "answer" and (B[q]["status"] == "answered" or X[q]["status"] == "answered")]
    diff = [q for q in ok if B[q]["answer"].strip() != X[q]["answer"].strip()]
    same = [q for q in ok if q not in diff]
    rnd = random.Random(42)
    ctrl = rnd.sample(same, 6)
    sel = [(q, "difference") for q in diff] + [(q, "controle_identique") for q in ctrl]
    rnd.shuffle(sel)
    rows = []
    for i, (q, kind) in enumerate(sel, 1):
        a_is_b0 = rnd.random() < 0.5
        A, Bx = (B[q], X[q]) if a_is_b0 else (X[q], B[q])
        rows.append({"pair_id": f"P{i:02d}", "question_id": q, "type": kind, "langue": B[q]["lang"], "question": B[q]["q"],
                     "historique": " | ".join(str(t.get("content", t)) if isinstance(t, dict) else str(t) for t in B[q]["history"]),
                     "bras_A": "B0" if a_is_b0 else "H+S v2", "bras_B": "H+S v2" if a_is_b0 else "B0",
                     "reponse_A": A["answer"], "citations_A": " ".join(A["cited"]), "reponse_B": Bx["answer"], "citations_B": " ".join(Bx["cited"]),
                     "source": "réponses existantes, copiées sans modification (results/B0-r1.json, results/HSA-probable-v2.json)"})
    wr(f, rows, list(rows[0]))
    print(f"paires : {len(diff)} différentes + {len(ctrl)} contrôles identiques = {len(rows)}")


def build_repr() -> None:
    """Representative sample: simple random draw (seed 43) of 40 answerable questions among ALL those answered, not only the differing ones."""
    f = APP / "CLE-INTERNE-echantillon-representatif.csv"
    if f.exists():
        return
    L = lambda a: {r["id"]: r for r in json.loads((CMP / "results" / f"{a}.json").read_text("utf-8"))["rows"]}  # noqa: E731
    B, X = L("B0-r1"), L("HSA-probable-v2")
    pop = sorted(q for q in B if B[q]["expect"] == "answer" and (B[q]["status"] == "answered" or X[q]["status"] == "answered"))
    pair = {r["question_id"]: r["pair_id"] for r in rd(APP / "CLE-INTERNE-ne-pas-distribuer.csv")}
    rows = []
    for i, q in enumerate(sorted(random.Random(43).sample(pop, 40)), 1):
        same = B[q]["answer"].strip() == X[q]["answer"].strip()
        rows.append({"rep_id": f"R{i:02d}", "question_id": q, "type": "identique" if same else "difference", "ref_pair_id": "" if same else pair[q],
                     "langue": B[q]["lang"], "question": B[q]["q"], "historique": " | ".join(str(t.get("content", t)) if isinstance(t, dict) else str(t) for t in B[q]["history"]),
                     "reponse": B[q]["answer"] if same else "", "citations": " ".join(B[q]["cited"]) if same else "",
                     "population": len(pop), "population_difference": sum(B[x]["answer"].strip() != X[x]["answer"].strip() for x in pop)})
    wr(f, rows, list(rows[0]))
    print(f"échantillon représentatif : {len(rows)} sur {len(pop)} ; identiques à relire {sum(r['type'] == 'identique' for r in rows)}, différentes (déjà dans les paires) {sum(r['type'] == 'difference' for r in rows)}")


def sheets_repr() -> None:
    cards = []
    for r in rd(APP / "CLE-INTERNE-echantillon-representatif.csv"):
        if r["type"] != "identique":
            continue
        cl = " ".join(link(url(s)) for s in r["citations"].split()) or "<i>aucune</i>"
        hist = f'<p><i>Contexte (messages précédents) : {html.escape(r["historique"])}</i></p>' if r["historique"] else ""
        cards.append((r["rep_id"], f'<h3>{r["rep_id"]} · {r["langue"]}</h3>{hist}<p dir="auto"><b>Question :</b> {html.escape(r["question"])}</p>'
                      f'<div class="ans" dir="auto">{html.escape(r["reponse"])}</div><p>Pages citées : {cl}</p>'))
    page("revue-echantillon.html", "Relecture factuelle d'une réponse",
         "<p>Ouvre les <b>pages citées</b> (site officiel) et vérifie chaque fait de la réponse. <b>Exacte</b> : <i>oui</i> = tous les faits sont confirmés par la page ; <i>partiel</i> = exacts mais incomplets ou un détail non confirmé ; "
         "<i>non</i> = au moins un fait faux, inventé, ou attribué au mauvais établissement/niveau. Ne présume pas qu'une réponse est correcte : vérifie-la. <b>Citation</b> : la page citée contient-elle l'information ? <b>Répond à la question</b> : indépendamment de l'exactitude, la réponse traite-t-elle ce qui est demandé (bon programme, bon établissement, en tenant compte du contexte des messages précédents) ?</p>", "rep_id", cards,
         [("exact", "Réponse exacte ?", "select", ["oui", "partiel", "non"]), ("citation", "Citation correcte ?", "select", ["oui", "non"]),
          ("repond", "Répond à la question posée ?", "select", ["oui", "partiellement", "non"]),
          ("commentaire", "Commentaire (obligatoire si un « oui » manque)", "textarea", [])])


def sheets_pairs() -> None:
    cards = []
    for r in rd(APP / "CLE-INTERNE-ne-pas-distribuer.csv"):
        def blk(t, a, c):
            cl = " ".join(link(url(s)) for s in c.split()) or "<i>aucune</i>"
            return f'<div><b>Réponse {t}</b><div class="ans" dir="auto">{html.escape(a)}</div><p>Pages citées : {cl}</p></div>'
        hist = f'<p><i>Contexte (messages précédents) : {html.escape(r["historique"])}</i></p>' if r["historique"] else ""
        cards.append((r["pair_id"], f'<h3>{r["pair_id"]} · {r["langue"]}</h3>{hist}<p dir="auto"><b>Question :</b> {html.escape(r["question"])}</p>'
                      f'<div class="cols">{blk("A", r["reponse_A"], r["citations_A"])}{blk("B", r["reponse_B"], r["citations_B"])}</div>'))
    sel = ["oui", "partiel", "non"]
    page("revue-reponses-appariees.html", "Relecture à l'aveugle : réponses A et B",
         "<p>Deux systèmes ont répondu à la même question ; l'ordre A/B est aléatoire et tu ne sais pas lequel est lequel. Ouvre les <b>pages citées</b> (site officiel) et vérifie chaque fait. "
         "<b>Exacte</b> : <i>oui</i> = tous les faits sont confirmés par la page ; <i>partiel</i> = exacts mais incomplets ou un détail non confirmé ; <i>non</i> = au moins un fait faux, inventé, ou attribué au mauvais établissement/niveau. "
         "<b>Citation</b> : la page citée contient-elle bien l'information ? <b>Répond à la question</b> : indépendamment de l'exactitude, la réponse traite-t-elle bien ce qui est demandé (bon programme, bon établissement, en tenant compte du contexte des messages précédents) ? Une réponse qui refuse de répondre est <i>non</i> si le site contient la réponse.</p>", "pair_id", cards,
         [("exact_A", "A : réponse exacte ?", "select", sel), ("citation_A", "A : citation correcte ?", "select", ["oui", "non"]),
          ("repond_A", "A : répond-elle à la question posée ?", "select", ["oui", "partiellement", "non"]),
          ("exact_B", "B : réponse exacte ?", "select", sel), ("citation_B", "B : citation correcte ?", "select", ["oui", "non"]),
          ("repond_B", "B : répond-elle à la question posée ?", "select", ["oui", "partiellement", "non"]),
          ("preference", "Laquelle est la meilleure ?", "select", ["A", "B", "egal"]), ("commentaire", "Commentaire (obligatoire si partiel ou non)", "textarea", [])])


CONS = {"answerable": "Écris une question qu'un étudiant pourrait vraiment poser et dont la réponse se trouve, selon toi, sur le site de l'IIT ou de l'ISB.",
        "unanswerable": "Écris une question réaliste sur l'IIT ou l'ISB dont la réponse ne se trouve PAS, selon toi, sur leur site.",
        "wrong_institution": "Écris une question sur une formation en citant l'établissement qui, à ta connaissance, ne la propose pas (c'est l'autre qui la propose)."}
LANG = {"FR": "en français", "EN": "en anglais", "AR": "en arabe", "DERJA": "en dialecte tunisien, écrit comme tu l'écris sur ton téléphone",
        "ARABIZI": "en arabizi (lettres latines et chiffres, ex. 9, 3, 7)"}


def sheets_students() -> None:
    m = rd(H / "modele-questions-etudiants.csv")
    rows = [{"id": r["id"], "langue": r["langue"], "consigne": f'{CONS[r["categorie"]]} Écris-la {LANG[r["langue"]]}.', "question": "", "question_precedente": "",
             "etablissement_nomme": "", "attestation": ""} for r in m]
    wr(D / "formulaire-etudiants.csv", rows, list(rows[0]))
    cards = [(r["id"], f'<h3>{r["id"]} · {r["langue"]}</h3><p>{html.escape(r["consigne"])}</p>') for r in rows]
    page("formulaire-etudiants.html", "Écris des questions pour tester l'assistant IIT / ISB",
         "<p>Écris <b>ta</b> question, comme tu la poserais vraiment. Pas d'IA, pas de copie, ne cherche pas la réponse avant d'écrire. Tu peux laisser des cases vides. "
         "Pour une question de suivi, remplis « question précédente ». Coche l'attestation pour chaque question que tu as écrite.</p>", "id", cards,
         [("question", "Ta question", "textarea", []), ("question_precedente", "Question précédente (si suivi)", "text", []),
          ("etablissement_nomme", "Établissement cité (IIT / ISB / aucun)", "select", ["IIT", "ISB", "aucun"]),
          ("attestation", "Je l'ai écrite moi-même, sans IA et sans avoir vu de questions d'évaluation", "check", [])], "Ton code anonyme (donné par l'organisateur)")


def sheets_reviewers() -> None:
    m = [r for r in rd(H / "modele-questions-etudiants.csv") if r["question"].strip() and r["attestation_auteur_na_vu_ni_mapping_ni_resolveur_ni_questions_existantes(oui/non)"].strip().lower() == "oui"]
    if not m:
        return
    cards = [(r["id"], f'<h3>{r["id"]} · {r["langue"]}</h3><p dir="auto"><b>Question :</b> {html.escape(r["question"])}</p>'
              + (f'<p><i>Question précédente : {html.escape(r["question_precedente_si_suivi"])}</i></p>' if r["question_precedente_si_suivi"] else "")
              + (f'<p>Établissement cité : <b>{html.escape(r["etablissement_nomme"])}</b></p>' if r["etablissement_nomme"] else "")) for r in m]
    page("fiche-relecteur.html", "Pages attendues : cherche sur le site officiel",
         "<p>Cherche la réponse <b>sur le site officiel en ligne</b> (pas dans l'outil). Indique l'URL de la page et l'extrait exact. Si tu ne trouves pas la réponse : « absent du site » (note où tu as cherché). "
         "Si l'établissement cité ne propose pas le programme mais l'autre oui : « autre établissement ». Travaille seul·e : n'échange pas avec l'autre relecteur.</p>", "id", cards,
         [("verdict", "Résultat", "select", ["trouve", "absent_du_site", "autre_etablissement", "question_ambigue"]), ("url_page_attendue", "URL de la page qui répond", "text", []),
          ("extrait_exact", "Extrait exact du site", "textarea", []), ("commentaire", "Où as-tu cherché ? remarques", "textarea", [])])


if __name__ == "__main__":
    D.mkdir(exist_ok=True), APP.mkdir(exist_ok=True), ORIG.mkdir(exist_ok=True), (H / "journal").mkdir(exist_ok=True)
    if "--html" not in sys.argv:
        for n in ("revue-pages-probables.csv", "modele-questions-etudiants.csv"):
            if not (ORIG / n).exists():
                shutil.copy(H / n, ORIG / n)
        (ORIG / "ORIGINAUX.sha256").write_text("".join(f"{hashlib.sha256((ORIG / n).read_bytes()).hexdigest()}  {n}\n" for n in ("revue-pages-probables.csv", "modele-questions-etudiants.csv")), encoding="utf-8")
        build_pairs()
        build_repr()
    sheets_pages(), sheets_pairs(), sheets_repr(), sheets_students(), sheets_reviewers()
    print("fiches :", sorted(p.name for p in D.iterdir()))
