"use client";

import { createContext, type ReactNode, useContext, useState } from "react";
import { type ExecucaoBusca, RASCUNHO_INICIAL } from "@/lib/execucao";
import type { ValoresFiltros } from "@/lib/filtros";

/** O texto e os filtros que saem de uma busca para o rascunho da Pergunta. */
type Transferencia = ValoresFiltros & { pergunta: string };

function useEstadoDaSessao() {
  const [campos, setCampos] = useState(RASCUNHO_INICIAL);
  const [execucao, setExecucao] = useState<ExecucaoBusca>();
  const [transferencia, setTransferencia] = useState<Transferencia>();
  return { campos, setCampos, execucao, setExecucao, transferencia, setTransferencia };
}

const Contexto = createContext<ReturnType<typeof useEstadoDaSessao> | null>(null);

/**
 * O que a Busca guarda enquanto a pessoa navega. Fica só na memória desta aba: recarregar descarta,
 * e nenhuma consulta vai para o endereço da página nem para o armazenamento do navegador.
 */
export function SessaoBusca({ children }: { children: ReactNode }) {
  return <Contexto value={useEstadoDaSessao()}>{children}</Contexto>;
}

export function useSessaoBusca() {
  const sessao = useContext(Contexto);
  if (!sessao) throw new Error("useSessaoBusca precisa de SessaoBusca");
  return sessao;
}
