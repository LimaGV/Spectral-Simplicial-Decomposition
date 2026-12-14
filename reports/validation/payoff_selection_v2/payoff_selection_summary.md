# Seleção geométrica de payoff — resultados executados

Existe exatamente um registro ativo v2 selecionado para cada uma das nove instâncias. A mesma seleção será reutilizada por todos os algoritmos e sementes da instância. A correção da regra externa foi autorizada nesta tarefa; as regras matemáticas internas permanecem inalteradas. Os nove registros v1 continuam preservados no diretório próprio.

| Instância | Payoffs válidas únicas | ID selecionado | d | K | Ω máxima | L mínima | Consultas | Certificação |
|---|---:|---|---:|---:|---:|---:|---:|---|
| dtlz2 | 24 | 63a6316ded2b | 1 | 4 | 1 | 2.82842712475 | 34 | ANALYTICAL_MINIMA_VALIDATED_GEOMETRY |
| dtlz5 | 1 | dd864dc9b007 | 1 | 7 | 1 | 8.5523597412 | 16 | ANALYTICAL_MINIMA_VALIDATED_GEOMETRY |
| dtlz6 | 1 | d33966a32760 | 1 | 7 | 1 | 8.5523597412 | 16 | ANALYTICAL_MINIMA_VALIDATED_GEOMETRY |
| wfg3 | 1 | 0e323a704595 | 1 | 7 | 1 | 8.5523597412 | 48 | ANALYTICAL_MINIMA_VALIDATED_GEOMETRY |
| maf6 | 24 | 6998cc7cc5e2 | 1 | 4 | 0 | 5.3452247073e-09 | 50 | ANALYTICAL_MINIMA_VALIDATED_GEOMETRY |
| maf8 | 1 | 062ed34ecf7f | 3 | 2 | 0 | 2.1796945758 | 16 | ANALYTICAL_MINIMA_VALIDATED_GEOMETRY |
| maf9 | 24 | aee1db686a79 | 2 | 3 | 0 | 2.33051210427 | 64 | ANALYTICAL_MINIMA_VALIDATED_GEOMETRY |
| maf13 | 24 | b30bc20bcb90 | 1 | 6 | 1 | 6.53197264742 | 30 | ANALYTICAL_MINIMA_VALIDATED_GEOMETRY |
| turning | 1 | a74b88dd58d6 | 2 | 3 | 0 | 0.593308041188 | 16 | NUMERICAL_GLOBAL_CERTIFICATE |

## Comparação exclusivamente geométrica e de custo

| Instância | Antiga d/K/Ω | Nova d/K/Ω | L antiga → nova | Consultas antigas → nova |
|---|---|---|---|---|
| dtlz2 | 7/1/0 | 1/4/1 | 4.2761798706 → 2.82842712475 | 8 → 34 |
| dtlz5 | 1/7/1 | 1/7/1 | 8.5523597412 → 8.5523597412 | 8 → 16 |
| dtlz6 | 1/7/1 | 1/7/1 | 8.5523597412 → 8.5523597412 | 8 → 16 |
| wfg3 | 1/7/1 | 1/7/1 | 8.5523597412 → 8.5523597412 | 8 → 48 |
| maf6 | 1/7/1 | 1/4/0 | 8.5523597412 → 5.3452247073e-09 | 8 → 50 |
| maf8 | 3/2/0 | 3/2/0 | 2.1796945758 → 2.1796945758 | 8 → 16 |
| maf9 | 2/3/0 | 2/3/0 | 2.16478440058 → 2.33051210427 | 8 → 64 |
| maf13 | 2/6/1 | 1/6/1 | 4.2761798706 → 6.53197264742 | 8 → 30 |
| turning | 2/3/0 | 2/3/0 | 0.593308041188 → 0.593308041188 | 8 → 16 |

## Comparação com a política geométrica v1 preservada

| Instância | v1 d/K/Ω | v2 d/K/Ω | Mesmas candidatas? |
|---|---|---|---|
| dtlz2 | 7/1/0 | 1/4/1 | não: eixos certificados adicionados |
| dtlz5 | 1/7/1 | 1/7/1 | sim |
| dtlz6 | 1/7/1 | 1/7/1 | sim |
| wfg3 | 1/7/1 | 1/7/1 | sim |
| maf6 | 1/4/0 | 1/4/0 | sim |
| maf8 | 3/2/0 | 3/2/0 | sim |
| maf9 | 2/3/0 | 2/3/0 | sim |
| maf13 | 1/6/1 | 1/6/1 | sim |
| turning | 2/3/0 | 2/3/0 | sim |

DTLZ2 passa de d=7, K=1 e Ω=0 para d=1, K=4 e Ω=1 entre as candidatas avaliadas. Há dois fatores explícitos: inclusão das recombinações de eixos certificadas discutidas com o usuário e precedência da dimensão. Aplicar a regra v1 a esse conjunto ampliado ainda escolheria a canônica d=7, Ω=0. O resultado não é uma afirmação sobre todas as payoffs possíveis de DTLZ2.

A ordem corrigida é decisiva: dimensão vem primeiro; sobreposição vem depois; em seguida número de grupos e separação. Por isso uma candidata pode vencer com aresta muito curta ou com mais grupos. Nenhum limiar foi ajustado para evitar ou favorecer esse resultado. Consultar candidate_results.csv para todas as alternativas, inclusive duplicatas e exclusões.

A checagem algébrica NBI encontrou 13 CHIMs degenerados em 52 contextos. Em MaF6 isso inclui três dos quatro grupos escolhidos e o Full. Esses diagnósticos não alteraram os critérios geométricos nem acionaram outro método de otimização.

MaF13 conserva cinco linhas coincidentes obrigatórias, pois f4..f8 têm um único minimizador comum. Como restam só três outras linhas, há no máximo quatro posições distintas e d<=3. Um simplexo não degenerado contém no máximo uma dessas cinco etiquetas; há no máximo C(3,d)<=3 geometrias de células que contêm essa posição. Cobrir as cinco etiquetas força uma repetição geométrica e Ω máxima=1. O polo comum de f2/f3 permite d=1, caso analítico adicional validado.

Testes: 197 executados, 197 aprovados, 0 falhos e 0 ignorados. A CI portável é verificada após o envio da branch; a preparação completa registrada foi executada no Windows com os dados locais.

Pendências: decidir e revisar a alocação da preparação compartilhada no orçamento por execução; congelar referências/normalização; resolver as pendências NBI. A busca é finita e não prova otimalidade sobre todas as payoffs admissíveis. O critério geométrico não garante qualidade dos otimizadores, e famílias sensíveis a arredondamentos exigem o uso do registro congelado. A campanha permanece desativada, results/final vazio e main sem merge automático.
