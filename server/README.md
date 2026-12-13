# Exetragram Local API (Termius / VPS)

Чаты остаются на серверах Telegram. Здесь только **локальные** premium и stars для приложения Exetragram.

## Установка (команды в Termius)

```bash
sudo apt update
sudo apt install -y python3 python3-pip python3-venv
mkdir -p ~/exetragram-api && cd ~/exetragram-api
# скопируй main.py и requirements.txt сюда
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Запуск

```bash
export EXETRAGRAM_API_SECRET="my-api-secret"
export EXETRAGRAM_ADMIN_SECRET="my-admin-secret"
export EXETRAGRAM_DB="$HOME/exetragram-api/exetragram.db"
cd ~/exetragram-api
source venv/bin/activate
uvicorn main:app --host 0.0.0.0 --port 8080
```

Проверка с телефона/ПК:

```bash
curl http://48.102.168.129:8080/health
```

## Выдать premium (с телефона через Termius)

```bash
curl -X POST http://127.0.0.1:8080/admin/premium \
  -H "Content-Type: application/json" \
  -H "X-Admin-Secret: my-admin-secret" \
  -d '{"telegram_user_id": 123456789, "days": 30, "premium": true}'
```

`days: 0` = навсегда.

## Выдать stars

```bash
curl -X POST http://127.0.0.1:8080/admin/stars \
  -H "Content-Type: application/json" \
  -H "X-Admin-Secret: my-admin-secret" \
  -d '{"telegram_user_id": 123456789, "stars": 500}'
```

Открой порт 8080 в файрволе / security group VPS.

В BuildVars клиента:
- LOCAL_API_URL = http://48.102.168.129:8080
- LOCAL_API_SECRET = тот же EXETRAGRAM_API_SECRET
