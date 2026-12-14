# Política canônica de âncoras

Recomendação: manter `analytic-pareto-witness-v1` sem alteração. O arquivo `src/dse/anchors.py` permanece idêntico ao commit 8d2b050. A regra é determinística, viável, usa oito consultas vetoriais por construção e não envolve uma otimização multiobjetivo nem dados de desempenho posterior.

WFG3: blocos de posição não determinantes em coordenadas normalizadas 1/2; distância em 0,35; primeiro bloco nas extremidades necessárias. MaF6: g=0, x1 nas extremidades, ângulos restantes em 1/2. MaF8: vértices alvo na ordem original. MaF9: pontos médios, mínimos de norma em relação à origem original.

MaF13: dentro da família de testemunhas com todos os resíduos zero, minimizar a distância de (x1,x2) a (1/2,1/2), com desempate lexicográfico. As escolhas são (0,1/2), (1/2,0), (1/2,1) para f1..f3 e (0,1/2) para os extras. Isso não afirma minimizar a norma das cinco decisões sobre o conjunto inteiro de minimizadores.

Norma mínima depende da origem, das unidades e da parametrização. Foi testada uma origem alternativa (0,1; 0,2) em MaF9: suas projeções viáveis continuam minimizadores e alteram a payoff. Essa é uma política candidata investigada, não adotada. Não há fundamento para impor norma mínima universal a todos os benchmarks.

A seleção das âncoras integra a definição reproduzível da instância. Não se exige invariância dos grupos sob troca legítima de minimizadores, e nenhum empate foi decidido por HV, IGD+ ou resultados de otimizadores.
