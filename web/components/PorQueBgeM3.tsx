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

// A do artigo é a de results/artigo.csv.
const MEDIDAS_DEMO = [
  MEDIDAS[0],
  ["BM25 de referência", "28,2", "56,1", "53,0"],
  MEDIDAS[1],
  ["OpenAI.large (artigo)", "47,3", "61,8", "60,8"],
];

/** Fica na página, e não num arquivo servido: continua legível sem rede. */
export function PorQueBgeM3({ demo = false }: { demo?: boolean }) {
  return (
    <details className="justificativa" open={demo}>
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
          {(demo ? MEDIDAS_DEMO : MEDIDAS).map(([metodo, ...valores]) => (
            <TableRow key={metodo}>
              {/* Quebra a linha: em 320 px a tabela rolaria, e o teclado não alcança essa rolagem. */}
              <TableHead scope="row" className="whitespace-normal">{metodo}</TableHead>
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
      {demo ? (
        <>
          <p>
            O OpenAI.large, um modelo pago medido no artigo do JurisTCU, fica acima do bge-m3 no G1 e
            no G2 e abaixo no G3. O bge-m3 é aberto e roda na própria máquina.
          </p>
          <p>
            Esses números são da avaliação publicada. As consultas desta demonstração usam um índice
            reconstruído depois, então a média da densa pode diferir em até 4 pontos.
          </p>
        </>
      ) : (
        <p>
          Esses números são da avaliação publicada. O tempo mostrado em cada busca é só o daquela
          execução.
        </p>
      )}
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
