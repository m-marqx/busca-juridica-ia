# Validação da feature 06-demo-estatica (T1–T6)

**Data**: 2026-12-24 (rodada 1 de no máximo 3)
**Spec**: `.specs/features/06-demo-estatica/spec.md` (com `design.md`, `tasks.md` e AD-004, 007, 015 e 019 a 022 de `.specs/STATE.md`)
**Intervalo**: `489206f..bfb6554`, 6 commits
**Verificador**: subagente independente (autor ≠ verificador), com a regra "evidência ou zero"

## Veredito: ❌ FAIL

O arquivo publicado e as páginas geradas estão certos. A reprovação vem de cinco critérios escritos na spec cujos testes não percebem o defeito, e de uma mudança pequena no modo ao vivo.

| Parte | Resultado |
| ----- | --------- |
| Critérios de aceite | 25 de 30 com evidência completa; 5 com teste que não discrimina (01.6, 01.12, 02.2, 04.5 e 05.2) |
| Casos de borda | 3 de 4 |
| Dados publicados | Recalculados sem `projeto_b.demo`: nDCG@10, métricas do RAG, sugeridas, notas, citações e documentos conferem |
| Gate | 1.378 testes Python, 84 execuções da demonstração e 465 do modo ao vivo passam; 0 falhas, 0 pulados |
| Sensor | 51 mutantes, 41 mortos, 10 vivos: 5 bloqueiam |
| Lacunas de precisão da spec | 3 |

---

## O que bloqueia

| # | Lacuna | Onde | Correção |
| - | ------ | ---- | -------- |
| 1 | **DEMO-01.12.** "A primeira pergunta fora do domínio que terminou em recusa": trocar por "a primeira pergunta fora do domínio" não derruba nenhum teste, porque na fixture as dez recusam | `src/projeto_b/demo.py:188`; `tests/integration/test_exportar_demo.py:215` | Um teste em que `fora-01` não recusa e a sugerida é `fora-02`; outro em que nenhuma recusa, com o erro da linha 189 |
| 2 | **DEMO-02.2.** Aceitar "CC BY 4.0" em qualquer lugar do arquivo, e não em `metadados.atribuicao`, não derruba nenhum teste | `scripts/checar_artefatos.py`, `_tem_licenca`; `tests/unit/test_checar_artefatos.py:231-237` | Um caso com a frase fora de `metadados.atribuicao` |
| 3 | **DEMO-04.5.** Sem `order: 1` no CSS, o nDCG@10 do BM25 vai para baixo dos dez cartões da densa, e o teste passa: `toBeVisible` não diz se o elemento está na tela | `web/app/globals.css:483`; `web/e2e-demo/consulta.spec.ts:135` | Depois de rolar até o botão, exigir os dois nDCG@10 com `toBeInViewport` |
| 4 | **DEMO-01.4 e 01.6.** Sem a conferência de documento ausente do banco, nenhum teste falha, e o arquivo sairia com um id sem o texto em `documentos` | `src/projeto_b/demo.py:161` | Uma resposta com um documento que não está no banco: código 1 e arquivo anterior intacto |
| 5 | **DEMO-05.2.** "A nota do gabarito para aquela pergunta": usar em todas as respostas o gabarito da pergunta 101 não derruba nenhum teste, porque a 101 é a única resposta do G3 que os testes abrem | `web/app/perguntar/[id]/page.demo.tsx:25`; `web/e2e-demo/perguntar.spec.ts:38-64` | Conferir as notas dos cartões também numa segunda resposta. A 128 cita acórdãos julgados e não julgados |
| 6 | **Modo ao vivo mudou.** Numa página inexistente, a navegação agora marca "Busca" como página atual (`aria-current="page"`). Em `489206f` nenhum link seria marcado, porque o arquivo comparava o caminho por igualdade (leitura do código; só o 404 de HEAD foi aberto). O objetivo da spec é que esse modo "continua igual". O 404 da demonstração tem o mesmo erro | `web/components/Navegacao.tsx:17` | Marcar "Busca" só em `/` e em `/consulta/…`; testar o 404 dos dois modos |

As lacunas 1 a 5 são de teste: o código atual faz o que a spec pede. A 6 é um defeito de código, de gravidade baixa.

---

## Critérios de aceite

`I/` é `tests/integration/test_exportar_demo.py`, `U/` é `tests/unit/`, `E/` é `web/e2e-demo/`. "Dados" é o recálculo independente da próxima seção.

### DEMO-01: exportar os dados

| AC | Resultado exigido | Evidência | Situação |
| -- | ----------------- | --------- | -------- |
| 1 | 150 consultas, até 10 resultados, pelas funções do `avaliar` | `I/:102-119`: as listas são iguais às de `avaliacao._buscador`. Dados: 150 consultas, 300 listas com 10 | ✅ |
| 2 | `posicao` de 1 em diante, `score` com 4 casas, `nota` de 0 a 3 ou `null` | `I/:110-119` e `:123` (`vistas == {3, 0, None}`) | ✅ |
| 3 | `gabarito` completo e `ndcg10` × 100 com uma casa | `I/:120-126` | ✅ |
| 4 | Cada acórdão uma vez, com os oito campos; nenhum outro | `I/:139` (conjunto igual ao usado), `:146-159` (301, 300 e nenhuma palavra). Falta o documento ausente do banco | ⚠️ lacuna 4 |
| 5 | 60 respostas da execução publicada, sem LLM nem chave | `I/:84-86` (sem chave e sem cache), `:163-188` (outra execução não entra). Dados: 50 + 10 | ✅ |
| 6 | Código 1, motivo e arquivo anterior intacto | `I/:244-263`, sete casos. Falta o documento ausente do banco | ❌ lacuna 4 |
| 7 | nDCG@10 recalculado só do JSON, limites 4 e 0,5, seis linhas, código 1 fora do limite | `U/test_demo.py:137-141`, `:144-164` (no limite e logo acima, dos dois lados), `:167-187` (ordem e ideal do gabarito); `I/:273-286` | ✅ |
| 8 | Cinco métricas das respostas iguais às publicadas | `U/test_demo.py:201-217`; `I/:270` | ✅ |
| 9 | Metadados e `-dirty` | `I/:195-209` (dicionário inteiro), `:296-321` (arquivo novo não conta, mudança em rastreado conta) | ✅ |
| 10 | Tamanho em bytes e caminho de publicação | `I/:217-218` | ✅ |
| 11 | Mediana por grupo, desempate por id numérico, erro sem vitória ou derrota | `U/test_demo.py:34-68`; `I/:210-214` | ✅ |
| 12 | Duas do G3 e a primeira fora do domínio que recusou | `I/:215` confere o resultado, mas não a condição de recusa | ❌ lacuna 1 |

O AC 4 conta como completo na soma: a parte que falta é a falha pedida no AC 6.

### DEMO-02: publicar no git

| AC | Evidência | Situação |
| -- | --------- | -------- |
| 1 | `U/test_checar_artefatos.py:215-228`: sem corpus, com corpus e por commits; três caminhos vizinhos barrados | ✅ |
| 2 | `:231-245`: chave barrada; licença errada, ausente ou arquivo ilegível barrados. O lugar da licença não é conferido | ❌ lacuna 2 |

### DEMO-03: modo de demonstração

| AC | Evidência | Situação |
| -- | --------- | -------- |
| 1 | `E/site.spec.ts:55-69`: 210 páginas com 200 num servidor de arquivos. Sem a variável, o build lista só `/`, `/_not-found` e `/perguntar`, gera `.next/standalone` e não cria `out/`; 465 testes passam no `npm start` | ✅ |
| 2 | `E/site.spec.ts:15-41`: texto exato, link, licença, data e commit em seis páginas, a 404 inclusive. As âncoras `#como-rodar`, `#rag` e `#resultados` existem no README | ✅ |
| 3 | `E/demo.ts:9-22` (método, status e erro) sobre `web/e2e/api.ts:24-37` (origem). Nenhum recurso externo nos HTML e CSS de `out/` | ✅ |

### DEMO-04: comparar uma consulta

| AC | Evidência (`E/consulta.spec.ts`) | Situação |
| -- | -------------------------------- | -------- |
| 1 | `:11-40`: seis links, linha inteira de cada um, regra e contagem | ✅ |
| 2 | `:42-68` e `:70-77`: três grupos com todos os textos, nenhum `input` nem `textarea`, abertura por teclado | ✅ |
| 3 | `:98-106`: nDCG@10 e títulos na ordem da busca, em três consultas | ✅ |
| 4 | `:103-113`: todos os campos. A consulta 112 tem as notas 0, 1, 2, 3 e não julgado; a 51 e a 68 têm excertos cortados e inteiros | ✅ |
| 5 | `:127-149`: uma lista por vez. "À vista" é conferido só com `toBeVisible` | ❌ lacuna 3 |
| 6 | `:151-166`: as cinco linhas e a frase sobre o OpenAI.large. Os valores são os de `results/metricas.csv` e `results/artigo.csv` | ✅ |

### DEMO-05: ler uma resposta

| AC | Evidência (`E/perguntar.spec.ts`) | Situação |
| -- | --------------------------------- | -------- |
| 1 | `:7-36`: três sugeridas, dois grupos com 50 e 10 | ✅ |
| 2 | `:38-64` (foco, título, nota e campos de cada cartão) e `:66-75` (teclado), só na resposta 101 | ❌ lacuna 5 |
| 3 | `:77-86`: frase exata da recusa e nenhum cartão | ✅ |
| 4 | `:88-95`: nome do modelo e origem dos acórdãos, na lista e na resposta | ✅ |

### DEMO-06: deploy e documentação

| AC | Evidência | Situação |
| -- | --------- | -------- |
| 1 | `web/vercel.json:3-5`. O gate rodou o `buildCommand` lido desse arquivo e gerou `out/` com 214 páginas `index.html` | ✅ |
| 2 | README, "Demonstração estática": passos na Vercel, como regenerar e o que ela não faz | ✅ |
| 3 | `.github/workflows/ci.yml:75-95`: job `demo`, com `playwright.demo.config.ts`, que herda os três navegadores. Os outros jobs não mudaram. Não executado: a branch é só local | ✅ no arquivo |

### Casos de borda

- [x] Menos de 10 resultados: no mini-corpus, o BM25 devolve de 1 a 7, e `I/:119` compara as listas inteiras. Nenhuma lista publicada tem menos de 10.
- [x] Consulta que não existe: `E/site.spec.ts:68` (404) e `:71-77` (link para o início).
- [ ] Campos nulos: área, tema, número e ano têm teste no modo ao vivo (`web/e2e/busca.spec.ts:101-108`), com o mesmo cartão. **O colegiado nulo não tem.** Não bloqueia: nenhum dos 16.045 acórdãos do corpus tem colegiado vazio.
- [x] 320 px sem rolagem horizontal: `E/site.spec.ts:43-52`, seis páginas, com os excertos abertos.

---

## Recálculo independente

O script lê só `web/demo/juristcu.json` e não importa `projeto_b`. Usa ganho linear, desconto `log2(posição + 1)` e o ideal com as dez maiores notas de todo o `gabarito`.

| Busca | Grupo | Recalculado | `results/metricas.csv` | Diferença | Limite |
| ----- | ----- | ---: | ---: | ---: | ---: |
| Densa | G1 | 43,3 | 43,3 | 0,0 | 4,0 |
| Densa | G2 | 61,4 | 60,1 | +1,3 | 4,0 |
| Densa | G3 | 62,0 | 63,7 | −1,7 | 4,0 |
| BM25 | G1 | 28,2 | 28,2 | 0,0 | 0,5 |
| BM25 | G2 | 56,1 | 56,1 | 0,0 | 0,5 |
| BM25 | G3 | 53,0 | 53,0 | 0,0 | 0,5 |

- **nDCG@10 por consulta:** os 300 valores são iguais aos do arquivo.
- **RAG:** `precisao_citacoes` 77,8, `pct_citacoes_nao_julgadas` 21,0, `pct_sem_citacao` 0,0, `pct_recusa_g3` 0,0 e `recusas_fora_dominio` 10/10, iguais às publicadas para o modelo principal.
- **Sugeridas:** 10, 11, 92, 94, 128 e 101; perguntas 101, 128 e `fora-01`. Iguais às do arquivo. A densa vence em 109 consultas, empata em 3 e perde em 38.
- **Nota 0 e `null`:** 3 resultados com nota 0 e 1.781 com `null`. Todos conferem com o `gabarito`, e o `gabarito` é igual ao `qrel.csv` do dataset.
- **Documentos:** 1.642 ids, sem chave repetida, sem falta e sem sobra. Metadados, enunciado e excerto conferem com o `doc.csv`. O maior excerto tem 300 palavras, e 1.375 estão cortados.
- **Citações:** as 162 apontam para `documentos[n - 1]`, e os `[n]` do texto são os mesmos das citações. As 60 respostas são iguais às do `rag_respostas.jsonl`.
- **Origem:** o arquivo é idêntico a `data/resultados/juristcu.json`; o commit gravado, `80a4458`, não tem `-dirty`, e o exportador não mudou depois dele.
- **Páginas geradas:** os 3.000 cartões das 150 consultas e os 162 das respostas mostram a nota, os campos, o score e o excerto do arquivo.

---

## Gate

Python na árvore real; interface numa cópia de `bfb6554`, um modo por vez.

| Comando | Resultado |
| ------- | --------- |
| `ruff check .` e `ruff format --check .` | exit 0, 98 arquivos |
| `pytest tests/unit -q` | 747 passam |
| `pytest tests/integration -q` | 631 passam (260 s) |
| `npm run lint` | exit 0 |
| `NEXT_PUBLIC_MODO=demo npm run build` | exit 0, 214 páginas |
| `npx playwright test -c playwright.demo.config.ts` | 84 passam, 28 por navegador |
| `npm run build` e `npx playwright test`, sem a variável | 465 passam, 155 por navegador |
| `checar_artefatos.py` | 217 arquivos, 0 violações |
| `checar_artefatos.py --commits 489206f..HEAD --corpus data/raw` | 44 arquivos, 0 violações |
| `checar_artefatos.py --corpus data/raw` | 4 achados em `tests/fixtures/mini/doc.csv`, conhecidos |

- **Testes antes da feature:** 1.333 em Python. Agora são 1.378, 45 a mais, e nenhum pulado.
- **Asserções enfraquecidas:** nenhuma. O diff só acrescenta linhas em `tests/`, e `web/e2e/` não mudou.
- **Modo ao vivo:** com a API simulada, busca e pergunta a 1280 e 375 px saem idênticas, pixel a pixel, em `489206f` e em HEAD. A diferença da lacuna 6 só aparece no 404, que essas capturas não cobrem.

---

## Sensor

Rodou numa cópia descartável no scratchpad, já removida. Antes dos mutantes, os testes sem mutação passaram e `projeto_b.__file__` apontava para a cópia. Os da interface tiveram build novo e a suíte da demonstração no Chromium.

| # | Mutação | Resultado |
| - | ------- | --------- |
| P1 | `demo.py`: limite com `<` no lugar de `<=` | Morto |
| P2 | BM25 com o limite da densa | Morto |
| P3 | Mediana com `n // 2` | Morto |
| P4 | Desempate por id como texto | Morto |
| P5 | Empate conta como vitória | Morto |
| P6 | Sem comparar as métricas das respostas | Morto |
| P7 | Conferência usa o `ndcg10` gravado, sem recalcular | Morto |
| P8 | Troca o arquivo mesmo com falha | Morto |
| P9 | Sem conferir a citação | Morto |
| P10 | Nota 0 vira `null` | Morto |
| P11 | Excerto de 300 palavras marcado como cortado | Morto |
| **P12** | Confere o objeto em memória, sem reler o arquivo | **Vivo, não bloqueia**: o resultado é o mesmo com JSON |
| P13 | Sem conferir a pergunta | Morto |
| P14 | Sem comparar o documento com o corpus | Morto |
| P15 | Sem a conferência com `results/` | Morto |
| P16 | Respostas de qualquer execução | Morto |
| **P17** | Sugere a primeira fora do domínio, mesmo sem recusa | **Vivo, bloqueia** (lacuna 1) |
| P18 | Exporta documentos não usados | Morto |
| **P19** | `citacoes_invalidas` sempre 0 | **Vivo, não bloqueia**: a spec não cita o campo |
| **P20** | Sem conferir documento ausente do banco | **Vivo, bloqueia** (lacuna 4) |
| A1 | `checar_artefatos.py`: exceção pelo nome do arquivo | Morto |
| A2 | Exceção para a pasta `web/demo/` | Morto |
| **A3** | Licença aceita em qualquer lugar do arquivo | **Vivo, bloqueia** (lacuna 2) |
| A4 | Chave de API aceita no arquivo da demonstração | Morto |
| A5 | Sem exigir a licença | Morto |
| **A6** | Caminho comparado sem maiúsculas | **Vivo, não bloqueia**: exige uma pasta com outro nome |
| W1 | Nota 0 exibida como "Não julgado" | Morto |
| W2 | Lista do BM25 na coluna da densa | Morto |
| W3 | Duas listas em tela estreita | Morto |
| W4 | Recusa tratada como resposta comum | Morto |
| **W5** | Nota 0 vira "Não julgado" só nos cartões das respostas | **Vivo, não bloqueia**: nenhuma citação publicada tem nota 0 |
| W6 | Cartões das respostas sempre "Não julgado" | Morto |
| W7 | `next.config.ts` sem `trailingSlash` | Morto |
| **W8** | Colegiado nulo sem "Não informado" | **Vivo, não bloqueia** (ver Casos de borda) |
| W9 | Numeração invertida | Morto |
| W10 | Todo excerto marcado como cortado | Morto |
| W11 | Commit errado no rodapé | Morto |
| W12 | Tocar no botão ativo esconde as duas listas | Morto |
| W13 | Contagem de derrotas errada | Morto |
| W15 | OpenAI.large com outro valor no G3 | Morto |
| W16 | Empate contado como vitória do BM25 | Morto |
| **W17** | Notas sempre do gabarito da pergunta 101 | **Vivo, bloqueia** (lacuna 5) |
| W18 | Sem o nome do LLM | Morto |
| W19 | Recusa sem a frase | Morto |
| W20 | Coluna inteira some em tela estreita | Morto |
| W21 | Cartões das respostas sem nota nem colegiado | Morto |
| **W23** | nDCG@10 do BM25 abaixo dos cartões da densa em tela estreita | **Vivo, bloqueia** (lacuna 3) |
| W24 | Sugeridas com pré-carga de links | Morto |
| W25 | Vencedor trocado na lista de sugeridas | Morto |
| W26 | Aviso aponta para outra seção do README | Morto |
| W27 | 404 leva às perguntas, e não ao início | Morto |

W14 e W22 não foram executados: eram trocas sem efeito.

---

## Lacunas de precisão da spec

1. **DEMO-04.5:** "sempre à vista" não diz se vale durante a rolagem. Hoje os dois valores ficam juntos, acima da lista, e somem quando a pessoa desce pelos cartões.
2. **DEMO-01.12:** a spec não diz o que fazer se nenhuma pergunta fora do domínio terminar em recusa. O código sai com erro.
3. **DEMO-01.8:** a lista tem cinco métricas, e o comando também exige `n_g3` igual. É mais rígido que o pedido e não atrapalha.

---

## Qualidade do código

| Princípio | Situação |
| --------- | -------- |
| Mínimo de código, sem opções além do pedido | ✅ |
| Buscas e métricas pelas funções existentes (AD-004) | ✅ |
| Nenhuma mudança em busca, corpus, `results/` ou chamada ao LLM | ✅ |
| Mudanças só onde a feature precisa | ⚠️ `Navegacao.tsx` mudou o 404 do modo ao vivo |
| Testes ligados a critérios | ✅ |
| Guias seguidos | AD-006 e a matriz de `tasks.md` |

O AD-022 e o `design.md` dizem que o código da demonstração não entra no pacote do modo ao vivo. Vale para as rotas. O texto e a tabela que a demonstração acrescenta a `PorQueBgeM3.tsx` entram, porque o componente é compartilhado. Não aparece na tela; é só uma frase a ajustar.

---

## O que não foi verificado

- O deploy na Vercel e o job `demo` do CI: a branch não foi enviada.
- `exportar-demo` no banco real: não foi executado de novo. A conferência partiu do arquivo publicado.
- Os mutantes da interface no Firefox e no WebKit: rodaram só no Chromium.
- O build em Linux e a versão do Node na Vercel. Os testes rodaram no Windows, com o Node 22.11.0.
- Leitor de tela e celular reais.

---

## Rastreabilidade

`spec.md` não foi alterado. Situação sugerida:

| Requisito | Situação sugerida |
| --------- | ----------------- |
| DEMO-01 | Precisa de correção (lacunas 1 e 4) |
| DEMO-02 | Precisa de correção (lacuna 2) |
| DEMO-03 | Verificado; falta a lacuna 6, do modo ao vivo |
| DEMO-04 | Precisa de correção (lacuna 3) |
| DEMO-05 | Precisa de correção (lacuna 5) |
| DEMO-06 | Verificado, menos o CI e o deploy em execução |
