# Coleta das resoluções tarifárias da ANEEL, 1998 a 2010

Esta pasta baixa do site da ANEEL as resoluções que fixaram a tarifa residencial (B1) de cada distribuidora entre 1998 e 2010. Com elas, o gráfico "Como a mediana mudou" do painel Conta de luz passa a começar em 1998, e não mais em nov/2010.

Situação em 30/11/2026: o site da ANEEL bloqueia o acesso por programa (proteção Cloudflare), inclusive a partir de computadores no Brasil. Enquanto o bloqueio durar, a coleta automática não funciona.

## 1. Antes de começar

Precisa ter o Python 3 instalado.

| Sistema | Como conferir | Se não tiver |
|---|---|---|
| Mac | Abra o Terminal e digite `python3 --version` | Instale pelo [python.org](https://www.python.org/downloads/). Depois, em Aplicativos > Python 3.x, dê dois cliques em `Install Certificates.command` |
| Windows | Abra o Prompt de Comando e digite `py --version` | Instale pelo [python.org](https://www.python.org/downloads/) marcando "Add python.exe to PATH" |

Reserve cerca de 1 GB livre em disco. O tamanho final é estimativa: a coleta nunca rodou com acesso.

## 2. Rodar

| Sistema | O que fazer |
|---|---|
| Mac | Dois cliques em `coletar_mac.command`. Se o Mac bloquear, clique com o botão direito, escolha Abrir e confirme |
| Windows | Dois cliques em `coletar_windows.bat`. Se aparecer o aviso do SmartScreen, clique em "Mais informações" e em "Executar assim mesmo" |

O coletor primeiro testa o acesso com uma resolução conhecida de 2005. Se o teste passar, ele percorre os anos de 1998 a 2010, uma linha por ano, mostrando quantas resoluções achou e há quantos minutos está rodando.

## 3. Quanto tempo leva

Algumas horas, numa estimativa sem medição. O computador pode ficar em uso, mas não pode dormir. Se a coleta parar (queda de internet, computador desligado), basta rodar de novo: ela continua de onde parou e não baixa outra vez o que já tem.

## 4. Ao terminar

Aparecem nesta pasta dois arquivos:

- `resolucoes_aneel_1998_2003.zip`
- `resolucoes_aneel_2004_2010.zip`

Suba os dois para o seu Google Drive e avise no chat o nome dos arquivos. O processamento (leitura das tabelas, conferência e gráfico) é feito a partir deles. Cada zip leva também o `manifesto.csv`, com o registro de cada endereço tentado, e o `coleta.log`.

## Se aparecer erro

| Mensagem | O que significa | O que fazer |
|---|---|---|
| "A ANEEL recusou a conexão" | A proteção do site da ANEEL (Cloudflare) bloqueia acesso por programa, também a partir do Brasil (constatado em 30/11/2026) | Não insista; a alternativa é o pedido de acesso à informação à ANEEL |
| "não reconhece o certificado" | Python do Mac sem os certificados instalados | Em Aplicativos > Python 3.x, dê dois cliques em `Install Certificates.command` e rode de novo |
| "erros de rede seguidos" | Internet instável ou site fora do ar | Espere alguns minutos e rode de novo |
| "Python 3 não encontrado" | Python não instalado | Veja o passo 1 |

## O que exatamente é baixado

O site da ANEEL não tem uma lista dessas resoluções. Por isso o coletor tenta os endereços em sequência e guarda os que existem:

| Período | Tipo de ato | Endereço |
|---|---|---|
| 1998 a 2003 | Resolução ANEEL (numeração recomeça a cada ano) | `www2.aneel.gov.br/cedoc/resAAAANNN.pdf` |
| 2003 e 2004 | Os dois tipos, por causa da transição | os dois padrões |
| 2004 a 2010 | Resolução Homologatória (numeração contínua) | `www2.aneel.gov.br/cedoc/rehAAAANNN.pdf` |
| todos | Anexos publicados à parte | `www2.aneel.gov.br/cedoc/aresAAAANNN_K.pdf` e `arehAAAANNN_K.pdf` |

Entre 1998 e 2003 vêm todas as resoluções da ANEEL, não só as tarifárias. A separação é feita no processamento. São atos públicos, baixados no ritmo de cerca de três pedidos por segundo.

Opções para uso avançado: `python3 coletar.py --help`.
