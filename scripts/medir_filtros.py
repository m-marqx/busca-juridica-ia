"""Mede a latência da busca densa com filtros (RF17), que é exata e não usa o HNSW.

python scripts/medir_filtros.py   na raiz do repositório, com DATABASE_URL definida

Mesmo protocolo de `avaliar`: consulta codificada na CPU, k=10, 10 buscas de aquecimento e as 150
consultas do gabarito, uma vez para cada filtro. Grava data/resultados/latencia_filtros.csv.
"""

import functools
import time

import pandas as pd
from sqlalchemy import text

from projeto_b import avaliacao, busca, config, db

MODELO, K = "bge-m3", 10
# Os dois extremos de custo no JurisTCU: 1,0% e 98,7% dos documentos.
FILTROS = {
    "area=Desestatização": busca.Filtros(area="Desestatização"),
    "ano_de=2003": busca.Filtros(ano_de=2003),
}


def main() -> None:
    linhas = []
    eng = db.engine()
    try:
        with eng.connect() as conn:
            consultas = conn.execute(
                text("SELECT id, grupo, texto FROM consulta ORDER BY grupo, id")
            ).all()
            for nome, filtros in FILTROS.items():
                print(f"medir_filtros: densa {MODELO}, {nome} ({len(consultas)} consultas)")
                buscar = functools.partial(busca.densa, conn, modelo=MODELO, k=K, filtros=filtros)
                rankings, tempos_ms = avaliacao._medir(buscar, consultas, time.perf_counter)
                # Os dois filtros têm mais de 10 documentos: menos que isso é filtro ou banco errado
                # e o tempo não valeria.
                if any(len(ranking) != K for ranking in rankings.values()):
                    raise SystemExit(f"{nome}: há consulta com menos de {K} documentos")
                linhas.append(
                    {"filtro": nome, "modo": "densa", "modelo": MODELO}
                    | avaliacao.latencia(tempos_ms)
                )
    finally:
        eng.dispose()
    destino = config.pasta_resultados() / "latencia_filtros.csv"
    tabela = pd.DataFrame(linhas).round(2).to_csv(index=False, lineterminator="\n")
    destino.write_text(tabela, encoding="utf-8", newline="\n")
    print(tabela, end="")


if __name__ == "__main__":
    main()
