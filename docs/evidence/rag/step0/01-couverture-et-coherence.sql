BEGIN READ ONLY;
\pset format aligned
\echo '=== A. institutions / programmes'
SELECT i.code, i.website, count(p.id) AS programmes, count(*) FILTER (WHERE p.is_active) AS actifs
FROM institutions i LEFT JOIN programs p ON p.institution_id = i.id GROUP BY 1,2 ORDER BY 1;
SELECT i.code, p.type, count(*) FROM programs p JOIN institutions i ON i.id=p.institution_id GROUP BY 1,2 ORDER BY 1,2;
\echo '=== B. documents'
SELECT i.code, d.source_type, d.status, d.review_state,
       (d.published_version IS NOT NULL) AS publie, count(*) AS n,
       count(*) FILTER (WHERE d.program_id IS NULL) AS sans_formation
FROM documents d JOIN institutions i ON i.id=d.institution_id GROUP BY 1,2,3,4,5 ORDER BY 1,2,3,4,5;
\echo '=== C. fragments courants (is_current)'
SELECT i.code, count(*) AS fragments,
       count(*) FILTER (WHERE f.program_id IS NOT NULL) AS avec_formation,
       count(*) FILTER (WHERE f.section_title IS NOT NULL AND f.section_title <> '') AS avec_section,
       count(DISTINCT f.document_id) AS documents,
       count(DISTINCT f.section_title) AS sections_distinctes
FROM document_fragments f JOIN institutions i ON i.id=f.institution_id WHERE f.is_current GROUP BY 1 ORDER BY 1;
\echo '=== C2. fragments visibles a l etudiant (document actif et publie)'
SELECT i.code, count(*) AS fragments,
       count(*) FILTER (WHERE f.program_id IS NOT NULL) AS avec_formation,
       count(*) FILTER (WHERE f.section_title IS NOT NULL AND f.section_title <> '') AS avec_section,
       count(DISTINCT f.document_id) AS documents
FROM document_fragments f JOIN documents d ON d.id=f.document_id
JOIN institutions i ON i.id=f.institution_id
WHERE f.is_current AND d.status='active' AND d.published_version IS NOT NULL
  AND f.document_version = d.published_version
GROUP BY 1 ORDER BY 1;
\echo '=== D. coherence d indexation'
SELECT 'fragment.institution != document.institution' AS controle, count(*) FROM document_fragments f JOIN documents d ON d.id=f.document_id WHERE f.institution_id <> d.institution_id
UNION ALL SELECT 'fragment.program != document.program', count(*) FROM document_fragments f JOIN documents d ON d.id=f.document_id WHERE f.program_id IS DISTINCT FROM d.program_id
UNION ALL SELECT 'fragment courant, version <> document.version', count(*) FROM document_fragments f JOIN documents d ON d.id=f.document_id WHERE f.is_current AND f.document_version <> d.version
UNION ALL SELECT 'fragment courant, version <> published_version (actif)', count(*) FROM document_fragments f JOIN documents d ON d.id=f.document_id WHERE f.is_current AND d.status='active' AND d.published_version IS NOT NULL AND f.document_version <> d.published_version
UNION ALL SELECT 'document actif publie sans fragment courant', count(*) FROM documents d WHERE d.status='active' AND d.published_version IS NOT NULL AND NOT EXISTS (SELECT 1 FROM document_fragments f WHERE f.document_id=d.id AND f.is_current)
UNION ALL SELECT 'fragment courant sans embedding', count(*) FROM document_fragments f WHERE f.is_current AND f.embedding IS NULL
UNION ALL SELECT 'fragment courant, contenu vide', count(*) FROM document_fragments f WHERE f.is_current AND length(trim(f.content))=0
UNION ALL SELECT 'fragments courants (total)', count(*) FROM document_fragments f WHERE f.is_current
UNION ALL SELECT 'fragments non courants (anciennes versions)', count(*) FROM document_fragments f WHERE NOT f.is_current;
\echo '=== D2. modeles d embedding des synchronisations reussies'
SELECT embedding_model, status, count(*) FROM document_syncs GROUP BY 1,2 ORDER BY 1,2;
\echo '=== D3. fragments_count declare vs reel (derniere synchro reussie par document)'
SELECT count(*) AS documents_compares,
       count(*) FILTER (WHERE s.fragments_count <> r.n) AS ecarts
FROM (SELECT DISTINCT ON (document_id) document_id, document_version, fragments_count
      FROM document_syncs WHERE status='succeeded' ORDER BY document_id, document_version DESC, created_at DESC) s
JOIN (SELECT document_id, document_version, count(*) AS n FROM document_fragments GROUP BY 1,2) r
  ON r.document_id=s.document_id AND r.document_version=s.document_version;
\echo '=== E. attribution d etablissement : domaine de la source vs etablissement'
SELECT i.code AS etablissement,
       CASE WHEN d.source_uri ILIKE '%isb.tn%' THEN 'isb.tn' WHEN d.source_uri ILIKE '%iit.tn%' THEN 'iit.tn'
            WHEN d.source_uri ILIKE 'http%' THEN 'autre domaine' ELSE 'fichier (pas d URL)' END AS domaine,
       count(*) AS documents
FROM documents d JOIN institutions i ON i.id=d.institution_id WHERE d.status='active' GROUP BY 1,2 ORDER BY 1,2;
\echo '=== F. sections : valeurs les plus frequentes (fragments courants)'
SELECT coalesce(nullif(section_title,''),'(vide)') AS section, count(*) AS n
FROM document_fragments WHERE is_current GROUP BY 1 ORDER BY 2 DESC LIMIT 25;
\echo '=== G. formations : documents rattaches'
SELECT i.code, p.code AS formation, p.type, count(d.id) AS documents
FROM programs p JOIN institutions i ON i.id=p.institution_id
LEFT JOIN documents d ON d.program_id=p.id AND d.status='active' GROUP BY 1,2,3 ORDER BY 1,4 DESC, 2;
\echo '=== H. ambiguites : noms de formation partages'
SELECT lower(p.name) AS nom, count(*) AS n, string_agg(i.code||':'||p.code, ', ') AS ou
FROM programs p JOIN institutions i ON i.id=p.institution_id GROUP BY 1 HAVING count(*)>1 ORDER BY 2 DESC;
SELECT lower(d.title) AS titre, count(*) AS n, string_agg(DISTINCT i.code, ',') AS etablissements
FROM documents d JOIN institutions i ON i.id=d.institution_id WHERE d.status='active' GROUP BY 1 HAVING count(*)>1 ORDER BY 2 DESC LIMIT 15;
ROLLBACK;
