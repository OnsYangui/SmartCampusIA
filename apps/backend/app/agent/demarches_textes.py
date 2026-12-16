"""SA-76 — Les phrases de l'agent pendant une démarche (préinscription, rendez-vous).

Écrites par le Backend, en français, anglais et arabe, comme `reponses.py` : le modèle ne
rédige jamais une question du formulaire ni un récapitulatif.
"""

from typing import Any

from app.agent.rendezvous import local

QUESTIONS = {
    "fr": {
        "program_id": "Pour quelle formation voulez-vous vous préinscrire ?",
        "first_name": "Quel est votre prénom ?",
        "last_name": "Quel est votre nom de famille ?",
        "birth_date": "Quelle est votre date de naissance (par exemple 14/05/2007) ?",
        "phone": "Quel est votre numéro de téléphone ?",
        "city": "Dans quelle ville habitez-vous ?",
        "bac_section": "Quelle est la section de votre baccalauréat (mathématiques, "
        "sciences expérimentales, informatique…) ?",
        "bac_average": "Quelle est votre moyenne au baccalauréat (sur 20) ?",
        "bac_year": "En quelle année avez-vous obtenu (ou obtiendrez-vous) le baccalauréat ?",
    },
    "en": {
        "program_id": "Which programme do you want to pre-register for?",
        "first_name": "What is your first name?",
        "last_name": "What is your last name?",
        "birth_date": "What is your date of birth (for example 14/05/2007)?",
        "phone": "What is your phone number?",
        "city": "Which city do you live in?",
        "bac_section": "Which baccalaureate section do you hold (mathematics, experimental "
        "sciences, computer science…)?",
        "bac_average": "What is your baccalaureate average (out of 20)?",
        "bac_year": "In which year did you (or will you) obtain the baccalaureate?",
    },
    "ar": {
        "program_id": "في أي تكوين تريد التسجيل المسبق؟",
        "first_name": "ما هو اسمك؟",
        "last_name": "ما هو لقبك؟",
        "birth_date": "ما هو تاريخ ولادتك (مثلا 14/05/2007)؟",
        "phone": "ما هو رقم هاتفك؟",
        "city": "في أي مدينة تسكن؟",
        "bac_section": "ما هي شعبة الباكالوريا (رياضيات، علوم تجريبية، إعلامية...)؟",
        "bac_average": "ما هو معدلك في الباكالوريا (على 20)؟",
        "bac_year": "في أي سنة تحصلت (أو ستتحصل) على الباكالوريا؟",
    },
}
TEXTES = {
    "fr": {
        "etape": "Préinscription, étape {n} sur {total}.",
        "invalide": "Je n'ai pas compris cette réponse.",
        "creneaux": "Voici les créneaux d'entretien libres pour « {formation} » :",
        "choisir": "Répondez par le numéro du créneau (par exemple « 2 ») ou par son jour et "
        "son heure.",
        "rappel": "Reprenons votre démarche :",
        "deja_preinscrit": "Votre préinscription est déjà envoyée (« {formation} »). Suivez-la "
        "depuis votre espace candidat.",
        "campagne_fermee": "La préinscription n'est pas ouverte pour « {formation} » "
        "({etablissement}) pour le moment : aucune campagne d'admission n'est en cours. "
        "Revenez plus tard ou contactez l'établissement.",
        "rdv_ferme": "Les rendez-vous d'entretien s'ouvrent une fois votre orientation validée "
        "par l'établissement.",
        "aucun_creneau": "Aucun créneau d'entretien n'est libre pour le moment. Revenez un peu "
        "plus tard.",
        "deja_reserve": "Vous avez déjà un rendez-vous d'entretien le {date} à {heure} ({lieu}).",
        "abandon": "D'accord, j'arrête là. Rien n'a été enregistré.",
        "soumettre": "Voici le récapitulatif de votre préinscription. Vérifiez-le, puis "
        "cliquez sur « Confirmer » (valable {minutes} minutes). En confirmant, vous acceptez le "
        "traitement de vos données pour votre candidature. Pour corriger, écrivez par exemple "
        "« ville : Sousse ».",
        "reserver": "Je peux réserver ce créneau d'entretien : {jour} {date} à {heure}. "
        "Vérifiez, puis cliquez sur « Confirmer » (valable {minutes} minutes).",
        "envoyee": "C'est fait : votre préinscription en « {formation} » est envoyée. Suivez-la "
        "depuis votre espace candidat.",
        "brouillon": "Vos informations sont enregistrées dans votre brouillon de préinscription "
        "(« {formation} »), mais elle n'a pas pu être envoyée : {motif}",
        "reservee": "C'est réservé : votre entretien aura lieu le {date} à {heure} ({lieu}).",
        "pris": "Ce créneau n'est plus disponible : rien n'a été réservé. Redemandez les "
        "créneaux libres.",
        "non_publie": "Cette formation n'est plus proposée : rien n'a été enregistré.",
        "annulee": "D'accord, je n'ai rien enregistré.",
        "annulee_preinscription": "D'accord, je n'ai rien enregistré. Vous pouvez corriger une "
        "information (par exemple « ville : Sousse ») ou redemander la préinscription.",
        "jours": "lundi mardi mercredi jeudi vendredi samedi dimanche",
    },
    "en": {
        "etape": "Pre-registration, step {n} of {total}.",
        "invalide": "I did not understand this answer.",
        "creneaux": "Here are the free interview slots for “{formation}”:",
        "choisir": "Reply with the slot number (for example “2”) or with its day and time.",
        "rappel": "Back to your request:",
        "deja_preinscrit": "Your pre-registration has already been sent (“{formation}”). Follow "
        "it from your candidate space.",
        "campagne_fermee": "Pre-registration is not open for “{formation}” ({etablissement}) "
        "right now: no admission campaign is running. Please come back later or contact the "
        "institution.",
        "rdv_ferme": "Interview appointments open once the institution has validated your "
        "orientation.",
        "aucun_creneau": "No interview slot is free for now. Please come back later.",
        "deja_reserve": "You already have an interview on {date} at {heure} ({lieu}).",
        "abandon": "All right, I stop here. Nothing was saved.",
        "soumettre": "Here is the summary of your pre-registration. Check it, then click "
        "“Confirm” (valid for {minutes} minutes). By confirming, you accept the processing of "
        "your data for your application. To correct, write for example “city: Sousse”.",
        "reserver": "I can book this interview slot: {jour} {date} at {heure}. Check it, then "
        "click “Confirm” (valid for {minutes} minutes).",
        "envoyee": "Done: your pre-registration for “{formation}” has been sent. Follow it "
        "from your candidate space.",
        "brouillon": "Your details are saved in your pre-registration draft (“{formation}”), "
        "but it could not be sent: {motif}",
        "reservee": "Booked: your interview will take place on {date} at {heure} ({lieu}).",
        "pris": "This slot is no longer available: nothing was booked. Ask again for the free "
        "slots.",
        "non_publie": "This programme is no longer offered: nothing was saved.",
        "annulee": "All right, nothing was saved.",
        "annulee_preinscription": "All right, nothing was saved. You can correct a detail (for "
        "example “city: Sousse”) or ask for the pre-registration again.",
        "jours": "Monday Tuesday Wednesday Thursday Friday Saturday Sunday",
    },
    "ar": {
        "etape": "التسجيل المسبق، المرحلة {n} من {total}.",
        "invalide": "لم أفهم هذه الإجابة.",
        "creneaux": "هذه مواعيد المقابلة المتاحة لـ « {formation} »:",
        "choisir": "أجب برقم الموعد (مثلا « 2 ») أو بيومه وساعته.",
        "rappel": "لنواصل طلبك:",
        "deja_preinscrit": "تم إرسال تسجيلك المسبق (« {formation} »). تابعه من فضاء المترشح.",
        "campagne_fermee": "التسجيل المسبق غير مفتوح حاليا في « {formation} » ({etablissement}): "
        "لا توجد حملة قبول جارية. عد لاحقا أو اتصل بالمؤسسة.",
        "rdv_ferme": "تفتح مواعيد المقابلة بعد أن تصادق المؤسسة على توجيهك.",
        "aucun_creneau": "لا يوجد موعد مقابلة متاح حاليا. عد لاحقا.",
        "deja_reserve": "لديك موعد مقابلة يوم {date} على الساعة {heure} ({lieu}).",
        "abandon": "حسنا، أتوقف هنا. لم يتم تسجيل أي شيء.",
        "soumettre": "هذا ملخص تسجيلك المسبق. تثبت منه ثم اضغط على « تأكيد » (صالح {minutes} "
        "دقائق). بالتأكيد، توافق على معالجة معطياتك لترشحك. للتصحيح، اكتب مثلا « المدينة : سوسة ».",
        "reserver": "يمكنني حجز موعد المقابلة هذا: {jour} {date} على الساعة {heure}. تثبت ثم "
        "اضغط على « تأكيد » (صالح {minutes} دقائق).",
        "envoyee": "تم: أرسل تسجيلك المسبق في « {formation} ». تابعه من فضاء المترشح.",
        "brouillon": "تم حفظ معطياتك في مسودة التسجيل المسبق (« {formation} ») لكن لم يتم "
        "إرسالها: {motif}",
        "reservee": "تم الحجز: مقابلتك يوم {date} على الساعة {heure} ({lieu}).",
        "pris": "هذا الموعد لم يعد متاحا: لم يتم حجز أي شيء. اطلب المواعيد المتاحة من جديد.",
        "non_publie": "هذا التكوين لم يعد مقترحا: لم يتم تسجيل أي شيء.",
        "annulee": "حسنا، لم أسجل أي شيء.",
        "annulee_preinscription": "حسنا، لم أسجل أي شيء. يمكنك تصحيح معلومة (مثلا « المدينة : "
        "سوسة ») أو طلب التسجيل المسبق من جديد.",
        "jours": "الاثنين الثلاثاء الأربعاء الخميس الجمعة السبت الأحد",
    },
}
STATUTS = frozenset(
    {"question", "creneaux", "deja_preinscrit", "rdv_ferme", "aucun_creneau", "deja_reserve",
     "abandon", "campagne_fermee"}
)  # fmt: skip


def _langue(langue: str) -> str:
    return {"derja": "ar", "arabizi": "fr"}.get(langue, langue if langue in TEXTES else "fr")


def _jour(t: dict[str, str], numero: int) -> str:
    return t["jours"].split()[numero]


def _creneaux(resultat: dict[str, Any], t: dict[str, str]) -> str:
    lignes = []
    if resultat.get("invalide"):
        lignes.append(t["invalide"])
    lignes.append(t["creneaux"].format(formation=resultat.get("formation", "")))
    for n, c in enumerate(resultat["creneaux"], start=1):
        debut, fin = local(c["debut"]), local(c["fin"])
        lieu = f" — {c['lieu']}" if c.get("lieu") else ""
        jour = _jour(t, debut.weekday())
        lignes.append(f"{n}. {jour} {debut:%d/%m/%Y}, {debut:%H:%M}–{fin:%H:%M}{lieu}")
    lignes.append(t["choisir"])
    return "\n".join(lignes)


def question_de(resultat: dict[str, Any], langue: str) -> str:
    """La question d'un champ de la préinscription, avec l'étape atteinte."""
    t = TEXTES[_langue(langue)]
    texte = QUESTIONS[_langue(langue)][resultat["champ"]]
    etape = t["etape"].format(n=resultat["faits"] + 1, total=resultat["total"])
    debut = f"{t['invalide']} " if resultat.get("invalide") else ""
    return f"{debut}{texte}\n({etape})"


def rediger(
    resultat: dict[str, Any], langue: str, minutes: int
) -> tuple[str, str, dict[str, Any] | None]:
    """(texte, statut du chat, confirmation) pour un résultat d'une démarche."""
    t = TEXTES[_langue(langue)]
    statut = resultat["statut"]
    if statut == "question":
        return question_de(resultat, langue), "clarification", None
    if statut == "creneaux":
        return _creneaux(resultat, t), "clarification", None
    if statut == "confirmation_requise":
        confirmation = resultat["confirmation"]
        recap = confirmation["recapitulatif"]
        if recap["action"] == "reserver":
            valeurs = {ligne["champ"]: ligne for ligne in recap["lignes"]}
            texte = t["reserver"].format(
                jour=_jour(t, valeurs["date"]["jour"]),
                date=valeurs["date"]["valeur"],
                heure=valeurs["heure"]["valeur"],
                minutes=minutes,
            )
        else:
            texte = t["soumettre"].format(minutes=minutes)
        return texte, "clarification", confirmation
    if statut == "deja_reserve" and resultat.get("debut"):
        debut = local(resultat["debut"])
        texte = t["deja_reserve"].format(
            date=f"{debut:%d/%m/%Y}", heure=f"{debut:%H:%M}", lieu=resultat.get("lieu") or "—"
        )
        return texte, "answered", None
    if statut == "deja_preinscrit":
        return t[statut].format(formation=resultat.get("formation") or "—"), "answered", None
    if statut == "campagne_fermee":
        texte = t[statut].format(
            formation=resultat.get("formation") or "—", etablissement=resultat.get("etablissement")
        )
        return texte, "no_evidence", None
    return t.get(statut, t["abandon"]), "no_evidence", None


def rappel(etat: dict[str, Any], langue: str) -> str | None:
    """Après une autre question, l'agent rappelle la démarche en attente d'une réponse."""
    t = TEXTES[_langue(langue)]
    if etat.get("champ") == "creneau":
        return f"{t['rappel']} {t['choisir']}"
    if etat.get("champ") in QUESTIONS["fr"]:
        return f"{t['rappel']} {QUESTIONS[_langue(langue)][etat['champ']]}"
    return None


def decision(outil: str, statut: str, resultat: dict[str, Any] | None, langue: str) -> str:
    """Le message du chat après le clic « Confirmer » ou « Annuler » (route de confirmation)."""
    t = TEXTES[_langue(langue)]
    if statut == "annulee":
        return t["annulee_preinscription"] if outil == "preinscrire" else t["annulee"]
    resultat = resultat or {}
    issue = resultat.get("statut")
    if outil == "reserver_entretien":
        if issue != "ok":
            return t["pris"]
        return t["reservee"].format(
            date=resultat["date"], heure=resultat["heure"], lieu=resultat.get("lieu") or "—"
        )
    if issue == "ok":
        return t["envoyee"].format(formation=resultat.get("formation", ""))
    if issue == "brouillon":
        return t["brouillon"].format(
            formation=resultat.get("formation", ""), motif=resultat.get("motif", "")
        )
    return t["non_publie"]
