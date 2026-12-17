# sport_shop

Интернет-магазин спортивного питания «СпортПит» на Django 5.2: каталог с фильтрами и поиском (с опечатками и неверной раскладкой), корзина, промокоды и дисконтные карты, оформление заказов, личный кабинет и панель управления для менеджеров и администраторов.

## Запуск

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py loaddata demo_data      # демо-товары, категории, бренды, промокоды
python manage.py createsuperuser
python manage.py runserver
```

Сайт: http://127.0.0.1:8000/, панель управления: http://127.0.0.1:8000/panel/

## Тесты

```bash
python manage.py test
```

## Продакшен

Задайте переменные окружения:

```bash
DJANGO_DEBUG=0
DJANGO_SECRET_KEY=<длинный случайный ключ>
DJANGO_ALLOWED_HOSTS=example.ru,www.example.ru
```
