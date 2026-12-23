-- Busca densa com filtros (RF17, AD-008): exata, em todos os trechos dos documentos elegíveis.
-- Sem ORDER BY pela distância com LIMIT, o planner não tem como usar o HNSW.
-- Uma CTE MATERIALIZED com os elegíveis também seria exata, mas copiaria os vetores.
-- O CAST dá o tipo do parâmetro, que o PostgreSQL não consegue deduzir de um IS NULL.
SELECT t.documento_id, max(1 - (e.vetor <=> :qv)) AS score
FROM {tabela} e
JOIN trecho t ON t.id = e.trecho_id
JOIN documento d ON d.id = t.documento_id
WHERE (CAST(:area AS text) IS NULL OR d.area = :area)
  AND (CAST(:tema AS text) IS NULL OR d.tema = :tema)
  AND (CAST(:ano_de AS int) IS NULL OR d.anoacordao >= :ano_de)
  AND (CAST(:ano_ate AS int) IS NULL OR d.anoacordao <= :ano_ate)
GROUP BY t.documento_id
ORDER BY score DESC, t.documento_id
LIMIT :k
