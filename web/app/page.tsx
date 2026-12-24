"use client";

import { useEffect, useRef, useState } from "react";
import { Avisos } from "@/components/Avisos";
import { Campo } from "@/components/Campo";
import { CamposFiltros } from "@/components/CamposFiltros";
import { ListaResultados } from "@/components/ListaResultados";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { FieldGroup, FieldLegend, FieldSet } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { buscar, type Erro, type Modelo, obterModelos, type RespostaBusca } from "@/lib/api";
import { filtrosPreenchidos } from "@/lib/filtros";
import { focarErro } from "@/lib/foco";

const MODELO_PADRAO: Modelo = { slug: "bge-m3", exige_chave: false, disponivel: true };
const DICAS_MODO = {
  densa: "Compara o significado do texto.",
  lexical: "Compara as palavras do texto.",
  hibrida: "Junta a busca lexical e a densa.",
};
type Modo = keyof typeof DICAS_MODO;

type Situacao = { buscando?: "simples" | "rerank"; resposta?: RespostaBusca; erro?: Erro };

export default function PaginaBusca() {
  const [modo, setModo] = useState<Modo>("densa");
  const [rerank, setRerank] = useState(false);
  const [modelos, setModelos] = useState([MODELO_PADRAO]);
  const [modeloEscolhido, setModeloEscolhido] = useState(MODELO_PADRAO.slug);
  const [avisosModelos, setAvisosModelos] = useState<string[]>([]);
  const [situacao, setSituacao] = useState<Situacao>({});
  const formulario = useRef<HTMLFormElement>(null);
  const estado = useRef<HTMLParagraphElement>(null);
  const emCurso = useRef<AbortController>(null);

  useEffect(() => {
    obterModelos().then(({ dados, erro }) => {
      if (erro) {
        setAvisosModelos([`Os modelos não carregaram: ${erro.avisos.join("; ")}`]);
        return;
      }
      setModelos(dados);
      const disponiveis = dados.filter((m) => m.disponivel).map((m) => m.slug);
      if (!disponiveis.includes(MODELO_PADRAO.slug)) setModeloEscolhido(disponiveis[0] ?? "");
    });
  }, []);

  useEffect(() => {
    focarErro(formulario.current);
  }, [situacao.erro]);

  async function enviar(evento: React.FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    // Campo desabilitado fica fora do FormData: a lexical vai sem modelo, e só a híbrida, com rerank.
    const dados = new FormData(evento.currentTarget);
    const parametros = new URLSearchParams({ q: String(dados.get("q")), modo });
    if (dados.get("modelo")) parametros.set("modelo", String(dados.get("modelo")));
    for (const [nome, valor] of filtrosPreenchidos(dados)) parametros.set(nome, valor);
    if (dados.has("rerank")) parametros.set("rerank", "true");

    emCurso.current?.abort();
    const busca = new AbortController();
    emCurso.current = busca;
    setSituacao({ buscando: dados.has("rerank") ? "rerank" : "simples" });
    // No celular ele fica abaixo da tela. No próximo quadro: logo depois de uma edição, o Firefox rola
    // de volta ao campo e desfaria uma rolagem feita agora. Se um 422 chegar antes, fica o campo com erro.
    requestAnimationFrame(() => {
      if (!formulario.current?.querySelector("[aria-invalid]"))
        estado.current?.scrollIntoView({ block: "nearest" });
    });
    const { dados: resposta, erro } = await buscar(parametros, busca.signal);
    if (!busca.signal.aborted) setSituacao({ resposta, erro });
  }

  const { buscando, resposta, erro } = situacao;
  const erros = erro?.campos ?? {};

  return (
    <>
      <header className="topo">
        <h1>Busca de acórdãos</h1>
        <p>Encontre a jurisprudência do TCU por palavras ou por significado.</p>
      </header>
      <main>
        <form ref={formulario} onSubmit={enviar} autoComplete="off">
          <Campo nome="q" rotulo="Consulta" erros={erros}>
            {(atributos) => <Input {...atributos} type="search" required className="h-13 text-lg" />}
          </Campo>
          <FieldSet>
            <FieldLegend>Tipo de busca</FieldLegend>
            <Avisos avisos={avisosModelos} />
            <FieldGroup className="grade">
              <Campo nome="modo" rotulo="Modo" dica={DICAS_MODO[modo]} erros={erros}>
                {(atributos) => (
                  <NativeSelect
                    {...atributos}
                    className="w-full"
                    value={modo}
                    onChange={(e) => {
                      setModo(e.target.value as Modo);
                      if (e.target.value !== "hibrida") setRerank(false);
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
                dica={modo === "lexical" ? "A busca lexical não usa modelo." : undefined}
                erros={erros}
                desabilitado={modo === "lexical"}
              >
                {(atributos) => (
                  <NativeSelect
                    {...atributos}
                    className="w-full"
                    value={modeloEscolhido}
                    onChange={(e) => setModeloEscolhido(e.target.value)}
                  >
                    {!modeloEscolhido && (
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
                    onCheckedChange={setRerank}
                  />
                )}
              </Campo>
            </FieldGroup>
          </FieldSet>
          <CamposFiltros erros={erros} />
          <Button type="submit" size="lg" className="justify-self-start">
            Buscar
          </Button>
        </form>

        <section aria-labelledby="titulo-resultados">
          <h2 id="titulo-resultados">Resultados</h2>
          <Avisos avisos={erro?.avisos ?? []} />
          <p ref={estado} role="status" className={buscando ? "estado buscando" : "estado"}>
            {textoDoEstado(situacao)}
          </p>
          {resposta && <ListaResultados resultados={resposta.resultados} />}
        </section>
      </main>
    </>
  );
}

function textoDoEstado({ buscando, resposta, erro }: Situacao): string {
  if (buscando === "rerank") return "Buscando e reordenando. Isso leva alguns segundos…";
  if (buscando) return "Buscando…";
  if (erro) return Object.keys(erro.campos).length ? "Corrija o campo marcado e busque de novo." : "";
  if (!resposta) return "Digite uma consulta para ver os acórdãos mais próximos dela.";
  const { consulta, latencia_ms, resultados } = resposta;
  if (!resultados.length)
    return `Nenhum acórdão para “${consulta}”. Mude a consulta ou retire um filtro.`;
  const total = resultados.length === 1 ? "1 acórdão" : `${resultados.length} acórdãos`;
  return `${total} para “${consulta}” em ${Math.round(latencia_ms).toLocaleString("pt-BR")} ms`;
}
