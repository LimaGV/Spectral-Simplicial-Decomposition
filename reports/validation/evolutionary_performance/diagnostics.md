# Diagnóstico parcial

O recorte foi interrompido por solicitação do usuário. Os resultados completos de A estão disponíveis apenas nas buscas concluídas; as conclusões sobre B se restringem aos históricos já analisados. Não há evidência sobre pilotos integrais das instâncias ainda não iniciadas.

A seleção local/final pode descartar soluções globalmente relevantes encontradas antes. O exemplo de DTLZ2/NSGA-II Full no summary.md mostra forte diferença A/B. Não se controlou cardinalidade por ablação, portanto essa diferença não isola apenas a política de seleção.

MOEA/D usa Tchebicheff explícito nos dois braços e NSGA-III tem 48 direções energy no número de objetivos de cada grupo, mantendo todas as variáveis. Os contadores físicos e a associação X/F dos casos analisados passaram. Não foi identificada violação aritmética nos marcos concluídos, mas os demais não foram avaliados até o fim.

Há uma ineficiência concreta de preparação: make_optimizer gera direções energy inclusive para NSGA-II, que não as usa. Na versão instalada de pymoo, energy inicia por redução de 10.000 pontos e a seleção calcula cdist(X,X), uma matriz da ordem de 800 MB. O pico observado de cerca de 960 MiB já aparece no resultado da busca; não deve ser atribuído todo ao diagnóstico de HV. Nenhum parâmetro ou algoritmo foi alterado para remover esse custo nesta etapa.

O HV exato sobre milhares de pontos em oito dimensões é caro. As tentativas inicialmente interrompidas e a posterior conferência do indicador WFG estão registradas. WFG aqui é o algoritmo de cálculo do mesmo hipervolume, sem executar outro otimizador ou benchmark. CPU do processo Java e pico de RSS foram adicionados ao custo diagnóstico; as curvas usam referências congeladas e prefixos proporcionais de todos os grupos.

MaF6 mantém a aresta projetada 5,345224707298257e-09, dimensão espectral 1 e quatro grupos. Arestas quase coincidentes e objetivos omitidos podem limitar a utilidade dos problemas locais; a parte ainda incompleta impede generalizar o efeito entre algoritmos. Os CSV de grupos/extremos cobrem somente os históricos diagnosticados; não foram preenchidos com dados inexistentes.

As referências aproximadas de DTLZ5/6, WFG3 e MaF6 permanecem bloqueadas. Melhoras de IGD+/HV são relativas a esses registros, não provas de convergência global. Spacing, entropia e número de pontos têm interpretações próprias. Não se fez teste de significância definitivo com três sementes.
