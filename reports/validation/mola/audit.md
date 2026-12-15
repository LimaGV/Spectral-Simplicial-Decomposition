# Auditoria da implementação MOLA

Auditoria realizada em 2026-12-15. A classificação técnica e os resultados finais constam em [summary.md](summary.md).

## Procedência e licença

Fonte prioritária: [repositório Python dos autores](https://github.com/PEREIRAJLJ/lichtenberg-algorithms/tree/0e69b6331904b28932ad8803d77ddf020c35de18), commit `0e69b6331904b28932ad8803d77ddf020c35de18`, de 2026-03-27. Inspecionaram-se `lichtenberg/mola.py`, `lichtenberg/LFND.mat` e `lichtenberg/examples/main.py`. O repositório não contém declaração de licença nem manifesto de dependências. O adaptador e o script de obtenção são próprios; código e dados dos autores permanecem em `tmp/mola-upstream/`, ignorado pelo Git. Não se atribui uma licença ao código alheio.

A distribuição [MATLAB oficial, versão 5.0.0](https://www.mathworks.com/matlabcentral/fileexchange/99689-multi-objective-lichtenberg-algorithm-mola), de 2024-11-20, foi efetivamente obtida e inspecionada. O pacote contém licença com três condições de redistribuição e atribuição a Pereira (2021). Essa licença não é inferida para todo o repositório Python. Nenhum arquivo original foi incluído na entrega. O conteúdo de `LFND.mat` é idêntico nas duas distribuições, SHA-256 `e47bee9b0a92f12aa1f669283064ae3623018878c22135342a17410dde66ed9b`.

O artigo de referência é Pereira et al., *Multi-objective Lichtenberg Algorithm: A Hybrid Physics-based Meta-heuristic for solving Engineering Problems*, Expert Systems with Applications 187, 115939, 2022, publicação online em 2021, [DOI](https://doi.org/10.1016/j.eswa.2021.115939). A correspondência de alto nível foi confrontada com a descrição pública; a comparação detalhada usa as duas implementações dos autores. Não se afirma reprodução independente de todas as equações do texto integral nem execução no MATLAB, que não foi utilizado.

## Defeitos reproduzidos e integração

| Item | Constatação | Tratamento |
|---|---|---|
| Importação | O original falha com `ModuleNotFoundError` por pandas ausente; a importação não tem uso no arquivo. | Remover somente essa importação da AST em memória; nenhuma dependência nova. |
| Arquivo MATLAB | Há uma leitura relativa ao fonte e outra relativa ao diretório corrente. A segunda exige mudar de diretório. | Interceptar as leituras para a figura exata ao lado do fonte; carregar somente `LFND`. |
| RNG | Uso do estado global NumPy dificulta independência de execuções concorrentes. | Substituir referências a `np.random` por uma instância privada de RandomState, mantendo o gerador/API legados e o mesmo fluxo de sorteios. |
| Parada | O critério original é número de iterações, além de uma população inicial paga à parte. | Fronteira serializável de inicialização/geração; a cota conta todas as consultas, incluindo a inicialização. |
| Geração parcial | Reutilizar fitness e PBEST completos com POS reduzido causa incompatibilidade ou linhas antigas. | Redimensionar explicitamente POS, fitness, PBEST e fitness de PBEST para a quantidade efetiva da última geração. |
| Arquivo inicial | O limite Nr só era aplicado após gerações. | Aplicar a mesma rotina original de truncamento também à inicialização, se necessário. |
| Crowding | Um ponto mínimo em um objetivo recebia distância negativa infinita e podia ser eliminado antes de um ponto interior. O MATLAB v5 contém o mesmo defeito. | Alterar exclusivamente o sentinela inferior para negativo infinito, produzindo distância positiva infinita em ambos os extremos. Um caso de quatro pontos em três objetivos prova a falha e a correção. |
| F/G/H | Chamadas separadas de objetivo/restrições podem repetir consultas físicas. | Uma consulta completa fornece F/G/H; os callbacks originais recuperam esses valores. Gerações usam avaliação vetorizada das linhas independentes. |
| Domínio MaF9 | A versão genérica só projeta na caixa; isso não preserva as regiões admissíveis de MaF9. | Reutilizar `OriginalDomainRepair`, com rejeição/reamostragem existente antes da consulta. Atualizar a linha de POS junto com a decisão reparada e o fitness. |

As mudanças são aplicadas à árvore sintática do commit exato em memória. O fonte baixado não é alterado, regravado ou embutido em outro arquivo. O carregador rejeita hashes divergentes antes da busca. A inicialização e o corpo da geração são extraídos da função original; dominância, atualização do arquivo, grade, geração das figuras, escolha do centro, escalas e misturas global/local continuam nas rotinas dos autores. O laço redundante de amostragem e as atualizações de PBEST foram preservados, incluindo seu consumo de aleatoriedade. Não se substituiu o algoritmo por operadores de outro método.

## Comparação com os autores e limites

Um teste executa a função original, removendo apenas a importação sem uso e colocando o diretório corrente no local exigido. Com semente 123, população 10, 17 variáveis, três objetivos selecionados e duas gerações após a inicialização, o arquivo de decisões e os objetivos são exatamente iguais aos do adaptador, sem tolerância numérica. Esse teste cobre a trajetória sem necessidade de truncamento; a diferença de crowding no truncamento é deliberada e documentada.

A formulação de penalidade é preservada: as restrições originais continuam passando por Fun/getconstraints dos autores. Nos problemas ativos, a única restrição não trivial é a exclusão geométrica de MaF9, reparada antes da consulta. Os objetivos usados pelo MOLA são o subconjunto do grupo, mas toda consulta física calcula os oito objetivos e mantém todas as variáveis originais. Após a busca, o arquivo é filtrado globalmente pelos oito objetivos.

A geração de figuras foi exercitada em 2, 5, 17, 24 e 27 variáveis. A implementação Python eleva uma figura planar: excetuando o ponto central explicitamente sobrescrito, o posto afim é no máximo dois; incluindo esse ponto, é no máximo três. Esse desenho também aparece no ramo de alta dimensão do MATLAB e foi mantido. Não se promete distribuição isotrópica em todo o espaço de decisão. O ramo MATLAB específico de três variáveis usa outra figura e não é equivalente ao Python; nenhuma instância ativa tem três variáveis, e esse caso fica fora da aprovação.

A dominância dos autores foi comparada a um oráculo Pareto independente em 2, 3, 4 e 8 objetivos, com empates e vetores repetidos. A grade e o truncamento também foram testados com objetivos constantes. As matrizes de grade são construídas apenas para os pontos existentes, sem alocar 30 elevado a oito células; os identificadores cabem em inteiros de 64 bits. O arquivo é limitado a 100 decisões por grupo; duplicatas admissíveis no arquivo original podem ser removidas somente no pós-processamento existente.

Não houve ajuste de parâmetros pelos indicadores nem exigência de que DSE superasse Full. A aprovação abrange funcionamento e integração nas instâncias testadas, sem garantia de convergência global ou equivalência de qualidade em problemas não avaliados.

## Parâmetros e operação

População 48, conforme o protocolo existente; refinamento 0,4, grade 30 e arquivo 100, conforme o exemplo Python. O exemplo Python usa população 10; o exemplo MATLAB usa 10 vezes a dimensão. A escolha fixa de 48 foi registrada antes dos pilotos e mantida entre Full/DSE e benchmarks. Inteiros desativados. A divisão global/local de pontos e as distribuições de escala/rotação são as originais.

Sementes exclusivas de validação: 202612151, 202612152 e 202612153; nenhuma pertence às 30 sementes definitivas. Cada grupo recebe a semente da execução acrescida de seu índice, conforme a convenção já existente. Testes comparam execução contínua e retomada, instâncias intercaladas e dois processos paralelos. Nenhum estado RNG global é modificado pelo adaptador.

Checkpoints guardam estado explícito, orçamento e RNG; funções/figuras originais ficam de fora. O intervalo de 1.000 avaliações é aproximado às fronteiras de geração; não altera a cota. CPU e wall incluem o custo real da persistência, classificado separadamente. A medição de memória é o pico de RSS do processo novo por caso, incluindo bibliotecas e interpretador, não apenas arrays do MOLA.

As consultas da verificação independente das saídas são registradas em `validation_queries`, fora da execução do otimizador. A comparação das saídas não fornece novos pontos à busca. Dados completos estão nos CSV/JSON de cada fase.

## Fontes de API e reprodução

As APIs foram conferidas via Context7: SciPy loadmat/variable_names, NumPy RandomState/serialização e interface vetorizada Problem de pymoo. O ambiente travado continua Python 3.12.15, NumPy 2.4.4, SciPy 1.17.1, pymoo 0.6.2 e moocore 0.3.2; nenhuma dependência foi acrescentada. [Instruções de reprodução](../../../docs/mola_integration.md) e [proveniência com hashes](provenance.json).

A CI Ubuntu identificou dois avisos de fork em processo com threads no helper paralelo comum. A correção usa explicitamente spawn, como o driver dos pilotos já fazia. Não modifica o MOLA nem as trajetórias medidas. O teste paralelo trata DeprecationWarning como erro. A escolha segue a [documentação do Python 3.12](https://docs.python.org/3.12/library/concurrent.futures.html#concurrent.futures.ProcessPoolExecutor), conferida via Context7. [Registro de hashes antes/depois](parallel_start_method_fix.json).
