-- Busca lexical (RF06): termos combinados com OU, ranking por ts_rank_cd, empate por id.
WITH q AS (SELECT replace(plainto_tsquery('pt_unaccent', :consulta)::text, '&', '|')::tsquery AS q)
SELECT d.id, ts_rank_cd(d.tsv, q.q) AS score
FROM documento d, q
WHERE d.tsv @@ q.q
ORDER BY score DESC, d.id
LIMIT :k
