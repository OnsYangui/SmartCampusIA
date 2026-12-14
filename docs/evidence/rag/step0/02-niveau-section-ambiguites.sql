BEGIN READ ONLY;

\echo '=== I. niveau deductible (documents actifs)'
WITH dl AS (
SELECT d.id, i.code AS etab, d.source_uri AS u, d.title AS t,
  CASE
    WHEN d.source_uri ~* 'cycle-preparatoire' THEN 'prepa'
    WHEN d.source_uri ~* '/filieres-ingenieur/' OR d.title ~* 'cycle ing[ée]nieur|^ing[ée]nieur ' THEN 'ingenieur'
    WHEN d.title ~* '^(mast[èe]re?|master)\M' OR d.title ~* '^MBA\M' OR d.source_uri ~* '/(mastere|mmd|mmd-en|program-(minf|mpc|msf|mba)|audit-interne|finance-islamique|finance-dentreprise[^/]*|comptabilite-3|digital-marketing)/' THEN 'mastere'
    WHEN d.title ~* '^licence' OR d.source_uri ~* '/(licences?|program-lba|programme-lba|licence-nationale-en-droit)/' OR d.source_uri ~* '/(big-data|reseaux-et-cybersecurite|systemes-embarques|genie-logiciel-systemes|architecture-2)' THEN 'licence'
    ELSE NULL END AS niveau
FROM documents d JOIN institutions i ON i.id=d.institution_id WHERE d.status='active'
)
SELECT etab, coalesce(niveau,'(aucun : institutionnel, actualite, contact)') AS niveau, count(*) FROM dl GROUP BY 1,2 ORDER BY 1,2;

\echo '=== J. niveau deductible (fragments courants)'
WITH dl AS (
SELECT d.id, i.code AS etab, d.source_uri AS u, d.title AS t,
  CASE
    WHEN d.source_uri ~* 'cycle-preparatoire' THEN 'prepa'
    WHEN d.source_uri ~* '/filieres-ingenieur/' OR d.title ~* 'cycle ing[ée]nieur|^ing[ée]nieur ' THEN 'ingenieur'
    WHEN d.title ~* '^(mast[èe]re?|master)\M' OR d.title ~* '^MBA\M' OR d.source_uri ~* '/(mastere|mmd|mmd-en|program-(minf|mpc|msf|mba)|audit-interne|finance-islamique|finance-dentreprise[^/]*|comptabilite-3|digital-marketing)/' THEN 'mastere'
    WHEN d.title ~* '^licence' OR d.source_uri ~* '/(licences?|program-lba|programme-lba|licence-nationale-en-droit)/' OR d.source_uri ~* '/(big-data|reseaux-et-cybersecurite|systemes-embarques|genie-logiciel-systemes|architecture-2)' THEN 'licence'
    ELSE NULL END AS niveau
FROM documents d JOIN institutions i ON i.id=d.institution_id WHERE d.status='active'
)
SELECT dl.etab, coalesce(dl.niveau,'(aucun)') AS niveau, count(*) AS fragments
FROM document_fragments f JOIN dl ON dl.id=f.document_id WHERE f.is_current GROUP BY 1,2 ORDER BY 1,2;

\echo '=== K. bruit des titres de section (en-tetes de page ISB)'
SELECT count(*) FILTER (WHERE section_title ~* '^(international school of business|school of business|of business|business|international school|school)$') AS entetes_parasites,
       count(*) FILTER (WHERE section_title ~ '^[A-ZÉÈÀÇ0-9 ’''&:\-]{4,}$') AS tout_en_majuscules,
       count(*) AS total
FROM document_fragments WHERE is_current;

\echo '=== L. section semantique deductible du titre de section'
SELECT CASE
  WHEN section_title ~* 'admission|condition|inscription|candidat|dossier' THEN 'admission'
  WHEN section_title ~* 'frais|tarif|co[uû]t|bourse|financ' AND section_title !~* 'finance|financi' THEN 'frais'
  WHEN section_title ~* 'd[ée]bouch|carri[èe]re|m[ée]tier|emploi|avenir professionnel|domaines? d.activit' THEN 'debouches'
  WHEN section_title ~* 'programme|mati[èe]re|module|semestre|cours|enseignement|unit[ée]' THEN 'programme'
  WHEN section_title ~* 'contact|adresse|t[ée]l' THEN 'contact'
  WHEN section_title ~* 'international|mobilit|[ée]change|partenaire' THEN 'international'
  ELSE '(autre / nom de formation / titre libre)' END AS section_semantique, count(*) AS fragments
FROM document_fragments WHERE is_current GROUP BY 1 ORDER BY 2 DESC;

\echo '=== M. formation nommee dans le titre de section (heading numerote avec un nom de formation)'
SELECT count(*) FILTER (WHERE section_title ~* '(g[ée]nie|licence|master|mast[èe]re|ing[ée]nierie)') AS section_nomme_une_formation,
       count(*) AS total
FROM document_fragments WHERE is_current;

\echo '=== N. pages doublons d une meme formation (meme nom apres nettoyage du titre)'
WITH dl AS (
SELECT d.id, i.code AS etab, d.source_uri AS u, d.title AS t,
  CASE
    WHEN d.source_uri ~* 'cycle-preparatoire' THEN 'prepa'
    WHEN d.source_uri ~* '/filieres-ingenieur/' OR d.title ~* 'cycle ing[ée]nieur|^ing[ée]nieur ' THEN 'ingenieur'
    WHEN d.title ~* '^(mast[èe]re?|master)\M' OR d.title ~* '^MBA\M' OR d.source_uri ~* '/(mastere|mmd|mmd-en|program-(minf|mpc|msf|mba)|audit-interne|finance-islamique|finance-dentreprise[^/]*|comptabilite-3|digital-marketing)/' THEN 'mastere'
    WHEN d.title ~* '^licence' OR d.source_uri ~* '/(licences?|program-lba|programme-lba|licence-nationale-en-droit)/' OR d.source_uri ~* '/(big-data|reseaux-et-cybersecurite|systemes-embarques|genie-logiciel-systemes|architecture-2)' THEN 'licence'
    ELSE NULL END AS niveau
FROM documents d JOIN institutions i ON i.id=d.institution_id WHERE d.status='active'
)
SELECT etab, niveau, regexp_replace(lower(t), ' (en tunisie|à sfax|- international school of business).*$','') AS nom_normalise, count(*) AS pages, string_agg(regexp_replace(u,'^https?://(www\.)?',''), '  ') AS urls
FROM dl WHERE niveau IS NOT NULL GROUP BY 1,2,3 HAVING count(*)>1 ORDER BY 1,2,3;

\echo '=== O. memes noms de formation presents a plusieurs niveaux (ambiguite de niveau)'
WITH dl AS (
SELECT d.id, i.code AS etab, d.source_uri AS u, d.title AS t,
  CASE
    WHEN d.source_uri ~* 'cycle-preparatoire' THEN 'prepa'
    WHEN d.source_uri ~* '/filieres-ingenieur/' OR d.title ~* 'cycle ing[ée]nieur|^ing[ée]nieur ' THEN 'ingenieur'
    WHEN d.title ~* '^(mast[èe]re?|master)\M' OR d.title ~* '^MBA\M' OR d.source_uri ~* '/(mastere|mmd|mmd-en|program-(minf|mpc|msf|mba)|audit-interne|finance-islamique|finance-dentreprise[^/]*|comptabilite-3|digital-marketing)/' THEN 'mastere'
    WHEN d.title ~* '^licence' OR d.source_uri ~* '/(licences?|program-lba|programme-lba|licence-nationale-en-droit)/' OR d.source_uri ~* '/(big-data|reseaux-et-cybersecurite|systemes-embarques|genie-logiciel-systemes|architecture-2)' THEN 'licence'
    ELSE NULL END AS niveau
FROM documents d JOIN institutions i ON i.id=d.institution_id WHERE d.status='active'
)
SELECT nom, count(DISTINCT niveau) AS niveaux, string_agg(DISTINCT niveau, ',') AS lesquels FROM (
  SELECT etab, niveau, trim(regexp_replace(regexp_replace(lower(t), '^(licence nationale|licence|mast[èe]re? professionnel|mast[èe]re?|master of science|master|cycle ing[ée]nieur)( en | in | de | d.)?',''), ' (en tunisie|à sfax|- international school of business).*$','')) AS nom
  FROM dl WHERE niveau IS NOT NULL) x
GROUP BY etab, nom HAVING count(DISTINCT niveau)>1 ORDER BY 1;

\echo '=== P. pages sans niveau : liste (institutionnel, evenements)'
WITH dl AS (
SELECT d.id, i.code AS etab, d.source_uri AS u, d.title AS t,
  CASE
    WHEN d.source_uri ~* 'cycle-preparatoire' THEN 'prepa'
    WHEN d.source_uri ~* '/filieres-ingenieur/' OR d.title ~* 'cycle ing[ée]nieur|^ing[ée]nieur ' THEN 'ingenieur'
    WHEN d.title ~* '^(mast[èe]re?|master)\M' OR d.title ~* '^MBA\M' OR d.source_uri ~* '/(mastere|mmd|mmd-en|program-(minf|mpc|msf|mba)|audit-interne|finance-islamique|finance-dentreprise[^/]*|comptabilite-3|digital-marketing)/' THEN 'mastere'
    WHEN d.title ~* '^licence' OR d.source_uri ~* '/(licences?|program-lba|programme-lba|licence-nationale-en-droit)/' OR d.source_uri ~* '/(big-data|reseaux-et-cybersecurite|systemes-embarques|genie-logiciel-systemes|architecture-2)' THEN 'licence'
    ELSE NULL END AS niveau
FROM documents d JOIN institutions i ON i.id=d.institution_id WHERE d.status='active'
)
SELECT etab, count(*) AS pages, string_agg(regexp_replace(u,'^https?://(www\.)?(iit|isb)\.tn/',''), ', ') FROM dl WHERE niveau IS NULL GROUP BY 1;
ROLLBACK;
