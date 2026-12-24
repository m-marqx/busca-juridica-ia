import { FieldGroup, FieldLegend, FieldSet } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import type { Filtros } from "@/lib/api";
import type { ValoresFiltros } from "@/lib/filtros";
import { Campo } from "./Campo";

/** Os nomes são os parâmetros da API; `aoMudar` recebe só o filtro editado. */
export function CamposFiltros({
  filtros,
  valores,
  aoMudar,
  erros,
}: {
  filtros?: Filtros;
  valores: ValoresFiltros;
  aoMudar: (mudanca: Partial<ValoresFiltros>) => void;
  erros: Record<string, string>;
}) {
  const ligar = (nome: keyof ValoresFiltros) => ({
    value: valores[nome],
    onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
      aoMudar({ [nome]: e.target.value }),
  });
  // Um valor guardado de outra página pode ter saído da lista. Ele continua à vista: trocá-lo por
  // “todas” em silêncio mudaria a consulta.
  const foraDaLista = (nome: "area" | "tema", lista?: string[]) =>
    lista && valores[nome] && !lista.includes(valores[nome])
      ? "Esta opção saiu da lista da API. Escolha outra antes de enviar."
      : undefined;
  return (
    <FieldSet>
      <FieldLegend>Filtros</FieldLegend>
      <FieldGroup className="grade">
        <Campo
          nome="area"
          rotulo="Área"
          dica={foraDaLista("area", filtros?.areas)}
          erros={erros}
        >
          {(atributos) => (
            <Opcoes
              {...atributos}
              {...ligar("area")}
              todas="Todas as áreas"
              valores={filtros?.areas}
            />
          )}
        </Campo>
        <Campo
          nome="tema"
          rotulo="Tema"
          dica={foraDaLista("tema", filtros?.temas)}
          erros={erros}
        >
          {(atributos) => (
            <Opcoes
              {...atributos}
              {...ligar("tema")}
              todas="Todos os temas"
              valores={filtros?.temas}
            />
          )}
        </Campo>
        {/* Texto, e não number: um valor inválido chega à API, que responde ao lado do campo. */}
        <Campo
          nome="ano_de"
          rotulo="Ano inicial"
          dica={filtros?.ano_min ? `O primeiro é ${filtros.ano_min}.` : undefined}
          erros={erros}
        >
          {(atributos) => <Input {...atributos} {...ligar("ano_de")} inputMode="numeric" />}
        </Campo>
        <Campo
          nome="ano_ate"
          rotulo="Ano final"
          dica={filtros?.ano_max ? `O último é ${filtros.ano_max}.` : undefined}
          erros={erros}
        >
          {(atributos) => <Input {...atributos} {...ligar("ano_ate")} inputMode="numeric" />}
        </Campo>
      </FieldGroup>
    </FieldSet>
  );
}

function Opcoes({
  todas,
  valores = [],
  ...atributos
}: { todas: string; valores?: string[] } & React.ComponentProps<typeof NativeSelect>) {
  const atual = String(atributos.value);
  // A escolha restaurada também aparece antes de a lista chegar.
  const opcoes = !atual || valores.includes(atual) ? valores : [atual, ...valores];
  return (
    <NativeSelect {...atributos} className="w-full">
      <NativeSelectOption value="">{todas}</NativeSelectOption>
      {opcoes.map((valor) => (
        // Sem value, o navegador junta os espaços do texto, e a API compara por igualdade exata.
        <NativeSelectOption key={valor} value={valor}>
          {valor}
        </NativeSelectOption>
      ))}
    </NativeSelect>
  );
}
