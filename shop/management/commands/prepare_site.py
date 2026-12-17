import os
from django.core.management import call_command
from django.core.management.base import BaseCommand
from shop.models import Product
from users.models import CustomUser


class Command(BaseCommand):
    help = 'Применяет миграции, загружает демо-данные и создаёт администратора'

    def handle(self, *args, **options):
        call_command('migrate', interactive=False)

        if not Product.objects.exists():
            call_command('loaddata', 'demo_data')
            self.stdout.write('Демо-данные загружены')

        username = os.environ.get('DJANGO_SUPERUSER_USERNAME')
        if username and os.environ.get('DJANGO_SUPERUSER_PASSWORD'):
            if not CustomUser.objects.filter(username=username).exists():
                call_command('createsuperuser', interactive=False, email=os.environ.get('DJANGO_SUPERUSER_EMAIL', ''))
                CustomUser.objects.filter(username=username).update(role=CustomUser.Role.ADMIN)
                self.stdout.write(f'Администратор {username} создан')
