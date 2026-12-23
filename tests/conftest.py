from datetime import datetime
from pathlib import Path

ERROS = Path(__file__).parents[1] / "erros-pytest.log"


def pytest_runtest_logreport(report):
    # Um erro de fixture já se perdeu porque quem rodou só guardou a última linha da saída.
    if report.failed and report.when != "call":
        agora = datetime.now().astimezone().isoformat(timespec="seconds")
        with ERROS.open("a", encoding="utf-8") as arquivo:
            arquivo.write(f"{agora} {report.when} {report.nodeid}\n{report.longreprtext}\n\n")
