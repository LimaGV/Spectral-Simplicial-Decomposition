# DSC adaptativo — revisão metodológica de 15/12/2026

Esta revisão foi solicitada **depois** dos pilotos documentados no commit `566da00`: 115 buscas de desempenho concluídas de 180 planejadas, com 13 diagnósticos completos do histórico. A seleção de benchmarks é uma revisão exploratória posterior à observação desses pilotos, e não uma seleção previamente registrada. Seus resultados continuam preservados e não são reclassificados como validação confirmatória do protocolo revisado.

O escopo passa a DTLZ1, DTLZ2, DTLZ5, WFG3, WFG4, MaF8, MaF9 e MaF13, todos com oito objetivos. A motivação é estudar a adaptação da decomposição a uma frente linear (DTLZ1), esférica (DTLZ2), degenerada (DTLZ5/WFG3), multimodal (WFG4), às construções poligonais (MaF8/9) e a objetivos redundantes (MaF13). Isso é uma delimitação metodológica solicitada, não evidência de superioridade do DSC. DTLZ6, DTLZ7 e MaF6 saem da campanha; implementações, configurações, referências e resultados são históricos preservados. Torneamento continua excluído. MOLA e NBI continuam implementados, desativados no novo escopo.

## Regra fixada antes da preparação das novas payoffs

Para cada objetivo i, a âncora deve pertencer ao conjunto de minimizadores globais de f_i e ser globalmente Pareto eficiente nos oito objetivos. A seleção maximiza `min_{i<j} ||(F(x_i)-F(x_j))/(nadir-ideal)||_2`, calculada **antes** do Z-score e sem projeção. Ideal e nadir são fixos por benchmark, independentes dos algoritmos, sementes e da payoff. Usam-se os registros congelados anteriores; DTLZ1 acrescenta ideal 0 e nadir 1/2. As escalas empíricas de DTLZ5 e WFG3 continuam identificadas como aproximadas. Não entram IGD+, HV, dimensão espectral, sobreposição ou desempenho de busca na seleção da payoff. Não há pesos de preferência entre objetivos normalizados.

As famílias analíticas ampliam as candidatas antigas: todas as permutações admissíveis dos oito eixos em DTLZ1/2 e WFG4, pontos contínuos das faces de mínimo e os extremos das arestas em MaF9. Os eixos atingem o limite superior sqrt(2) da distância normalizada em DTLZ1/2 e WFG4; escolhe-se um desarranjo determinístico, sem atribuir peso a qualquer objetivo. Em MaF8 os mínimos são únicos. Em MaF9 a comparação de distância é afim na região poligonal, e o perímetro fornece o limite superior, atingido pelos oito vértices. O alcance das provas é registrado, sem confundir uma busca finita com certificação global.

**Desempate determinístico (definido antes de gerar as payoffs):** se a maior distância mínima é positiva, usar a família simétrica ótima e o menor desarranjo lexicográfico das etiquetas canônicas do benchmark. O uso dessas etiquetas é apenas uma convenção de representação em soluções geometricamente equivalentes; não é uma prioridade de desempenho entre objetivos. Se a distância mínima é forçosamente zero, manter os pontos coincidentes. Preferir resíduos de distância nulos e, entre representações equivalentes, as variáveis de forma mais próximas do centro do domínio, com desempate lexicográfico. Nenhum desempate consulta SVD ou geometria projetada. O objetivo maximin é invariante a permutações dos objetivos e das unidades com escalas correspondentes; o representante lexicográfico não é alegado equivariante sob reetiquetagem.

DTLZ5 e WFG3 têm sete minimizadores individuais eficientes com o mesmo vetor objetivo; a distância mínima ótima é zero. O ponto de resíduo nulo é Pareto eficiente, mesmo que a descrição integral de suas frentes continue incompleta. Em MaF13, os cinco objetivos adicionais são idênticos e possuem o único ótimo de forma `(a,b)=(0,1/2)` com resíduos nulos; cinco âncoras coincidem em qualquer payoff admissível. Seu desempate usa `(0,1/2)`, `(1/2,0)`, `(1/2,1)` para os três primeiros objetivos, obtidos pela regra de proximidade ao centro. O primeiro também coincide com as âncoras adicionais; isso é permitido e explicitado. Outras formas residuais nulas são investigadas separadamente, sem escolher pelo indicador dos algoritmos. Não se usa uma perturbação dominada para aumentar a separação ou mudar d.

## Decomposição e protocolo

Z-score por coluna, SVD, energia, entropia espectral, dimensão efetiva exp(H) e arredondamento para cima permanecem byte a byte nos núcleos históricos. A dimensão é medida somente depois de escolhida a payoff. Se d=7, há um único grupo com os oito objetivos e a busca DSC é a mesma busca Full. Se d<7, utiliza-se o seletor simplicial existente: cobertura, teste robusto de dimensão afim, menor sobreposição, menor número de grupos, maior menor aresta. Coincidências são preservadas; uma impossibilidade de cobertura bloqueia a execução, sem fabricar vértices. A menor aresta dos grupos projetados e a distância mínima original da payoff são campos diferentes.

A campanha terá `8 × 3 × 2 × 30 = 1.440` execuções desativadas, totalizando 72.000.000 avaliações vetoriais exclusivas de otimização. As 30 sementes anteriores são preservadas. Os algoritmos são NSGA-II, NSGA-III e MOEA/D com Tchebicheff interno; população 48, condições Full e DSC, orçamento 50.000 incluindo inicialização. Preparação compartilhada, verificação de âncoras e pós-processamento são contados separadamente. IGD+ e HV são principais; spacing e entropia normalizada dos ganhos são complementares.

Testes curtos de equivalência de trajetória são testes de software, com métricas desativadas e sementes auxiliares, não pilotos de desempenho. Não se executa a campanha ou novo piloto nesta revisão. `campaign_enabled: false` e `results/final` vazio permanecem requisitos. O relatório de preparação registra limitações de referência, certificação, impossibilidade geométrica e custo, sem liberar automaticamente a prontidão científica.

## DTLZ1 e fontes

DTLZ1 usa M=8, k=5, n=12, domínio [0,1]^12, g=100·sum((x_j−1/2)^2+1−cos(20π(x_j−1/2))) nas cinco últimas variáveis. A frente é F≥0, sum(F)=1/2, alcançada com essas cinco variáveis em 1/2. O oracle independente usa produtos escalares e a referência é amostrada diretamente no simplex, sem saídas de otimizadores. A realização inversa das decisões, os extremos, a normalização e identidades analíticas de IGD+/HV são conferidos separadamente.

Fontes: [formulação DTLZ e frente analítica](https://pymoo.org/problems/many/dtlz.html), [DTLZ1 no MOEA Framework](https://moeaframework.org/javadoc/org/moeaframework/problem/DTLZ/DTLZ1.html), [MaF13 no MOEA Framework](https://moeaframework.org/javadoc/org/moeaframework/problem/MaF/MaF13.html). As provas específicas de seleção são desenvolvidas no código/relatório desta revisão, não atribuídas a essas bibliotecas.

## Reprodução dos relatórios e validação

Com as dependências travadas instaladas e o diretório do repositório como diretório atual:

```powershell
$env:DSE_VALIDATE_WITHOUT_NBI='1'
$env:DSE_VALIDATE_WITHOUT_MOLA='1'
$env:DSC_TRAJECTORY_RECEIPTS='reports/validation/adaptive_dsc/raw/trajectory_receipts'
.\.venv\Scripts\python.exe scripts/prepare_adaptive_dsc.py --use-cached-external-oracle
.\.venv\Scripts\python.exe -m pytest --junitxml=reports/validation/adaptive_dsc/tests.xml
.\.venv\Scripts\python.exe scripts/finalize_adaptive_validation.py
```

A reconstrução reutiliza os registros imutáveis e a auditoria pública de candidatas; não depende de raw/ e não faz consultas aos modelos. Os testes de validação fazem suas próprias consultas curtas, fora da campanha. O oracle Java foi executado na preparação original e tem fixture independente publicada; sua execução nova exige os caches MOEA/JDK descritos no script. A evidência de preservação de 8.207 arquivos refere-se à execução local desta revisão: o clone público não inclui os dados históricos privados.

A verificação portátil de MaF8 aceita diferença de representação de até 2e-14 entre as coordenadas trigonométricas do mesmo vértice analítico. A geração continua usando os vértices canônicos, sem deslocamentos. A CI inicial passou no Windows e identificou essa diferença de libm no Linux. O registro `frozen_payoffs/portable-v1` preserva exatamente as matrizes, âncoras, grupos e custos anteriores, acrescentando somente a nova identidade da verificação. O primeiro registro permanece preservado; a revisão não faz novas consultas de preparação.
