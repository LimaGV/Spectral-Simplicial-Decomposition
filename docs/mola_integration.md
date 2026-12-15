# MOLA condicional: execução e reprodução

O adaptador chama as rotinas Python dos autores no commit `0e69b6331904b28932ad8803d77ddf020c35de18`. O código original e `LFND.mat` ficam locais, fora do Git: o repositório Python não declara licença. O pacote MATLAB v5 possui licença própria com condições de redistribuição; ela não é presumida como licença de todos os arquivos Python. A auditoria e os resultados ficam em [reports/validation/mola](../reports/validation/mola/summary.md).

No ambiente travado do projeto, obtenha os arquivos e verifique os hashes:

```powershell
.\.venv\Scripts\python.exe scripts/obtain_mola.py
```

O download usa URLs do commit exato e valida SHA-256. Não execute arquivos de outro commit sob os mesmos resultados. Não é necessário instalar pandas: sua importação sem uso é removida apenas na AST em memória. Os arquivos baixados permanecem intactos. O carregamento da figura é relativo ao arquivo original, com leitura somente da variável `LFND`, independentemente do diretório corrente.

`configs/mola_validation.yaml` fixa os parâmetros antes dos resultados: população 48, como no protocolo vigente; refinamento 0,4, grade 30 e arquivo máximo 100, como no exemplo Python dos autores. O exemplo usa população 10 e o MATLAB sugere 10 vezes a dimensão; escolheu-se a população já existente no estudo, constante entre Full/DSE e benchmarks. Não houve ajuste por desempenho. Os inteiros estão desativados, pois todas as instâncias autorizadas são contínuas.

O controle de iterações torna-se controle de avaliações efetivas, incluindo a população inicial. Cada grupo recebe quociente e resto do orçamento completo e mantém todas as variáveis e restrições originais. A geração final pode ser parcial; POS, fitness, PBEST e seu fitness mantêm a mesma quantidade de linhas. A inicialização também pode ser parcial quando a alocação é menor que a população solicitada.

As diferenças em memória são explicitadas na [auditoria](../reports/validation/mola/audit.md): isolamento de RandomState por grupo, fronteira serializável entre gerações, consultas em lote com F/G/H conjuntos, reparo original do domínio MaF9 e correção comprovada da distância de crowding em um extremo inferior. A mesma falha de crowding existe no MATLAB v5. A trajetória sem truncamento coincide exatamente com a rotina original em gerações completas no teste de paridade. As demais rotinas de busca, dominância, grade e seleção do centro são as dos autores.

Checkpoints registram arrays, arquivo, RNG, consultas e tempos, sem embutir funções ou figuras dos autores. A cada 1.000 avaliações aproximadamente há um checkpoint, além das fronteiras dos grupos. Após uma falha com consultas posteriores ao último estado durável, a infraestrutura recusa uma retomada que apagaria custos físicos. Uma interrupção abrupta do processo pode exigir abandonar a tentativa; não se promete recuperação transparente de consultas não persistidas.

O pós-processamento ocorre após o fechamento da busca e recupera os oito objetivos em cache. Reavaliações físicas adicionais, quando necessárias, ficam fora da cota e não podem orientar novas iterações. As métricas usam os registros congelados comuns; a referência de MaF6 é uma aproximação ainda sem aprovação de completude.

Para reproduzir as fases, em diretório novo para os resultados:

```powershell
.\.venv\Scripts\python.exe scripts/validate_mola.py --phase reduced --workers 2
.\.venv\Scripts\python.exe scripts/validate_mola.py --phase pilot --workers 2
.\.venv\Scripts\python.exe scripts/validate_mola.py --phase remaining --workers 2
```

As etapas seguintes exigem a aprovação dos resultados da anterior. `--report` permite escolher outra pasta; os arquivos originais não são substituídos. Cada caso usa processo novo, limitando a dois processos, com BLAS em uma thread. O pico de RSS do processo inclui interpretador e bibliotecas. As verificações independentes de consistência das saídas têm contador próprio, fora do custo registrado da execução do otimizador.

Para a suíte desta validação, defina `DSE_VALIDATE_WITHOUT_NBI=1`: NBI e os testes legados que a executam em laços são omitidos explicitamente, com uma barreira contra execução acidental. A CI adota a mesma regra. Os pilotos de MOLA são autorizados em `mode: pilot`; esse modo não serve aos outros algoritmos. MOLA em `mode: campaign` é recusado mesmo com liberação genérica. O manifesto definitivo e suas 1.820 linhas não incluem MOLA e continuam desativados.

O helper paralelo `run_batch` também seleciona spawn explicitamente em Windows e Ubuntu. Isso evita herdar threads e estado do processo principal por fork. A CI revelou esse risco, e o teste paralelo passou a rejeitar o aviso correspondente; o driver dos pilotos já usava spawn desde o início.
