# 03 — RAG — Context

**Gathered:** 2026-12-20
**Spec:** `.specs/features/03-rag/spec.md`
**Status:** Ready for design

---

## Feature Boundary

Gerar respostas citadas a partir de até cinco documentos da busca densa com bge-m3 (AD-011), recusar sem base e medir a precisão das citações e a recusa fora do domínio.

---

## Implementation Decisions

### LLM da geração

- SDK `openai` apontado para o OpenRouter, com modelos gratuitos.
- O usuário indicou dois modelos: Nemotron 3.5 Super VL e GLM 5.3. Em 2026-12-22, trocou o reserva para o Nemotron 3 Ultra (AD-014).
- Ficam em `OPENROUTER_MODEL` (principal) e `OPENROUTER_MODEL_FALLBACK` (reserva).
- Slugs confirmados pelo usuário e presentes em `GET https://openrouter.ai/api/v1/models` em 2026-12-22: `nvidia/nemotron-3.5-super-vl:free` (principal) e `z-ai/glm-5.3:free` (reserva até a troca pelo `nvidia/nemotron-3-ultra-550b-a55b:free`, no mesmo dia).
- Na execução, limitar cada chamada a uma variante `:free`, inclusive a tentativa de reserva e a avaliação com alvo explícito.

### Recuperação (AD-011)

- Padrão: `busca.densa` com bge-m3 e k = 5, com a consulta codificada na GPU e volta para a CPU. Híbrida e e5-base continuam disponíveis como escolha explícita.
- `avaliar` (feature 02) continua codificando consultas na CPU: é o protocolo das tabelas publicadas.

### Agent's Discretion

- Raciocínio do LLM: desligado nos dois Nemotron; no GLM, reserva anterior, que não permite desligar, esforço `low` com limite de tokens maior. Motivo na tabela de premissas da spec.

- A recusa exige igualdade integral com a frase normalizada. As citações só podem apontar para posições presentes no prompt. Respostas e revisões ficam locais e só os resultados agregados são publicados.
- Intervalo mínimo no cliente para cada tentativa remota, inclusive fallback; retomada vinculada à identidade da execução.
- Revisão de 2026-12-21: atendimento mantém fallback; cada avaliação fixa um slug e desabilita fallback. Respostas e revisões de configurações diferentes ficam separadas por `execucao_id` (AD-008).

### Declined / Undiscussed Gray Areas → Assumptions

- Quantidade de contexto por documento, parâmetros de geração, regra para citação não julgada, perguntas fora do domínio e aviso de privacidade: registrados na tabela de premissas da spec.

---

## Specific References

- Limites do OpenRouter para variantes `:free`: 20 req/min; 50 req/dia com menos de 10 créditos comprados, 1.000 req/dia com 10 ou mais (documentação do OpenRouter, via Context7, 2026-12-20). A conta do projeto tem 10 créditos comprados: limite diário de 1.000 confirmado na chave em 2026-12-21.

---

## Deferred Ideas

- Roteador `openrouter/free` como terceira opção automática.
- Avaliar a geração com o BR-TaxQA-R.
