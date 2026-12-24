import { DEMO, REPOSITORIO } from "@/lib/demo";

export function SobreRespostas() {
  return (
    <p className="nota max-w-[70ch]">
      Um LLM ({DEMO.metadados.modelo_llm}) escreveu as respostas e pode errar. Os acórdãos são os que
      ele recebeu na avaliação publicada, e podem não ser os cinco primeiros da busca desta
      demonstração. <a href={`${REPOSITORIO}#rag`}>Como as respostas foram avaliadas</a>.
    </p>
  );
}
