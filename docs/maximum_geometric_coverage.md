# Seleção por cobertura geométrica máxima — revisão de 16/12/2026

Esta investigação parte de `validation/adaptive-dsc-performance`, commit `64021e6cf3ef81f4cf52989da9efbf226e6ee935`, e fica em `feature/maximum-geometric-coverage`. Ela sucede os pilotos já publicados. Não é apresentada como uma escolha anterior aos experimentos. A política A continua operacional. B é uma alternativa explicitamente experimental, sem aprovação de uso na campanha.

## Escopo preservado

São usados os mesmos oito objetivos e as mesmas payoffs maximin, âncoras certificadas, escalas, Z-score, SVD, energia, entropia, posto efetivo, arredondamento e projeções dos oito benchmarks ativos. Os arquivos anteriores de produção, configuração, referência, resultados e histórico são protegidos por hashes. Os módulos anteriores não foram alterados. Nenhuma resposta do benchmark, piloto de otimização ou novo indicador de desempenho é calculado. MOLA e NBI não são executados, inclusive na CI desta revisão. `configs/experiment.yaml` continua com `campaign_enabled: false`.

`coverage_selection.select_maximum_coverage` é uma nova entrada experimental; o executor e `geometry.select_cover` continuam usando a política anterior. A nova configuração separada `configs/maximum_geometric_coverage.yaml` registra `operational_policy: A` e `alternative_policy_enabled: false`. Sua promoção exigirá aprovação explícita e mudança posterior. As branches/commits anteriores permitem reproduzir seus resultados com as respectivas identidades de código e retomar seus checkpoints; esta branch não redefine a identidade dos experimentos antigos.

## Definição e ordem

Para os pontos espectrais congelados P em R^d, H=conv(P). A medida usada é comprimento em d=1, área em d=2 e volume ambiente d-dimensional nas demais dimensões:

`C(F) = Vol_d(union_{s in F} s) / Vol_d(H)`.

Ela não é cobertura de rótulos nem o hipervolume multiobjetivo. Interseções, inclusive triplas ou superiores, são contadas apenas uma vez.

Todos os rótulos devem ocorrer, cada grupo tem d+1 rótulos distintos e a admissibilidade continua sendo o predicado anterior: menor valor singular das arestas maior que `1e-10 * max(1, sigma_max)`. Os `C(m,d+1)` candidatos são gerados exaustivamente; não se usam amostragem, candidatos extras ou jitter. Rótulos coincidentes são mantidos, sem deslocar suas coordenadas. Quando d=m−1 o único candidato admissível é o grupo integral.

A ordem é lexicográfica: maior C; menor máximo de sobreposição; menor número de grupos; maior menor aresta global; maior soma das menores arestas de cada grupo; índices lexicograficamente menores. Não há soma ponderada entre critérios. A sobreposição continua sendo volume da interseção dividido pelo menor volume entre os dois simplexos.

## União por células e verificação

O motor novo subdivide H por todos os hiperplanos das faces dos candidatos. A classificação por um interior de célula é constante dentro dela, após verificar que nenhuma face atravessa seu interior além da tolerância. Os volumes positivos das células interiores disjuntas são somados segundo sua incidência nos simplexos selecionados.

O corte de um politopo convexo preserva seus vértices do semiespaço e inclui as interseções do plano com todos os segmentos entre vértices. Todas as arestas verdadeiras estão incluídas; os segmentos diagonais adicionais permanecem no politopo e não ampliam o fecho do corte. Um novo fecho convexo retém os vértices extremos. Isso é uma forma de arranjo de hiperplanos/decomposição em células, não um seletor Delaunay. Triangulações de faces servem apenas para medida e desenho.

São verificados: conservação por corte, conservação total de H, reconstrução do volume de CADA candidato a partir das células, inexistência de célula interior sem testemunha e limites de medida/interseção. As interseções dos pares selecionados A/B são comparadas com `intersections.intersection_fraction`, o motor anterior independente de células, com aritmética racional 2D e fallback racional 3D quando necessário. NPZ públicos em `geometry/` contêm pontos, candidatos, células, volumes e incidências; os índices não cobertos de cada caso identificam a região ausente.

As tolerâncias do código/configuração são fixas: distância de planos `1e-10` e união de vértices `1e-11` no referencial interno uniformemente escalado; verificação de volume relativa a H `1e-8`; sobreposição nula conforme a regra anterior `1e-8`; comparação de arestas arredondada a 12 casas; folga de soma `1e-9`, com conferência independente até `2e-9`. A translação e a escala uniforme internas só condicionam a aritmética: as projeções originais e suas distâncias não são modificadas. Não há perturbação aleatória. Um erro Qhull, esgotamento de recursos, dimensão inconclusiva ou conservação inválida gera erro explícito, nunca cobertura zero/integral inventada.

Essa é geometria NUMÉRICA verificada. Os resíduos são evidência de consistência, não limites intervalares rigorosos. Não se alega certificado racional exato do volume dos dados binários congelados, especialmente das faces quase coplanares. As fórmulas analíticas abaixo referem-se à estrutura simétrica ideal e concordam com os dados dentro das tolerâncias.

## Certificação combinatória e limites

A incidência das células transforma a cobertura integral em restrições de cobertura de conjuntos: cada célula e cada rótulo precisa de ao menos um candidato. A união de todos os candidatos é uma testemunha de C=1 para ESTES oito casos; o limite superior trivial é 1. O teorema de Carathéodory explica a cobertura por simplexos afim-independentes em aritmética ideal, mas, isoladamente, não garante o predicado ROBUSTO numérico: a testemunha por células é verificada adicionalmente.

O MILP binário resolve os critérios subordinados sucessivamente. Busca binária nos valores distintos de interseção determina o menor teto viável, proibindo pares acima dele. O estágio seguinte minimiza o número de grupos. Com esse número fixo, outra busca determina a melhor aresta mínima e elimina candidatos abaixo dela. Depois se maximiza a soma das arestas mínimas. Fixações binárias sucessivas escolhem os menores índices ainda compatíveis com os critérios anteriores. Não se aplica um peso artificial para misturar objetivos.

Cada estágio conserva status, objetivo, dual bound, gap e wall do HiGHS. O pedido de gap relativo é zero, mas a solução ainda usa as tolerâncias numéricas do solver, com validações independentes da solução binária. Portanto o status é `OPTIMAL_DISCRETE_WITH_NUMERICAL_GEOMETRY`, não ótimo geométrico racional incondicional. A consistência lexicográfica é testada contra todas as famílias de um caso analítico independente.

Limites: arranjo 120s/20.000 células; MILP 120s por estágio; fronteira 60s por cardinalidade. Em timeout, o melhor incumbente viável verificado é preservado, com limite de cobertura 1 e gap do estágio disponível. Se o critério subordinado não foi certificado, o status diz explicitamente `...SUBORDINATE_OPTIMALITY_UNRESOLVED`; gap zero de COBERTURA não certifica os demais critérios. Se a geometria não pôde ser estabelecida, a medida fica indisponível com erro. Nos oito casos medidos, todos os estágios terminaram e a cobertura integral foi atingida.

A fronteira opcional maximiza somente a medida de união com no máximo K grupos e cobertura de rótulos. Suas variáveis indicam as células cobertas. Ela não impõe o teto ótimo de sobreposição da política principal e não muda o resultado lexicográfico. Limites/gaps/inviabilidade ficam separados; inviabilidade não vira cobertura zero.

## MaF8: espaço de decisão e relação espectral

Para objetivos `f_i(x)=||x-v_i||`, o conjunto Pareto local de um grupo é exatamente o fecho convexo de seus vértices-alvo, dentro da caixa original. Fora dele, a projeção ortogonal reduz estritamente todas as distâncias. Dentro dele, escreva `x=sum lambda_i v_i`, com pesos não negativos somando 1: a soma ponderada das distâncias QUADRADAS tem minimizador único em x, impedindo dominância. O quadrado é monotônico em distâncias não negativas, logo essa prova preserva a ordem Pareto dos objetivos originais.

No octógono unitário, área(P)=2√2. Os quadriláteros consecutivos {1,2,3,4} e {5,6,7,8} têm área √2/2 cada e interiores disjuntos. A união tem área √2: a hipótese de 50% de área descoberta é analiticamente confirmada.

O exemplo {1,2,3,4}, {1,4,5,6}, {1,6,7,8} é uma partição em leque de P: áreas √2/2, √2, √2/2. Sua união cobre 100% da área de decisão, sem sobreposição de área. Ele não participa de preferência especial do seletor.

No modelo espectral simétrico ideal, uma transformação linear invertível leva os pontos a `q_j=(cos(j*pi/4),sin(j*pi/4),cos(j*pi/2))`. Razões de volume são preservadas. O volume de H é `(4+2√2)/3`; cada tetraedro consecutivo tem volume `(2−√2)/6`. Assim a cobertura espectral A é `3/2−√2 ≈ 0.085786437627`. O tetraedro central do exemplo tem volume `√2/3`; sua família disjunta tem volume `2/3`, cobertura `1−1/√2 ≈ 0.292893218813`. A concordância dessas identidades constitui um oráculo independente para a medição numérica congelada.

Os dois primeiros modos espectrais do problema regular são os harmônicos de primeira ordem; suas coordenadas determinam afimmente os vértices-alvo de decisão. O mapa afim ajustado aos oito pontos é salvo com seu resíduo. Mapas afins comutam com fechos e uniões: cobertura espectral integral implica cobertura integral dos fechos de decisão em MaF8. A recíproca é falsa pelo exemplo de três grupos. Essa propriedade específica não é estendida a outros benchmarks.

## MaF9: distâncias às retas e domínio

No interior do octógono P, as distâncias às oito retas são ramos afins `f_i(x)=a_i.x+b_i` com b_i>0 na origem. Fora, vale `|a_i.x+b_i|`. As regiões externas excluídas e a caixa original são preservadas; por definição do código do benchmark, todo P é viável. Os diagramas mostram um recorte do domínio em torno de P, não toda a caixa [-10000,10000]^2.

Para três objetivos:

- Se as normais a_i envolvem estritamente a origem (maior lacuna angular menor que pi), há pesos ESTRITAMENTE positivos cancelando sua soma. Para QUALQUER y, `sum lambda_i |a_i.y+b_i| >= sum lambda_i(a_i.y+b_i)=sum lambda_i b_i`. Todo x em P atinge esse mínimo, logo é globalmente eficiente do subproblema, mesmo considerando a viabilidade externa. A tripla {f1,f4,f6} exemplifica isso apenas como diagnóstico.
- Se as normais estão em um semicírculo fechado e têm posto 2, há direção não nula u com `a_i.u<=0` para todos e desigualdade estrita para ao menos um. Um passo suficientemente pequeno a partir de QUALQUER ponto interior de P permanece em P e o domina. Nenhum ponto interior pode estar no PS local global. A fronteira pode conter pontos eficientes, mas tem área 2D zero.

No octógono regular esse teste é combinatório exato: a maior lacuna cíclica entre índices é menor que quatro para o primeiro caso; maior ou igual a quatro para o segundo. Pesos positivos ou direções de descida são também verificados numericamente e publicados. Todos os grupos A e B selecionados estão no segundo caso. A área de `union PS_local intersect P` é zero em ambas, embora B cubra o fecho espectral inteiro. Isso NÃO afirma que os PS locais são vazios nem caracteriza todas as suas fronteiras e componentes no domínio externo. Não se supõe PS local igual ao fecho das âncoras de distância zero.

## Coincidências e orçamento

DTLZ5/WFG3 têm sete rótulos em um extremo e o oitavo no outro: todo segmento admissível usa o oitavo e um dos sete. Preservar todos os rótulos requer sete segmentos iguais, com C=1 e sobreposição 1. MaF13 tem cinco objetivos idênticos (f4...f8) e f1 compartilha seu ponto ótimo: são seis âncoras coincidentes, mais dois pontos distintos. Só são admissíveis os seis triângulos com f2, f3 e um dos seis rótulos coincidentes; todos são o mesmo triângulo geométrico. Cobertura integral e sobreposição inevitável coexistem sem fabricar separação.

MaF8 e MaF9 passam a seis grupos: cotas hipotéticas de 50.000 são [8334,8334,8333,8333,8333,8333]. Em A são [25000,25000] e [16667,16667,16666], respectivamente. Essa fragmentação é documentada e nenhuma consulta de otimização foi realizada. Não se pressupõe que cobertura geométrica compense o menor orçamento de cada subproblema.

## Reprodução e fontes

Com as dependências travadas:

```powershell
$env:PYTHONUTF8='1'
$env:DSE_VALIDATE_WITHOUT_MOLA='1'
$env:DSE_VALIDATE_WITHOUT_NBI='1'
.\.venv\Scripts\python.exe -m pytest tests/unit/test_coverage_geometry.py tests/unit/test_coverage_decision.py tests/integration/test_maximum_coverage_frozen.py
.\.venv\Scripts\python.exe scripts/validate_maximum_geometric_coverage.py
.\.venv\Scripts\python.exe scripts/report_maximum_geometric_coverage.py
```

Casos concluídos são reutilizados somente quando os hashes dos três módulos geométricos e da payoff congelada coincidem. A CI Windows/Ubuntu executa os testes novos, regressões geométricas anteriores e as 16 comparações em diretório temporário separado, sem obter ou executar MOLA/NBI. Recursos são medidos em processo novo por benchmark/política; CPU/wall começam dentro da tarefa, RSS inclui interpretador/imports. Custos de arranjo, seleção e diagnóstico da fronteira são separados. Conferências e I/O também entram no total da tarefa; não são tempos de busca multiobjetivo.

Fontes de formulação: [Cheng et al. 2017](https://doi.org/10.1007/s40747-017-0039-7), [MaF8 original](https://github.com/BIMK/PlatEMO/blob/master/PlatEMO/Problems/Multi-objective%20optimization/MaF/MaF8.m), [MaF9 original](https://github.com/BIMK/PlatEMO/blob/master/PlatEMO/Problems/Multi-objective%20optimization/MaF/MaF9.m); o projeto mantém seus snapshots e certificações anteriores. Os cálculos usam [ConvexHull](https://docs.scipy.org/doc/scipy-1.17.1/reference/generated/scipy.spatial.ConvexHull.html) e [milp](https://docs.scipy.org/doc/scipy-1.17.1/reference/generated/scipy.optimize.milp.html) das dependências já fixadas; não se adicionou biblioteca.

[Relatório quantitativo](../reports/validation/maximum_geometric_coverage/summary.md). A recomendação permanece investigação geométrica adicional; esta etapa não sustenta promoção operacional ou alegação de ganho em IGD+/HV.

## Verificação final desta revisão

94 testes locais e os mesmos 94 testes nas duas plataformas de CI passaram, além das 16 comparações por plataforma. Houve 148 conferências de pares pelo motor de interseção anterior. A proteção por hashes conservou 11.108 arquivos históricos. [Custos e diagnósticos completos](../reports/validation/maximum_geometric_coverage/details.md).

Os testes de escala comparam entradas admissíveis nas duas escalas. O predicado legado contém uma componente absoluta e pode mudar a admissibilidade em escalas extremas; isso foi preservado e constitui uma limitação. A validação dos volumes exige reconstrução positiva e erro relativo por simplexo, impedindo que uma região fina, mas admissível, desapareça silenciosamente como cobertura zero.

Quando há apenas um grupo, não existem pares; sobreposições máxima e média são registradas como zero por convenção de ausência de pares. Essa convenção é distinta de uma geometria inconclusiva, que nunca é convertida em zero.
