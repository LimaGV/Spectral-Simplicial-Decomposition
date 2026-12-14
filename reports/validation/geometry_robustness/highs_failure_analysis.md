# Falha HiGHS e defeito de medida

Reprodução observada: `numerical_failure`. Mensagem: `Intersection interior search failed: The HiGHS status code was not recognized. (HiGHS Status 15: model_status is Unknown; primal_status is Infeasible)`. Dimensão=2, r_eff=2. `highs_failure_reproduction.json` registra decisões, payoff, projeção, c, A_ub, b_ub, bounds e o resultado integral do LP, incluindo códigos, mensagens, resíduos, marginais e iterações disponíveis.

A formulação histórica usa as desigualdades de coordenadas baricêntricas negativas, A*x+b+t<=0, t>=0, e maximiza t. Status Unknown com primal status Infeasible não é uma declaração de inviabilidade do modelo. A implementação anterior elevava ArithmeticError; ela não transformava essa falha em zero. O defeito aqui era robustez numérica insuficiente, não ocultação do status.

O par registrado foi verificado por clipping poligonal exato independente e por enumeração racional de restrições ativas. Ambos confirmaram disjunção dos dados binary64. A nova seleção completa o caso MaF9 perturbado de ordem 1e-8, com cobertura 8/8 e três grupos. Essa conclusão vem da segunda construção geométrica, não da falha do solver.

Defeito adicional reproduzido: um triângulo de área 4.5e-11 inteiramente contido no triângulo unidade tinha O legado=0.0; clipping exato e rotina corrigida dão O=1. A folga baricêntrica t<=1e-8 não pode substituir a razão de volumes. Esse corte foi removido do caminho numérico público, mantendo a definição matemática de O.

Em 2D o caminho público usa enumeração exata racional de pares de retas. Em 3D e acima, o LP usa translação, escala por coordenada e normais unitárias; seu raio só certifica um interior estrito. Quando o LP/Qhull é ambíguo, 3D recorre à enumeração racional; em dimensões maiores, retorna NUMERICALLY_INCONCLUSIVE e a interface escalar lança GeometryUnresolved. Não se usa jitter aleatório.

Fontes da interface, conferidas via Context7 e versão instalada: [SciPy 1.17.1 linprog/HiGHS](https://github.com/scipy/scipy/blob/v1.17.1/scipy/optimize/_linprog_highs.py), [tutorial espacial](https://github.com/scipy/scipy/blob/v1.17.1/doc/source/tutorial/spatial.rst).
