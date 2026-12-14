# Validação do seletor lexicográfico

O(A,B)=vol_d(A∩B)/min(vol_d(A),vol_d(B)). O protocolo torna razões <=1e-8 iguais a zero e razões >=1-1e-8 iguais a um. Um status inconclusivo nunca entra na matriz como zero.

A chave matemática é (máxima O, q, -round(menor aresta global,12), -round(soma das menores arestas por célula,12), índices ordenados dos candidatos). Cobertura de todos os rótulos é obrigatória. Cada grupo tem exatamente d+1 rótulos; candidatos degenerados são excluídos sem apagar rótulos coincidentes.

Sete configurações geométricas independentes de cinco pontos, sementes 19100..19106, foram comparadas a enumeração de todas as 2^10-1=1023 famílias não vazias, usando clipping exato independente para a matriz de sobreposição. Todos os grupos coincidiram com o ótimo enumerado. `selector_cases.json` contém pontos, matrizes, chaves e vencedores.

Os testes incluem fixtures combinatórias abstratas que isolam a hierarquia: três grupos com O=0 vencem dois com O=1; gargalo de aresta vence soma maior; depois vencem soma e índices lexicográficos. São fixtures do problema combinatório, sem alegação de realização geométrica da matriz arbitrária.

A árvore sintática do núcleo de busca é idêntica à histórica após normalizar somente nomes das contagens de pontos/candidatos. CoverSearch, best_cover, busca binária dos caps, limites e tolerâncias permanecem iguais. A geração pública para sobreposição deixa de executar LPs da outra métrica (margem baricêntrica), cujos resultados eram substituídos antes da busca. O método histórico permanece disponível para comparação.
