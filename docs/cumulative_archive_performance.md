# Piloto independente com arquivo acumulado global

Branch `validation/cumulative-archive-performance`, derivada de `26ac8f3`.
Preparação em 2026-12-16; a preparação não executa buscas. A campanha definitiva
permanece desativada. Nenhum resultado de busca anterior entra neste piloto.

192 buscas novas: oito benchmarks ativos, quatro algoritmos (NSGA-II, NSGA-III,
MOEA/D com Tchebycheff e MOLA), Full × DSC B, sementes 202612151–202612153.
População 48 e 50.000 avaliações vetoriais por busca, incluindo inicialização:
9.600.000 de otimização e 1.536 verificações operacionais de âncoras previstas.
MOLA mantém refinement 0.4, grids 30, arquivo 100 e checkpoint interno 1.000.
DSC reparte o orçamento por quociente e resto inteiros na ordem congelada dos
grupos. Full e DSC são executados independentemente inclusive sem decomposição.
Nenhum NBI, ajuste de parâmetros, nova auditoria geométrica ou gráfico é feito.

O executor utiliza o runner validado, com uma ligação limitada ao novo estudo
para carregar os oito desenhos B congelados. Confere hashes, vínculo da payoff
e projeção; não recalcula geometria, dimensão ou grupos. A implementação dos
otimizadores permanece a de `26ac8f3`. Métricas ficam desativadas durante buscas.

**Violação conhecida da fronteira de referência.** O contrato local em
`AGENTS.md`, na regra `Main archive`, determina: “Held-out references and their
scales must not influence construction, search or solution selection; report
leakage if found.” A construção congelada da payoff maximin recebeu `ideal/nadir`
do registro de referências (`scripts/prepare_adaptive_dsc.py:320`;
`src/dse/adaptive_dsc.py:60,199,407`). A distância usa `nadir-ideal`;
DTLZ5/WFG3 têm escalas empíricas. A seleção B recebe a projeção previamente
construída. Isso é uma dependência de escalas da referência na construção, não
evidência de passagem da frente completa aos otimizadores. Não foi medido nem
alegado que outras escalas mudariam os grupos. Preservamos a metodologia, como
solicitado, e registramos `held_out_boundary_compliant: false`. O executor exige
`--acknowledge-reference-scale-dependency` para a exceção explícita ao contrato;
esse reconhecimento nunca converte a violação em conformidade.

Após concluir as 192 buscas, o protocolo principal reúne todas as 50.000 respostas
pagas viáveis de cada busca, em todos os grupos/gerações, preservando oito
objetivos. Remove duplicatas e dominância global sem pré-filtro local. As oito
verificações operacionais não entram no arquivo. Os arquivos finais naturais e
os históricos completos com viabilidade são preservados em diretórios próprios.

A comparação complementar usa exatamente a regra de
`codex/history-protocol-comparison` (`903c114`):
`q=min(capacidade, |ND Full|, |ND DSC|)`, capacidade 48 (MOLA: 100).
Seleção determinística farthest-first nas amplitudes observadas conjuntas dos
dois arquivos ND; ponto inicial mais distante do centro; empates 1e-12 em ordem
lexicográfica dos objetivos. Referências e escalas de métricas não entram nessa
seleção. Ela ocorre antes da leitura da referência. Não se reutilizam resultados
daquela branch, somente `history_protocols.py`, `HistoryOracle.java`, testes e a
rotina limitada de HV adaptada ao novo diretório.

Confere hashes dos dados, domínio, finitude, duplicatas, associação X/F/G/H,
orçamentos de grupos e arquivo natural. Um oráculo Java independente confere
antichain e completude do ND global contra todas as respostas viáveis e calcula
IGD+ em toda a referência. A normalização tem conferência independente em cada
coordenada e amostras Decimal. Espaçamento usa L1 no espaço normalizado, e a
entropia é a média das entropias normalizadas dos ganhos, conforme as definições
existentes. Sem decomposição (DTLZ1/DTLZ2/WFG4), exige identidade dos históricos
Full/DSC sob a mesma semente para os quatro algoritmos (36 pares).

IGD+ de todos os arquivos precede o HV. A etapa separada de HV exato permite
até 2 segundos por arquivo e 60 segundos por alocação global, priorizando os
arquivos de cardinalidade equivalente. Mantém valores exatos parciais por motor
e confirmação independente moocore × WFG, com estados e valores ausentes nulos.
Comparações com confirmação incompleta são explicitamente identificadas. Nenhuma
aproximação substitui HV pendente. A alocação é reservada antes de iniciar;
retomadas não a repetem automaticamente. `--retry-hv` autoriza outra alocação de
60 segundos, reutilizando motores já concluídos. Há pequeno custo adicional de
encerramento dos subprocessos além do limite de cálculo.

Máximo de dois processos, uma tarefa por processo, reserva de memória de 2 GiB
e estimativa de 1,17 GiB por trabalhador. Caso falte memória, o executor interrompe
o lançamento e registra a falha. Checkpoints a cada 5.000 avaliações, e a cada
1.000 no MOLA. Rerodar o mesmo comando retoma somente casos compatíveis deste
estudo. Arquivos/configurações, código ou dados incompatíveis são recusados.
`STOP_NEW_SEARCHES` na raiz do relatório permite parar após as tarefas em curso.
Se um encerramento abrupto deixar lock, verificar o PID antes de removê-lo.
O runner recusa rollback com avaliações físicas posteriores ao checkpoint;
esses casos exigem diagnóstico, sem repetição silenciosa de buscas pagas.

Relatórios: `reports/validation/cumulative_archive_performance/`.
`individual.csv`: 384 linhas (192 buscas × dois protocolos);
`paired_gains.csv`: 192 comparações pareadas;
`summary.csv`: 64 combinações benchmark/algoritmo/protocolo, com medianas e ganhos.
Ganho positivo favorece DSC: redução de IGD+/spacing; aumento de HV/entropia/
cardinalidade. Entropia e cardinalidade são descritivas, não critérios isolados
de superioridade. Denominador zero ou valor ausente gera campo vazio, nunca zero.
HV incompleto não produz mediana como se três sementes estivessem disponíveis.
DTLZ5/WFG3 usam referências empíricas congeladas, sem certificação da frente
completa. Três sementes não sustentam inferência confirmatória.

O comando entregue usa `--execute --acknowledge-reference-scale-dependency
--finalize-git`. Sem `--execute`, apenas prepara. Depois das buscas, análise e
testes restritos, `--finalize-git` permite commit/push só dos arquivos deste estudo.
Os dados brutos permanecem locais. Instruções AGENTS/.codex/.serena e outros
arquivos do usuário ficam fora do commit. Pendências explícitas de HV não bloqueiam
publicação; divergências de integridade, IGD+/HV e trajetória bloqueiam. Não há
merge automático; o commit utiliza `[skip ci]` para evitar disparar as antigas
auditorias geométricas da CI. Os testes necessários são executados localmente.


## Retomada após a interrupção por margem de memória

O novo ponto de entrada `ops/resume_cumulative_archive_pilot.py` conserva o código
científico, as configurações e a identidade do estudo original. O controlador
operacional tem hash próprio registrado em `runtime_scheduler.json` e será
versionado no commit final. O executor original permanece congelado para manter
compatíveis os resultados já pagos.

A retomada confere os hashes dos casos concluídos no processo principal e não
cria trabalhadores para eles. Por padrão usa um trabalhador. Encerra e aguarda o
lote inteiro antes de medir memória para o próximo lote, evitando exigir espaço
para outro processo enquanto trabalhadores ociosos ainda estão carregados.
Mantém a reserva de 2 GiB e a estimativa por trabalhador original. Se a margem
não estiver disponível, registra `waiting_memory` e espera; não repete buscas.
`--workers 2` permite até dois trabalhadores quando houver margem. Os parâmetros
dos algoritmos não mudam. `--check-only` confere compatibilidade/integridade sem
executar otimizações. O arquivo STOP_NEW_SEARCHES continua válido durante a espera.
