# Dicionário e proveniência dos dados

## Dados de origem (preservados)

### `source/Resultados_Docker_Local_Azure.csv`

- `environment`: ambiente (`Local-CachyOS` ou `Azure-Standard_B2ls_v2`).
- `benchmark`: ferramenta de benchmark.
- `metric`: métrica registada.
- `unit`: unidade reportada no CSV de origem.
- `repetition`: identificador da observação (1 a 5).
- `value`: valor numérico recebido.

Contém 160 observações, 16 combinações benchmark/métrica e cinco observações por métrica e ambiente.

### `source/Resumo_Docker_Local_Azure.csv`

Resumo fornecido pelo grupo: número de observações, média, desvio-padrão amostral, mínimo e máximo.

### `source/Comparacao_Docker_Local_Azure_limpo.csv`

Comparação fornecida: médias e desvios dos dois ambientes, variação percentual Azure relativamente a Local e número de observações.

## Dados derivados

- `derived/Resumo_recalculado.csv`: estatística recalculada a partir das 160 linhas, acrescida do erro-padrão e IC 95% de cada média.
- `derived/Comparacao_recalculada.csv`: comparação com os campos fundamentais da versão anterior, acrescida de IC 95%, Welch e correção de Holm.
- `derived/Comparacao_estatistica.csv`: tabela alargada com estatística descritiva e inferencial.
- `derived/Observacoes_recolhidas.csv`: destino de futuras recolhas convertidas pelo `parse_results.py`; não contém dados sintéticos por omissão.

## Unidades e cautelas

As unidades do CSV de origem são mantidas literalmente para não reinterpretar os dados. O harness novo usa MiB/s para resultados IOzone/FIO e Mbit/s para iPerf3. Não misturar esses dados novos com os registos de origem sem harmonizar unidades e confirmar a equivalência dos parâmetros.

O throughput FIO e IOPS são matematicamente proporcionais no conjunto fornecido (4 KiB por operação). A latência p99 é exatamente 2,8 vezes a latência média em todas as observações. Estas relações sugerem dependência entre indicadores e exigem confirmação com os outputs brutos antes de os tratar como evidência independente.
