# Limites méthodologiques de AUTO-IND (état final de validation, 2026-12-14)

## 1. Faits équivalents entre les tirages A et B (documenté, non rejeté)
Décision : les critères figés (phrase-preuve identique, cosinus de question ≥ 0,75, pages exclues, langue, fuite du développement) sont conservés ; **l'équivalence des faits n'est pas une règle de rejet**.
Audit croisé complet (`audit_cross.py` → `audit-croise-A-B.json`, B 220 contre A 220) :
- phrases-preuves identiques : **0** ; questions de cosinus ≥ 0,75 : **0** (max 0,73) ; cosinus ≥ 0,6 : 34 paires (informatif) ;
- faits équivalents sur une même page attendue (phrase contenue dans l'autre ou recouvrement de mots ≥ 0,6) : **39 paires, 29 questions de B** (≈ 13 % de ses questions avec réponse) ;
- identifiants B concernés : B004, B005, B009, B019, B021, B035, B044, B048, B055, B059, B061, B072, B097, B112, B117, B140, B157, B176, B183, B191, B192, B193, B194, B204, B205, B206, B208, B219, B229.
Conséquence : A et B ne sont pas indépendants au niveau des faits ; la stabilité entre tirages est légèrement surestimée.
**Analyse de sensibilité** : `SENSIBILITE-exclusion-faits-equivalents.json` liste ces 29 identifiants (ils restent dans le jeu principal). Au moment de l'évaluation, refaire chaque mesure de B sans eux ; composition restante de B (191 questions) : réponses par langue {"DERJA": 24, "ARABIZI": 24, "EN": 24, "FR": 33, "AR": 26}. L'analyse au niveau des métriques n'est pas encore faite (aucun benchmark lancé).

## 2. Autres limites
Questions générées par un modèle de 4 milliards de paramètres (origine = IA) ; Derja et arabizi synthétiques, rapportés à part ; fort recouvrement lexical avec les pages ; 71 pages distinctes seulement (ISB 184 questions, IIT 136) ; arabe obtenu par base française + réécriture ; exemples de dialecte rédigés par l'assistant ; pages attendues = pages contenant la phrase-preuve (≤ 3, 9 questions multi-sources) ; diagnostic D incomplet (13 sur 20).
