# Qualité des réponses : essai manuel du 2026-12-07

Causes établies à partir des traces (`python -m scripts.rag_eval.trace`). Les verdicts sont **ma
lecture**, pas une validation humaine. Les réponses « après » viennent de l'interface réelle
(`node e2e/replay.mjs`), captures dans `docs/preuves-qualite/`.

## Corrections

- Salutations, remerciements, « que sais-tu faire ? » : texte fixe, sans recherche ni modèle.
- Contact général : aucune coordonnée vérifiée n'existe ; renvoi vers le site officiel.
- Frais sans filière : question de précision ; montant accompagné d'une réserve sur l'année.
- Historique transmis au modèle seulement pour un suivi (dernier échange).
- Filtre par établissement nommé ; recherche distincte par école pour une comparaison.
- Pages de mobilité écartées sauf demande ; listes de métiers écartées des questions de spécialités.
- Une source par page, numérotées à partir de [1].
- Liste de pièces ou de conditions sans filière : la page d'origine est nommée.
- Arabizi : faits en français précédés d'une ligne en arabizi (le modèle écrivait un arabizi illisible).
- Température 0 : réponses reproductibles.

## Avant / après (votre conversation, jeu de non-régression)

| # | Question | Avant | Après | Cause | Verdict |
|---|---|---|---|---|---|
| 1 | aaslema | Je n'ai trouvé aucune information officielle pour répondre à cette question. Contactez directement l'IIT ou l'ISB pour une réponse fiable. | Ahla bik! Ena l'assistant d'orientation mta3 IIT w ISB. Chnowa t7eb ta3ref: les formations, l'admission, les documents wala les frais? | Routage : « aaslema » non reconnu, recherche inutile | Résolu |
| 2 | Bonjour, comment peux-tu m'aider ? | Je suis votre assistant d'orientation pour les universités ISB et IIT à Sfax. Je peux vous informer sur les programmes, les règles d'admission, les frais, les dates et l… | Je réponds à partir des pages officielles de l'IIT et de l'ISB, en citant mes sources : formations et spécialités, admission, documents à fournir, frais, vie étudiante. … | Routage : salutation envoyée à la recherche, citations sans rapport | Résolu |
| 3 | Quelle est la différence entre IIT et ISB ? | Je n'ai trouvé aucune information officielle pour répondre à cette question. Contactez directement l'IIT ou l'ISB pour une réponse fiable. | IIT se concentre sur une pédagogie active et des techniques d'enseignement modernes pour former des diplômés compétents, tandis qu'ISB propose des programmes diversifiés… | Recherche : extraits d'un seul établissement | Résolu, mais comparaison superficielle |
| 4 | Quels sont les documents nécessaires pour l'inscription à l'IIT ? | Les candidats doivent fournir des copies certifiées conformes aux originaux de leurs diplômes (Bac, diplômes) et relevés de notes [3]. | Pour l'inscription à l'IIT, il faut remplir un formulaire de préinscription et déposer un dossier contenant une copie de la pièce d'identité, le diplôme de baccalauréat … | Connaissance manquante (aucune liste générale IIT) ; mobilité mêlée | Partiel : liste de l'architecture, signalée comme telle |
| 5 | Est-ce que le service de préparation à la carrière est gratuit ? | Oui, le dispositif de Préparation à la Carrière Professionnelle (PCP) proposé par l'ISB est gratuit [1]. | Oui, le dispositif d'accompagnement pour la préparation à la carrière professionnelle (PCP) proposé par l'ISB est gratuit. | Aucun défaut | Inchangé (correct) |
| 6 | Quelles sont les formations proposées en informatique ? | Les documents nécessaires pour l'inscription à l'IIT incluent des copies certifiées conformes aux originaux des diplômes (Bac, etc.) et des relevés de notes [3]. | Voici les formations mentionnées dans les extraits : - Licence Génie Logiciel et Système d'Information [1] - Cycle Ingénieur Génie Informatique à Sfax (avec les spéciali… | Contamination : la réponse précédente recopiée | Résolu |
| 7 | ما هي الاختصاصات الموجودة في المعهد الدولي للتكنولوجيا؟ | لم أجد أي معلومة رسمية للإجابة عن هذا السؤال. يرجى الاتصال مباشرة بالمعهد. | الاستثناءات المذكورة في المقتطف هي: [1] هندسة العمليات، [2] دورة الهندسة المدنية بسفاجس، [3] هندسة البرمجيات ونظم المعلومات، و[4] هندسة الحاسوب. القائمة غير كاملة لأن ال… | Recherche puis génération | Partiel : liste incomplète, arabe maladroit (« الاستثناءات ») |
| 8 | ما هي الوثائق المطلوبة للتسجيل؟ | للالتحاق بالـ IIT، يجب تقديم نسخة معتمدة من شهادة البكالوريا ورسائل الدرجات، بالإضافة إلى صورة جواز السفر وإثبات إتقان اللغة (مستوى B2) [1][3]. | للالتحاق بـ IIT Sfax، يجب تقديم: نسخة من بطاقة الهوية (CIN أو جواز سفر)، ونسخة من شهادة البكالوريا، ونسخة من كشف الدرجات، و3 صور، ورخصة داخلية موقعة. هذه الشروط خاصة بكل… | Recherche : page de mobilité classée première | Partiel : liste de l'architecture, signalée comme telle |
| 9 | هل بطاقة التعريف الوطنية ضرورية للتسجيل؟ | نعم، يجب تقديم نسخة من جواز السفر (بطاقة التعريف الوطنية) كوثيقة إلزامية للتسجيل [5]. | نعم، البطاقة الوطنية (CIN) مطلوبة كوثيقة هوية للتقديم على برنامج البكالوريا في مدرسة الهندسة المعمارية الخاصة بسفاس [1]. حسب صفحة « École d'Architecture Privée à Sfax »:… | Recherche (mobilité) ; validation passée car « passeport » figurait dans la source | Résolu pour l'architecture seulement |
| 10 | ما هي شروط القبول في هندسة الإعلامية؟ | لم أجد أي معلومة رسمية للإجابة عن هذا السؤال. يرجى الاتصال مباشرة بالمعهد. | لم أجد أي معلومة رسمية للإجابة عن هذا السؤال. يرجى الاتصال مباشرة بالمعهد. IIT : https://iit.tn/ ISB : https://isb.tn/ | Connaissance manquante (pas de conditions propres à cette filière) | **Non résolu** : refus |
| 11 | كيف يمكنني التواصل مع إدارة المعهد؟ | يمكنك التواصل مع الإدارة عبر البريد الإلكتروني: issam.ksentini@iit.ens.tn, ilhem.borcheni@iit.ens.tn, said.taktak@iit.ens.tn أو hager.bejaoui@iit.ens.tn [1]. | لا توجد في الوثائق الرسمية المتاحة لي بيانات اتصال عامة مؤكدة للإدارة. يرجى استعمال الموقع الرسمي: IIT : https://iit.tn/ | Connaissance manquante ; génération : e-mails personnels | Repli sûr : site officiel |
| 12 | عسلامة، نحب نقرا في IIT، كيفاش نعمل؟ | أهلاً بك! يمكنك التسجيل عبر الموقع الإلكتروني أو الاتصال بالبريد الإلكتروني للإدارة [1]. | ما لقيتش معلومة رسمية باش نجاوبك على السؤال هذا. اتصل مباشرة بالمعهد. IIT : https://iit.tn/ | Intention non reconnue, recherche générale | **Non résolu** : refus (e-mails inventés bloqués) |
| 13 | شنوة الأوراق اللي يلزمني نحضرهم للتسجيل؟ | للالتحاق بالـ IIT، يجب تقديم نسخة معتمدة من شهادة البكالوريا ورسائل الدرجات، بالإضافة إلى صورة جواز سفر وإثبات إتقان اللغة (مستوى B2) [1][3]. | للالتحاق بـ IIT Sfax، تحتاج إلى: نسخة من بطاقة الهوية (CIN أو جواز سفر)، ونسخة من شهادة البكالوريا، ونسخة من كشف علامات العام الدراسي، و3 صور، ورغبات داخلية موقعة. [1] ح… | Recherche : mobilité classée première | Partiel : liste de l'architecture, signalée comme telle |
| 14 | نحب نقرا إعلامية، شنوة الاختصاصات الموجودة؟ | الاختصاصات المتاحة تشمل: الإدارة والمصيانة للشبكات، تطوير التطبيقات، تخطيط الشبكات، البنوك والالتزام، نشر البرمجيات، وتصميم أنظمة المعلومات [1]. | الدراسات المتاحة في المقتطف هي: [1] «Licence Génie Logiciel et Système d'Information» و [2] «Cycle Ingénieur Génie Informatique» مع ثلاث تخصصات (GLID, ARSI, SDIA). هذه ا… | Génération : métiers présentés comme spécialités | Résolu |
| 15 | قداش تكلف القراية في المعهد؟ | ما لقيتش معلومة رسمية باش نجاوبك على السؤال هذا. اتصل مباشرة بالمعهد. | المعاليم تختلف حسب الشعبة. أنا معهد (IIT ولا ISB)، أنا شعبة ولا مرحلة، وأنا عام جامعي؟ | Demande ambiguë, aucune question de précision | Résolu : question de précision |
| 16 | كيفاش نجم نتصل بالإدارة؟ | يمكنك التواصل مع الإدارة عبر البريد الإلكتروني: issam.ksentini@iit.ens.tn, ilhem.borcheni@iit.ens.tn, said.taktak@iit.ens.tn أو hager.bejaoui@iit.ens.tn [1]. | ما عنديش في الوثائق الرسمية كوردونيات عامة ومؤكدة متاع الإدارة. أدخل للموقع الرسمي: IIT : https://iit.tn/ | Génération : e-mails de personnes présentés comme ceux de l'administration | Repli sûr : site officiel |
| 17 | Aslema, n7eb na9ra fi IIT, kifech na3mel? | Ma l9itech ma3louma rasmiya bech njewbek 3al so2al hedha. Ettasel directement bel IIT walla ISB. | Hedhi el ma3louma mel site officiel (bel français): Pour s'inscrire à l'IIT Sfax, vous devez d'abord faire une préinscription en ligne sur le site web de l'université [1… | Recherche ; arabizi | Résolu (faits en français) |
| 18 | Chnouma les documents eli lezemni lel inscription? | للاستجابة على سؤالك عن الوثائق المطلوبة للتسجيل، يجب تقديم نموذج التسجيل، السيرة الذاتية ورسالة الدافعية، شهادة النجاح والدرجات، نسخة من جواز السفر، وإثبات إتقان اللغة [… | Ma l9itech ma3louma rasmiya bech njewbek 3al so2al hedha. Ettasel directement bel IIT walla ISB. IIT : https://iit.tn/ ISB : https://isb.tn/ | Recherche (mobilité ISB) ; réponse en arabe | **Non résolu** : refus |
| 19 | 9adech les frais d'inscription? | فريسة التسجيل لـ IIT Sfax هي 5800 دينار تونسي أو 2900 يورو [3]. | El frais yetbaddlou 7asb el formation. Anou etablissement (IIT wala ISB), anou formation wala cycle, w anou année universitaire? | Montant sans filière ni année ; réponse en arabe | Résolu : question de précision |
| 20 | N7eb na9ra informatique, chnowa les specialites mawjoudin? | الاختصاصات المتاحة في الهندسة informática تشمل: الإدارة والمصيانة للشبكات، تطوير التطبيقات، تخطيط الشبكات، البنوك والالتزام، نشر البرمجيات، وتصميم أنظمة المعلومات [3]. | Hedhi el ma3louma mel site officiel (bel français): Voici les formations mentionnées dans les extraits : - Génie Informatique [1] - Licence Génie Logiciel et Système d'I… | Génération (métiers) ; réponse en arabe | Résolu (faits en français) |
| 21 | Kifech najem netwasel m3a administration? | Ma l9itech ma3louma rasmiya bech njewbek 3al so2al hedha. Ettasel directement bel IIT walla ISB. | Ma 3andich fel documents officiels contact général w m2akked mta3 l'administration. Od5ol lel site officiel: IIT : https://iit.tn/ | Connaissance manquante ; réponse en arabe | Repli sûr : site officiel |

## Questions inédites (16, écrites avant les corrections)

Par moi, pas par de vrais visiteurs ; non utilisées pour régler. Salutations, remerciement,
comparaison, contact et frais en arabe se comportent correctement (refusés ou hasardeux avant).
Défauts qui restent :

- « Et ça coûte combien ? » après le génie civil : seule la hausse de 5 % est citée, aucun montant.
- Pièces pour l'architecture en arabizi : seul le baccalauréat est cité, liste incomplète.
- Génie mécanique en derja : un fragment de menu (« Prepa|Licence|Mastère 611DT ») entre dans la réponse.
- « يعطيك الصحة » reçoit un remerciement en arabe standard, pas en derja.
- « Which marketing degrees » : la remarque « liste incomplète » est confuse.

## Jeu de développement (80 questions)

| | Avant | Après |
|---|---|---|
| Répondues | 56 | 50 |
| Précisions demandées | 0 | 4 |
| Refus | 24 | 26 |
| Questions sans réponse possible auxquelles il a répondu | 5/20 | **0/20** |

Sur les questions qui ont une réponse : 51 répondues avant, 50 après. Trois attentes perdues visent
des pages non publiées (absentes de la base d'aperçu).

## Limites

- **Connaissance manquante**, qu'aucun réglage ne corrige : liste générale des pièces à fournir,
  coordonnées de l'administration, année universitaire des tarifs, liste officielle des formations
  (le catalogue n'en contient que 4). À demander aux établissements puis à publier.
- Les questions « quelles formations ? » donnent une liste partielle : la recherche ne voit que
  quelques pages à la fois. Compléter le catalogue permettrait de répondre sans le modèle.
- **Derja** : le modèle écrit en arabe standard. Non résolu. **Arabizi** : les faits sont en français.
- Erreurs de langue en arabe toujours possibles.
- L'intention est reconnue par mots-clés : une formulation imprévue suit la recherche ordinaire.
