/** Fica sempre na página: o leitor de tela só anuncia o que muda numa região que já existia. */
export function Avisos({ avisos }: { avisos: string[] }) {
  return (
    <div role="alert" className="avisos">
      {avisos.map((aviso) => (
        <p key={aviso}>{aviso}</p>
      ))}
    </div>
  );
}
