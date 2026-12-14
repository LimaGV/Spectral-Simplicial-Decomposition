# Validação das interseções

Foram aprovados 108 casos na auditoria principal: segmentos, triângulos, tetraedros, contatos pontuais/por aresta/por face, contenção fina, degenerescência, escalas e 80 pares de triângulos aleatórios (semente 932701). Foram executados mais 20 pares de tetraedros (semente 99312), confrontando LP/Qhull ou separação de caixas com enumeração racional exata; 14 usam métodos diferentes. Os restantes já usam a mesma enumeração exata e não são contados como duas provas independentes do mesmo algoritmo.

Métodos independentes: clipping sequencial exato em 2D versus enumeração de pares de restrições; fórmulas analíticas para interseções de simplexos ortantes em dimensões 3..7; enumeração racional sem solver para confrontar LP/Qhull em 3D. Resultados completos estão em `intersection_cases.json` e `tetrahedron_crosschecks.json`.

Estados: INTERSECTION_CONFIRMED inclui contato de dimensão menor que d; DISJOINT_CONFIRMED exige evidência geométrica; NUMERICALLY_INCONCLUSIVE não fornece volume/sobreposição; DEGENERATE_SIMPLEX segue o limiar histórico; INVALID_INPUT rejeita formato ou valores não finitos. As duas últimas situações não são convertidas em disjunção.

Medida ambiente é vol_d. Contato por vértice, aresta ou face pode existir e ter vol_d=0. O campo dimension distingue esses casos. Degenerescência numérica usa sigma_min>1e-10*max(1,sigma_max), preservando a dependência de escala histórica. Triângulos de altura 9e-11 são excluídos; altura 1,1e-10 é admitida.

2D é exato para os valores binary64 codificados. Isso não recupera precisão já perdida antes da entrada, por exemplo ao somar deslocamentos minúsculos a coordenadas enormes. Em dimensões maiores, resultados LP/Qhull são numéricos e sujeitos aos resíduos/checagens registrados; não constituem uma certificação aritmética universal.

| Caso | Estado | dim(interseção) | Medida ambiente | O |
|---|---|---:|---:|---:|
| segments_separated | DISJOINT_CONFIRMED | -1 | 0.0 | 0.0 |
| segments_coincident | INTERSECTION_CONFIRMED | 1 | 1.0 | 1.0 |
| segments_point_contact | INTERSECTION_CONFIRMED | 0 | 0.0 | 0.0 |
| segments_partial | INTERSECTION_CONFIRMED | 1 | 0.5 | 0.5 |
| triangles_disjoint | DISJOINT_CONFIRMED | -1 | 0.0 | 0.0 |
| triangles_vertex | INTERSECTION_CONFIRMED | 0 | 0.0 | 0.0 |
| triangles_edge | INTERSECTION_CONFIRMED | 1 | 0.0 | 0.0 |
| triangles_partial | INTERSECTION_CONFIRMED | 2 | 0.28125 | 0.5625 |
| triangles_coincident | INTERSECTION_CONFIRMED | 2 | 0.5 | 1.0 |
| triangles_thin_contained | INTERSECTION_CONFIRMED | 2 | 4.5000000000000006e-11 | 1.0 |
| tetrahedra_separated | DISJOINT_CONFIRMED | -1 | 0.0 | 0.0 |
| tetrahedra_coincident | INTERSECTION_CONFIRMED | 3 | 0.16666666666666677 | 1.0 |
| tetrahedra_partial | INTERSECTION_CONFIRMED | 3 | 0.0703125 | 0.421875 |
| tetrahedra_vertex | INTERSECTION_CONFIRMED | 0 | 0.0 | 0.0 |
| tetrahedra_edge | INTERSECTION_CONFIRMED | 1 | 0.0 | 0.0 |
| tetrahedra_face | INTERSECTION_CONFIRMED | 2 | 0.0 | 0.0 |
| dimension_4_partial | INTERSECTION_CONFIRMED | 4 | 0.01318359375000001 | 0.3164062500000002 |
| dimension_5_partial | INTERSECTION_CONFIRMED | 5 | 0.001977539062500001 | 0.23730468750000017 |
| dimension_6_partial | INTERSECTION_CONFIRMED | 6 | 0.00024719238281249966 | 0.17797851562499975 |
| dimension_7_partial | INTERSECTION_CONFIRMED | 7 | 2.6484898158482123e-05 | 0.1334838867187499 |
| degeneracy_height_0.0 | DEGENERATE_SIMPLEX | None | None | None |
| degeneracy_height_1e-12 | DEGENERATE_SIMPLEX | None | None | None |
| degeneracy_height_9e-11 | DEGENERATE_SIMPLEX | None | None | None |
| degeneracy_height_1.1e-10 | INTERSECTION_CONFIRMED | 2 | 5.5e-11 | 1.0 |
| degeneracy_height_1e-08 | INTERSECTION_CONFIRMED | 2 | 5e-09 | 1.0 |
| affine_binary64_scale_1e-06 | INTERSECTION_CONFIRMED | 2 | 2.812495698870799e-13 | 0.5625 |
| affine_binary64_scale_1.0 | INTERSECTION_CONFIRMED | 2 | 0.28125000000008105 | 0.5624999999998247 |
| affine_binary64_scale_1000000.0 | INTERSECTION_CONFIRMED | 2 | 281250000000.00006 | 0.5625000000000001 |
