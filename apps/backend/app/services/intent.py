# ruff: noqa: E501  (keyword tables read better on one line)
"""What a question asks for, in French, English, Arabic, Tunisian Derja and Arabizi.

Keyword rules, not a model: instant, predictable, testable. Anything not recognised is "other"
and follows the plain search. The rules only choose how to search; they hold no answer.
"""

import json
import math
import re
import unicodedata
from difflib import get_close_matches
from pathlib import Path

from app.services.guards import _TERMS
from app.services.indexing import Embedder

_INTENTS: list[tuple[str, str]] = [
    # Order matters: the first match wins.
    (
        "comparison",
        r"differen|compar|\bfar9\b|\bfar9a\b|\bvs\b|الفرق|فرق بين|قارن|مقارنة|deux ecoles|both schools",
    ),
    # Advice on what to study, from a profile or a wish.
    (
        "orientation",
        r"conseill|recommand|oriente[rz]|quoi (?:choisir|etudier)|je ne sais pas quoi|je veux devenir|\badvise\b|recommend|suggest|(?:would|will) suit|i want to (?:become|be an?)\b|what should i (?:study|choose)|تنصح|نصيحة|ما نعرفش شنوة|(?:نحب|nheb|n7eb) (?:نولي|nwalli|nwali)|tansa7|tnsa7|nansa7|ma na3refch chnowa",
    ),
    (
        "fees",
        r"droits? d.inscription|\bfrais\b|\btarif|\bprix\b|\bcout|scolarite.{0,15}(?:combien|coute)|combien.{0,20}(?:coute|paye)|\bfees?\b|tuition|how much|9a?dd?ech.{0,25}(?:frais|soum|nkhall|nkhal)|\bsoum\b|قداش.{0,25}(?:نخلص|تكلف|الخلاص|السوم|القراية)|رسوم|معلوم(?!ة|ات)|معاليم|ب\s?قدا[هش]|\bb ?9a?dd?[ae](?:ch|h)\b|مصاريف|كم تكلف|بكم|9a?dd?e(?:ch|h).{0,20}(?:tswa|9raya)|(?:tswa|سوم).{0,12}(?:9raya|القراية)",
    ),
    (
        "contact",
        r"بمن [أا]تصل|contact|\bjoindre\b|\breach\b|appeler|\bappel\b|telephone|(?:quel|votre|un) numero|numero de tel|\bphone\b|numero mta3|numero متاع|هاتف|تليفون|نومرو|e-?mail|netwasel|nkallem|netsel|\btwasel|التواصل|الاتصال|نتصل|نكلم|رقم الهاتف",
    ),
    (
        "documents",
        r"documents?\b|\bpapiers?\b|\bpieces?\b|\bdossier (?:de |d.)?(?:candidature|inscription)|(?:quel|constituer).{0,12}dossier|\bpapers\b|paperwork|\bwra9\b|\bwar9a\b|carte d.identite|\bcin\b|passe?port|الوثائق|وثيقة|الأوراق|الاوراق|الوراق|ملف التسجيل|بطاقة التعريف|جواز",
    ),
    # "How do I join?": asked without the word admission.
    (
        "admission",
        r"m.inscrire|s.inscrire|\bnsajj?el|نسجل|how (?:do|can) i (?:apply|enrol|enroll|join)|"
        r"(?:kifech|kifeh|كيفاش).{0,12}(?:na3mel|نعمل)|\brejoindre\b|pour entrer|\bnod5el|\bnodkhel|ندخل",
    ),
    (
        "careers",
        r"debouche|\bmetiers?\b|\bcarriere|\bcareer|\bjobs?\b|travailler apres|nekhdem|ye?khd[ae]m|\bkhedma\b|employment|prospects|نخدم|يخدم|الخدمة|مجالات العمل|آفاق|الشغل",
    ),
    (
        "admission",
        r"admission|conditions? d.acces|conditions? d.entree|\bacceder\b|\bintegrer\b|requirements?|eligib|\bconditions?\b(?! de travail)|\bchourou?t\b|9boul|الشروط|accepted|\bbac(?:calaureat)? (?:tracks?|sections?)|شعب البكالوريا|\bchourout\b|\bchrout\b|شروط|القبول|الالتحاق|entry criteria|prerequi|candidater|get in\b|نترشح|نترسم|netrach",
    ),
    (
        "programmes",
        r"formations?\b|filieres?\b|specialit|specialisation|programmes?\b|\bcursus\b|\bdegrees?\b|\bprograms?\b|\bcourses?\b|\bmajors?\b|ikhtisas|\bshou3ab\b|الاختصاصات|اختصاص|الشعب|التخصصات|تخصص|التكوين|الإجازات|شهادات|إجازات|ماجستيرات|ماسترات",
    ),
]
# A named service has its own address in the documents: only the general one is unknown.
_NAMED_SERVICE = re.compile(r"cellule|departement|\bclub\b|stage|coordinat|المكتبة|خلية|قسم")
_PHRASES = {
    "greeting": r"السلام عليكم|صباح الخير|مساء الخير|comment (?:ca va|allez[ -]vous|vas[ -]tu)|ca va|how are you|شنوة احوالك|good (?:morning|evening)",
    "thanks": r"يعطيك الصحة|thank you",
    "ack": r"الحمد لله|el ?7amdoulleh",
    "farewell": r"au revoir|a bientot|see you|bonne (?:journee|soiree)|مع السلامة",
}
_WORDS = {
    "thanks": "merci thanks thx y3aychek يعيشك شكرا ميرسي",
    "farewell": "bye bislema goodbye ciao باي بسلامة",
    "greeting": "bonjour bonsoir salut coucou hello hi hey slm salem ahla marhba aslema 3aslema labes cv "
    "مرحبا أهلا اهلا عسلامة لاباس",
    "ack": "hamdoullah hamdoulah hamdullah hamdoulillah hamdulillah ok okay oui non daccord accord super parfait cool nice mrigel behi d'accord "
    "تمام باهي مريقل اوكي نعم لا",
}
_FILLERS = frozenset(
    [
        "beaucoup",
        "bcp",
        "bien",
        "tres",
        "alors",
        "donc",
        "et",
        "a",
        "toi",
        "vous",
        "barcha",
        "برشا",
        "جزيلا",
        "much",
        "so",
        "very",
    ]
)
_LAUGHTER = re.compile(
    r"^(?:(?:h[aei]){2,}h?|h{3,}|j[aj]{3,}|ha+ha+|mdr|ptdr|lo+l|xd|ه{3,}|لول|خخ+)$"
)


def _squeeze(word: str) -> str:
    return re.sub(r"(.)\1+", r"\1", word)


def _small_talk(text: str) -> str | None:
    """The kind of a message made only of conversational words, None when it says anything else."""
    found: list[str] = []
    for kind, pattern in _PHRASES.items():
        text, count = re.subn(rf"(?<!\w)(?:{pattern})(?!\w)", " ", text)
        found += [kind] * bool(count)
    vocabulary = {_squeeze(w): kind for kind, words in _WORDS.items() for w in words.split()}
    for word in re.findall(r"[\w']+", text):
        if _LAUGHTER.match(word):
            found.append("laughter")
            continue
        short = _squeeze(word)
        near = [short] if short in vocabulary else []
        if not near and len(short) >= 5:  # a typing mistake: bonjoir, mercu
            near = get_close_matches(short, vocabulary, n=1, cutoff=0.8)
        if near:
            found.append(vocabulary[near[0]])
        elif word not in _FILLERS:
            return None
    order = ("thanks", "farewell", "greeting", "laughter", "ack")
    return next((kind for kind in order if kind in found), None)


# Words that only announce a question: on their own, there is nothing to look up yet.
_ANNOUNCING = frozenset(
    [
        "je",
        "j",
        "veux",
        "voudrais",
        "aimerais",
        "savoir",
        "demander",
        "une",
        "question",
        "sur",
        "le",
        "la",
        "les",
        "l",
        "de",
        "des",
        "d",
        "un",
        "pour",
        "et",
        "i",
        "want",
        "would",
        "like",
        "to",
        "know",
        "ask",
        "a",
        "the",
        "about",
        "can",
        "you",
        "tell",
        "me",
        "n7eb",
        "nheb",
        "na3ref",
        "nes2el",
        "so2el",
        "3la",
        "نحب",
        "نعرف",
        "نسأل",
        "سؤال",
        "على",
        "أريد",
        "أن",
        "أعرف",
        "عن",
    ]
)


def is_incomplete(question: str) -> bool:
    words = re.findall(r"\w+", _plain(question))
    return len(words) > 1 and all(word in _ANNOUNCING for word in words)


_CAPABILITY = re.compile(
    r"(?:comment|en quoi) (?:peux|pouvez|vas).{0,20}aider|(?:tu|vous) (?:peux|pouvez|sais|savez) faire quoi|que (?:peux|pouvez|sais|savez).{0,12}faire|qui (?:es|etes)\b|(?:tu|vous) (?:sers|servez) a quoi|a quoi (?:tu )?sers|what can you|how can you help|who are you|chnowa tnajem|chkoun enti|شنوة تنجم|شكون انت|كيف يمكنك مساعدتي|ماذا يمكنك"
)
_INTERNATIONAL = re.compile(
    r"internationa|mobilit|echange|etranger|erasmus|double diplom|abroad|exchange|foreign|l5arej|البرا|خارج|الخارج|التبادل|الدولي(?!\s+(?:للتكنولوجيا|للأعمال))"
)
_INSTITUTIONS = {
    "IIT": r"\biit\b|institut international de technologie|international institute of technology|المعهد الدولي للتكنولوجيا",
    "ISB": r"\bisb\b|international school of business|المدرسة الدولية للأعمال",
}
# French wording of each intent: the official pages are mostly French.
_FRENCH = {
    "documents": "dossier de candidature : documents à fournir pour l'inscription, carte d'identité, diplôme du baccalauréat, relevés de notes",
    "admission": "conditions et procédure d'admission, préinscription, candidature",
    "fees": "frais d'inscription et de scolarité",
    "programmes": "formations, filières et spécialités proposées",
    "careers": "débouchés et métiers après la formation",
}
_SUBJECTS = {
    "computer_science": "informatique",
    "civil_engineering": "génie civil",
    "mechanical": "génie mécanique",
    "electrical": "génie électrique et électronique",
    "industrial_engineering": "génie industriel",
    "architecture": "architecture",
    "audiovisual": "audiovisuel",
    "marketing": "marketing",
    "accounting": "comptabilité",
    "finance": "finance",
    "law": "droit",
    "logistics": "logistique",
}
_EXTRA_SUBJECTS = {
    "informatique": r"software|computer engineer|i3lami(?:ya|a)\b|informatik|اعلامي[ةه]|إعلامي[ةه]",
    "gestion": r"\bgestion\b|management|تصرف|\btasarr?[ou]f\b",
    "droit": r"\bdroit\b(?! d.inscription)|\bavocat|\blawyer|\bm7ami\b|محامي|القانون(?!ي)|قانون\s+(?:ال)?[أا]عمال|الحقوق",
    "finance": r"المالية",
    "génie des procédés": r"procedes",
    "marketing": r"ماركتينغ|التسويق",
    "génie civil": r"civil engineer|ingenieurs? civils?|مهندس مدني|genie mdani",
    "architecture": r"architect|معمار|\bm[ie]3mar",
    "génie mécanique": r"\bm[ei]kanik",
    "audiovisuel": r"سمعي\s*(?:و\s*)?(?:ال)?بصري",
    "audit": r"\baudit\b|التدقيق",
    "industrie 4.0": r"industr(?:ie|y) 4",
    "big data": r"big data|بيانات ضخمة|البيانات الضخمة",
    "médecine": r"medic|medecine|الطب(?!خ)",
    "pharmacie": r"pharmac|صيدلة",
    "cycle préparatoire": r"preparatoire|preparatory|\bprepa\b|التحضيري|بريبا",
    "cybersécurité et réseaux": r"cyber|\breseaux?\b|سيبراني|شبكات",
    "mécatronique": r"mecatro|ميكاترون",
    "systèmes embarqués et IoT": r"embarque|\biot\b|المضمنة",
}


def _plain(text: str) -> str:
    """Lower case without Latin accents; Arabic letters are kept as typed."""
    decomposed = unicodedata.normalize("NFD", text.lower())
    return unicodedata.normalize("NFC", re.sub(r"[̀-ͯ]", "", decomposed))


_OFFER = re.compile(
    r"do you (?:have|offer|teach)|avez-vous|proposez|y a-t-il|\bfamm?a\b|فما|هل توجد|"
    r"n7eb na9ra|نحب نقرا|(?:je veux|i want|n7eb|nheb|نحب).{0,25}(?:mast|ماستر|licence|إجازة)|"
    r"(?:je (?:veux|voudrais)|j.aimerais|i want to|i.d like to).{0,12}(?:etudier|study)"
)


_HOW_MUCH = re.compile(r"9a?dd?[ae](?:ch|h)|\bkadd?[ae]ch\b|قداش|\bcombien\b|how much")
_PROGRAMME_LEVEL = re.compile(r"licence|\bmaste?re?\b|\bmba\b|prepa|ليسانس|اجاز|ماجستير|ماستر")
_DURATION = re.compile(
    r"modda|duree|\bdure|\btemps\b|\bans?\b|years?|months?|\bmois\b|[ty]e?dou?m|chha?r|3am\b|snin|stage|تربص|مدة|سنة|سنين|وقت|دوم|شهر|عام"
)


# "I have a literature bac, what can I study?": the profile decides, not the whole catalogue.
_PROFILE = re.compile(
    r"(?:j.ai (?:un|le) |i have an? |3andi |عندي )(?:bac|باك)\w*.{0,60}"
    r"(?:etudier|faire|study|na9ra|نقرا|nekhdem|نخدم|choisir)"
)


# "How many credits / hours / years": a count of something other than money.
_NOT_MONEY = re.compile(
    r"(?:combien (?:de |d.)|how many |nombre (?:de |d.)|kam |كم (?:من )?|قداش (?:من )?|"
    r"9a?dd?e(?:ch|h) (?:men |mn )?)(?:\w+ )?"
    r"(?:credits?|ects|heures?|hours?|semestres?|semesters?|matieres?|modules?|subjects?|"
    r"ans?\b|annees?|years?|mois\b|months?|رصيد|ارصدة|أرصدة|ساعة|ساعات|سداسي|مادة|مواد|"
    r"سنة|سنوات|عام|se3a|se3at|mat[ie]+re)"
)
# Studying further after a first degree: advice, even when a job is mentioned as the goal.
_PROGRESSION = re.compile(
    r"(?:apres|after|ba3d|بعد)\b.{0,25}(?:licence|bachelor|إجازة|الإجازة|اجازة|الاجازة|ليسانس)"
    r".{0,80}(?:continuer|poursuivre|quel (?:mast|diplome)|specialis|study next|continue|"
    r"nkammel|nkamel|نكمل|نواصل)|"
    r"(?:continuer|poursuivre|specialis\w+|study next|nkammel|نكمل)\b.{0,60}"
    r"(?:apres|after|ba3d|بعد)\b.{0,25}(?:licence|bachelor|إجازة|الإجازة|ليسانس)|"
    r"(?:apres|after|ba3d|بعد)\b.{0,60}(?:chnowa nkammel|شنوة نكمل)"
)


_PERSON_ASKED = re.compile(
    r"responsable|coordinat|directeur|\bchef d|who (?:is|runs|heads)|qui (?:est|dirige)|"
    r"chkoun|شكون|مسؤول|من هو"
)


# One programme's length or content is asked, not which programmes exist.
_ABOUT_ONE = re.compile(
    r"\blength\b|\bduration\b|how long|\bduree\b|programme des|contenu|syllabus|مدة|\bmodd?a"
)
# "And how much?", "w 9addeh el 3am ?": nothing but the price is being asked.
_BARE_HOW_MUCH = re.compile(
    r"(?:(?:w|et|and|so|و)\s*)?(?:9a?dd?[ae](?:ch|h)|kadd?[ae]ch|قداش|قداه|combien|how much)"
    r"(?:\s+(?:el |l |le |the )?(?:3am|العام|annee|year))?"
)


def intent_of(question: str) -> str:
    text = _plain(question)
    if kind := _small_talk(text):
        return kind
    letters = re.sub(r"[\W\d_]+", "", text)
    if not letters or len(set(letters)) == 1:
        return "unclear"  # "???", "zzzz"
    if _CAPABILITY.search(text):
        return "capability"
    either = re.search(r"\bwala\b|\bou\b|\bor\b|ولا|أم\b", text)
    if either and len(institutions_in(question)) == 2 and not subject_of(question):
        return "comparison"  # "IIT or ISB?": both are set out, neither is ranked
    for intent, pattern in _INTENTS:
        if re.search(pattern, text):
            # A programme's own department has its address on the programme page.
            named = set(_NAMED_SERVICE.findall(text)) if intent == "contact" else set()
            if named and not (named <= {"departement", "قسم"} and subject_of(question)):
                return "other"
            if intent == "fees" and _NOT_MONEY.search(text):
                continue
            if intent == "programmes" and _ABOUT_ONE.search(text):
                continue
            if intent == "programmes" and _PERSON_ASKED.search(text):
                return "other"  # a person is asked for, not a list of programmes
            if intent in ("careers", "programmes") and _PROGRESSION.search(text):
                return "orientation"
            return "orientation" if intent == "programmes" and _PROFILE.search(text) else intent
    if _PROFILE.search(text) or _PROGRESSION.search(text):
        return "orientation"
    if _BARE_HOW_MUCH.fullmatch(text.strip(" ?؟!.")):
        return "fees"
    # "9adech el licence ...": how much, about a programme, and not how long.
    priced = _HOW_MUCH.search(text) and _PROGRAMME_LEVEL.search(text)
    if priced and not _DURATION.search(text) and not _NOT_MONEY.search(text):
        return "fees"
    # "Do you have medicine?", "I want a marketing master": an offer about a named field.
    if subject_of(question) and _OFFER.search(text):
        return "programmes"
    return "other"


# Phrasings no keyword list foresees are compared with example questions (bge-m3, multilingual).
# "other" holds look-alikes that must not be routed. Threshold set on development questions only.
_EXAMPLES = {
    "documents": [
        "Quels papiers dois-je fournir pour m'inscrire ?",
        "What paperwork is needed to register?",
        "ما هي الأوراق المطلوبة للتسجيل؟",
        "chnowa lazem njib m3aya bech nsajjel ?",
    ],
    "admission": [
        "Comment être admis dans cette formation ?",
        "How can I get into this school?",
        "كيف يمكنني الالتحاق بالمعهد؟",
        "kifech nod5el lel jam3a ?",
        "Who is eligible to apply for this programme?",
        "Quel niveau faut-il pour postuler ?",
        "شكون عندو الحق يترشح؟",
        "bac mte3i ye9belni walla le ?",
    ],
    "fees": [
        "Combien coûtent les études ?",
        "What is the price of studying here?",
        "كم تكلف الدراسة؟",
        "9addech lazem nkhalles ?",
        "Is it expensive to study here?",
        "C'est cher ? Il faut payer combien par an ?",
        "قداه لازمني فلوس باش نقرا؟",
        "el 9raya ghalya 3andkom ?",
    ],
    "programmes": [
        "Quelles études peut-on faire chez vous ?",
        "What can I study here?",
        "ماذا يمكنني أن أدرس عندكم؟",
        "chnowa najem na9ra 3andkom ?",
    ],
    "careers": [
        "Quel métier après ce diplôme ?",
        "Where do graduates work?",
        "ماذا أشتغل بعد التخرج؟",
        "chnowa najem nwalli ki nkammel ?",
        "Quel avenir professionnel avec cette formation ?",
        "What does this degree lead to?",
    ],
    "other": [
        "Où se trouve la bibliothèque ?",
        "Is there a sports club for students?",
        "هل يوجد سكن للطلبة؟",
        "waktech tabda el 9raya ?",
        "Combien de temps dure la formation ?",
        "Which language are the classes taught in?",
        "Y a-t-il des bourses ou des stages ?",
        "فين العنوان متاع المعهد؟",
        "chnowa les matières elli na9rawhom ?",
    ],
}
SEMANTIC_THRESHOLD = 0.68
# The examples do not change: embedded once for each model of each server.
_VECTORS: dict[tuple, list[list[float]]] = {}


def nearest_intent(question: str, embed: Embedder) -> str:
    labels = [intent for intent, texts in _EXAMPLES.items() for _ in texts]
    examples = [t for texts in _EXAMPLES.values() for t in texts]
    key = getattr(embed, "cache_key", None)  # a stand-in embedder is never cached
    if key is not None and key in _VECTORS:
        vector, known = embed([question])[0], _VECTORS[key]
    else:
        vector, *known = embed([question, *examples])
        if key is not None:
            _VECTORS[key] = known

    def cosine(a: list[float], b: list[float]) -> float:
        norm = math.sqrt(sum(x * x for x in a) * sum(y * y for y in b))
        return sum(x * y for x, y in zip(a, b, strict=True)) / (norm or 1.0)

    best: dict[str, float] = {}
    for example, label in zip(known, labels, strict=True):
        best[label] = max(best.get(label, -1.0), cosine(vector, example))
    (score, intent), (runner_up, _) = sorted(((v, k) for k, v in best.items()), reverse=True)[:2]
    # Two intents equally close say nothing.
    return intent if score >= SEMANTIC_THRESHOLD and score - runner_up >= 0.01 else "other"


_SIDES = [
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"(?:\bentre\b|\bbetween\b|\bbin\b|\bbin(?:et|at)\b|بين)\s+(.+?)(?:\s+(?:et|and|vs\.?|w|ou|or)\s+|\s+و\s*)(.+)",
        r"(?:\bcompare[rz]?\b|\bqaren\b|قارن(?:لي)?)\s+(.+?)(?:\s+(?:et|and|vs\.?|w|with|avec|à|to)\s+|\s+و\s*)(.+)",
        r"^(.+?)\s+(?:vs\.?|versus)\s+(.+)",
    )
]


def compared_sides(question: str) -> tuple[str, str] | None:
    """The two programmes or fields set against each other; None when it is about the schools."""
    for pattern in _SIDES:
        if found := pattern.search(question):
            first, second = (side.strip(" ?؟.!،,") for side in found.groups())
            schools = [institutions_in(side) for side in (first, second)]
            if all(schools) and not any(subject_of(side) for side in (first, second)):
                return None
            return first, second
    return None


def institutions_in(question: str) -> list[str]:
    text = _plain(question)
    return [code for code, pattern in _INSTITUTIONS.items() if re.search(pattern, text)]


GLOSSARY: list[dict] = json.loads(
    (Path(__file__).parent.parent / "content" / "glossary.json").read_text("utf-8")
)


# One Arabic name per field. Its consonants are the same however a student spells it in Latin
# letters (mo7asba, mohasaba) or with or without the article. True marks an adjective ("civil",
# مدني): the word must end like one, so that مدينة (city) is not it.
_SOUNDS = {
    "إعلامية": ("informatique", True),
    "قانون": ("droit", False),
    "محاسبة": ("comptabilité", False),
    "صناعية": ("génie industriel", True),
    "كهرباء": ("génie électrique et électronique", False),
    "مدني": ("génie civil", True),
    "ميكانيك": ("génie mécanique", False),
    "معمارية": ("architecture", True),
    "لوجستيك": ("logistique", False),
    "ماركتينغ": ("marketing", False),
    "مالية": ("finance", True),
}
# The same sounds are everyday words (قانون: a rule): only where studying is what is talked about.
_STUDY = re.compile(
    r"na9ra|ye?9ra|9raya|handsa|mohend|mohandes|ikhtisas|licence|master|mastere|ijaza|genie|"
    r"ingenieur|sho?u?3ba|nod5el|nodkh[ae]l|\biit\b|\bisb\b|"
    r"نقرا|يقرا|تقرا|قراية|هندسة|مهندس|اختصاص|إجازة|اجازة|ماجستير|ماستر|ندخل|شعبة"
)
_CONSONANTS = dict(zip("بتثجحخدذرزسشصضطظعغفقكلمنه", "bttjhhddrzsxsdtd3gfkklmnh", strict=True))


def _consonants(word: str) -> str:
    if re.search("[\u0600-\u06ff]", word):
        word = re.sub(r"^[وفب]?(?:ال|لل)(?=.{3})", "", word)
        return "".join(_CONSONANTS.get(c, "") for c in word)
    for written, sound in (("kh", "5"), ("gh", "g"), ("q", "9"), ("c", "k")):
        word = word.replace(written, sound)
    word = re.sub(r"[aeiouy']", "", _squeeze(word))
    return word.translate(str.maketrans("975", "khh"))


def _by_sound(text: str) -> str | None:
    """The one field a word of the question sounds like; None when none or several do."""
    if not _STUDY.search(text):
        return None
    names = {_consonants(name): entry for name, entry in _SOUNDS.items()}
    found = set()
    for word in re.findall(r"[\w']+", text):
        sound = _consonants(word)
        if sound not in names:
            continue
        field, adjective = names[sound]
        # Two consonants say very little: the full feminine ending is required (maliya).
        ending = r"(?:iya|ia|ya|ية)$" if len(sound) == 2 else r"(?:iya|ia|ya|i|y|ي|ية)$"
        if not adjective or re.search(ending, word):
            found.add(field)
    return found.pop() if len(found) == 1 else None


def subject_of(question: str) -> str | None:
    """French name of the field of study the question mentions."""
    text = _plain(question)
    for key, french in _SUBJECTS.items():
        # The last form matches French typed without accents: "mecanique".
        if (
            _TERMS[key].search(question)
            or _TERMS[key].search(text)
            or re.search(_plain(_TERMS[key].pattern), text)
        ):
            return french
    if found := next((s for s, p in _EXTRA_SUBJECTS.items() if re.search(p, text)), None):
        return found
    return next(
        (
            entry["subject"]
            for entry in GLOSSARY
            if "subject" in entry
            and any(
                re.search(rf"(?<![a-z]){re.escape(_plain(form))}(?![a-z])", text)
                for form in entry["forms"].values()
            )
        ),
        None,
    ) or _by_sound(text)


def wants_international(question: str) -> bool:
    return bool(_INTERNATIONAL.search(_plain(question)))


def search_query(question: str, intent: str) -> str:
    """French search text added for a recognised intent; empty when there is nothing to add."""
    if intent not in _FRENCH:
        return ""
    return " ".join(p for p in (_FRENCH[intent], subject_of(question)) if p)
