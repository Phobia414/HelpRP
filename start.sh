#!/usr/bin/env bash
set -e

if [ ! -f .env ]; then
  echo "❌ Нет .env. Скопируй .env.example в .env и заполни."
  exit 1
fi

if [ ! -d venv ]; then
  echo "📦 Создаю venv..."
  python3 -m venv venv
fi

source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

mkdir -p data
echo "🚀 Запуск бота..."
python -u main.py