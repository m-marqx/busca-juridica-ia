"use client";

import { useEffect, useRef, useState } from "react";
import { AvisoMetadados } from "@/components/AvisoMetadados";
import { Avisos } from "@/components/Avisos";
import { Campo } from "@/components/Campo";
import { CamposFiltros } from "@/components/CamposFiltros";
import { documentosCitados, Resposta } from "@/components/Resposta";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { type Erro, perguntar, type RespostaPergunta } from "@/lib/api";
import { filtrosPreenchidos, SEM_FILTROS } from "@/lib/filtros";
import { focarErro } from "@/lib/foco";
import { useMetadados } from "@/lib/metadados";

type Situacao = { esperando?: boolean; resposta?: RespostaPergunta; erro?: Erro };

export default function PaginaPergunta() {
  const [rascunho, setRascunho] = useState({ ...SEM_FILTROS, pergunta: "" });
  const metadados = useMetadados();
  const [situacao, setSituacao] = useState<Situacao>({});
  const formulario = useRef<HTMLFormElement>(null);
  const estado = useRef<HTMLParagraphElement>(null);
  const emCurso = useRef<AbortController>(null);

  useEffect(() => {
    focarErro(formulario.current);
  }, [situacao.erro]);

  async function enviar(evento: React.FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const corpo: Record<string, string | number> = { pergunta: rascunho.pergunta };
    for (const [nome, valor] of filtrosPreenchidos(rascunho))
      corpo[nome] = nome.startsWith("ano_") ? anoParaJson(valor) : valor;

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
    const { dados: resposta, erro } = await perguntar(corpo, pedido.signal);
    if (!pedido.signal.aborted) setSituacao({ resposta, erro });
  }

  const editar = (mudanca: Partial<typeof rascunho>) =>
    setRascunho((atual) => ({ ...atual, ...mudanca }));
  const { resposta, erro } = situacao;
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
          {resposta && !resposta.recusou && <Resposta resposta={resposta} />}
        </section>
      </main>
    </>
  );
}

/** O que não é um inteiro exato vai como foi digitado, e a API responde ao lado do campo. */
function anoParaJson(valor: string): string | number {
  const ano = Number(valor);
  return /^\s*-?[0-9]+\s*$/.test(valor) && Number.isSafeInteger(ano) ? ano : valor;
}

function classeDoEstado({ esperando, resposta }: Situacao): string {
  if (esperando) return "buscando";
  return resposta && !documentosCitados(resposta).length ? "ressalva" : "";
}

function textoDoEstado({ esperando, resposta, erro }: Situacao): string {
  if (esperando)
    return "Buscando acórdãos e escrevendo a resposta. Isso pode levar dezenas de segundos…";
  if (erro)
    return Object.keys(erro.campos).length ? "Corrija o campo marcado e pergunte de novo." : "";
  if (!resposta) return "Escreva uma pergunta para receber uma resposta com fontes.";
  if (resposta.recusou) return `${resposta.resposta} Mude a pergunta ou retire um filtro.`;
  const total = documentosCitados(resposta).length;
  if (!total) return "Esta resposta não tem fonte: ela não cita nenhum dos acórdãos recuperados.";
  return total === 1 ? "A resposta cita 1 acórdão." : `A resposta cita ${total} acórdãos.`;
}
