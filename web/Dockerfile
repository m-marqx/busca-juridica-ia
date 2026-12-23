FROM node:22.24.0-alpine3.25 AS base
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1

FROM base AS build
COPY package.json package-lock.json ./
RUN --mount=type=cache,target=/root/.npm npm ci
COPY . .
# O Next grava a URL no JavaScript do navegador: mudar o valor exige refazer a imagem.
ARG NEXT_PUBLIC_API_URL=
RUN NEXT_PUBLIC_API_URL="$NEXT_PUBLIC_API_URL" npm run build

FROM base
# HOSTNAME: o Docker põe nela o id do contêiner, e o server.js escutaria só nesse endereço.
ENV NODE_ENV=production \
    HOSTNAME=0.0.0.0 \
    PORT=3000
COPY --from=build /app/.next/standalone ./
COPY --from=build /app/.next/static ./.next/static

USER node
EXPOSE 3000

HEALTHCHECK --interval=10s --timeout=5s --start-period=30s --start-interval=1s --retries=3 \
    CMD ["node", "-e", "fetch('http://127.0.0.1:3000').then((r) => process.exit(r.ok ? 0 : 1), () => process.exit(1))"]

CMD ["node", "server.js"]
