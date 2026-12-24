import { DEMO, GRUPOS, type Grupo } from "@/lib/demo";
import { Escolha } from "./Escolha";

export function EscolhaConsulta(props: { atual?: string; className?: string }) {
  const grupos = (Object.keys(GRUPOS) as Grupo[]).map((grupo) => ({
    nome: `${grupo}: ${GRUPOS[grupo]}`,
    itens: DEMO.consultas
      .filter((c) => c.grupo === grupo)
      .map(({ id, texto }) => ({ id, texto })),
  }));
  return (
    <Escolha
      {...props}
      rotulo={`Uma das ${DEMO.consultas.length} consultas`}
      caminho="/consulta"
      grupos={grupos}
    />
  );
}
