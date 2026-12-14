# Alterações e reprodução

Base: commit 8d2b050. Arquivos históricos em src/dse/_legacy, certificados de âncoras, benchmarks, SVD, otimizadores, NBI, orçamentos e relatórios anteriores mantêm seus hashes. A implementação pública ganhou estados explícitos, enumeração racional 1D/2D, contingência exata 3D e a mesma busca combinatória com uma matriz de sobreposição corrigida.

No ambiente congelado, executar: `python scripts/audit_geometry_robustness.py --phase reproduce`; `python scripts/audit_geometry_robustness.py`; `python -m pytest -q --junitxml=reports/local/geometry_final_tests.xml`; `python -m ruff check src scripts tests`; `python scripts/build_geometry_reports.py`. O primeiro comando preserva o caso legado; em outra plataforma o erro HiGHS pode não reaparecer, mas o fixture versionado mantém o problema observado.

As saídas tabulares e os pequenos dados matemáticos reproduzíveis são versionados. Históricos locais extensos ficam em raw/ e não são enviados. O script de relatórios exige a suíte executada sem falhas e registra separadamente suas verificações adicionais. A campanha permanece desativada e results/final vazio.
