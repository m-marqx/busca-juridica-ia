"use client";

import { useRouter } from "next/navigation";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { AvisoMetadados } from "@/components/AvisoMetadados";
import { Avisos } from "@/components/Avisos";
import { Campo } from "@/components/Campo";
import { CamposFiltros } from "@/components/CamposFiltros";
import { Comparacao } from "@/components/Comparacao";
import { ListaResultados } from "@/components/ListaResultados";
import { PorQueBgeM3 } from "@/components/PorQueBgeM3";
import { ResumoExecucao } from "@/components/ResumoExecucao";
import { useSessaoBusca } from "@/components/SessaoBusca";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { FieldGroup, FieldLegend, FieldSet } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { buscar, type Erro } from "@/lib/api";
import {
  contarAcordaos,
  emMs,
  type ExecucaoBusca,
  explicarScore,
  mudou,
  NOMES_MODO,
  parametrosDaBusca,
  RASCUNHO_INICIAL,
  type RascunhoBusca,
} from "@/lib/execucao";
import { descreverFiltros } from "@/lib/filtros";
import { focarErro } from "@/lib/foco";
import { useMetadados } from "@/lib/metadados";

const MODELO_PADRAO = RASCUNHO_INICIAL.modelo;
// Da demonstração do README, com acórdãos fictícios.
const EXEMPLO = "obra com imprevisto no solo";
const DICAS_MODO = {
  densa: "Compara o significado do texto.",
  lexical: "Compara as palavras do texto.",
  hibrida: "Junta a busca lexical e a densa.",
};
type Situacao = { buscando?: "simples" | "rerank"; erro?: Erro };

export default function PaginaBusca() {
  const { campos, setCampos, execucao, setExecucao, setTransferencia } = useSessaoBusca();
  const rota = useRouter();
  const metadados = useMetadados({ comModelos: true });
  const [situacao, setSituacao] = useState<Situacao>({});
  const formulario = useRef<HTMLFormElement>(null);
  const estado = useRef<HTMLParagraphElement>(null);
  const emCurso = useRef<AbortController>(null);

  // Enquanto a lista não chega, ou se ela falhar, vale o que já estava escolhido.
  const modelos = metadados.modelos ?? [{ slug: campos.modelo, disponivel: true }];
  const disponiveis = modelos.filter((m) => m.disponivel).map((m) => m.slug);
  const modelo =
    [campos.modelo, MODELO_PADRAO].find((slug) => disponiveis.includes(slug)) ??
    disponiveis[0] ??
    "";
  const rascunho = { ...campos, modelo };
  const { modo, rerank } = rascunho;
  const editar = (mudanca: Partial<RascunhoBusca>) =>
    setCampos((atual) => ({ ...atual, ...mudanca }));

  useEffect(() => {
    focarErro(formulario.current);
  }, [situacao.erro]);
  // Ao sair, cancela já: a limpeza de um useEffect roda depois da pintura, e uma resposta passaria antes.
  useLayoutEffect(() => () => emCurso.current?.abort(), []);

  async function enviar(evento: React.FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    emCurso.current?.abort();
    const busca = new AbortController();
    emCurso.current = busca;
    // O modelo que vai é o que está à vista, e não o que saiu da lista.
    setCampos({ ...rascunho, modelo: modelo || campos.modelo });
    setSituacao({ buscando: rerank ? "rerank" : "simples" });
    // No celular ele fica abaixo da tela. No próximo quadro: logo depois de uma edição, o Firefox rola
    // de volta ao campo e desfaria uma rolagem feita agora. Se um 422 chegar antes, fica o campo com erro.
    requestAnimationFrame(() => {
      if (!formulario.current?.querySelector("[aria-invalid]"))
        estado.current?.scrollIntoView({ block: "nearest" });
    });
    // `rascunho` é o deste envio: uma edição durante a espera cria outro.
    const { dados: resposta, erro } = await buscar(parametrosDaBusca(rascunho), busca.signal);
    if (busca.signal.aborted) return;
    setSituacao({ erro });
    if (resposta) setExecucao({ enviado: rascunho, resposta });
  }

  function usarComoPergunta({ enviado: { q, area, tema, ano_de, ano_ate } }: ExecucaoBusca) {
    setTransferencia({ pergunta: q, area, tema, ano_de, ano_ate });
    rota.push("/perguntar");
  }

  const { buscando, erro } = situacao;
  const concluida = buscando || erro ? undefined : execucao;
  const pendente = concluida !== undefined && mudou(rascunho, concluida.enviado);
  const semPadrao = metadados.modelos !== undefined && !disponiveis.includes(MODELO_PADRAO);
  // Sem o bge-m3 não começa outra comparação, mas a que já foi feita continua à vista.
  const comparavel =
    concluida?.resposta.modo === "densa" &&
    concluida.resposta.modelo === MODELO_PADRAO &&
    (!semPadrao || concluida.lexical !== undefined);
  const erros = erro?.campos ?? {};
  const botaoPergunta = concluida && (
    <Button type="button" variant="outline" onClick={() => usarComoPergunta(concluida)}>
      Usar como pergunta
    </Button>
  );

  return (
    <>
      <header className="topo">
        <h1>Busca de acórdãos</h1>
        <p>Encontre a jurisprudência do TCU por palavras ou por significado.</p>
      </header>
      <main>
        <form ref={formulario} onSubmit={enviar} autoComplete="off">
          <Campo nome="q" rotulo="Consulta" erros={erros}>
            {(atributos) => (
              <Input
                {...atributos}
                type="search"
                value={rascunho.q}
                onChange={(e) => editar({ q: e.target.value })}
                required
                className="h-13 text-lg"
              />
            )}
          </Campo>
          <Button
            type="button"
            variant="outline"
            className="-mt-4 h-auto min-h-8 shrink justify-self-start py-1 text-left whitespace-normal"
            onClick={() => editar({ q: EXEMPLO })}
          >
            Usar exemplo: {EXEMPLO}
          </Button>
          <AvisoMetadados metadados={metadados} />
          <FieldSet>
            <FieldLegend>Tipo de busca</FieldLegend>
            <FieldGroup className="grade tipo">
              <Campo nome="modo" rotulo="Modo" dica={DICAS_MODO[modo]} erros={erros}>
                {(atributos) => (
                  <NativeSelect
                    {...atributos}
                    className="w-full"
                    value={modo}
                    onChange={(e) => {
                      const novo = e.target.value as RascunhoBusca["modo"];
                      editar({ modo: novo, rerank: novo === "hibrida" && rerank });
                    }}
                  >
                    <NativeSelectOption value="densa">Densa</NativeSelectOption>
                    <NativeSelectOption value="lexical">Lexical</NativeSelectOption>
                    <NativeSelectOption value="hibrida">Híbrida</NativeSelectOption>
                  </NativeSelect>
                )}
              </Campo>
              <Campo
                nome="modelo"
                rotulo="Modelo"
                dica={dicaDoModelo(rascunho, campos.modelo)}
                erros={erros}
                desabilitado={modo === "lexical"}
              >
                {(atributos) => (
                  <NativeSelect
                    {...atributos}
                    className="w-full"
                    value={modelo}
                    onChange={(e) => editar({ modelo: e.target.value })}
                  >
                    {!modelo && (
                      <NativeSelectOption value="">Nenhum modelo disponível</NativeSelectOption>
                    )}
                    {modelos.map(({ slug, disponivel }) => (
                      <NativeSelectOption key={slug} value={slug} disabled={!disponivel}>
                        {disponivel ? slug : `${slug} (indisponível)`}
                      </NativeSelectOption>
                    ))}
                  </NativeSelect>
                )}
              </Campo>
              <Campo
                nome="rerank"
                rotulo="Reordenar com rerank"
                dica={
                  modo === "hibrida"
                    ? "Reavalia os 50 primeiros. Leva alguns segundos a mais."
                    : "Só no modo híbrido."
                }
                erros={erros}
                desabilitado={modo !== "hibrida"}
                aoLado
                className="md:pt-6"
              >
                {(atributos) => (
                  // Botão nativo: assim o `id` fica no controle visível, e não no input oculto.
                  <Checkbox
                    {...atributos}
                    nativeButton
                    render={<button />}
                    checked={rerank}
                    onCheckedChange={(marcado) => editar({ rerank: marcado })}
                  />
                )}
              </Campo>
            </FieldGroup>
          </FieldSet>
          <CamposFiltros
            filtros={metadados.filtros}
            valores={rascunho}
            aoMudar={editar}
            erros={erros}
          />
          <Button type="submit" size="lg" className="justify-self-start">
            Buscar
          </Button>
        </form>

        <section aria-labelledby="titulo-resultados">
          <h2 id="titulo-resultados">Resultados</h2>
          <Avisos avisos={erro?.avisos ?? []} />
          <p ref={estado} role="status" className={buscando ? "estado buscando" : "estado"}>
            {textoDoEstado(situacao, concluida)}
          </p>
          <PorQueBgeM3 />
          {semPadrao && (
            <p className="nota">
              A comparação guiada parte da Densa com bge-m3, e a API informa que esse modelo não está
              disponível: falta a carga dele nesta instalação. A busca manual continua funcionando.
            </p>
          )}
          {concluida && (
            <>
              <ResumoExecucao
                titulo="Busca executada"
                itens={descreverBusca(concluida)}
                pendente={pendente}
              >
                <p className="nota">{explicarScore(concluida.resposta)}</p>
              </ResumoExecucao>
              {comparavel ? (
                <Comparacao
                  execucao={concluida}
                  pendente={pendente}
                  aoComparar={(lexical) => setExecucao({ ...concluida, lexical })}
                >
                  {botaoPergunta}
                </Comparacao>
              ) : (
                <>
                  <div className="acoes">{botaoPergunta}</div>
                  <ListaResultados resultados={concluida.resposta.resultados} />
                </>
              )}
            </>
          )}
        </section>
      </main>
    </>
  );
}

function dicaDoModelo({ modo, modelo }: RascunhoBusca, escolhido: string): string | undefined {
  if (modo === "lexical") return "A busca lexical não usa modelo.";
  if (modelo === escolhido) return undefined;
  return `${escolhido} não está disponível agora.${modelo && ` No lugar dele, ${modelo}.`}`;
}

function descreverBusca({ enviado, resposta }: ExecucaoBusca): [string, string][] {
  const { consulta, modo, modelo, rerank, k, latencia_ms, resultados } = resposta;
  return [
    ["Consulta", consulta],
    ["Modo", NOMES_MODO[modo]],
    ...(modelo ? [["Modelo", modelo] as [string, string]] : []),
    ["Rerank", rerank ? "Sim" : "Não"],
    ["Filtros", descreverFiltros(enviado)],
    ["Resultados", `${resultados.length} (limite de ${k})`],
    ["Tempo da busca", emMs(latencia_ms)],
  ];
}

function textoDoEstado({ buscando, erro }: Situacao, concluida?: ExecucaoBusca): string {
  if (buscando === "rerank") return "Buscando e reordenando. Isso leva alguns segundos…";
  if (buscando) return "Buscando…";
  if (erro) return Object.keys(erro.campos).length ? "Corrija o campo marcado e busque de novo." : "";
  if (!concluida) return "Digite uma consulta para ver os acórdãos mais próximos dela.";
  const { consulta, latencia_ms, resultados } = concluida.resposta;
  if (!resultados.length)
    return `Nenhum acórdão para “${consulta}”. Mude a consulta ou retire um filtro.`;
  return `${contarAcordaos(resultados.length)} para “${consulta}” em ${emMs(latencia_ms)}`;
}
