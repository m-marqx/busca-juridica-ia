/** Leva o foco ao primeiro campo com erro e deixa na tela também o rótulo e as mensagens dele. */
export function focarErro(formulario: HTMLFormElement | null) {
  const campo = formulario?.querySelector<HTMLElement>("[aria-invalid]");
  campo?.focus();
  campo?.closest("[data-slot=field]")?.scrollIntoView({ block: "nearest" });
}
