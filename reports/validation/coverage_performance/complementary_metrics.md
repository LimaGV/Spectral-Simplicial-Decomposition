# Indicadores complementares — medianas de três sementes

Ordem nas células: Full / A / B. Arquivos finais próprios dos algoritmos, sem substituir pelo histórico.

| Benchmark | Algoritmo | Spacing | Entropia dos ganhos | ND | Retornadas antes do filtro global | Wall (s) | Pico RSS (MiB) |
|---|---|---|---|---|---|---|---|
| MAF8 | NSGA-II | 0.221433 / 0.129918 / 0.0702246 | 0.847713 / 0.869991 / 0.889096 | 48 / 96 / 221 | 48 / 96 / 288 | 10.9432 / 10.9002 / 11.8315 | 272.668 / 271.57 / 273.48 |
| MAF8 | NSGA-III | 0.111189 / 0.0885156 / 0.0939323 | 0.950321 / 0.88916 / 0.90488 | 48 / 96 / 257 | 48 / 96 / 288 | 12.6557 / 12.6441 / 15.2202 | 887.664 / 937.605 / 970.871 |
| MAF8 | MOEA/D | 0.257887 / 0.106364 / 0.144761 | 0.928951 / 0.924714 / 0.910501 | 47 / 81 / 123 | 48 / 96 / 288 | 12.9809 / 13.1239 / 15.2922 | 887.305 / 936.988 / 971.441 |
| MAF8 | MOLA | 0.441694 / 0.67545 / 1.24696 | 0.831436 / 0.769889 / 0.708163 | 22 / 8 / 3 | 22 / 9 / 12 | 25.3972 / 24.9218 / 25.3924 | 272.281 / 273.695 / 273.25 |
| MAF9 | NSGA-II | 327.084 / 46.2724 / 206.838 | 0.149673 / 0.31244 / 0.226943 | 48 / 142 / 247 | 48 / 144 / 288 | 18.8394 / 20.4103 / 19.5089 | 272.285 / 273.492 / 273.871 |
| MAF9 | NSGA-III | 549.911 / 0.6775 / 29.0071 | 0.647053 / 0.402299 / 0.310538 | 48 / 139 / 257 | 48 / 144 / 288 | 21.3387 / 23.1048 / 23.5333 | 887.598 / 952.047 / 968.25 |
| MAF9 | MOEA/D | 0.404208 / 12.983 / 260.556 | 0.867416 / 0.585718 / 0.643299 | 43 / 75 / 114 | 48 / 144 / 288 | 19.8046 / 20.3855 / 21.3935 | 887.055 / 951.852 / 969.109 |
| MAF9 | MOLA | 1300.54 / 874.644 / 1264.68 | 0.21892 / 0.146031 / 0.174931 | 100 / 53 / 62 | 100 / 58 / 93 | 32.6248 / 30.9731 / 31.7069 | 272.566 / 273.281 / 274.449 |

Spacing mede regularidade, entropia mede equilíbrio dos ganhos; nenhum deles certifica cobertura da frente. A capacidade dos arquivos difere entre condições. Tempos históricos e novos foram medidos em períodos diferentes, e somente a coleta anterior teve análise concorrente de histórico IGD.
