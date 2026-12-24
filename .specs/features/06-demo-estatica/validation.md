# Validação da feature 06-demo-estatica (T1–T6)

**Data**: 2026-12-24 (rodadas 1 e 2 de no máximo 3)
**Spec**: `.specs/features/06-demo-estatica/spec.md` (com `design.md`, `tasks.md` e AD-004, 007, 015 e 019 a 022 de `.specs/STATE.md`)
**Intervalo**: `5b38518..7bd3d70`, 7 commits (rodada 1 até `cfb2b56`; rodada 2 em `cfb2b56..7bd3d70`)
**Verificador**: subagente independente (autor ≠ verificador), com a regra "evidência ou zero"

**Rodadas**:
- Rodada 1, em `cfb2b56`: ❌ FAIL. Dados e páginas certos, mas cinco critérios da spec tinham testes que não percebiam o defeito, e o menu do modo ao vivo mudou na página 404.
- Depois do PASS, a branch foi rebaseada sobre `main` (`5b38518`), que já tinha a feature 05 com o mesmo conteúdo. Os ids de commit deste relatório são os novos. O JSON foi exportado de novo no commit rebaseado: só `gerado_em` e `commit` mudaram, e o blob `2201586`, citado abaixo, é o de antes. O código não mudou. Os testes da demonstração passaram de novo (87).
- Rodada 2, em `7bd3d70`: ✅ PASS. As seis lacunas foram fechadas, e os testes novos matam os cinco mutantes que bloqueavam.

## Veredito: ✅ PASS

| Parte | Resultado |
| ----- | --------- |
| Critérios de aceite | 30 de 30 com evidência |
| Casos de borda | 3 de 4; falta teste para o colegiado nulo, que não existe no corpus |
| Dados publicados | `web/demo/juristcu.json` não mudou desde a rodada 1 (mesmo blob, `2201586`), então o recálculo continua valendo |
| Gate | 1.382 testes Python, 87 execuções da demonstração e 468 do modo ao vivo passam; 0 falhas, 0 pulados |
| Sensor | Rodada 1: 51 mutantes, 41 mortos. Rodada 2: 17 mutantes (5 repetidos), 15 mortos. Nenhum vivo bloqueia |
| Lacunas de precisão da spec | As 3 da rodada 1 foram fechadas na spec |

---

## Rodada 2

| Lacuna da rodada 1 | Correção | Prova |
| ------------------ | -------- | ----- |
| DEMO-01.12: recusa não testada | `I/:222-231`, com `fora-01` sem recusa, e `I/:276`, com nenhuma | P17 e P22 mortos |
| DEMO-02.2: lugar da licença não testado | `U/test_checar_artefatos.py:231-245`, com a licença certa em dois lugares errados | A3 morto |
| DEMO-04.5: posição do nDCG@10 não testada | `E/consulta.spec.ts:132-142`, com `toBeInViewport({ ratio: 1 })` nos dois | W23 e N4 mortos |
| DEMO-01.4 e 01.6: documento ausente do banco | `I/:275` | P20 morto |
| DEMO-05.2: só uma resposta do G3 aberta | `E/perguntar.spec.ts:39-69`, com as perguntas 101 e 128 | W17 morto |
| Menu marcava "Busca" no 404 | `web/components/Navegacao.tsx:18-21`: no modo ao vivo, a comparação voltou a ser por igualdade. Testes em `web/e2e/navegacao.spec.ts:380-392` e `E/site.spec.ts:27` | L2 e N1 mortos |

**Páginas 404 da demonstração, abertas à mão:** `/404.html`, `/nao-existe`, `/consulta/999/` e `/perguntar/xyz/` não marcam nenhum link e não dão erro de JavaScript. `/consulta/10/` marca "Busca" e `/perguntar/101/` marca "Pergunta".

**Mudanças na spec:**

| Critério | Mudança | Avaliação |
| -------- | ------- | --------- |
| 01.8 | Entrou `n_g3` | Mais rígido; o código já exigia |
| 01.12 | Sem nenhuma recusa, é erro com código 1 | Mais rígido, e testado |
| 03.1 | "As mesmas rotas e o mesmo menu" | Mais rígido, e testado |
| 04.5 | "Sempre à vista" virou "ficam juntos, acima da lista, com qualquer uma das duas aberta" | Legítimo: troca uma frase ambígua por uma posição que dá para testar, e o texto novo reprova W23. Mas deixa explícito que os valores **não** acompanham a rolagem. Se o usuário queria isso, é um pedido novo |

**Sensor da rodada 2**, em cópia descartável já removida. Os da interface tiveram build novo e a suíte do modo, no Chromium.

| # | Mutação | Resultado |
| - | ------- | --------- |
| P17, P20, A3, W17, W23 | Os cinco que bloqueavam a rodada 1 | Mortos |
| P21 | `n_g3` fora da comparação | Morto |
| P22 | Sem o erro quando nenhuma pergunta recusa | Morto |
| P23 | `score` com 3 casas | Morto |
| N1 | Menu da demonstração volta à regra da rodada 1 | Morto por `/404.html` |
| N2 | Página de consulta não marca "Busca" | Morto |
| N3 | Páginas de pergunta não marcam "Pergunta" | Morto |
| N4 | Os dois nDCG@10 depois da lista | Morto |
| N5 | Data do rodapé em outro fuso | Morto |
| N6 | Cada grupo da lista com as 150 consultas | Morto |
| L2 | Menu do modo ao vivo volta à regra da rodada 1 | Morto por `navegacao.spec.ts:380` |
| **L1** | O modo ao vivo usa a regra da demonstração | **Vivo, equivalente**: o 404 já chega pronto do servidor sem marca, e a hidratação do React não acrescenta o atributo |
| **L3** | O modo ao vivo sem pré-carga de links | **Vivo, não bloqueia**: a spec fala em rotas e menu, e a navegação funciona igual, só sem a pré-carga (`Navegacao.tsx:14`) |

**Aberto, sem bloquear:** os vivos P12, P19, A6, W5 e W8 da rodada 1, o L3 e o teste do colegiado nulo (`web/components/Cartao.tsx:50`).

---

## Critérios de aceite

Linhas de `7bd3d70`. `I/` é `tests/integration/test_exportar_demo.py`, `U/` é `tests/unit/`, `E/` é `web/e2e-demo/`. "Dados" é o recálculo independente da próxima seção.

### DEMO-01: exportar os dados

| AC | Resultado exigido | Evidência | Situação |
| -- | ----------------- | --------- | -------- |
| 1 | 150 consultas, até 10 resultados, pelas funções do `avaliar` | `I/:102-119`: as listas são iguais às de `avaliacao._buscador`. Dados: 150 consultas, 300 listas com 10 | ✅ |
| 2 | `posicao` de 1 em diante, `score` com 4 casas, `nota` de 0 a 3 ou `null` | `I/:110-119` e `:123` (`vistas == {3, 0, None}`) | ✅ |
| 3 | `gabarito` completo e `ndcg10` × 100 com uma casa | `I/:120-126` | ✅ |
| 4 | Cada acórdão uma vez, com os oito campos; nenhum outro | `I/:139` (conjunto igual ao usado), `:146-159` (301, 300 e nenhuma palavra). Documento ausente do banco: `:275` | ✅ |
| 5 | 60 respostas da execução publicada, sem LLM nem chave | `I/:84-86` (sem chave e sem cache), `:163-188` (outra execução não entra). Dados: 50 + 10 | ✅ |
| 6 | Código 1, motivo e arquivo anterior intacto | `I/:265-286`, nove casos, com o documento ausente do banco | ✅ |
| 7 | nDCG@10 recalculado só do JSON, limites 4 e 0,5, seis linhas, código 1 fora do limite | `U/test_demo.py:137-141`, `:144-164` (no limite e logo acima, dos dois lados), `:167-187` (ordem e ideal do gabarito); `I/:289-309` | ✅ |
| 8 | Seis métricas das respostas iguais às publicadas | `U/test_demo.py:201-217`; `I/:293` | ✅ |
| 9 | Metadados e `-dirty` | `I/:195-209` (dicionário inteiro), `:319-344` (arquivo novo não conta, mudança em rastreado conta) | ✅ |
| 10 | Tamanho em bytes e caminho de publicação | `I/:217-218` | ✅ |
| 11 | Mediana por grupo, desempate por id numérico, erro sem vitória ou derrota | `U/test_demo.py:34-68`; `I/:210-214` | ✅ |
| 12 | Duas do G3 e a primeira fora do domínio que recusou | `I/:215`; `:222-231` (a primeira não recusa) e `:276` (nenhuma recusa) | ✅ |

### DEMO-02: publicar no git

| AC | Evidência | Situação |
| -- | --------- | -------- |
| 1 | `U/test_checar_artefatos.py:215-228`: sem corpus, com corpus e por commits; três caminhos vizinhos barrados | ✅ |
| 2 | `:231-253`: chave barrada; licença errada, fora de `metadados.atribuicao`, ausente ou arquivo ilegível barrados | ✅ |

### DEMO-03: modo de demonstração

| AC | Evidência | Situação |
| -- | --------- | -------- |
| 1 | `E/site.spec.ts:58-72`: 210 páginas com 200 num servidor de arquivos. Sem a variável, o build lista só `/`, `/_not-found` e `/perguntar`, gera `.next/standalone` e não cria `out/`; 468 testes passam no `npm start`. Menu: `web/e2e/navegacao.spec.ts:380-392` | ✅ |
| 2 | `E/site.spec.ts:16-44`: texto exato, link, licença, data e commit em seis páginas, a 404 inclusive. As âncoras `#como-rodar`, `#rag` e `#resultados` existem no README | ✅ |
| 3 | `E/demo.ts:9-22` (método, status e erro) sobre `web/e2e/api.ts:24-37` (origem). Nenhum recurso externo nos HTML e CSS de `out/` | ✅ |

### DEMO-04: comparar uma consulta

| AC | Evidência (`E/consulta.spec.ts`) | Situação |
| -- | -------------------------------- | -------- |
| 1 | `:11-40`: seis links, linha inteira de cada um, regra e contagem | ✅ |
| 2 | `:42-68` e `:70-77`: três grupos com todos os textos, nenhum `input` nem `textarea`, abertura por teclado | ✅ |
| 3 | `:98-106`: nDCG@10 e títulos na ordem da busca, em três consultas | ✅ |
| 4 | `:103-113`: todos os campos. A consulta 112 tem as notas 0, 1, 2, 3 e não julgado; a 51 e a 68 têm excertos cortados e inteiros | ✅ |
| 5 | `:127-151`: uma lista por vez, e os dois nDCG@10 inteiros na mesma tela, junto dos botões, com qualquer uma aberta | ✅ |
| 6 | `:153-168`: as cinco linhas e a frase sobre o OpenAI.large. Os valores são os de `results/metricas.csv` e `results/artigo.csv` | ✅ |

### DEMO-05: ler uma resposta

| AC | Evidência (`E/perguntar.spec.ts`) | Situação |
| -- | --------------------------------- | -------- |
| 1 | `:7-36`: três sugeridas, dois grupos com 50 e 10 | ✅ |
| 2 | `:39-69` (foco, título, nota e campos de cada cartão, nas perguntas 101 e 128) e `:71-80` (teclado) | ✅ |
| 3 | `:82-91`: frase exata da recusa e nenhum cartão | ✅ |
| 4 | `:93-100`: nome do modelo e origem dos acórdãos, na lista e na resposta | ✅ |

### DEMO-06: deploy e documentação

| AC | Evidência | Situação |
| -- | --------- | -------- |
| 1 | `web/vercel.json:3-5`. O gate rodou o `buildCommand` lido desse arquivo e gerou `out/` com 214 páginas `index.html` | ✅ |
| 2 | README, "Demonstração estática": passos na Vercel, como regenerar e o que ela não faz | ✅ |
| 3 | `.github/workflows/ci.yml:75-95`: job `demo`, com `playwright.demo.config.ts`, que herda os três navegadores. Os outros jobs não mudaram. Não executado: a branch é só local | ✅ no arquivo |

### Casos de borda

- [x] Menos de 10 resultados: no mini-corpus, o BM25 devolve de 1 a 7, e `I/:119` compara as listas inteiras. Nenhuma lista publicada tem menos de 10.
- [x] Consulta que não existe: `E/site.spec.ts:71` (404) e `:74-80` (link para o início).
- [ ] Campos nulos: área, tema, número e ano têm teste no modo ao vivo (`web/e2e/busca.spec.ts:101-108`), com o mesmo cartão. **O colegiado nulo não tem.** Não bloqueia: nenhum dos 16.045 acórdãos do corpus tem colegiado vazio.
- [x] 320 px sem rolagem horizontal: `E/site.spec.ts:46-55`, seis páginas, com os excertos abertos.

---

## Recálculo independente

Feito na rodada 1. O arquivo é o mesmo na rodada 2.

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
- **Origem:** o arquivo é idêntico a `data/resultados/juristcu.json`; o commit gravado, `995c1ee`, não tem `-dirty`, e o exportador não mudou depois dele.
- **Páginas geradas:** os 3.000 cartões das 150 consultas e os 162 das respostas mostram a nota, os campos, o score e o excerto do arquivo.

---

## Gate

Em `7bd3d70`, na árvore real, um modo por vez. A pasta `web/.next` ficou com o build do modo ao vivo.

| Comando | Resultado |
| ------- | --------- |
| `ruff check .` e `ruff format --check .` | exit 0, 98 arquivos |
| `pytest tests/unit -q` | 748 passam |
| `pytest tests/integration -q` | 634 passam (258 s) |
| `npm run lint` | exit 0 |
| `NEXT_PUBLIC_MODO=demo npm run build` | exit 0, 214 páginas |
| `npx playwright test -c playwright.demo.config.ts` | 87 passam, 29 por navegador |
| `npm run build` e `npx playwright test`, sem a variável | 468 passam, 156 por navegador |
| `checar_artefatos.py` | 218 arquivos, 0 violações |
| `checar_artefatos.py --commits origin/main..HEAD --corpus data/raw` | 182 arquivos, 0 violações |
| `checar_artefatos.py --corpus data/raw` | 4 achados em `tests/fixtures/mini/doc.csv`, conhecidos |

- **Testes antes da feature:** 1.333 em Python. Agora são 1.382, 49 a mais, e nenhum pulado.
- **Asserções enfraquecidas:** nenhuma. Os casos de licença e o do nDCG@10 em tela estreita ficaram mais exigentes, e `web/e2e/` só ganhou um teste.
- **Modo ao vivo:** com a API simulada, busca e pergunta a 1280 e 375 px saem idênticas, pixel a pixel, em `5b38518` e em `cfb2b56` (rodada 1). Desde então, no modo ao vivo só mudou o menu, que voltou à regra de `5b38518`.

---

## Sensor da rodada 1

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
| **P17** | Sugere a primeira fora do domínio, mesmo sem recusa | Vivo na rodada 1; morto na rodada 2 |
| P18 | Exporta documentos não usados | Morto |
| **P19** | `citacoes_invalidas` sempre 0 | **Vivo, não bloqueia**: a spec não cita o campo |
| **P20** | Sem conferir documento ausente do banco | Vivo na rodada 1; morto na rodada 2 |
| A1 | `checar_artefatos.py`: exceção pelo nome do arquivo | Morto |
| A2 | Exceção para a pasta `web/demo/` | Morto |
| **A3** | Licença aceita em qualquer lugar do arquivo | Vivo na rodada 1; morto na rodada 2 |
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
| **W17** | Notas sempre do gabarito da pergunta 101 | Vivo na rodada 1; morto na rodada 2 |
| W18 | Sem o nome do LLM | Morto |
| W19 | Recusa sem a frase | Morto |
| W20 | Coluna inteira some em tela estreita | Morto |
| W21 | Cartões das respostas sem nota nem colegiado | Morto |
| **W23** | nDCG@10 do BM25 abaixo dos cartões da densa em tela estreita | Vivo na rodada 1; morto na rodada 2 |
| W24 | Sugeridas com pré-carga de links | Morto |
| W25 | Vencedor trocado na lista de sugeridas | Morto |
| W26 | Aviso aponta para outra seção do README | Morto |
| W27 | 404 leva às perguntas, e não ao início | Morto |

W14 e W22 não foram executados: eram trocas sem efeito.

---

## Lacunas de precisão da spec

As três da rodada 1 (DEMO-01.8, 01.12 e 04.5) foram fechadas por mudanças na spec, avaliadas na seção da rodada 2. Nenhuma nova.

---

## Qualidade do código

| Princípio | Situação |
| --------- | -------- |
| Mínimo de código, sem opções além do pedido | ✅ |
| Buscas e métricas pelas funções existentes (AD-004) | ✅ |
| Nenhuma mudança em busca, corpus, `results/` ou chamada ao LLM | ✅ |
| Mudanças só onde a feature precisa | ✅ desde a rodada 2 |
| Testes ligados a critérios | ✅ |
| Guias seguidos | AD-006 e a matriz de `tasks.md` |

O AD-022 e o `design.md` agora dizem que os componentes comuns levam poucas linhas da demonstração para o pacote do modo ao vivo. Confere com o que o build gera.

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
| DEMO-01 a DEMO-05 | Verificado |
| DEMO-06 | Verificado, menos o CI e o deploy em execução |
