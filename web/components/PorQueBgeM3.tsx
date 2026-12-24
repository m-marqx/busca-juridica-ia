import {
  Table,
  TableBody,
  TableCaption,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

// Os valores são os da tabela "Resultados" do README.
const MEDIDAS = [
  ["Densa com bge-m3", "43,3", "60,1", "63,7"],
  ["Lexical", "8,4", "15,1", "11,7"],
];

/** Fica na página, e não num arquivo servido: continua legível sem rede. */
export function PorQueBgeM3() {
  return (
    <details className="justificativa">
      <summary>Por que bge-m3?</summary>
      <p>
        Na avaliação do projeto com o JurisTCU, a densa com bge-m3 teve o maior nDCG@10 dos três
        grupos de consultas entre os métodos que o projeto mediu, e latência menor que a da híbrida
        com o mesmo modelo.
      </p>
      <Table>
        <TableCaption>
          nDCG@10 × 100: vai de 0 a 100, e maior é melhor. Cada grupo tem 50 consultas.
        </TableCaption>
        <TableHeader>
          <TableRow>
            <TableHead scope="col">Método</TableHead>
            <TableHead scope="col">G1</TableHead>
            <TableHead scope="col">G2</TableHead>
            <TableHead scope="col">G3</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {MEDIDAS.map(([metodo, ...valores]) => (
            <TableRow key={metodo}>
              <TableHead scope="row">{metodo}</TableHead>
              {valores.map((valor) => (
                <TableCell key={valor}>{valor}</TableCell>
              ))}
            </TableRow>
          ))}
        </TableBody>
      </Table>
      <p>
        G1 vem do log de busca, G2 são expressões tiradas de perguntas geradas por um LLM, e G3 são
        as perguntas geradas. O gabarito é incompleto: um acórdão sem nota conta como irrelevante.
      </p>
      <p>
        Esses números são da avaliação publicada. O tempo mostrado em cada busca é só o daquela
        execução.
      </p>
      <p>
        <a
          href="https://github.com/m-marqx/projeto-b-juristcu#resultados"
          target="_blank"
          rel="noreferrer"
        >
          Resultados publicados no GitHub (abre em outra aba)
        </a>
      </p>
    </details>
  );
}
