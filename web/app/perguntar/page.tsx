"use client";

import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { AvisoMetadados } from "@/components/AvisoMetadados";
import { Avisos } from "@/components/Avisos";
import { Campo } from "@/components/Campo";
import { CamposFiltros } from "@/components/CamposFiltros";
import { documentosCitados, Resposta } from "@/components/Resposta";
import { ResumoExecucao } from "@/components/ResumoExecucao";
import { useSessaoBusca } from "@/components/SessaoBusca";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { type Erro, perguntar, type RespostaPergunta } from "@/lib/api";
import { contarAcordaos } from "@/lib/execucao";
import { descreverFiltros, filtrosPreenchidos, SEM_FILTROS } from "@/lib/filtros";
import { focarErro } from "@/lib/foco";
import { useMetadados } from "@/lib/metadados";

const RASCUNHO_INICIAL = { ...SEM_FILTROS, pergunta: "" };
type Rascunho = typeof RASCUNHO_INICIAL;
/** `enviado` é a cópia do rascunho no envio, porque a API não devolve filtros. */
type Execucao = { enviado: Rascunho; resposta: RespostaPergunta };
type Situacao = { esperando?: boolean; execucao?: Execucao; erro?: Erro };

export default function PaginaPergunta() {
  const { transferencia, setTransferencia } = useSessaoBusca();
  const [rascunho, setRascunho] = useState({ ...RASCUNHO_INICIAL, ...transferencia });
  const metadados = useMetadados();
  const [situacao, setSituacao] = useState<Situacao>({});
  const pergunta = useRef<HTMLTextAreaElement>(null);
  const formulario = useRef<HTMLFormElement>(null);
  const estado = useRef<HTMLParagraphElement>(null);
  const emCurso = useRef<AbortController>(null);

  useEffect(() => {
    focarErro(formulario.current);
  }, [situacao.erro]);
  // Ao sair, cancela já: a limpeza de um useEffect roda depois da pintura, e uma resposta passaria antes.
  useLayoutEffect(() => () => emCurso.current?.abort(), []);
  // Vale uma vez: voltar a esta página pelo menu não traz o caso de novo.
  useEffect(() => {
    if (!transferencia) return;
    pergunta.current?.focus();
    setTransferencia(undefined);
  }, [transferencia, setTransferencia]);

  async function enviar(evento: React.FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    emCurso.current?.abort();
    const pedido = new AbortController();
    emCurso.current = pedido;
    setSituacao({ esperando: true });
    // No celular ele fica abaixo da tela. No próximo quadro: logo depois de uma edição, o Firefox rola
    // de volta ao campo e desfaria uma rolagem feita agora. Se um 422 chegar antes, fica o campo com erro.
    requestAnimationFrame(() => {
      if (!formulario.current?.querySelector("[aria-invalid]"))
        estado.current?.scrollIntoView({ block: "nearest" });
    });
    // `rascunho` é o deste envio: uma edição durante a espera cria outro.
    const { dados: resposta, erro } = await perguntar(corpoDaPergunta(rascunho), pedido.signal);
    if (pedido.signal.aborted) return;
    setSituacao({ erro, execucao: resposta && { enviado: rascunho, resposta } });
  }

  const editar = (mudanca: Partial<Rascunho>) =>
    setRascunho((atual) => ({ ...atual, ...mudanca }));
  const { execucao, erro } = situacao;
  const erros = erro?.campos ?? {};

  return (
    <>
      <header className="topo">
        <h1>Pergunta sobre acórdãos</h1>
        <p>Receba uma resposta curta, com links para os acórdãos do TCU que ela cita.</p>
      </header>
      <main>
        <form ref={formulario} onSubmit={enviar} autoComplete="off">
          <Campo
            nome="pergunta"
            rotulo="Pergunta"
            dica="A pergunta e os trechos recuperados vão para um provedor externo de LLM, que pode registrar o conteúdo. Não envie dados pessoais nem sigilosos."
            erros={erros}
          >
            {(atributos) => (
              <Textarea
                {...atributos}
                ref={pergunta}
                value={rascunho.pergunta}
                onChange={(e) => editar({ pergunta: e.target.value })}
                rows={3}
                required
                className="field-sizing-fixed resize-y text-lg"
              />
            )}
          </Campo>
          <AvisoMetadados metadados={metadados} />
          <CamposFiltros
            filtros={metadados.filtros}
            valores={rascunho}
            aoMudar={editar}
            erros={erros}
          />
          <Button type="submit" size="lg" className="justify-self-start">
            Perguntar
          </Button>
        </form>

        <section aria-labelledby="titulo-resposta">
          <h2 id="titulo-resposta">Resposta</h2>
          <Avisos avisos={erro?.avisos ?? []} />
          <p ref={estado} role="status" className={`estado ${classeDoEstado(situacao)}`}>
            {textoDoEstado(situacao)}
          </p>
          {execucao && (
            <>
              <ResumoExecucao
                titulo="O que foi enviado"
                itens={descreverPergunta(execucao)}
                pendente={mudou(rascunho, execucao.enviado)}
              />
              {!execucao.resposta.recusou && <Resposta resposta={execucao.resposta} />}
            </>
          )}
        </section>
      </main>
    </>
  );
}

function corpoDaPergunta(rascunho: Rascunho): Record<string, string | number> {
  const corpo: Record<string, string | number> = { pergunta: rascunho.pergunta };
  for (const [nome, valor] of filtrosPreenchidos(rascunho))
    corpo[nome] = nome.startsWith("ano_") ? anoParaJson(valor) : valor;
  return corpo;
}

/** Se enviar o rascunho agora faria outra pergunta. */
const mudou = (rascunho: Rascunho, enviado: Rascunho) =>
  JSON.stringify(corpoDaPergunta(rascunho)) !== JSON.stringify(corpoDaPergunta(enviado));

/** Sem modelo quando a API recusa sem chamar o LLM: nenhum gerou a resposta. */
function descreverPergunta({ enviado, resposta }: Execucao): [string, string][] {
  return [
    ["Pergunta", resposta.pergunta],
    ["Filtros", descreverFiltros(enviado)],
    ...(resposta.modelo_llm
      ? [["Modelo que respondeu", resposta.modelo_llm] as [string, string]]
      : []),
  ];
}

/** O que não é um inteiro exato vai como foi digitado, e a API responde ao lado do campo. */
function anoParaJson(valor: string): string | number {
  const ano = Number(valor);
  return /^\s*-?[0-9]+\s*$/.test(valor) && Number.isSafeInteger(ano) ? ano : valor;
}

function classeDoEstado({ esperando, execucao }: Situacao): string {
  if (esperando) return "buscando";
  if (!execucao) return "";
  const { resposta } = execucao;
  return resposta.citacoes_invalidas || !documentosCitados(resposta).length ? "ressalva" : "";
}

function textoDoEstado({ esperando, execucao, erro }: Situacao): string {
  if (esperando)
    return "Buscando acórdãos e escrevendo a resposta. Isso pode levar dezenas de segundos…";
  if (erro)
    return Object.keys(erro.campos).length ? "Corrija o campo marcado e pergunte de novo." : "";
  if (!execucao) return "Escreva uma pergunta para receber uma resposta com fontes.";
  const { resposta } = execucao;
  if (resposta.recusou) return `${resposta.resposta} Mude a pergunta ou retire um filtro.`;
  const total = documentosCitados(resposta).length;
  if (!total) return "Esta resposta não tem fonte: ela não cita nenhum dos acórdãos recuperados.";
  const invalidas = resposta.citacoes_invalidas;
  if (!invalidas) return `A resposta cita ${contarAcordaos(total)}.`;
  const citados = total === 1 ? "1 acórdão citado" : `${total} acórdãos citados`;
  const soltas = invalidas === 1 ? "1 referência" : `${invalidas} referências`;
  return `${citados} · ${soltas} sem correspondência. Só os números com link têm acórdão.`;
}
