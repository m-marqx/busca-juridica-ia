"use client";

import { useEffect, useState } from "react";
import { FieldGroup, FieldLegend, FieldSet } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { type Filtros, obterFiltros } from "@/lib/api";
import { Avisos } from "./Avisos";
import { Campo } from "./Campo";

/** Os nomes são os parâmetros da API; `filtrosPreenchidos` lê os valores no envio. */
export function CamposFiltros({ erros }: { erros: Record<string, string> }) {
  const [filtros, setFiltros] = useState<Filtros>();
  const [avisos, setAvisos] = useState<string[]>([]);

  useEffect(() => {
    obterFiltros().then(({ dados, erro }) => {
      setFiltros(dados);
      if (erro) setAvisos([`Áreas e temas não carregaram: ${erro.avisos.join("; ")}`]);
    });
  }, []);

  return (
    <FieldSet>
      <FieldLegend>Filtros</FieldLegend>
      <Avisos avisos={avisos} />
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
