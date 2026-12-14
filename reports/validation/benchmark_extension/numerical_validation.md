# Validação independente — DTLZ7 e WFG4

| Instância | Decisões distintas | Erro máximo vs MOEA | Erro máximo vs oráculo | Divergências fora da tolerância |
|---|---:|---:|---:|---:|
| dtlz7 | 1359 | 2.84217e-14 | 2.13163e-14 | 0 |
| wfg4 | 2365 | 3.55271e-15 | 7.10543e-15 | 0 |

Pymoo 0.6.2 é a implementação de produção. A comparação externa usa MOEA Framework 5.1 no commit 59158b88e774dc854937db4360959fb14a6b85b6, distribuição e JAR identificados por SHA-256, e JDK registrado no JSON. O adaptador Java somente configura e consulta os problemas; o oráculo escalar é exclusivo da validação. Não foi duplicada a implementação de produção.

Tolerância pré-fixada: atol=2e-10 e rtol=2e-11 por entrada. numerical_validation.json conserva erros absolutos/relativos por objetivo, versões, chamadas e tempos. Foram incluídas 1.024 amostras internas reproduzíveis, limites globais e por variável, vizinhanças de .35, âncoras e pontos de frente; WFG4 inclui uma linha densa de 1.025 pontos para resolver a transformação multimodal. Decisões repetidas foram removidas antes da comparação.

A transformação WFG4 é s_multi(y;30,10,.35), seguida de médias em sete pares de posição e dez variáveis de distância, forma côncava e escalas 2i. k=14 e l=10 são passados explicitamente. A equação sum((f_i/(2i))²)=1 foi verificada também em decisões viáveis com distância normalizada .35; limites de domínio fora da frente não foram confundidos com a equação da frente.

Fontes: [Pymoo DTLZ](https://pymoo.org/problems/many/dtlz.html), [Pymoo WFG](https://pymoo.org/problems/many/wfg.html), [MOEA DTLZ7 5.1](https://moeaframework.org/javadoc/org/moeaframework/problem/DTLZ/DTLZ7.html), [MOEA WFG4 5.1](https://moeaframework.org/javadoc/org/moeaframework/problem/WFG/WFG4.html). Os fontes Java fixados e seus hashes estão em reference_sources.json. As fixtures portáveis conservam uma seleção de decisões/saídas externas; os arrays completos permanecem em raw/ ignorado pelo Git.
