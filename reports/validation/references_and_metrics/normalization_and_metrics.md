# Normalização comum e contratos das métricas

z=(f−ideal)/(nadir−ideal) nos oito objetivos originais, com extremos fixos por instância. Full/DSE, algoritmos e sementes usam o mesmo record_sha256. Não há inferência por população ou clipping em IGD+, HV ou Spacing. Faixa não positiva ou <=1e-12*max(1,|ideal|,|nadir|) é rejeitada explicitamente; nenhuma dimensão é descartada. FU=ideal e FN=nadir para as dez instâncias de minimização.

IGD+ mantém a implementação moocore: média em R da menor norma de max(a−r,0), com p=1. A direção e a média foram verificadas por fórmula NumPy independente e casos de oito objetivos. É sempre calculado no espaço normalizado de oito dimensões.

HV é exato, via moocore, com r=[1.1]*8 fixo. O ponto domina estritamente todos os vetores de cada referência congelada após normalização. Para as quatro estimativas de nadir isso não prova adequação ao nadir verdadeiro. Soluções com alguma coordenada >=r não geram volume positivo e são excluídas somente da chamada HV; continuam em IGD+, Spacing e entropia. Nenhum vetor é projetado/clippado para o cubo. Caixas de pontos abaixo do ideal mantêm seu volume correto. Casos analíticos de inclusão-exclusão verificam o resultado.

Spacing preserva distâncias L1 até o vizinho mais próximo e desvio padrão amostral ddof=1. Duplicatas de objetivos são retidas e podem ter distância zero; população vazia/unitária retorna None. Uma árvore de vizinhos exata substitui a matriz quadrática de distâncias, preservando a definição e evitando a alocação n×n. O resultado foi comparado à definição por matriz de distâncias.

Entropia preserva G=clip((y−FN)/(FU−FN),0,1), normalização dos ganhos e divisão por ln(8). Ganhos totais nulos retornam zero; extremos coincidentes contribuem zero mantendo ln(8). Ela mede equilíbrio dos ganhos de cada solução, não dispersão espacial da população. Entradas não finitas e dimensões incompatíveis são rejeitadas. TOPSIS não foi executado nesta etapa.

As alterações de implementação se limitam à validação comprovadamente necessária de entradas/faixas, ao tratamento explícito de contribuição HV e à redução de memória de Spacing. Modelos, otimizadores, regras DSE, payoffs e grupos ficaram inalterados. [Documentação moocore](https://multi-objective.github.io/moocore/python/reference/functions.metrics.html) e [HV](https://multi-objective.github.io/moocore/python/reference/generated/moocore.hypervolume.html); a versão efetivamente fixada é 0.3.2, não a versão de desenvolvimento do site.
