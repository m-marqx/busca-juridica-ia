"use client";

import { type ReactNode, useLayoutEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { buscar, RESPOSTA_INESPERADA, type RespostaBusca } from "@/lib/api";
import {
  contarAcordaos,
  emMs,
  type ExecucaoBusca,
  explicarScore,
  parametrosDaLexical,
} from "@/lib/execucao";
import { Avisos } from "./Avisos";
import { ListaResultados } from "./ListaResultados";

/**
 * A lista da Densa e, a pedido, a da Lexical com a mesma consulta. A página desmonta este componente
 * a cada nova busca, o que cancela a lexical pendente: as listas nunca vêm de pedidos diferentes.
 */
export function Comparacao({
  execucao,
  pendente,
  indisponivel,
  aoComparar,
  children,
}: {
  execucao: ExecucaoBusca;
  pendente: boolean;
  /** Id do texto que explica por que não dá para começar outra comparação agora. */
  indisponivel?: string;
  aoComparar: (lexical?: RespostaBusca) => void;
  /** Outras ações sobre a mesma busca, na linha dos botões daqui. */
  children?: ReactNode;
}) {
  const [situacao, setSituacao] = useState<{ esperando?: boolean; avisos?: string[] }>();
  // Só vale em tela estreita, onde cabe uma lista por vez.
  const [visivel, setVisivel] = useState("densa");
  const emCurso = useRef<AbortController>(null);
  const botaoComparar = useRef<HTMLButtonElement>(null);
  const tituloLexical = useRef<HTMLHeadingElement>(null);
  // Ao sair, cancela já: a limpeza de um useEffect roda depois da pintura, e uma resposta passaria antes.
  useLayoutEffect(() => () => emCurso.current?.abort(), []);

  const { resposta: densa, lexical } = execucao;
  const aberta = Boolean(lexical || situacao);
  const orientar = pendente && !aberta && !indisponivel;

  async function comparar() {
    if (situacao?.esperando) return;
    const pedido = new AbortController();
    emCurso.current = pedido;
    setSituacao({ esperando: true });
    const { dados, erro } = await buscar(parametrosDaLexical(execucao), pedido.signal);
    if (pedido.signal.aborted) return;
    if (erro) return setSituacao({ avisos: [...erro.avisos, ...Object.values(erro.campos)] });
    const mesmaBusca =
      dados.modo === "lexical" && dados.consulta === densa.consulta && dados.k === densa.k;
    if (!mesmaBusca) return setSituacao({ avisos: [RESPOSTA_INESPERADA] });
    setSituacao(undefined);
    aoComparar(dados);
  }

  function fechar() {
    emCurso.current?.abort();
    setSituacao(undefined);
    aoComparar(undefined);
    setVisivel("densa");
    botaoComparar.current?.focus();
  }

  return (
    <>
      <div className="acoes">
        {/* Continua no lugar depois do clique: um clique duplo não acerta o botão de fechar. */}
        <Button
          ref={botaoComparar}
          type="button"
          disabled={aberta || pendente || Boolean(indisponivel)}
          focusableWhenDisabled
          aria-describedby={orientar ? "comparar-dica" : aberta ? undefined : indisponivel}
          onClick={comparar}
        >
          Comparar com Lexical
        </Button>
        {aberta && (
          <Button type="button" variant="outline" onClick={fechar}>
            Fechar comparação
          </Button>
        )}
        {children}
        {orientar && (
          <p id="comparar-dica" className="nota">
            Para comparar, busque de novo com as alterações ou desfaça-as.
          </p>
        )}
      </div>
      {!aberta ? (
        <ListaResultados resultados={densa.resultados} />
      ) : (
        <>
          <p className="nota">
            Mesma consulta, mesmos filtros e mesmo limite. Compare a ordem dos acórdãos: os scores de
            métodos diferentes têm escalas diferentes e não medem qualidade nem confiança.
          </p>
          {lexical && (
            <ToggleGroup
              aria-label="Lista à vista"
              variant="outline"
              className="mt-4 md:hidden"
              value={[visivel]}
              // Tocar na que já está à vista a desmarcaria: uma das duas fica sempre.
              onValueChange={([escolhida]) => escolhida && setVisivel(escolhida)}
            >
              <ToggleGroupItem value="densa">Ver a Densa</ToggleGroupItem>
              <ToggleGroupItem value="lexical">Ver a Lexical</ToggleGroupItem>
            </ToggleGroup>
          )}
          <div className="comparacao">
            <section aria-labelledby="titulo-densa" data-recolhida={visivel !== "densa" || undefined}>
              <div>
                <h3 id="titulo-densa">Densa com {densa.modelo}</h3>
                <p>{contagemETempo(densa)}</p>
                <p className="nota">{explicarScore(densa)}</p>
              </div>
              <ListaResultados resultados={densa.resultados} />
            </section>
            <section
              aria-labelledby="titulo-lexical"
              data-recolhida={visivel !== "lexical" || undefined}
            >
              <div>
                <h3 id="titulo-lexical" ref={tituloLexical} tabIndex={-1} className="w-fit">
                  Lexical
                </h3>
                <p role="status" className={situacao?.esperando ? "buscando" : undefined}>
                  {situacao?.esperando
                    ? "Buscando com a Lexical…"
                    : lexical
                      ? contagemETempo(lexical)
                      : ""}
                </p>
                <Avisos avisos={situacao?.avisos ?? []} />
                {situacao?.avisos && (
                  <Button
                    type="button"
                    variant="outline"
                    onClick={() => {
                      tituloLexical.current?.focus(); // este botão some durante a espera
                      comparar();
                    }}
                  >
                    Repetir a Lexical
                  </Button>
                )}
                {lexical && <p className="nota">{explicarScore(lexical)}</p>}
              </div>
              {lexical && <ListaResultados resultados={lexical.resultados} />}
            </section>
          </div>
        </>
      )}
    </>
  );
}

const contagemETempo = ({ resultados, latencia_ms }: RespostaBusca) =>
  `${resultados.length ? contarAcordaos(resultados.length) : "Nenhum acórdão"} em ${emMs(latencia_ms)}`;
