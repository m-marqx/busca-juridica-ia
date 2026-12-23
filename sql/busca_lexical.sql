-- Busca lexical (RF06): termos combinados com OU, ranking por ts_rank_cd, empate por id.
-- Filtros (RF17) antes do LIMIT; o CAST dá o tipo que o PostgreSQL não deduz de um IS NULL.
WITH q AS (SELECT replace(plainto_tsquery('pt_unaccent', :consulta)::text, '&', '|')::tsquery AS q)
SELECT d.id, ts_rank_cd(d.tsv, q.q) AS score
FROM documento d, q
WHERE d.tsv @@ q.q
  AND (CAST(:area AS text) IS NULL OR d.area = :area)
  AND (CAST(:tema AS text) IS NULL OR d.tema = :tema)
  AND (CAST(:ano_de AS int) IS NULL OR d.anoacordao >= :ano_de)
  AND (CAST(:ano_ate AS int) IS NULL OR d.anoacordao <= :ano_ate)
ORDER BY score DESC, d.id
LIMIT :k
