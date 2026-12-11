# Alert Router

Serviço em **Python + FastAPI** que recebe grupos de alertas do **Prometheus Alertmanager** e encaminha notificações para um canal do **Discord** por meio de webhook.

> **Status:** projeto de estudo e laboratório local. A integração demonstra um fluxo de observabilidade de ponta a ponta, mas ainda não deve ser exposta diretamente à internet nem considerada pronta para produção.

## Arquitetura

```mermaid
flowchart LR
    CAD["cAdvisor"] -->|"Métricas"| PROM["Prometheus"]
    PROM -->|"Regras de alerta"| AM["Alertmanager"]
    AM -->|"POST /alerts"| API["FastAPI"]
    API -->|"Webhook HTTPS"| DISCORD["Discord"]
```

1. O cAdvisor expõe métricas dos contêineres Docker.
2. O Prometheus coleta as métricas e avalia as regras de `prometheus/alert.rules`.
3. Quando uma regra é acionada ou resolvida, o Alertmanager envia o grupo para `POST /alerts`.
4. A API valida o payload, identifica o estado de cada alerta e monta os embeds do Discord.
5. A API encaminha os embeds ao webhook configurado.

## Funcionalidades

- Recebe payloads de grupos de alertas no formato do Alertmanager.
- Diferencia alertas **firing** (ativo) e **resolved** (resolvido).
- Apresenta nome, severidade, descrição e recurso relacionado.
- Envia até 10 embeds por mensagem do Discord, respeitando o limite da API.
- Usa cliente HTTP assíncrono com timeout e tratamento de falhas.
- Retorna HTTP 502 quando o Discord rejeita a notificação ou não responde, permitindo que o Alertmanager tente novamente.
- Disponibiliza verificações HTTP em `/` e `/healthz`.
- Inclui testes automatizados e workflow de CI com GitHub Actions.

## Tecnologias

| Tecnologia | Utilização |
|---|---|
| Python 3.12 | Linguagem |
| FastAPI | API HTTP |
| Pydantic | Validação dos payloads |
| HTTPX | Envio assíncrono das notificações |
| Prometheus | Coleta de métricas e avaliação de regras |
| Alertmanager | Agrupamento e roteamento de alertas |
| cAdvisor | Métricas dos contêineres |
| Discord Webhook | Entrega das notificações |
| Docker Compose | Execução do laboratório |
| Pytest | Testes automatizados |
| GitHub Actions | Integração contínua |

## Estrutura do repositório

```text
.
├── main.py
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── requirements-dev.txt
├── .env.example
├── prometheus/
│   ├── prometheus.yml
│   └── alert.rules
├── alertmanager/
│   └── alertmanager.yml
├── tests/
│   └── test_app.py
└── .github/
    └── workflows/
        └── ci.yml
```

## Pré-requisitos

- Docker Engine.
- Docker Compose v2.
- Python 3.12 ou superior para executar os testes localmente.
- Um webhook de um canal do Discord.

## Configuração

Clone o repositório e entre na pasta:

```bash
git clone https://github.com/ricardodiass/alert-router.git
cd alert-router
```

Crie o arquivo de ambiente a partir do exemplo:

```bash
cp .env.example .env
```

Edite o arquivo `.env` e informe a URL do webhook:

```env
DISCORD_WEBHOOK_URL=https://discord.com/api/webhooks/ID/TOKEN
```

Restrinja as permissões do arquivo, pois a URL do webhook funciona como uma credencial:

```bash
chmod 600 .env
```

**Não compartilhe nem versione o arquivo `.env`.** O arquivo está incluído no `.gitignore`.

## Executar o laboratório

Valide a configuração do Compose:

```bash
docker compose config
```

Construa e inicie os serviços:

```bash
docker compose up --build -d
```

Confira os contêineres:

```bash
docker compose ps
```

A API é executada com o servidor ASGI de produção do FastAPI e com usuário não privilegiado dentro do contêiner. As portas publicadas pelo Compose ficam vinculadas a `127.0.0.1`, para acesso local.

| Serviço | Endereço local |
|---|---|
| Alert Router | http://127.0.0.1:8000 |
| Saúde da API | http://127.0.0.1:8000/healthz |
| Prometheus | http://127.0.0.1:9090 |
| Alertmanager | http://127.0.0.1:9093 |
| cAdvisor | http://127.0.0.1:8080 |

O Alertmanager acessa a API pela rede interna do Docker usando `http://app:8000/alerts`.

Para acompanhar os logs:

```bash
docker compose logs -f app
```

Para interromper o laboratório:

```bash
docker compose down
```

## API

### Verificar a aplicação

**GET `/`**

```bash
curl http://127.0.0.1:8000/
```

**GET `/healthz`**

Retorna `{"status":"ok"}` quando a API está em execução.

```bash
curl http://127.0.0.1:8000/healthz
```

### Receber alertas

**POST `/alerts`**

O endpoint recebe o payload enviado pelo Alertmanager. Cada item em `alerts` pode conter:

| Campo | Utilização |
|---|---|
| `status` | Estado individual: `firing` ou `resolved` |
| `labels.alertname` | Nome do alerta |
| `labels.severity` | Severidade |
| `labels.name` ou `labels.instance` | Recurso relacionado, quando informado |
| `annotations.description` | Descrição exibida no Discord |
| `annotations.summary` | Texto alternativo quando não há descrição |
| `startsAt` | Data de início exibida no embed |

Exemplo de requisição:

```bash
curl -X POST http://127.0.0.1:8000/alerts \
  -H "Content-Type: application/json" \
  --data-binary @test-payload.json
```

A chamada acima encaminha notificações reais ao canal associado ao webhook. Utilize-a somente depois de configurar a URL em `.env`.

Quando o envio é concluído, a API retorna a quantidade de alertas processados:

```json
{
  "status": "sent",
  "processed": 4
}
```

Grupos vazios retornam `processed: 0` sem chamar o Discord. Falhas na entrega retornam HTTP 502 para que o Alertmanager possa tentar novamente.

## Testes automatizados

Crie um ambiente virtual e instale as dependências de desenvolvimento:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
```

Execute a suíte:

```bash
python -m pytest -q
```

Os testes verificam o endpoint de saúde, o processamento de alertas ativos e resolvidos, grupos vazios e falhas na comunicação com o Discord. As chamadas ao webhook são simuladas; a suíte não envia notificações reais.

O workflow em `.github/workflows/ci.yml` executa os testes no GitHub Actions em pushes e pull requests para `main`.

## Regras de monitoramento

O arquivo `prometheus/alert.rules` define quatro regras independentes de uso de memória. Todas utilizam a métrica `container_memory_working_set_bytes`, agrupada pelo nome do contêiner e pelo serviço do Docker Compose, para evitar somar séries duplicadas do mesmo contêiner.

| Serviço | Limite de alerta | Tempo acima do limite |
|---|---:|---:|
| API FastAPI | 128 MiB | 2 minutos |
| Alertmanager | 64 MiB | 2 minutos |
| cAdvisor | 256 MiB | 2 minutos |
| Prometheus | 512 MiB | 2 minutos |

As quatro regras utilizam severidade `warning`. Os limites são valores iniciais definidos a partir do consumo observado neste laboratório; não são limites de memória impostos pelo Docker. Ajuste-os conforme o perfil de uso e a capacidade do ambiente monitorado.

O Alertmanager agrupa alertas por 30 segundos, aguarda cinco minutos entre grupos e repete notificações após quatro horas. Alertas resolvidos também são encaminhados ao Discord.

## Segurança e limitações conhecidas

- O endpoint `POST /alerts` **não possui autenticação**. No Compose, as portas publicadas estão vinculadas ao loopback, mas os serviços continuam acessíveis entre si pela rede interna do Docker. Não exponha a API ou a rede do laboratório a outras máquinas.
- A URL do webhook do Discord é um segredo. Mantenha-a apenas no arquivo `.env` e evite publicá-la em logs, capturas de tela ou commits.
- O cAdvisor recebe acesso a diretórios do host, incluindo `/var/run`, para coletar métricas. Execute o laboratório apenas em uma máquina confiável e revise esses volumes antes de qualquer uso compartilhado.
- O envio em lotes respeita o limite de 10 embeds por mensagem do Discord. Se um grupo tiver mais de 10 alertas e um lote posterior falhar, uma nova tentativa do Alertmanager pode reenviar alertas do lote anterior.
- O projeto não possui persistência, deduplicação própria nem fila de mensagens. A confiabilidade de novas tentativas depende do Alertmanager.

Antes de um uso em produção, implemente autenticação entre Alertmanager e API, controle de acesso, proteção adicional dos segredos, observabilidade do próprio serviço e estratégia de deduplicação.

## Melhorias futuras

- Autenticar as requisições recebidas do Alertmanager.
- Implementar deduplicação e controle de notificações repetidas.
- Tratar limites de taxa e respostas 429 do Discord.
- Adicionar testes de integração com serviços isolados.
- Fortalecer o isolamento e as permissões dos contêineres de monitoramento.

## Autor

**Ricardo Germano Dias**

- GitHub: [@ricardodiass](https://github.com/ricardodiass)
