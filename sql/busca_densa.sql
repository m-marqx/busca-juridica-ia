-- Busca densa (RF07). A tabela vem só de modelos.tabela(slug) (AD-003); o resto é bind.
-- Três partes separadas por ";" + linha em branco: ajustes da transação, vizinhos mais próximos e
-- busca por documento. busca.densa executa a 1ª e a 3ª, com a 2ª embutida; busca.densa_trechos
-- executa a 1ª e a 2ª. Assim o recall do HNSW mede a mesma consulta que a busca usa.
-- SET não aceita bind, e set_config(..., true) vale só até o fim da transação atual.
-- force_custom_plan não favorece nenhum caminho: só obriga a planejar com os ajustes e parâmetros
-- desta transação. Sem ele, o plano genérico de uma consulta preparada na conexão (o psycopg
-- prepara após 5 execuções) sobrevive à troca dos ajustes, e o EXPLAIN mostra outro plano.
SELECT set_config('hnsw.ef_search', :ef_search, true),
       set_config('hnsw.iterative_scan', 'strict_order', true),
       set_config('plan_cache_mode', 'force_custom_plan', true);

SELECT trecho_id, vetor <=> :qv AS dist
FROM {tabela}
ORDER BY vetor <=> :qv
LIMIT :n_trechos;

-- Subconsulta só sobre a tabela de vetores, para o planner usar o HNSW antes do JOIN.
WITH viz AS (
{vizinhos}
)
SELECT t.documento_id, max(1 - viz.dist) AS score
FROM viz JOIN trecho t ON t.id = viz.trecho_id
GROUP BY t.documento_id
ORDER BY score DESC, t.documento_id
LIMIT :k
