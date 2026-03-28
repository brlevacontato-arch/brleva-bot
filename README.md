# 🚗 BR Leva — WhatsApp Bot

Bot de solicitação de corridas via WhatsApp com IA (GPT-4o-mini) e cálculo de rota via Google Maps.

---

## ✨ Funcionalidades

- Fluxo completo de solicitação de corrida via chat
- Cálculo de distância, tempo e **preço dinâmico** (Google Maps)
- Interpretação de linguagem natural com GPT-4o-mini
- Cancelamento a qualquer momento
- Sessões por usuário com expiração automática (Redis, 1h)
- Fallback de preço fixo se Google Maps não estiver configurado
- Proteção contra mensagens de mídia (áudio, imagem)

---

## 📁 Estrutura

```
brleva-bot/
├── main.py            # Núcleo do bot
├── test_bot.py        # Testes do fluxo
├── requirements.txt
├── Dockerfile
├── docker-compose.yml # App + Redis local
├── .env.example       # Modelo de variáveis
└── README.md
```

---

## ⚙️ Variáveis de Ambiente

| Variável              | Obrigatória | Descrição                                         |
|-----------------------|-------------|---------------------------------------------------|
| `OPENAI_API_KEY`      | ✅           | Chave da API OpenAI                               |
| `WHATSAPP_API_URL`    | ✅           | URL base da API WhatsApp                          |
| `WHATSAPP_API_TOKEN`  | ✅           | Token de autenticação                             |
| `WHATSAPP_INSTANCE_ID`| ✅           | ID da instância WhatsApp                          |
| `REDIS_HOST`          | ✅           | Host do Redis (padrão: `localhost`)               |
| `GOOGLE_MAPS_API_KEY` | ⬜           | Chave Google Maps (sem ela usa tarifa base fixa)  |
| `PRICE_PER_KM`        | ⬜           | Preço por km em R$ (padrão: `3.5`)                |
| `BASE_FARE`           | ⬜           | Tarifa base em R$ (padrão: `6.0`)                 |

---

## 🚀 Rodando Local

**1. Copie o .env e preencha:**
```bash
cp .env.example .env
```

**2. Suba com Docker Compose (recomendado):**
```bash
docker compose up --build
```

**3. Ou rode manualmente:**
```bash
pip install -r requirements.txt
python main.py
```

**4. Rode os testes:**
```bash
python test_bot.py
```

---

## ☁️ Deploy no Railway

1. Crie um novo projeto no [Railway](https://railway.app)
2. Adicione um serviço **Redis** (Add Service → Redis)
3. Conecte seu repositório GitHub
4. Configure todas as variáveis de ambiente no painel
5. Configure `REDIS_HOST` com a URL interna do Redis do Railway
6. O deploy acontece automaticamente

**Configurar o Webhook no seu provedor WhatsApp:**
```
https://seu-app.railway.app/webhook
```

---

## 💬 Fluxo de Conversa

```
Usuário: "oi"
Bot: Bem-vindo! Me diga a origem...

Usuário: "Rua das Flores, 100 - SP"
Bot: Origem confirmada. Agora o destino...

Usuário: "Av. Paulista, 1000"
Bot: Distância: 5.2km | 12 min | R$ 24,20
     SIM para confirmar | NÃO para trocar

Usuário: "sim"
Bot: ✅ Corrida confirmada! Motorista a caminho 🚗
```

A qualquer momento o usuário pode digitar **cancelar** para encerrar.

---

## 🔌 Compatibilidade WhatsApp

Testado com payloads no formato:
```json
{
  "messages": [
    { "from": "5511999999999", "body": "oi", "type": "text" }
  ]
}
```
Compatível com **Evolution API**, **Z-API** e **WPPConnect**.
Ajuste `send_whatsapp()` em `main.py` se necessário para seu provedor.
