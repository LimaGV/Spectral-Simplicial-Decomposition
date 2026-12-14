# Auditoria de robustez geométrica da DSE — 2026-12-14

Executados 52 casos espectrais: 20 perturbações artificiais A, 20 perturbações viáveis B e 12 famílias canônicas/alternativas. Todos obtiveram seleção completa; os 0 casos inconclusivos estão explicitamente contabilizados. Custo principal: 127.484375s CPU, 712 consultas vetoriais, nenhuma otimização individual. Não houve campanha ou avaliação de desempenho Full×DSE.

Os valores singulares/energias foram confrontados com um oráculo de covariância independente. Esse oráculo não certifica modos abaixo de sqrt(epsilon), pois a covariância quadratiza o condicionamento. Seis calibrações Hadamard têm espectro analítico conhecido e testam separadamente posto, entropia e o arredondamento histórico a 12 casas.

Na calibração de dois modos iguais e um terceiro de peso 1e-8, o posto numérico é 3 mas a dimensão continua 2 pelo arredondamento de r_eff. Com peso 1e-6 a dimensão torna-se 3. Essa mudança discreta pertence à regra histórica, que não foi modificada. `spectral_calibration.csv` contém diferenças em relação ao inteiro 2.

Classificação: (1) minimizadores exatos diferentes podem mudar legitimamente a payoff e a decomposição; (2) payoffs artificiais expõem sensibilidade a cortes de posto, degenerescência e empates; (3) o HiGHS legado mostrou instabilidade, preservada como falha registrada; (4) o corte indevido por folga do LP produzia um defeito comprovado de volume, agora corrigido. Não se exige invariância artificial de grupos.

Mudanças muito pequenas podem alterar q sem mudar d quando âncoras antes coincidentes se separam. MaF13 B de 1e-8 muda q=6 para q=5 mantendo d=2. A payoff A de MaF6 a 1e-6 muda d=1 para d=2. Esses casos estão rotulados corretamente; A não é tratada como âncoras viáveis.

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

Testes locais: 128 executados, 128 aprovados, 0 falhos, 0 ignorados. Linha de base: 72 aprovados. Ruff é executado separadamente. A execução completa da auditoria é uma medição Windows; CI testa as regressões portáveis também em Ubuntu.

Respostas científicas: (1) a geometria é numericamente confiável nos casos auditados, com evidência exata em 2D e verificações independentes/resíduos nos demais; não é uma garantia universal para toda entrada mal condicionada. (2) A política de âncoras está suficientemente definida para reprodução e permanece inalterada. (3) Sim, escolhas matemáticas legítimas alteram d, q ou sobreposição. (4) A campanha principal continua impedida por referências/normalização ainda não congeladas e pelas limitações NBI anteriores. (5) Resolver essas duas pendências antes de habilitar a campanha; qualquer interseção futura inconclusiva deve interromper a preparação e ser investigada, nunca usada como zero.

Mudanças metodológicas propostas: nenhuma. Uma futura troca de política de âncoras, de limiar de degenerescência, de arredondamento da dimensão ou da chave lexicográfica exigiria revisão própria. Esta branch limita-se a correções numéricas da mesma medida geométrica. Nenhum merge automático é feito.
