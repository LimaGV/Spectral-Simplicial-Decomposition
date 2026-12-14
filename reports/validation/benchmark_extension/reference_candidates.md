# Referências candidatas e cobertura

São propostas independentes para a etapa seguinte de métricas. Não foram usadas populações de experimentos definitivos e a política global de normalização não foi alterada.

DTLZ7: intervalos não dominados [0,0.251411836088917] e (0.631626530700061,0.859400856644724]. O extremo esquerdo do segundo intervalo é aberto: q(b)=q(a), portanto a domina b. As 128 regiões são o produto das duas escolhas nas sete coordenadas. Distância zero (g=1) sozinha não basta: o ponto com sete coordenadas .5 é dominado pelo ponto zero.

A monotonicidade de q em cada trecho de recordes certifica não dominância global: reduzir qualquer coordenada da forma t para s<t reduz q nessa coordenada, e as outras coordenadas menores não conseguem compensar a soma. A amostragem estratifica as 128 regiões com 128 pontos internos por região e inclui extremos analíticos. Não é uniforme na medida de superfície.

WFG4: módulo de oito normais padrão, normalização euclidiana e escalas 2i, com os oito eixos incluídos. A amostra é uniforme na esfera antes de escalar, não na área do elipsoide. Continuidade e abrangência [0,1] de s_multi permitem realizar qualquer ângulo reduzido por pares iguais, mantendo a distância zero.

dtlz7: 16393 pontos não dominados; ideal analítico=[0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 4.149030558511043]; nadir analítico=[0.859400856644724, 0.859400856644724, 0.859400856644724, 0.859400856644724, 0.859400856644724, 0.859400856644724, 0.859400856644724, 16.0]; candidato HV bruto=[0.9453409423091964, 0.9453409423091964, 0.9453409423091964, 0.9453409423091964, 0.9453409423091964, 0.9453409423091964, 0.9453409423091964, 17.185096944148896]. Arquivo `data/references/candidates/dtlz7.npz`, SHA-256 `47675cd2a9967a53ebd2be3bc6998145a28e188ad873edeb456150983ccf5514`. Cobertura de regiões, resíduos e custo estão em reference_candidates.json.

wfg4: 16392 pontos não dominados; ideal analítico=[0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]; nadir analítico=[2, 4, 6, 8, 10, 12, 14, 16]; candidato HV bruto=[2.2, 4.4, 6.6000000000000005, 8.8, 11.0, 13.200000000000001, 15.400000000000002, 17.6]. Arquivo `data/references/candidates/wfg4.npz`, SHA-256 `57deb5243d8c1d46bf11f0e1bb8fe48f39cd79976abddc9e15b71f1577719106`. Cobertura de regiões, resíduos e custo estão em reference_candidates.json.
