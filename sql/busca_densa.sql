-- Busca densa (RF07). {tabela} vem só de modelos.tabela(slug) (AD-003); o resto é bind.
-- Dois comandos separados por ";" + linha em branco: busca.densa executa um de cada vez.
-- SET não aceita bind, e set_config(..., true) vale só até o fim da transação atual.
SELECT set_config('hnsw.ef_search', :ef_search, true),
       set_config('hnsw.iterative_scan', 'strict_order', true);

-- Subconsulta só sobre a tabela de vetores, para o planner usar o HNSW antes do JOIN.
WITH viz AS (
  SELECT trecho_id, vetor <=> :qv AS dist
  FROM {tabela}
  ORDER BY vetor <=> :qv
  LIMIT :n_trechos
)
SELECT t.documento_id, max(1 - viz.dist) AS score
FROM viz JOIN trecho t ON t.id = viz.trecho_id
GROUP BY t.documento_id
ORDER BY score DESC, t.documento_id
LIMIT :k
