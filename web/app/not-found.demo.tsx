import Link from "next/link";

export default function NaoEncontrada() {
  return (
    <>
      <header className="topo">
        <h1>Página não encontrada</h1>
        <p>A demonstração só tem as consultas e perguntas da lista.</p>
      </header>
      <main>
        <div className="painel">
          <Link prefetch={false} href="/">Escolher uma consulta</Link>
        </div>
      </main>
    </>
  );
}
