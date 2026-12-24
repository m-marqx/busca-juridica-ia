// Só lê arquivos de out/, como a Vercel: `x/` é `x/index.html`, e o que falta é o 404.html.
import { readFile } from "node:fs/promises";
import { createServer } from "node:http";
import { extname, join } from "node:path";

const RAIZ = join(import.meta.dirname, "..", "out");
const TIPOS = {
  ".html": "text/html; charset=utf-8",
  ".txt": "text/plain; charset=utf-8",
  ".js": "text/javascript",
  ".css": "text/css",
  ".woff2": "font/woff2",
};

createServer(async (pedido, resposta) => {
  // `URL` resolve os `..`, então nada fora de out/ é lido.
  const { pathname } = new URL(pedido.url, "http://localhost");
  const caminho = decodeURIComponent(pathname).replace(/\/$/, "/index.html");
  const [status, arquivo] = await readFile(join(RAIZ, caminho)).then(
    (conteudo) => [200, conteudo],
    async () => [404, await readFile(join(RAIZ, "404.html"))],
  );
  const tipo = status === 404 ? ".html" : extname(caminho);
  resposta.writeHead(status, { "content-type": TIPOS[tipo] ?? "application/octet-stream" });
  resposta.end(arquivo);
}).listen(3101, "127.0.0.1");
