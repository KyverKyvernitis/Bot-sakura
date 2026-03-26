# Bot de verificação pronto para GitHub + Render

Este projeto foi ajustado para:

- remover token hardcoded
- usar variáveis de ambiente
- subir um endpoint HTTP simples (`/health`) para a Render aceitar o serviço como **Web Service**
- ficar mais fácil de publicar no GitHub sem vazar segredo

## Arquivos principais

- `bot_verificacao_atualizado.py` → bot principal
- `requirements.txt` → dependências
- `render.yaml` → blueprint opcional para criar o serviço na Render
- `.env.example` → modelo para ambiente local
- `.gitignore` → evita subir `.env`, cache e arquivos locais

## Como rodar localmente

1. Crie e ative um ambiente virtual
2. Instale as dependências:

```bash
pip install -r requirements.txt
```

3. Copie o arquivo de exemplo:

```bash
cp .env.example .env
```

4. Preencha o `TOKEN` no `.env`
5. Rode:

```bash
python bot_verificacao_atualizado.py
```

## Como subir no GitHub

Suba estes arquivos no repositório, mas **não suba o `.env` real**.

## Como criar na Render

### Opção 1: com `render.yaml`

1. Envie o projeto para o GitHub
2. Na Render, escolha **New > Blueprint**
3. Selecione o repositório
4. A Render vai ler o `render.yaml`
5. Preencha a variável `TOKEN`
6. Deploy

### Opção 2: manualmente

Crie um **Web Service** com:

- Runtime: `Python 3`
- Build Command:

```bash
pip install -r requirements.txt
```

- Start Command:

```bash
python bot_verificacao_atualizado.py
```

- Health Check Path:

```text
/health
```

## Variáveis de ambiente

Obrigatória:

- `TOKEN` = token do bot

Opcionais:

- `VERIFY_CHANNEL_ID` = canal inicial de verificação
- `VERIFIED_ROLE_ID` = cargo inicial de aprovado
- `PORT` = porta HTTP usada pela Render (ela normalmente define isso sozinha)

## Limitação importante da Render grátis

A Render grátis **não é 24/7 de verdade**. Web services free entram em spin down após 15 minutos sem tráfego HTTP/WebSocket e podem reiniciar a qualquer momento. Também existe limite mensal de 750 horas por workspace. Por isso, para um bot Discord, essa opção serve mais como gambiarra de teste/hobby do que hospedagem confiável.

Se você quiser insistir no grátis:

- use um ping externo para chamar `https://SEU-SERVICO.onrender.com/health`
- saiba que ainda pode haver reinícios, suspensão e perda de estado local

## Observação sobre configuração

O comando `/configurar` salva em `config.json`, mas em serviço grátis da Render o filesystem é efêmero. Então, depois de restart/redeploy/spin down, esse arquivo pode sumir. Para algo mais estável, deixe `VERIFY_CHANNEL_ID` e `VERIFIED_ROLE_ID` nas variáveis de ambiente.
