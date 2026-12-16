"""Index locally retained pilot artifacts without running models or indicators."""

import csv
import hashlib
import json

from dse.environment import ROOT

REPORT = ROOT / "reports/validation/adaptive_dsc_performance"


def main():
    manifest = json.loads((REPORT / "validation_manifest.json").read_text(encoding="utf-8"))
    assert manifest["completed_runs"] == 120
    assert manifest["synchronized_igd_histories"] == 120
    rows = []
    for directory in ("raw", "cases"):
        for path in sorted((REPORT / directory).rglob("*")):
            if not path.is_file():
                continue
            digest = hashlib.sha256()
            with path.open("rb") as stream:
                while block := stream.read(1024 * 1024):
                    digest.update(block)
            rows.append(
                dict(
                    path=path.relative_to(REPORT).as_posix(),
                    bytes=path.stat().st_size,
                    sha256=digest.hexdigest(),
                )
            )
    with (REPORT / "local_artifacts.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, ("path", "bytes", "sha256"), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    totals = dict(
        files=len(rows),
        bytes=sum(r["bytes"] for r in rows),
        complete_optimization_histories=sum(
            r["path"].startswith("raw/search/") and r["path"].endswith("/history.npz") for r in rows
        ),
        optimization_vectors=manifest["optimization_queries"],
        model_queries_by_this_indexer=0,
    )
    assert totals["complete_optimization_histories"] == 120
    manifest["local_artifacts"] = {**totals, "inventory": "local_artifacts.csv"}
    manifest["postprocessing_tools_sha256"] = {
        p.relative_to(REPORT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted((REPORT / "analysis_tools").glob("*.py"))
    }
    (REPORT / "validation_manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    storage = f"""# Evidências locais e retomada

Os resultados consolidados, gráficos, recibos de validação e este índice são versionados. Os diretórios `raw/` e `cases/` são preservados localmente e ignorados pelo Git, conforme o procedimento do projeto. Não foram enviados ao GitHub os históricos e checkpoints binários. O índice [local_artifacts.csv](local_artifacts.csv) contém caminho relativo, tamanho e SHA-256 de {totals["files"]} arquivos ({totals["bytes"]:,} bytes).

Há 120 históricos completos em `raw/search/<caso>/history.npz`, totalizando 6.000.000 vetores de otimização. Cada histórico contém X, F, G, H, fase e grupo, incluindo a inicialização; viabilidade é recuperável de G/H. `operational_history.npz` separa as verificações das oito âncoras. `solutions.npz` preserva o arquivo final retornado e seu filtro ND global. `history_nd_archive.npz` é derivado somente do histórico viável. Configurações, identidades, recibos de tempo/contagem e checkpoints ficam no mesmo diretório, sem substituir os arquivos finais.

`cases/search/`, `cases/igd/` e `cases/hv/` conservam os recibos por execução. O índice descreve o estado após esta etapa diagnóstica; deve ser regenerado quando um diagnóstico pendente for concluído. CPU indisponível após interrupção e HV pendente permanecem nulos, nunca zeros.

O código das buscas é o commit `bbf3d90f64ef34ff1dd16e3645b354dba8c96fc9`; o hash de conteúdo comum às 120 buscas está em [validation_checks.json](validation_checks.json). Os relatórios e ferramentas deste diretório não entram nesse hash. Para reaproveitar casos concluídos ou retomar checkpoints, use `scripts/validate_adaptive_performance.py --phase search --workers 2`; não apague recibos/configurações locais. A retomada é bloqueada quando não há recibo seguro para contabilizar as consultas físicas anteriores. Não se executou novamente nenhuma busca para gerar estes relatórios.

Para completar apenas o HV exato pendente, use `scripts/analyze_adaptive_performance.py --phase hv` com os históricos preservados. Esse processo não chama o modelo nem modifica a busca. Os limites podem ser ampliados explicitamente pelos argumentos `--hv-case-seconds` e `--hv-stage-seconds`. Após novos diagnósticos, regenere os CSVs com `scripts/report_adaptive_performance.py`, a revisão com `reports/validation/adaptive_dsc_performance/analysis_tools/review_results.py`, a interpretação com `reports/validation/adaptive_dsc_performance/analysis_tools/interpret_results.py` e o índice com `reports/validation/adaptive_dsc_performance/analysis_tools/index_artifacts.py`. As conclusões publicadas correspondem aos limites operacionais registrados em [hv_status.json](hv_status.json).
"""
    (REPORT / "storage_and_resume.md").write_text(storage, encoding="utf-8", newline="\n")
    summary = REPORT / "summary.md"
    body = summary.read_text(encoding="utf-8").split("\n## Evidências locais e retomada\n")[0]
    body += "\n## Evidências locais e retomada\n\nOs 120 históricos completos e checkpoints foram preservados localmente. [Armazenamento e retomada](storage_and_resume.md), [índice SHA-256](local_artifacts.csv). Arquivos binários de raw/cases não foram enviados ao GitHub; os relatórios consolidados são versionados.\n"
    summary.write_text(body, encoding="utf-8", newline="\n")
    print(json.dumps(totals, indent=2))


if __name__ == "__main__":
    main()
