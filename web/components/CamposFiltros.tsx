import { FieldGroup, FieldLegend, FieldSet } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import type { Filtros } from "@/lib/api";
import { Campo } from "./Campo";

/** Os nomes são os parâmetros da API; `filtrosPreenchidos` lê os valores no envio. */
export function CamposFiltros({
  filtros,
  erros,
}: {
  filtros?: Filtros;
  erros: Record<string, string>;
}) {
  return (
    <FieldSet>
      <FieldLegend>Filtros</FieldLegend>
      <FieldGroup className="grade">
        <Campo nome="area" rotulo="Área" erros={erros}>
          {(atributos) => <Opcoes {...atributos} todas="Todas as áreas" valores={filtros?.areas} />}
        </Campo>
        <Campo nome="tema" rotulo="Tema" erros={erros}>
          {(atributos) => <Opcoes {...atributos} todas="Todos os temas" valores={filtros?.temas} />}
        </Campo>
        {/* Texto, e não number: um valor inválido chega à API, que responde ao lado do campo. */}
        <Campo
          nome="ano_de"
          rotulo="Ano inicial"
          dica={filtros?.ano_min ? `O primeiro é ${filtros.ano_min}.` : undefined}
          erros={erros}
        >
          {(atributos) => <Input {...atributos} inputMode="numeric" />}
        </Campo>
        <Campo
          nome="ano_ate"
          rotulo="Ano final"
          dica={filtros?.ano_max ? `O último é ${filtros.ano_max}.` : undefined}
          erros={erros}
        >
          {(atributos) => <Input {...atributos} inputMode="numeric" />}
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
  return (
    <NativeSelect {...atributos} className="w-full">
      <NativeSelectOption value="">{todas}</NativeSelectOption>
      {valores.map((valor) => (
        // Sem value, o navegador junta os espaços do texto, e a API compara por igualdade exata.
        <NativeSelectOption key={valor} value={valor}>
          {valor}
        </NativeSelectOption>
      ))}
    </NativeSelect>
  );
}
