# 06 — Demonstração estática — Design

**Spec**: [spec.md](spec.md)

## Fluxo

```mermaid
flowchart LR
    pg[(PostgreSQL)] --> exp[exportar-demo]
    jsonl[rag_respostas.jsonl] --> exp
    csv[doc.csv: colegiado] --> exp
    exp --> conf{confere com results/?}
    conf -->|não| erro[código 1, com a diferença]
    conf -->|sim| local[data/resultados/juristcu.json]
    local -->|cópia manual| git[web/demo/juristcu.json]
    git --> build["next build (NEXT_PUBLIC_MODO=demo)"]
    build --> out[web/out: só arquivos estáticos]
```

## `src/projeto_b/demo.py`

- `exportar() -> int`: monta, grava em `juristcu.part`, relê, confere e só então troca o arquivo.
- Busca por `avaliacao._buscador`, com `("densa", "bge-m3")` e `("bm25", "-")`: as funções da API, com a consulta na CPU, como no `avaliar` (AD-004, AD-013).
- nDCG por consulta e por grupo por `avaliacao.metricas`. O da conferência parte do JSON relido: `gabarito` dá o ranking ideal, que as notas do top 10 não bastam para calcular.
- Limites de `conferencia.TOLERANCIA` e referências lidas por `conferencia._ler`.
- Respostas por `avaliacao_rag._ler_respostas`, filtradas pelo `execucao_id`; métricas por `avaliacao_rag.precisao_citacoes`.
- `colegiado` não está no banco: é lido do `doc.csv`, sem mudar o esquema nem `dados.ler`, que alimentam os ids das revisões.

## `web/`

- **Rotas por extensão.** Com `NEXT_PUBLIC_MODO=demo`, `next.config.ts` usa `pageExtensions: ["demo.tsx"]`, `output: "export"` e `trailingSlash: true`. Sem ela, nada muda: `page.demo.tsx` não é uma rota no modo ao vivo, e as páginas da demonstração não entram no pacote dele. Os componentes comuns levam os poucos trechos dela, que não aparecem.
- **Uma página por consulta.** `/consulta/[id]` e `/perguntar/[id]` saem de `generateStaticParams`. O JSON é lido no build, por `lib/demo.ts`; o navegador recebe só os dados da página aberta, e não o arquivo inteiro. Cada consulta tem endereço próprio.
- **Reúso.** `Cartao` (com `nota`, `colegiado` e corte do excerto opcionais), `Resposta`, `Navegacao`, `PorQueBgeM3`, os estilos e os componentes de `components/ui/`.
- **`trailingSlash`** gera `perguntar/index.html`, que qualquer servidor de arquivos resolve. O teste serve `out/`, o mesmo diretório que a Vercel publica, com `e2e-demo/servidor.mjs`: o `http.server` do Python recusa conexões com muitos navegadores ao mesmo tempo.
- **Sem pré-carga de links** (`prefetch={false}`): no Windows, o export do Next.js 16.5.3 grava `__next.perguntar.__PAGE__.txt` como `__next.perguntar/__PAGE__.txt`. O 404 dessa pré-carga deixou a página em branco depois do clique em 35 de 60 testes; com os nomes certos ou sem a pré-carga, em nenhum.

| Arquivo | Papel |
| ------- | ----- |
| `app/layout.demo.tsx`, `not-found.demo.tsx` | Aviso, navegação e rodapé |
| `app/page.demo.tsx`, `app/consulta/[id]/page.demo.tsx` | Sugeridas, escolha e comparação |
| `app/perguntar/page.demo.tsx`, `app/perguntar/[id]/page.demo.tsx` | Sugeridas, escolha e resposta |
| `components/demo/Escolha.tsx` | Lista agrupada e botão (cliente) |
| `components/demo/Colunas.tsx` | As duas colunas e a escolha da lista em tela estreita (cliente) |
| `lib/demo.ts` | Tipos e leitura do JSON no build |

## Vercel

`web/vercel.json` com `framework: null`, `buildCommand` com a variável e `outputDirectory: "out"`: a Vercel só publica os arquivos que os testes exercitam. O usuário escolhe `web` como Root Directory. Docker e CI não leem o `vercel.json`.

## Regra de artefatos

`checar_artefatos.py` ganha a constante `DEMO = "web/demo/juristcu.json"`. O caminho exato fica fora de `texto_do_corpus` e, em `motivos`, precisa ter a licença. Decisão: AD-019.

## Riscos

| Risco | Tratamento |
| ----- | ---------- |
| O HNSW reconstruído muda a densa | Conferência com o limite do AD-015 |
| Os documentos da resposta não são os da densa da demonstração | Texto na página e no README |
| Os dois builds usam `.next` | Rodam em sequência; jobs separados no CI |
