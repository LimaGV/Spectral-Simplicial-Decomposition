# Adequação do MOLA à campanha futura

30 de 30 pilotos MOLA concluídos neste recorte. Implementação e parâmetros previamente validados foram mantidos: população 48, refinement 0.4, grids 30, arquivo 100. Nenhum ajuste foi feito por vitórias do DSC.

A avaliação considera integração, domínio/viabilidade, associação X/F, orçamento físico, retomada, identidade Full/DSC sem decomposição, CPU/memória e comportamento Full absoluto frente aos outros algoritmos. [Comparações Full](mola_full_comparisons.csv). Capacidades finais 100 versus 48 e múltiplos arquivos no DSC são limitações de comparabilidade, explicitadas em todos os resultados.

Decisão: MOLA permanece condicional para revisão futura do protocolo. Este recorte tem três sementes e apenas cinco benchmarks com desempenho integral; DTLZ1/2/WFG4 recebem testes reduzidos de identidade. Não há inclusão automática na campanha nem seleção por quantidade de vitórias DSC. A inclusão exigirá uma decisão metodológica própria sobre arquivo final, cobertura do escopo e plano confirmatório. NBI permanece desativado.

## Evidência numérica

MOLA Full frente a Full dos outros três algoritmos (15 comparações de medianas): `{"igd_plus": {"improves": 2, "worsens": 13, "ties": 0, "unavailable": 0}, "hypervolume": {"improves": 3, "worsens": 11, "ties": 1, "unavailable": 0}}`. Essa avaliação absoluta é separada das vitórias DSC e continua descritiva; as capacidades 100 e 48 diferem.

MOLA Full: 15 buscas, CPU mediana 31.7812s, wall mediana 32.6248s, pico máximo 292.062MiB. Todas as buscas concluídas passaram domínio, viabilidade, associação das respostas e orçamento completo, conforme o controlador.

MOLA DSC: 15 buscas, CPU mediana 30.25s, wall mediana 30.9731s, pico máximo 292.18MiB. Todas as buscas concluídas passaram domínio, viabilidade, associação das respostas e orçamento completo, conforme o controlador.

O perfil de custos, os arquivos por grupo e a cobertura de apenas cinco benchmarks integrais impedem transformar este piloto em aprovação automática para a campanha. Os dados sustentam uma revisão metodológica explícita do arquivo final e do protocolo futuro; nenhuma decisão nesta etapa depende exclusivamente de vitórias DSC.
