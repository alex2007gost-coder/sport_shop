from django.db import models
from django.contrib.auth.models import AbstractUser


class CustomUser(AbstractUser):
    class Role(models.TextChoices):
        CLIENT = 'CLIENT', 'Клиент'
        MANAGER = 'MANAGER', 'Менеджер'
        ADMIN = 'ADMIN', 'Администратор'

    role = models.CharField(
        max_length=50,
        choices=Role.choices,
        default=Role.CLIENT,
        verbose_name='Роль'
    )
    phone = models.CharField(max_length=20, blank=True, verbose_name='Телефон')

    @property
    def is_manager(self):
        return self.is_superuser or self.role in [self.Role.MANAGER, self.Role.ADMIN]

    @property
    def is_shop_admin(self):
        return self.is_superuser or self.role == self.Role.ADMIN
