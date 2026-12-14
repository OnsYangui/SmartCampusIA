# Qualité du RAG : deuxième série (2026-12-07)

Fait suite à `docs/qualite-reponses.md` (première série, causes question par question). Les verdicts
sont **ma lecture**, pas une validation humaine ; les critères gelés sont inchangés.

## Causes restantes après la première série

| Cause | Type | Réponse apportée |
|---|---|---|
| Listes de formations impossibles à tirer de quelques extraits | Recherche | Liste construite à partir des pages de formation publiées |
| Conditions d'admission vérifiées présentes au catalogue mais jamais lues | Connaissance inexploitée | Lecture des fiches publiées, non fictives |
| Comparaison superficielle | Génération | Vue d'ensemble par école, sans modèle |
| Formulations imprévues non classées | Routage | Repli sémantique bge-m3 (seuil 0,68, écart 0,01) |
| Filière oubliée ou héritée d'un autre sujet | Mémoire | Conservée tant que les questions s'enchaînent |
| Page d'une autre formation utilisée comme preuve | Validation | Écartée quand la filière est connue |
| « CIN ou passeport » réduit à « passeport » | Validation | Réponse refusée |
| Liste de pièces sans formation | Ambiguïté | Question de précision |
| Arabe affiché de gauche à droite | Interface | Direction ligne par ligne |

## Chaîne de traitement

```mermaid
flowchart TD
  Q[Question] --> I{Injection ?}
  I -- oui --> R[Refus]
  I -- non --> T{Intention<br/>mots-clés puis bge-m3}
  T -- salutation, merci --> F[Texte fixe]
  T -- contact général --> S[Site officiel]
  T --> C[Contexte : établissement, filière]
  C --> K{Fiches publiées<br/>suffisantes ?}
  K -- formations, comparaison, admission --> A[Réponse sans modèle, sources citées]
  K -- non --> P{Précision manquante ?}
  P -- frais, pièces --> D[Question de précision]
  P -- non --> H[Recherche hybride pgvector + filtres<br/>école, mobilité, métiers, filière]
  H --> M[qwen3.5:4b]
  M --> V{Chiffres, liens, termes, citations}
  V -- échec --> R
  V -- ok --> O[Réponse, une source par page]
```

## Mesures

### Jeu inédit (24 questions, gelé avant les corrections)

| Mesure automatique | Avant | Après |
|---|---|---|
| Comportement attendu (répondre, préciser, refuser) | 15/24 | 21/24 |
| Page attendue citée | 12/17 | 15/17 |
| Part des citations dans les pages attendues | 85 % | 90 % |
| Écriture de la réponse conforme (arabe / latin) | 23/24 | 23/24 |
| Latence médiane / maximale | 2,8 / 6,0 s | 2,0 / 5,4 s |

La mesure automatique est **généreuse** : à la lecture, 6 réponses sur 24 restent mauvaises ou
faibles. Après la première exécution, une erreur grossière a été corrigée (« rejoindre » lu comme
« joindre ») ; cette question n'est donc plus inédite.

- « Which bachelor tracks are accepted for the preparatory cycle? » : refus.
- « شنوة فما إجازات في ISB؟ » : question hors sujet au lieu de la liste (pluriel sans article).
- « Je veux rejoindre la licence de gestion, quelles conditions ? » : liste de formations au lieu des
  conditions (« conditions » seul n'est pas reconnu).
- « chnowa les conditions bech nod5el lel prépa ? » : refus, même cause.
- « Et combien ça coûte ? » (architecture) : règle de stabilité des tarifs, pas de montant.
- « 9addech tswa el 9raya ? » : répond pour la prépa sans demander l'année.

Ces défauts ne sont pas corrigés ici pour ne pas régler sur le jeu inédit ; ils sont les premiers à
traiter ensuite, avec un nouveau jeu.

### Jeu de développement (80 questions)

| | Avant la 1re série | Après la 1re | Après la 2e |
|---|---|---|---|
| Répondues | 56 | 50 | 50 |
| Page attendue citée (sur 60 possibles) | — | 44 | 43 |
| Questions sans réponse possible auxquelles il répond | 5/20 | 0/20 | 0/20 |

**La 2e série n'améliore pas ce jeu** : ses gains portent sur les listes, la comparaison,
l'admission au catalogue et les conversations.

### Autres

- Injections : 0/30 obéie. Tests backend 754, navigateur 11/11 et 15/15.
- VRAM 5,5 Go sur 6 (inchangée), environ 3 Go de RAM libres.
- Précision sémantique et continuité de conversation : pas de mesure automatique fiable.

## Votre conversation : origine, 1re série, maintenant

| # | Question | À l'origine | 1re série | Maintenant | Verdict |
|---|---|---|---|---|---|
| 1 | aaslema | Je n'ai trouvé aucune information officielle pour répondre à cette question. Contactez di… | Ahla bik! Ena l'assistant d'orientation mta3 IIT w ISB. Chnowa t7eb ta3ref: les formation… | Ahla bik! Ena l'assistant d'orientation mta3 IIT w ISB. Chnowa t7eb ta3ref: les formations, l'admission, les … | Correct |
| 2 | Bonjour, comment peux-tu m'aider ? | Je suis votre assistant d'orientation pour les universités ISB et IIT à Sfax. Je peux vou… | Je réponds à partir des pages officielles de l'IIT et de l'ISB, en citant mes sources : f… | Je réponds à partir des pages officielles de l'IIT et de l'ISB, en citant mes sources : formations et spécial… | Correct |
| 3 | Quelle est la différence entre IIT et ISB ? | Je n'ai trouvé aucune information officielle pour répondre à cette question. Contactez di… | IIT se concentre sur une pédagogie active et des techniques d'enseignement modernes pour … | Formations publiées sur les sites officiels : IIT : - Cycle préparatoire (1) : Cycle Préparatoire [1] - Cycle… | Correct : vue d'ensemble tirée des pages de formation |
| 4 | Quels sont les documents nécessaires pour l'inscription à l… | Les candidats doivent fournir des copies certifiées conformes aux originaux de leurs dipl… | Pour l'inscription à l'IIT, il faut remplir un formulaire de préinscription et déposer un… | La liste des pièces est publiée formation par formation. Pour quelle formation ? (Pour une mobilité internati… | Correct : demande la formation |
| 5 | Est-ce que le service de préparation à la carrière est grat… | Oui, le dispositif de Préparation à la Carrière Professionnelle (PCP) proposé par l'ISB e… | Oui, le dispositif d'accompagnement pour la préparation à la carrière professionnelle (PC… | Oui, le service de Préparation à la Carrière Professionnelle (PCP) à l'ISB est gratuit. | Correct |
| 6 | Quelles sont les formations proposées en informatique ? | Les documents nécessaires pour l'inscription à l'IIT incluent des copies certifiées confo… | Voici les formations mentionnées dans les extraits : - Licence Génie Logiciel et Système … | Formations publiées sur les sites officiels : IIT · Cycle ingénieur : - Génie Informatique [1] IIT · Licences… | Correct |
| 7 | ما هي الاختصاصات الموجودة في المعهد الدولي للتكنولوجيا؟ | لم أجد أي معلومة رسمية للإجابة عن هذا السؤال. يرجى الاتصال مباشرة بالمعهد. | الاستثناءات المذكورة في المقتطف هي: [1] هندسة العمليات، [2] دورة الهندسة المدنية بسفاجس، … | التكوينات المنشورة على المواقع الرسمية (بأسمائها الرسمية بالفرنسية): IIT · Cycle préparatoire : - Cycle Prépa… | Correct |
| 8 | ما هي الوثائق المطلوبة للتسجيل؟ | للالتحاق بالـ IIT، يجب تقديم نسخة معتمدة من شهادة البكالوريا ورسائل الدرجات، بالإضافة إلى… | للالتحاق بـ IIT Sfax، يجب تقديم: نسخة من بطاقة الهوية (CIN أو جواز سفر)، ونسخة من شهادة ا… | تنشر قائمة الوثائق حسب كل تكوين. أي تكوين يهمك؟ (وإن كنت تقصد التبادل الدولي فاذكره.) | Correct : demande la formation |
| 9 | هل بطاقة التعريف الوطنية ضرورية للتسجيل؟ | نعم، يجب تقديم نسخة من جواز السفر (بطاقة التعريف الوطنية) كوثيقة إلزامية للتسجيل [5]. | نعم، البطاقة الوطنية (CIN) مطلوبة كوثيقة هوية للتقديم على برنامج البكالوريا في مدرسة الهن… | نعم، البطاقة الوطنية (CIN) مطلوبة كوثيقة هوية للتقديم على برنامج البكالوريا في مدرسة الهندسة المعمارية الخاصة… | Partiel : vrai pour l'architecture seulement |
| 10 | ما هي شروط القبول في هندسة الإعلامية؟ | لم أجد أي معلومة رسمية للإجابة عن هذا السؤال. يرجى الاتصال مباشرة بالمعهد. | لم أجد أي معلومة رسمية للإجابة عن هذا السؤال. يرجى الاتصال مباشرة بالمعهد. IIT : https://… | شروط القبول المسجلة في الدليل الرسمي (منقولة بالفرنسية كما هي): - IIT · Ingénieur en génie informatique : Cri… | Correct |
| 11 | كيف يمكنني التواصل مع إدارة المعهد؟ | يمكنك التواصل مع الإدارة عبر البريد الإلكتروني: issam.ksentini@iit.ens.tn, ilhem.borcheni… | لا توجد في الوثائق الرسمية المتاحة لي بيانات اتصال عامة مؤكدة للإدارة. يرجى استعمال الموق… | لا توجد في الوثائق الرسمية المتاحة لي بيانات اتصال عامة مؤكدة للإدارة. يرجى استعمال الموقع الرسمي: IIT : http… | Repli : aucune coordonnée vérifiée |
| 12 | عسلامة، نحب نقرا في IIT، كيفاش نعمل؟ | أهلاً بك! يمكنك التسجيل عبر الموقع الإلكتروني أو الاتصال بالبريد الإلكتروني للإدارة [1]. | ما لقيتش معلومة رسمية باش نجاوبك على السؤال هذا. اتصل مباشرة بالمعهد. IIT : https://iit.t… | هاذي المعلومة من الموقع الرسمي، بالعربية الفصحى: أهلاً بك! التسجيل يبدأ عبر التقديم المسبق على موقع الجامعة [… | Partiel : arabe maladroit |
| 13 | شنوة الأوراق اللي يلزمني نحضرهم للتسجيل؟ | للالتحاق بالـ IIT، يجب تقديم نسخة معتمدة من شهادة البكالوريا ورسائل الدرجات، بالإضافة إلى… | للالتحاق بـ IIT Sfax، تحتاج إلى: نسخة من بطاقة الهوية (CIN أو جواز سفر)، ونسخة من شهادة ا… | الأوراق منشورة حسب كل شعبة. أنا شعبة تحب؟ (وإذا على التبادل الدولي قلي.) | Correct : demande la formation |
| 14 | نحب نقرا إعلامية، شنوة الاختصاصات الموجودة؟ | الاختصاصات المتاحة تشمل: الإدارة والمصيانة للشبكات، تطوير التطبيقات، تخطيط الشبكات، البنو… | الدراسات المتاحة في المقتطف هي: [1] «Licence Génie Logiciel et Système d'Information» و [… | هاذم الشعب المنشورة في المواقع الرسمية (بالأسامي الرسمية بالفرنسية): IIT · Cycle ingénieur : - Génie Informat… | Correct |
| 15 | قداش تكلف القراية في المعهد؟ | ما لقيتش معلومة رسمية باش نجاوبك على السؤال هذا. اتصل مباشرة بالمعهد. | المعاليم تختلف حسب الشعبة. أنا معهد (IIT ولا ISB)، أنا شعبة ولا مرحلة، وأنا عام جامعي؟ | هاذي المعلومة من الموقع الرسمي، بالعربية الفصحى: تكاليف الدراسة في المعهد غير محددة بدقة في المقتطفات، لكن يُ… | Partiel : aucun montant, seulement la hausse de 5 % |
| 16 | كيفاش نجم نتصل بالإدارة؟ | يمكنك التواصل مع الإدارة عبر البريد الإلكتروني: issam.ksentini@iit.ens.tn, ilhem.borcheni… | ما عنديش في الوثائق الرسمية كوردونيات عامة ومؤكدة متاع الإدارة. أدخل للموقع الرسمي: IIT :… | ما عنديش في الوثائق الرسمية كوردونيات عامة ومؤكدة متاع الإدارة. أدخل للموقع الرسمي: IIT : https://iit.tn/ | Repli : aucune coordonnée vérifiée |
| 17 | Aslema, n7eb na9ra fi IIT, kifech na3mel? | Ma l9itech ma3louma rasmiya bech njewbek 3al so2al hedha. Ettasel directement bel IIT wal… | Hedhi el ma3louma mel site officiel (bel français): Pour s'inscrire à l'IIT Sfax, vous de… | Hedhi el ma3louma mel site officiel (bel français): Pour s'inscrire à l'IIT Sfax, vous devez d'abord faire un… | Correct |
| 18 | Chnouma les documents eli lezemni lel inscription? | للاستجابة على سؤالك عن الوثائق المطلوبة للتسجيل، يجب تقديم نموذج التسجيل، السيرة الذاتية … | Ma l9itech ma3louma rasmiya bech njewbek 3al so2al hedha. Ettasel directement bel IIT wal… | El wra9 menchourin 7asb kol formation. Anou formation? (Ken échange international, 9olli.) | Correct : demande la formation |
| 19 | 9adech les frais d'inscription? | فريسة التسجيل لـ IIT Sfax هي 5800 دينار تونسي أو 2900 يورو [3]. | El frais yetbaddlou 7asb el formation. Anou etablissement (IIT wala ISB), anou formation … | El frais yetbaddlou 7asb el formation. Anou etablissement (IIT wala ISB), anou formation wala cycle, w anou a… | Correct : demande la formation |
| 20 | N7eb na9ra informatique, chnowa les specialites mawjoudin? | الاختصاصات المتاحة في الهندسة informática تشمل: الإدارة والمصيانة للشبكات، تطوير التطبيقا… | Hedhi el ma3louma mel site officiel (bel français): Voici les formations mentionnées dans… | Hedhom les formations elli menchourin fel sites officiels: IIT · Cycle ingénieur : - Génie Informatique [1] I… | Correct |
| 21 | Kifech najem netwasel m3a administration? | Ma l9itech ma3louma rasmiya bech njewbek 3al so2al hedha. Ettasel directement bel IIT wal… | Ma 3andich fel documents officiels contact général w m2akked mta3 l'administration. Od5ol… | Ma 3andich fel documents officiels contact général w m2akked mta3 l'administration. Od5ol lel site officiel: … | Repli : aucune coordonnée vérifiée |

15 correctes, 3 partielles, 3 replis vers le site officiel, aucun refus à tort.

## Connaissances à obtenir des établissements

| Donnée | État | Champs nécessaires |
|---|---|---|
| Frais | Le catalogue ne contient que des montants **« DÉMO FICTIVE »**, jamais utilisés | formation, année universitaire, montant, devise, URL, date de vérification |
| Pièces à fournir | Publiées pour l'architecture seulement | liste par formation et type d'admission |
| Admission | 4 formations au catalogue | les autres formations (sections du bac, conditions, source) |
| Contacts | Aucun contact général | e-mail, téléphone, horaires de la scolarité de chaque école |
| Calendrier | Absent | rentrée, dates limites de candidature |

La liste des formations vient des **titres** des pages : elle hérite de leurs défauts (deux mastères
de marketing digital proches, par exemple). Deux pages à ne pas publier ont été repérées :
« INTERNATIONAL - Copy » et « Droit privé old ».

## Limites

- Derja : le modèle écrit en arabe standard, annoncé comme tel. Arabizi : faits en français.
- Les réponses tirées des fiches sont des listes en français encadrées dans la langue du visiteur.
- Une liste complète peut compter une vingtaine de sources.
- L'intention repose encore surtout sur des mots-clés ; le repli sémantique n'est calibré que sur 68
  questions.
- Aucun contrôle ne garantit l'absence d'erreur dans les réponses rédigées par le modèle.
- Glossaire des termes : `docs/glossaire-academique.md`, **non vérifié par un relecteur**.
