import type { NextConfig } from "next";

// Os dois modos dividem só os componentes: as rotas da demonstração são os arquivos `*.demo.tsx`,
// que o modo ao vivo não reconhece como rotas, e o contrário também vale (AD-022).
const modo: NextConfig =
  process.env.NEXT_PUBLIC_MODO === "demo"
    ? { output: "export", trailingSlash: true, pageExtensions: ["demo.tsx"] }
    : { output: "standalone" };

const config: NextConfig = {
  ...modo,
  turbopack: {
    root: __dirname,
    rules: {
      "*.css": { loaders: ["@tailwindcss/turbopack"] },
    },
  },
};

export default config;
