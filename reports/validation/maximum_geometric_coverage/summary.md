# Cobertura geométrica máxima — validação de 16/12/2026

Foram comparadas A (operacional, menor sobreposição) e B (experimental, maior cobertura) sobre oito payoffs/projeções congeladas. Nenhum piloto, consulta ao modelo, indicador de desempenho, MOLA, NBI ou campanha definitiva foi executado. A continua sendo o padrão.

| Benchmark | d | Cobertura A | Cobertura B | Grupos A/B | Sobreposição A/B | Cotas B em 50k | Custo B seleção + células (wall) | Certificação B |
|---|---:|---:|---:|---:|---:|---|---:|---|
| DTLZ1 | 7 | 100.000000% | 100.000000% | 1/1 | 0/0 | 50000 | 0.0083s | Ótimo discreto condicionado à geometria numérica |
| DTLZ2 | 7 | 100.000000% | 100.000000% | 1/1 | 0/0 | 50000 | 0.0089s | Ótimo discreto condicionado à geometria numérica |
| DTLZ5 | 1 | 100.000000% | 100.000000% | 7/7 | 1/1 | 7143, 7143, 7143, 7143, 7143, 7143, 7142 | 0.0130s | Ótimo discreto condicionado à geometria numérica |
| WFG3 | 1 | 100.000000% | 100.000000% | 7/7 | 1/1 | 7143, 7143, 7143, 7143, 7143, 7143, 7142 | 0.0130s | Ótimo discreto condicionado à geometria numérica |
| WFG4 | 7 | 100.000000% | 100.000000% | 1/1 | 0/0 | 50000 | 0.0075s | Ótimo discreto condicionado à geometria numérica |
| MAF8 | 3 | 8.578644% | 100.000000% | 2/6 | 0/0 | 8334, 8334, 8333, 8333, 8333, 8333 | 1.4682s | Ótimo discreto condicionado à geometria numérica |
| MAF9 | 2 | 39.644661% | 100.000000% | 3/6 | 0/0 | 8334, 8334, 8333, 8333, 8333, 8333 | 0.6363s | Ótimo discreto condicionado à geometria numérica |
| MAF13 | 2 | 100.000000% | 100.000000% | 6/6 | 1/1 | 8334, 8334, 8333, 8333, 8333, 8333 | 0.0177s | Ótimo discreto condicionado à geometria numérica |

As cotas são diagnósticas: não foram gastas em otimização. [Tabela completa](comparison.csv), [todos os diagnósticos](diagnostics.csv), [fronteira cobertura/grupos](coverage_group_frontier.csv) e [casos](cases/). Cada caso separa CPU/wall/RSS, custo de seleção, arranjo, fronteira e evidências de interseção independentes.

## Respostas às nove questões

1. A política A deixa regiões do fecho convexo sem cobertura, apesar de cobrir todos os rótulos.
2. Isso ocorre em MaF8 (8,578644% cobertos; 91,421356% descobertos) e MaF9 (39,644661% cobertos; 60,355339% descobertos). Os outros seis já têm cobertura integral.
3. Há uma família admissível de cobertura integral nos oito benchmarks, verificada por todas as células do arranjo.
4. Sob a hierarquia completa, MaF8 passa de dois para seis grupos (+4), MaF9 de três para seis (+3); os demais mantêm seus grupos. A fronteira independente está no CSV, sem substituir a hierarquia.
5. MaF8/MaF9 alcançam 100% sem sobreposição de volume. DTLZ5/WFG3 exigem sete segmentos idênticos para os sete rótulos coincidentes; MaF13 exige seis triângulos idênticos. Nesses três casos a sobreposição máxima 1 é inevitável. DTLZ1/2/WFG4 mantêm um grupo integral 7D.
6. O custo adicional necessário a B é construir o arranjo e resolver os estágios MILP. A tabela registra a soma; comparison.csv separa esse custo do seletor A e dos diagnósticos opcionais. CPU/wall/RSS foram medidos em processos novos por benchmark/política; não são tempos de otimização.
7. Há relação demonstrável em MaF8: PS local é o fecho dos vértices-alvo e existe um mapa afim das coordenadas espectrais para os alvos de decisão. Cobrir H cobre sua imagem. A recíproca é falsa: o exemplo de três grupos cobre 100% do octógono e só 29,289322% de H. Para MaF9 a relação falha: A e B deixam sem representação toda a área INTERIOR do octógono Pareto, apesar de B cobrir H. Fronteiras podem conter soluções locais; têm área zero e não foram completamente caracterizadas.
8. A geometria usa ponto flutuante e tolerâncias fixadas no código/configuração; não é um certificado racional exato de volume. Há verificações de conservação, reconstrução de cada simplexo e interseções pelo motor anterior. Os MILPs reportam estágios/limites/gaps; um timeout preserva uma família viável e não declara otimalidade subordinada. Arranjos grandes podem ser inconclusivos, com erro explícito.
9. B é uma alternativa geométrica para investigação, sem base para promoção automática a padrão. O contraexemplo MaF9, a divisão menor do orçamento e a ausência de novos experimentos impedem alegar melhora de IGD+, HV ou desempenho. A segue operacional, campaign_enabled=false e sem merge na main.

## MaF8: prova e exemplo diagnóstico

O octógono regular de raio unitário tem área 2√2. Cada quadrilátero de quatro vértices consecutivos da família A tem área √2/2; seus interiores são disjuntos. Logo a união tem área √2, exatamente 50%. A prova do PS por distâncias euclidianas e a triangulação em leque do exemplo estão em [metodologia](../../../docs/maximum_geometric_coverage.md). A família B cobre 100% do PS em decisão, com seis grupos de quatro objetivos. O exemplo de três grupos não foi privilegiado no seletor.

## MaF9: certificado em decisão

No interior do octógono, cada distância absoluta à reta coincide com uma função afim. Em cada grupo A/B, as normais estão contidas em um semicírculo fechado: existe uma direção não nula que não aumenta nenhuma distância e reduz ao menos uma. Um pequeno passo permanece no octógono, que é sempre viável sob as restrições originais. Cada ponto interior é, portanto, dominado no subproblema correspondente. Os vetores de descida e derivadas constam dos JSON. Para a tripla balanceada {f1,f4,f6}, pesos estritamente positivos cancelam as normais e certificam todo o octógono como globalmente eficiente do subproblema. Essa tripla é apenas um diagnóstico. Não se confunde seu PS com o fecho das âncoras nem se caracteriza o PS em todo o domínio externo.

## Certificação e fontes

Há otimalidade combinatória de todos os critérios nos oito casos B, condicionada às células e coeficientes numéricos verificados. Os fatos sobre áreas de MaF8, direções locais de MaF9 e coincidências têm argumentos analíticos separados. Os arquivos NPZ em geometry/ conservam células, volumes, candidatos e incidências, incluindo a região não coberta por A. Não se apresenta aproximação numérica como prova racional exata.

As definições de distâncias e domínio seguem os códigos originais [MaF8](https://github.com/BIMK/PlatEMO/blob/master/PlatEMO/Problems/Multi-objective%20optimization/MaF/MaF8.m) e [MaF9](https://github.com/BIMK/PlatEMO/blob/master/PlatEMO/Problems/Multi-objective%20optimization/MaF/MaF9.m), já fixados no projeto. O motor discreto usa [SciPy milp](https://docs.scipy.org/doc/scipy-1.17.1/reference/generated/scipy.optimize.milp.html). Provas, restrições e limites em [metodologia](../../../docs/maximum_geometric_coverage.md).

[Galeria](figures.md), [manifesto](manifest.json), [validação local](local_tests.xml), [preservação](preservation.json).

## Validação final e custos

94 testes locais passaram (53 novos e 41 regressões anteriores); um teste histórico MaF6 foi excluído do escopo ativo. A [CI Windows/Ubuntu](https://github.com/LimaGV/Spectral-Simplicial-Decomposition/actions/runs/49801085152) passou os mesmos 94 testes e as 16 comparações por plataforma, sem MOLA/NBI. Os 11108 arquivos históricos protegidos conservaram seus hashes. [Recibo](validation_checks.json), [proveniência](source_provenance.json), [diagnósticos completos](details.md), [custos](resources.md).

As reexecuções geométricas de A custaram 13,714s em MaF8 e 2,258s em MaF9; B (arranjo + seleção) consumiu 1,468s e 0,636s, respectivamente. Isso mede preparação geométrica, sem inferir tempo ou qualidade da otimização. As cotas de seis grupos caem para 8.333–8.334 avaliações, fator que exige investigação futura antes de promover B.
