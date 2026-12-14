# Seleção geométrica de payoff — resultados executados

Existe exatamente um registro ativo selecionado para cada uma das nove instâncias. A mesma seleção será reutilizada por todos os algoritmos e sementes da instância. A nova regra externa foi autorizada nesta tarefa; as regras matemáticas internas permanecem inalteradas.

| Instância | Payoffs válidas únicas | ID selecionado | d | K | Ω máxima | L mínima | Consultas | Certificação |
|---|---:|---|---:|---:|---:|---:|---:|---|
| dtlz2 | 1 | f3b0506cad55 | 7 | 1 | 0 | 4.2761798706 | 16 | ANALYTICAL_MINIMA_VALIDATED_GEOMETRY |
| dtlz5 | 1 | 5f596c75d1d4 | 1 | 7 | 1 | 8.5523597412 | 16 | ANALYTICAL_MINIMA_VALIDATED_GEOMETRY |
| dtlz6 | 1 | 58e397ef50de | 1 | 7 | 1 | 8.5523597412 | 16 | ANALYTICAL_MINIMA_VALIDATED_GEOMETRY |
| wfg3 | 1 | f1850ffccdbf | 1 | 7 | 1 | 8.5523597412 | 48 | ANALYTICAL_MINIMA_VALIDATED_GEOMETRY |
| maf6 | 24 | 3825eb7acab1 | 1 | 4 | 0 | 5.3452247073e-09 | 50 | ANALYTICAL_MINIMA_VALIDATED_GEOMETRY |
| maf8 | 1 | a1e2e6567cec | 3 | 2 | 0 | 2.1796945758 | 16 | ANALYTICAL_MINIMA_VALIDATED_GEOMETRY |
| maf9 | 24 | 692a40118c8f | 2 | 3 | 0 | 2.33051210427 | 64 | ANALYTICAL_MINIMA_VALIDATED_GEOMETRY |
| maf13 | 24 | 6d73694b340b | 1 | 6 | 1 | 6.53197264742 | 30 | ANALYTICAL_MINIMA_VALIDATED_GEOMETRY |
| turning | 1 | 25d68f6982db | 2 | 3 | 0 | 0.593308041188 | 16 | NUMERICAL_GLOBAL_CERTIFICATE |

## Comparação exclusivamente geométrica e de custo

| Instância | Antiga d/K/Ω | Nova d/K/Ω | L antiga → nova | Consultas antigas → nova |
|---|---|---|---|---|
| dtlz2 | 7/1/0 | 7/1/0 | 4.2761798706 → 4.2761798706 | 8 → 16 |
| dtlz5 | 1/7/1 | 1/7/1 | 8.5523597412 → 8.5523597412 | 8 → 16 |
| dtlz6 | 1/7/1 | 1/7/1 | 8.5523597412 → 8.5523597412 | 8 → 16 |
| wfg3 | 1/7/1 | 1/7/1 | 8.5523597412 → 8.5523597412 | 8 → 48 |
| maf6 | 1/7/1 | 1/4/0 | 8.5523597412 → 5.3452247073e-09 | 8 → 50 |
| maf8 | 3/2/0 | 3/2/0 | 2.1796945758 → 2.1796945758 | 8 → 16 |
| maf9 | 2/3/0 | 2/3/0 | 2.16478440058 → 2.33051210427 | 8 → 64 |
| maf13 | 2/6/1 | 1/6/1 | 4.2761798706 → 6.53197264742 | 8 → 30 |
| turning | 2/3/0 | 2/3/0 | 0.593308041188 → 0.593308041188 | 8 → 16 |

A ordem dos critérios é decisiva: sobreposição vence dimensão; dimensão vence número de grupos; separação vem depois. Por isso uma candidata pode vencer com aresta muito curta ou com mais grupos. Nenhum limiar foi ajustado para evitar ou favorecer esse resultado. Consultar candidate_results.csv para todas as alternativas, inclusive duplicatas e exclusões.

A checagem algébrica NBI encontrou 9 CHIMs degenerados em 49 contextos. Em MaF6 isso inclui três dos quatro grupos escolhidos e o Full. Esses diagnósticos não alteraram os critérios geométricos nem acionaram outro método de otimização.

MaF13 conserva cinco linhas coincidentes obrigatórias, pois f4..f8 têm um único minimizador comum. Como restam só três outras linhas, há no máximo quatro posições distintas e d<=3. Um simplexo não degenerado contém no máximo uma dessas cinco etiquetas; há no máximo C(3,d)<=3 geometrias de células que contêm essa posição. Cobrir as cinco etiquetas força uma repetição geométrica e Ω máxima=1. O polo comum de f2/f3 permite d=1, caso analítico adicional validado.

Testes: 190 executados, 190 aprovados, 0 falhos e 0 ignorados. A CI portável é verificada após o envio da branch; a preparação completa registrada foi executada no Windows com os dados locais.

Pendências: decidir e revisar a alocação da preparação compartilhada no orçamento por execução; congelar referências/normalização; resolver as pendências NBI. A busca é finita e não prova otimalidade sobre todas as payoffs admissíveis. O critério geométrico não garante qualidade dos otimizadores, e famílias sensíveis a arredondamentos exigem o uso do registro congelado. A campanha permanece desativada, results/final vazio e main sem merge automático.
