# Mínimos individuais e candidatas

DTLZ7: f1..f7*=0. f8*=16−7 q(c)=4.14903055851104, onde c=0.859400856644724 e q(c)=1.69299563449842.

Para t<=2/3, q(t)<=4/3; em t=5/6, q=5/3. q é crescente em [2/3,5/6] e estritamente côncava em [5/6,1], com derivada de sinais opostos nos extremos. A única raiz c nessa faixa é, portanto, o máximo global. f8=16+72*mean(distância)−sum(q(x_i)); distância zero e sete coordenadas c atingem o limite global. O resíduo de estacionariedade e o intervalo de isolamento constam no certificado. A referência do oitavo objetivo não é zero.

Para f_i, i<=7, qualquer decisão viável com x_i=0 é uma testemunha exata. Foram explorados os outros componentes em zero, primeiro pico, pico global, .5 e 1, regiões alternadas e empates nas variáveis de distância. Empates dominados continuam sendo mínimos individuais legítimos, como já permite a política v2.

WFG4: todos os mínimos individuais são zero. A transformação multimodal é não negativa e z² força s_multi=0 somente em y=.35. Fixar as distâncias nesse valor e os pares de posição em transformados 0/1 produz os oito eixos escalados. Para minimizar f_i, usa-se e_j com j!=i. Recombinações com dois a sete eixos ampliam as payoffs distintas; codificações nos extremos y=0 ou y=1 fornecem empates adicionais.

Mantidos os limites existentes: 24 combinações, oito candidatas por objetivo, 512 consultas vetoriais e semente 20261214. Nenhum limite ou tolerância foi ajustado após observar a geometria. A regra externa continua (d, Ω, K, −L), e os arquivos do seletor externo, SVD e seletor interno são idênticos à referência a9c1ccb.

| Instância nova | Combinações | Payoffs distintas | Geometrias válidas distintas | Inconclusivas | Consultas |
|---|---:|---:|---:|---:|---:|
| dtlz7 | 24 | 24 | 13 | 11 | 58 |
| wfg4 | 24 | 22 | 22 | 0 | 42 |

DTLZ7 teve onze geometrias inconclusivas por ausência de testemunha interior estrita no teste LP de interseção. Foram excluídas sem receber sobreposição zero; candidate_results.csv conserva os diagnósticos. A vencedora tem certificado completo. WFG4 teve duas combinações com payoff já avaliada. A busca é finita e não prova ótimo sobre todas as payoffs possíveis.
