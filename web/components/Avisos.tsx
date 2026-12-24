import { Alert, AlertDescription } from "@/components/ui/alert";

/** Fica sempre na página: o leitor de tela só anuncia o que muda numa região que já existia. */
export function Avisos({ avisos }: { avisos: string[] }) {
  return (
    <div role="alert" className="grid gap-3 not-empty:mb-3">
      {avisos.map((aviso) => (
        // Sem o role do Alert: a região em volta já é o alerta, e dois anunciariam duas vezes.
        <Alert key={aviso} role={undefined} variant="destructive">
          <AlertDescription>
            <p>{aviso}</p>
          </AlertDescription>
        </Alert>
      ))}
    </div>
  );
}
