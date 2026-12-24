import { useEffect, useState } from "react";
import { type Filtros, type Modelo, obterFiltros, obterModelos, type Retorno } from "@/lib/api";

/** As opções dos formulários. Uma falha vira aviso, e o formulário continua utilizável sem elas. */
export function useMetadados({ comModelos = false } = {}) {
  const [modelos, setModelos] = useState<Retorno<Modelo[]>>();
  const [filtros, setFiltros] = useState<Retorno<Filtros>>();
  const [repetindo, setRepetindo] = useState(false);

  useEffect(() => {
    let montado = true;
    if (comModelos) obterModelos().then((retorno) => montado && setModelos(retorno));
    obterFiltros().then((retorno) => montado && setFiltros(retorno));
    return () => {
      montado = false;
    };
  }, [comModelos]);

  /** Só as leituras que falharam, uma rodada por vez: assim nenhum retorno antigo chega depois. */
  async function repetir() {
    if (repetindo) return;
    setRepetindo(true);
    await Promise.all([
      modelos?.erro && obterModelos().then(setModelos),
      filtros?.erro && obterFiltros().then(setFiltros),
    ]);
    setRepetindo(false);
  }

  return {
    modelos: modelos?.dados,
    filtros: filtros?.dados,
    avisos: avisosDe(modelos?.erro?.avisos.join("; "), filtros?.erro?.avisos.join("; ")),
    repetindo,
    repetir,
  };
}

function avisosDe(causaModelos?: string, causaFiltros?: string): string[] {
  if (causaModelos && causaModelos === causaFiltros)
    return [`Modelos, áreas e temas não carregaram: ${causaModelos}`];
  return [
    causaModelos && `Os modelos não carregaram: ${causaModelos}`,
    causaFiltros && `Áreas e temas não carregaram: ${causaFiltros}`,
  ].filter((aviso): aviso is string => Boolean(aviso));
}
