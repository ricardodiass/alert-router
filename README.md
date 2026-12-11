# Alert Router

Middleware simples para receber alertas do **Prometheus Alertmanager** por HTTP e encaminhar notificações para um canal do **Discord** usando um webhook.

O projeto utiliza FastAPI como endpoint de recebimento e a biblioteca `discord-webhook` para montar e enviar mensagens. A configuração atual inclui Prometheus, Alertmanager e cAdvisor executados em conjunto pelo Docker Compose.

> **Estado do projeto:** implementação experimental/de estudos. O serviço demonstra o fluxo básico de encaminhamento de alertas e ainda precisa de controles adicionais antes de ser utilizado em produção.

## Funcionamento

O fluxo configurado é:

1. O cAdvisor expõe métricas dos contêineres Docker.
2. O Prometheus coleta essas métricas e avalia as regras definidas em `prometheus/alert.rules`.
3. Quando uma regra é acionada, o Prometheus envia o alerta ao Alertmanager.
4. O Alertmanager encaminha o payload para o endpoint `POST /alerts` da aplicação FastAPI.
5. A aplicação extrai a severidade, o nome do alerta e a descrição e envia uma mensagem ao Discord.

```mermaid
flowchart LR
    CAD["cAdvisor"] -->|"Métricas dos contêineres"| PROM["Prometheus"]
    PROM -->|"Alertas"| AM["Alertmanager"]
    AM -->|"POST /alerts"| API["FastAPI — Alert Router"]
    API -->|"Webhook"| DISCORD["Discord"]
```

## Funcionalidades atuais

- Recebimento de grupos de alertas por meio de `POST /alerts`.
- Leitura dos campos `severity` e `alertname` em `labels`.
- Leitura do campo `description` em `annotations`.
- Formatação da mensagem em um embed do Discord.
- Execução da aplicação, Prometheus, Alertmanager e cAdvisor via Docker Compose.
- Regra de exemplo para monitorar o consumo de memória dos contêineres do projeto.

## Tecnologias

| Componente | Tecnologia |
|---|---|
| Linguagem | Python 3.10 |
| API HTTP | FastAPI |
| Servidor de desenvolvimento | FastAPI CLI / Uvicorn |
| Notificações | discord-webhook |
| Monitoramento | Prometheus |
| Gerenciamento de alertas | Alertmanager |
| Métricas de contêineres | cAdvisor |
| Contêineres | Docker e Docker Compose |

## Estrutura do repositório

```text
.
├── alert-router.py
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── alertmanager/
│   └── alertmanager.yml
└── prometheus/
    ├── alert.rules
    └── prometheus.yml
```

## Pré-requisitos

- Docker instalado.
- Docker Compose v2 (comando `docker compose`).
- Uma conta no Discord e um webhook criado no canal que receberá as notificações.

## Configuração

A aplicação precisa da variável de ambiente `DISCORD_WEBHOOK_URL`, utilizada para enviar mensagens ao Discord.

1. Na raiz do projeto, crie o arquivo `.env`:

   ```bash
   nano .env
   ```

2. Adicione a URL do webhook:

   ```env
   DISCORD_WEBHOOK_URL=https://discord.com/api/webhooks/SEU_WEBHOOK
   ```

3. Restrinja a leitura do arquivo:

   ```bash
   chmod 600 .env
   ```

O Docker Compose carrega esse arquivo no serviço `app`. Não publique a URL do webhook, não a inclua em capturas de tela e não versione o arquivo `.env`.

## Executar com Docker Compose

Na raiz do repositório, valide a configuração e inicie os serviços:

```bash
docker compose config
docker compose up --build -d
```

Confira o estado dos contêineres:

```bash
docker compose ps
```

Para acompanhar os registros da aplicação:

```bash
docker compose logs -f app
```

### Endereços locais

| Serviço | Endereço |
|---|---|
| Alert Router (FastAPI) | http://localhost:8000 |
| Prometheus | http://localhost:9090 |
| Alertmanager | http://localhost:9093 |
| cAdvisor | http://localhost:8080 |

Para interromper e remover os contêineres:

```bash
docker compose down
```

## API

### Verificação básica

**GET `/`**

Retorna uma resposta simples da aplicação:

```bash
curl http://localhost:8000/
```

### Receber alertas

**POST `/alerts`**

O endpoint espera um objeto JSON com uma lista `alerts`. Para cada item, a aplicação utiliza os seguintes campos:

| Campo | Finalidade |
|---|---|
| `alerts[].labels.severity` | Severidade exibida no título |
| `alerts[].labels.alertname` | Nome do alerta exibido no título |
| `alerts[].annotations.description` | Descrição apresentada no embed |

Exemplo de requisição:

```bash
curl -X POST http://localhost:8000/alerts \
  -H "Content-Type: application/json" \
  -d '{
    "alerts": [
      {
        "labels": {
          "severity": "critical",
          "alertname": "container_memory_too_high"
        },
        "annotations": {
          "description": "O consumo de memória do contêiner ultrapassou o limite configurado."
        }
      }
    ]
  }'
```

O formato corresponde à estrutura de alertas enviada pelo Alertmanager. O projeto mantém um exemplo mais completo em `test-payload.json`.

Para enviar o payload de exemplo manualmente:

```bash
curl -X POST http://localhost:8000/alerts \
  -H "Content-Type: application/json" \
  --data-binary @test-payload.json
```

Essa chamada envia notificações reais ao webhook configurado. Utilize-a somente depois de configurar o webhook e confirme que deseja publicar as mensagens no canal.

## Configuração do Prometheus e Alertmanager

### Prometheus

O arquivo `prometheus/prometheus.yml` define:

- Intervalo global de coleta de 15 segundos.
- Timeout de coleta de 10 segundos.
- Avaliação das regras a cada 15 segundos.
- Coleta das métricas do cAdvisor a cada 5 segundos.
- Integração com o Alertmanager no endereço interno `alertmanager:9093`.

As regras ficam em `prometheus/alert.rules`.

A regra incluída, `container_memory_too_high`, observa a métrica `container_memory_usage_bytes` dos contêineres cujo nome corresponde a `alert-router-.*`. O alerta é acionado quando o consumo agregado por contêiner ultrapassa **16.478.208 bytes** durante **30 segundos**.

Esse limite é apenas um valor de demonstração e pode precisar de ajuste conforme o ambiente.

### Alertmanager

O arquivo `alertmanager/alertmanager.yml` define o receptor `fastapi`, que encaminha os grupos de alertas para:

```text
http://app:8000/alerts
```

Os intervalos atuais de agrupamento e repetição estão definidos em 30 segundos (`group_wait`, `group_interval` e `repeat_interval`).

## Limitações e cuidados

A implementação atual é intencionalmente simples. Antes de utilizá-la em um ambiente real, considere os seguintes pontos:

- O endpoint `POST /alerts` não possui autenticação. Não o exponha diretamente à internet.
- O código utiliza `severity`, `alertname` e `description`; não diferencia alertas em estado `firing` e `resolved` na mensagem enviada.
- A cor do embed está fixa em vermelho, independentemente da severidade.
- O servidor iniciado pelo Dockerfile utiliza o modo de desenvolvimento do FastAPI. A execução precisa ser ajustada antes de um eventual uso em produção.
- O repositório ainda não possui uma suíte de testes automatizados nem um workflow de CI.
- As dependências em `requirements.txt` ainda não estão fixadas em versões específicas.
- O cAdvisor recebe acesso a diretórios do host por meio de volumes. Execute a stack apenas em ambientes confiáveis e revise as permissões antes de utilizá-la em servidores compartilhados.

## Melhorias futuras

- Diferenciar notificações de alertas ativos e resolvidos.
- Definir cores e formatos por severidade.
- Validar os campos recebidos e tratar falhas no envio ao Discord.
- Adicionar autenticação ou restringir a origem das requisições recebidas.
- Fixar versões das dependências.
- Criar testes automatizados para o endpoint e o encaminhamento de mensagens.
- Adicionar integração contínua com lint e testes.

## Autor

**Ricardo Germano Dias**

- GitHub: [@ricardodiass](https://github.com/ricardodiass)
