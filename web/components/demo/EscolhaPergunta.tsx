import { DEMO } from "@/lib/demo";
import { Escolha } from "./Escolha";

export function EscolhaPergunta(props: { atual?: string; className?: string }) {
  const grupos = [
    { nome: "Perguntas do G3", grupo: "G3" },
    { nome: "Fora do domínio", grupo: "fora" },
  ].map(({ nome, grupo }) => ({
    nome,
    itens: DEMO.respostas
      .filter((r) => r.grupo === grupo)
      .map(({ id, pergunta }) => ({ id, texto: pergunta })),
  }));
  return (
    <Escolha
      {...props}
      rotulo={`Uma das ${DEMO.respostas.length} perguntas`}
      caminho="/perguntar"
      grupos={grupos}
    />
  );
}
