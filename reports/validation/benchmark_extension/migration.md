# Migração explícita das nove payoffs

Os nove registros de a9c1ccb foram verificados contra seus hashes públicos originais, a identidade do kernel daquele commit, as configurações e os pacotes fixados. O CCD local de torneamento também deve coincidir com sua identidade original. A pinagem auditável está em configs/payoff_migration_a9c1ccb.json.

A leitura normal continua exigindo integridade e identidade do código atual; registros antigos não são aceitos silenciosamente. A entrada separada de migração verifica primeiro a origem, revalida as oito âncoras com o modelo atual e confere dimensão, projeção e não degenerescência dos grupos armazenados. Não chama geração de candidatas, seleção externa ou seleção combinatória.

Matrizes payoff, decisões, grupos, coordenadas projetadas, certificados, configurações, custos e contagens de exploração foram preservados exatamente. Mudaram apenas identidade do código, IDs/hash do novo registro e metadados explícitos de proveniência/verificação. As nove decomposições anteriores não mudaram. Original selection_id, record_sha256, instance_identity e hash do payload preservado acompanham cada migrado.

Novo registro: `data/payoffs/geometric-payoff-selection-v2-dtlz7-wfg4`. Verificação da migração: 72 consultas reais, registradas separadamente dos custos originais. Nenhum arquivo dos registros anteriores foi sobrescrito. Há exatamente onze active.json no novo estudo, um por instância. Dez snapshots matemáticos são públicos; o registro industrial permanece somente nos diretórios locais ignorados.
