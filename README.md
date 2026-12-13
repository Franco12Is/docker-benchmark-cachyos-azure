# Comparação de desempenho de containers Docker: CachyOS local e Microsoft Azure

Repositório de apoio ao relatório académico. O PDF do relatório é o documento principal de submissão; este repositório contém os dados de origem disponibilizados, os cálculos derivados, as figuras, os scripts e as instruções de reprodução.

> **GitHub:** [https://github.com/Franco12Is/docker-benchmark-cachyos-azure](https://github.com/Franco12Is/docker-benchmark-cachyos-azure)  

## Formato do relatório

O artigo usa a classe `IEEEtran` em modo `conference`, papel A4 e duas colunas, seguindo o template IEEE de conferência.

## 1. Objetivo e âmbito

Comparar o comportamento de containers Docker em dois ambientes:

- **Local:** CachyOS x86_64, Intel Core i7-7700 (4 núcleos físicos/8 threads), 15,50 GiB de RAM e Btrfs.
- **Cloud:** VM Azure `Standard_B2ls_v2`, Ubuntu 24.04, 2 vCPU, 4 GiB de RAM e ext4.

A comparação cobre CPU, memória, armazenamento e rede. A VM Azure `Standard_B2ls_v2` tem 2 vCPU e 4 GiB de memória; na série Bsv2, este tamanho apresenta desempenho base de CPU de 30%, 60 créditos iniciais e acumulação de 36 créditos por hora. O saldo efetivo de créditos durante as observações originais não está presente nos CSV. Consultar a documentação Microsoft indicada no relatório.

## 2. Integridade e proveniência dos dados

Os ficheiros seguintes são os dados recebidos no projeto e foram preservados sem alteração:

- `data/source/Resultados_Docker_Local_Azure.csv` - 160 observações detalhadas, 16 métricas, dois ambientes e cinco observações por métrica/ambiente.
- `data/source/Resumo_Docker_Local_Azure.csv` - resumo estatístico fornecido.
- `data/source/Comparacao_Docker_Local_Azure_limpo.csv` - comparação fornecida.

Os ficheiros em `data/derived/` são recalculados a partir do CSV detalhado. A análise reproduz as médias, desvios-padrão, mínimos e máximos fornecidos, com diferenças residuais de arredondamento inferiores a 0,001 nas métricas comparadas.

**Limitação de proveniência:** o arquivo original não inclui os outputs brutos das execuções (por exemplo, JSON original do FIO/iPerf3, relatórios completos do IOzone/Sysbench ou resultados exportados do Geekbench). Assim, os valores originais não podem ser auditados até ao comando e ao ficheiro de saída que lhes deu origem. Os scripts agora incluídos preparam um processo reprodutível para novas recolhas; não geram retroativamente os logs das observações existentes e não devem ser apresentados como prova de que essas observações foram novamente recolhidas.

## 3. Estrutura do repositório

```text
.
├── Dockerfile
├── Makefile
├── README.md
├── requirements.txt
├── data/
│   ├── source/       # CSV originais preservados
│   └── derived/      # estatística e comparação recalculadas
├── figures/          # gráficos com IC 95% e forest plot
├── report/           # artigo IEEE Conference (A4, duas colunas) e fonte LaTeX
├── results/
│   ├── actual/       # outputs de futuras execuções (não versionar logs volumosos)
│   └── examples/     # modelos de importação
├── scripts/          # recolha, execução, parsing e análise
└── tests/            # testes unitários
```

## 4. Reproduzir a análise já existente

Requisitos: Python 3.10+ e pip.

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
python3 scripts/analyze_csv.py
```

O script lê apenas `data/source/Resultados_Docker_Local_Azure.csv` e escreve:

- `data/derived/Resumo_recalculado.csv` - média, desvio-padrão, erro-padrão e IC 95% da média por grupo;
- `data/derived/Comparacao_estatistica.csv` - diferença de médias, IC 95% da diferença, variação relativa, IC 95% Fieller para a variação relativa, teste t de Welch e p-value ajustado por Holm;
- `data/derived/Comparacao_recalculada.csv` - o mesmo resultado estatístico, mantendo as colunas principais do comparativo antigo;
- `figures/*.png` - gráficos por dimensão e forest plot das variações relativas.

Os dados de origem não são modificados.

## 5. Construir a imagem de benchmark

Construir a imagem uma vez e usar a mesma imagem (idealmente o mesmo digest) nos dois ambientes:

```bash
docker build -t dockerbench:1.0 .
docker image inspect dockerbench:1.0 --format '{{.Id}} {{json .RepoDigests}}'
```

Guardar a saída do comando de inspeção em `results/actual/` ou no registo experimental. Para garantir a mesma imagem nos dois ambientes, pode exportar/importar a imagem:

```bash
docker save dockerbench:1.0 -o dockerbench-1.0.tar
# Transferir o .tar para a VM Azure
# Na VM:
docker load -i dockerbench-1.0.tar
```

A versão/tag Ubuntu é indicada no Dockerfile, mas os pacotes APT não estão fixados a versões específicas. Por isso, para reprodutibilidade estrita, conservar o digest da imagem construída e a saída de `dpkg-query -W`/`docker image inspect`.

## 6. Executar cinco repetições

### Perfil `host`

Utiliza os recursos que o Docker disponibiliza no anfitrião, sem impor limites adicionais ao container. Este perfil representa a capacidade de cada ambiente tal como configurado e **não** iguala os recursos disponíveis entre local e Azure.

No CachyOS:

```bash
REPETITIONS=5 RESOURCE_PROFILE=host \
  ./scripts/run_benchmark_suite.sh local dockerbench:1.0
```

Na VM Azure:

```bash
REPETITIONS=5 RESOURCE_PROFILE=host \
  ./scripts/run_benchmark_suite.sh azure dockerbench:1.0
```

### Perfil `matched`

Impõe aos containers o limite de 2 CPU e 4 GiB de memória. Serve como experiência complementar para aproximar os recursos atribuídos. Não torna os processadores, o armazenamento, o kernel ou a infraestrutura equivalentes.

Executar em ambos os anfitriões:

```bash
REPETITIONS=5 RESOURCE_PROFILE=matched \
  ./scripts/run_benchmark_suite.sh local dockerbench:1.0
```

Na VM, trocar `local` por `azure`.

O identificador do ensaio é criado automaticamente. Para associar as execuções local/Azure ao mesmo ensaio, definir manualmente um identificador comum com `RUN_ID=ensaio01` em ambas as máquinas. As pastas de saída são distintas por ambiente.

### Parâmetros configuráveis

| Variável | Predefinição | Utilização |
|---|---:|---|
| `REPETITIONS` | 5 | Repetições independentes |
| `FIO_RUNTIME` | 30 s | Duração temporizada do FIO por repetição |
| `FIO_FILESIZE` | 1 GiB | Ficheiro de teste FIO |
| `IOZONE_FILESIZE` | 1 GiB | Ficheiro de teste IOzone |
| `SYSBENCH_TOTAL_SIZE` | 10 GiB | Volume transferido no Sysbench |
| `UDP_BANDWIDTH` | 500 Mbit/s | Carga UDP oferecida no iPerf3 |
| `IPERF_DURATION` | 30 s | Duração TCP/UDP no iPerf3 |

Os workloads acima constituem uma configuração de recolha futura. Não se deve assumir que correspondem aos parâmetros usados para produzir os CSV originais: os logs e os parâmetros originais não estavam incluídos no arquivo recebido.

### Testes realizados pelo harness

- Sysbench Memory: leitura e escrita sequenciais, uma thread.
- IOzone: write, rewrite, read e reread, com registo de saída tabular.
- FIO: I/O aleatório misto 70% leitura/30% escrita, bloco de 4 KiB, `iodepth=32`, acesso direto, com métricas separadas para leitura e escrita.
- iPerf3: TCP forward/reverse e UDP entre dois containers na bridge Docker do mesmo anfitrião.

**Geekbench:** a ferramenta não é incluída nem redistribuída na imagem Docker devido ao seu licenciamento e forma de distribuição. A recolha deve ser feita separadamente com uma cópia legítima, na mesma versão em ambos os ambientes. Guardar os resultados individuais e transcrever/exportar as pontuações single-core/multi-core para o formato `metrics.json` documentado em `results/examples/geekbench_template.json`. Não misturar versões diferentes.

**Interpretação do iPerf3:** estes testes medem comunicação container-a-container dentro do mesmo anfitrião/bridge. Não medem latência nem throughput da ligação Internet entre o CachyOS e Azure. Um ensaio entre máquinas exige um servidor iPerf3 numa máquina e cliente na outra, com firewall/NSG e portas devidamente configuradas, e deve ser apresentado separadamente.

## 7. Converter outputs em CSV

Depois de executar os ensaios, o script de execução cria um `metrics.json` por repetição e preserva os ficheiros brutos de cada ferramenta. Converter os resultados:

```bash
python3 scripts/parse_results.py \
  --input results/actual \
  --output data/derived/Observacoes_recolhidas.csv
```

O parser percorre as pastas `local/` e `azure/`, pelo que os dois ambientes são exportados num único CSV. Não substituir o CSV original em `data/source/`. Para analisar a nova recolha, executar `python3 scripts/analyze_csv.py --input data/derived/Observacoes_recolhidas.csv`; confirmar primeiro que os dois ambientes usam o mesmo protocolo e as mesmas versões de ferramentas.

O schema normalizado `metrics.json` contém `environment`, `run_id`, `repetition`, `timestamp_utc`, `hostname` e uma lista `metrics`, cada item com `benchmark`, `metric`, `unit` e `value`. O parser rejeita campos obrigatórios em falta, métricas duplicadas na mesma repetição e valores não finitos.

## 8. Estatística usada

- Estatística descritiva: média, desvio-padrão amostral, erro-padrão e intervalo de confiança (IC) de 95% para a média.
- Diferença absoluta: média Azure menos média local, com IC 95% de Welch-Satterthwaite.
- Diferença relativa: `100 × (média_Azure / média_Local − 1)`, com IC 95% aproximado de Fieller usando o valor crítico t de Welch.
- Inferência: teste t de Welch bilateral, sem assumir variâncias iguais.
- Comparações múltiplas: correção de Holm-Bonferroni aplicada ao conjunto de 16 métricas; limiar de referência `p ajustado < 0,05`.

Os intervalos individuais são apresentados sem correção simultânea; os p-values usados para a decisão de significância são ajustados por Holm. Com apenas cinco observações por grupo, os resultados inferenciais são exploratórios: a normalidade e a independência não podem ser garantidas apenas com estes dados.

## 9. Verificações e testes de qualidade

```bash
make test
make syntax
python3 -m compileall -q scripts tests
```

Os testes unitários validam o cálculo de Welch/Holm, o carregamento dos CSV e os parsers com dados sintéticos. `make syntax` verifica individualmente a sintaxe de todos os scripts shell. Estas verificações não executam os benchmarks nem substituem a validação de runtime no CachyOS e Azure.

## 10. Referências técnicas

As referências completas estão no artigo. As páginas oficiais de Docker, Geekbench, Sysbench, IOzone, FIO, iPerf3 e Microsoft Azure devem ser consultadas para confirmar versões e parâmetros no momento de futuras execuções.
