# Não unicidade das âncoras — 2026-12-14

Os certificados anteriores foram reutilizados; nenhuma otimização individual foi refeita. `spectral_cases.npz` contém decisões, payoffs, Z e projeções de cada linha do CSV, na mesma ordem (`case_i_*`).

MaF6: f1..f7 atingem zero quando x1=1; f8 quando x1=0. As outras decisões podem variar. Para f1..f7, g>0 mantém o mínimo individual, mas aumenta f8=1+100g e produz âncoras dominadas. A política g=0 evita esses empates dominados. Alterar ângulos ignorados em g=0 deixa a payoff intacta.

MaF9: X_i* é a interseção da reta suporte i com o domínio viável original. Pontos médios, vértices e pontos externos viáveis podem compartilhar f_i=0 com vetores completos distintos. O ponto médio é a projeção da origem na reta e tem norma mínima entre todos esses minimizadores.

MaF13, D=5: escreva y_j=x_j-2*x2*sin(2*pi*x1+j*pi/5). f1=0 exige x1=0 e y4=0; f2=0 exige (x1=1 ou x2=0) e y5=0; f3=0 exige (x1=1 ou x2=1) e y3=0. Outras variáveis livres podem alterar os demais objetivos. Os cinco objetivos extras têm o mesmo minimizador único e mínimo 1/16, conforme o certificado de Jensen anterior.

WFG3: as variáveis de posição não usadas admitem minimizadores distintos, sem alterar o vetor completo nos ótimos certificados. MaF8: cada mínimo zero é atingido exclusivamente no vértice alvo; deslocamentos de 1e-12 são aproximadamente ótimos, nunca novos minimizadores exatos.

Equivalência foi estabelecida pela construção analítica, com verificação numérica |f_i-lower_i|<=1e-10 e viabilidade original. Esse limite é uma checagem de representação binary64, não uma prova de equivalência para pontos arbitrários. Payoffs artificiais não recebem certificação de âncoras.

| Instância/política | norma Frobenius ΔP | r_eff | d | q | Sobreposição |
|---|---:|---:|---:|---:|---:|
| wfg3/canonical | 0 | 1 | 1 | 7 | 1 |
| maf6/canonical | 0 | 1 | 1 | 7 | 1 |
| maf6/distance_ties | 4.76969600708 | 1.3338383157 | 2 | 4 | 0 |
| maf8/canonical | 0 | 2.74266683993 | 3 | 2 | 0 |
| maf9/canonical | 0 | 2 | 2 | 3 | 0 |
| maf9/vertices | 2.16478440058 | 2 | 2 | 3 | 0 |
| maf9/alternating_vertices | 2.16478440058 | 2 | 2 | 3 | 0.5 |
| maf9/far_line_ties | 559.438860683 | 2.50125672513 | 3 | 2 | 1 |
| maf9/minimum_norm_shifted_origin | 0.894427191 | 2 | 2 | 3 | 0 |
| maf13/canonical | 0 | 1.50699306577 | 2 | 6 | 1 |
| maf13/endpoint_ties | 2.88949064506 | 2.10420309159 | 3 | 5 | 1 |
| maf13/interior_ties | 1.12527715912 | 1.90135249193 | 2 | 5 | 1 |
