# Geração e certificação de candidatas

Limites padrão pré-fixados: 24 combinações de payoff, até oito candidatas por objetivo, teto de 512 consultas vetoriais por preparação e semente de geração 20261214. Templates analíticos vêm primeiro; o restante usa uma travessia de período completo por índices de produto misto com deslocamento/passo coprimos determinados pela semente e pelo nome da instância. Nenhuma resposta de otimizadores orienta a geração.

MaF6: x1 nas extremidades certifica o mínimo individual; os blocos de distância exploram gradações 1e-6, 1e-4, 0,01 e 0,03, além do extremo superior. A regra nova admite empates dominados porque eles pertencem ao argmin individual; não impõe a antiga preferência Pareto como um quinto critério oculto.

MaF9: pontos médios, vértices, quartos de lados, projeções da origem deslocada e representantes externos a 100 unidades na tangente. Esses externos entram somente como template completo, limitando misturas de alto posto. Toda decisão passa pelo domínio original. MaF13: testemunhas de resíduos zero em uma grade de quartos e no polo comum x1=1, que minimiza simultaneamente f2 e f3; os cinco objetivos extras conservam seu minimizador único.

WFG3: variar apenas os blocos de posição que não alteram os mínimos certificados; payoffs idênticas codificadas são deduplicadas para álgebra, mantendo as combinações exploradas na auditoria. MaF8 tem minimizadores únicos. DTLZ2/5/6 usam somente a payoff canônica atualmente certificada nesta implementação; isso não afirma unicidade matemática de seus minimizadores.

Torneamento: os oito certificados globais de região de confiança foram verificados via estacionariedade, semidefinição positiva, complementaridade e limite dual. Foi confirmada unicidade numérica nas oito funções; nenhuma família foi presumida. Dados, decisões e respostas industriais permanecem nos registros locais ignorados pelo Git.

Tolerâncias v1: ótimo 1e-10+1e-10*|referência|; desigualdades/igualdades 1e-8; caixa 1e-10; representação de testemunhas 2e-14; equivalência de sobreposição 1e-8; arestas arredondadas a 12 casas. A pertinência à família analítica é verificada antes da consulta. Um valor apenas próximo do ótimo sem essa evidência é rejeitado. Esses limites numéricos não tornam uma amostra arbitrária um ótimo global.

Cada registro individual conserva objetivo, decisões, oito funções, referência, resíduos, origem, testemunha, tipo de certificado e tolerâncias. Os registros completos e todas as combinações estão em raw/; candidate_generation_details.json documenta tamanhos, templates e índices de combinação sem expor dados industriais.
