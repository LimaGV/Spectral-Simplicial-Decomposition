# Seleção geométrica de payoff — geometric-payoff-selection-v1

A camada externa compara (Ω máxima, d, K, -L mínima), sem pesos. Cada payoff usa exatamente um minimizador validado por objetivo. A camada interna de Z-score, SVD, entropia, posto efetivo, arredondamento da dimensão, cardinalidade d+1, interseções e seleção combinatória é reutilizada sem mudanças.

Primeiro manter candidatas com Ω<=mínimo global observado+1e-8; dentro desse conjunto minimizar d inteiro; depois K inteiro; por último maximizar round(L,12). O desempate final usa a ordem determinística de geração, depois o identificador. A filtragem por níveis evita a não transitividade de comparadores epsilon par a par. O limiar do seletor interno permanece 1e-8 e sua hierarquia permanece intacta.

Os limiares internos também são preservados: coluna constante quando std<=1e-10*max(1,max|P|); posto quando sigma>1e-10*sigma1; posto efetivo arredondado a 12 casas antes do teto; simplexo admissível quando sigma_min>1e-10*max(1,sigma_max) das arestas. Os arquivos usam índices de objetivos/grupos com base zero.

Somente decomposições completas com cobertura dos oito rótulos são válidas. Posto zero, ausência de cobertura e resultados inconclusivos são excluídos sem receber Ω=0. Se nenhuma candidata passar, a instância fica BLOCKED, sem fallback fabricado.

A solução é a melhor no conjunto finito avaliado, não uma prova de ótimo sobre todas as payoffs matematicamente possíveis. Políticas antigas continuam disponíveis como analytic-pareto-witness-v1.

O congelamento mantém um active.json por instância e um registro imutável endereçado pelo hash de integridade. Uma seleção diferente não substitui o registro ativo. ID da seleção exclui tempos medidos; o hash do registro inclui custos. Alterações de fonte, dados, configuração ou pacotes são verificadas no carregamento. O hash detecta corrupção de JSON local confiável, não autentica alterações maliciosas.

Para transportar o mesmo artefato entre ambientes, `python scripts/prepare_geometric_payoffs.py --import-snapshots` ativa os snapshots acadêmicos sem repetir a busca ou consultar funções. O custo original permanece anexado. Os oito checks reais do runtime continuam obrigatórios. O dado industrial exige uma transferência privada autorizada e o mesmo CCD.

Na execução, carregam-se a mesma matriz, decisões e grupos para todos os algoritmos e sementes. O seletor externo não roda no pipeline de otimização. São feitas oito verificações vetoriais cobradas, a matriz armazenada é preservada e a dimensão é conferida. O arquivo de registro integra a identidade de retomada.
