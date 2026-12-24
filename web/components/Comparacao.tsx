"use client";

import { type ReactNode, useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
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
  aoComparar,
  children,
}: {
  execucao: ExecucaoBusca;
  pendente: boolean;
  aoComparar: (lexical?: RespostaBusca) => void;
  /** Outras ações sobre a mesma busca, na linha dos botões daqui. */
  children?: ReactNode;
}) {
  const [situacao, setSituacao] = useState<{ esperando?: boolean; avisos?: string[] }>();
  const emCurso = useRef<AbortController>(null);
  const botaoComparar = useRef<HTMLButtonElement>(null);
  useEffect(() => () => emCurso.current?.abort(), []);

  const { resposta: densa, lexical } = execucao;
  const aberta = Boolean(lexical || situacao);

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
    botaoComparar.current?.focus();
  }

  return (
    <>
      <div className="acoes">
        {/* Continua no lugar depois do clique: um clique duplo não acerta o botão de fechar. */}
        <Button
          ref={botaoComparar}
          type="button"
          disabled={aberta || pendente}
          focusableWhenDisabled
          aria-describedby={pendente && !aberta ? "comparar-dica" : undefined}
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
        {pendente && !aberta && (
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
          <div className="comparacao">
            <section aria-labelledby="titulo-densa">
              <div>
                <h3 id="titulo-densa">Densa com {densa.modelo}</h3>
                <p>{contagemETempo(densa)}</p>
                <p className="nota">{explicarScore(densa)}</p>
              </div>
              <ListaResultados resultados={densa.resultados} />
            </section>
            <section aria-labelledby="titulo-lexical">
              <div>
                <h3 id="titulo-lexical">Lexical</h3>
                <p role="status" className={situacao?.esperando ? "buscando" : undefined}>
                  {situacao?.esperando
                    ? "Buscando com a Lexical…"
                    : lexical
                      ? contagemETempo(lexical)
                      : ""}
                </p>
                <Avisos avisos={situacao?.avisos ?? []} />
                {situacao?.avisos && (
                  <Button type="button" variant="outline" onClick={comparar}>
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
