from decimal import Decimal
from django.db import models
from django.core.validators import MinValueValidator, MaxValueValidator
from django.urls import reverse
from users.models import CustomUser


class Category(models.Model):
    name = models.CharField(max_length=100, unique=True, verbose_name='Название')
    description = models.TextField(blank=True, verbose_name='Описание')
    image = models.ImageField(upload_to='categories/', blank=True, verbose_name='Фото')

    class Meta:
        verbose_name = 'Категория'
        verbose_name_plural = 'Категории'
        ordering = ['name']

    def __str__(self):
        return self.name


class Brand(models.Model):
    name = models.CharField(max_length=100, unique=True, verbose_name='Название')
    country = models.CharField(max_length=100, blank=True, verbose_name='Страна')
    description = models.TextField(blank=True, verbose_name='Описание')

    class Meta:
        verbose_name = 'Бренд'
        verbose_name_plural = 'Бренды'
        ordering = ['name']

    def __str__(self):
        return self.name


class Goal(models.Model):
    class Color(models.TextChoices):
        RED = 'red', 'Красный'
        BLUE = 'blue', 'Синий'
        YELLOW = 'yellow', 'Жёлтый'
        GREEN = 'green', 'Зелёный'

    name = models.CharField(max_length=100, unique=True, verbose_name='Цель')
    color = models.CharField(max_length=10, choices=Color.choices, default=Color.RED, verbose_name='Цвет блина')

    class Meta:
        verbose_name = 'Цель'
        verbose_name_plural = 'Цели'
        ordering = ['name']

    def __str__(self):
        return self.name


class Product(models.Model):
    name = models.CharField(max_length=200, verbose_name='Название')
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name='products', verbose_name='Категория')
    brand = models.ForeignKey(Brand, on_delete=models.PROTECT, related_name='products', verbose_name='Бренд')
    goals = models.ManyToManyField(Goal, blank=True, related_name='products', verbose_name='Цели')
    description = models.TextField(verbose_name='Описание')
    composition = models.TextField(blank=True, verbose_name='Состав')
    certificate = models.FileField(upload_to='certificates/', blank=True, verbose_name='Сертификат')
    image = models.ImageField(upload_to='products/', blank=True, verbose_name='Фото')
    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))],
        verbose_name='Цена'
    )
    is_active = models.BooleanField(default=True, verbose_name='Показывать в каталоге')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='Добавлен')

    class Meta:
        verbose_name = 'Товар'
        verbose_name_plural = 'Товары'
        ordering = ['-created_at']

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse('product_detail', kwargs={'pk': self.pk})

    def total_stock(self):
        return sum(variant.stock for variant in self.variants.all())


class Variant(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='variants', verbose_name='Товар')
    name = models.CharField(max_length=100, verbose_name='Вкус / размер')
    stock = models.PositiveIntegerField(default=0, verbose_name='Остаток, шт.')

    class Meta:
        verbose_name = 'Вариант товара'
        verbose_name_plural = 'Варианты товаров'
        ordering = ['name']
        unique_together = ['product', 'name']

    def __str__(self):
        return f'{self.product.name} — {self.name}'


class PromoCode(models.Model):
    code = models.CharField(max_length=30, unique=True, verbose_name='Код')
    description = models.CharField(max_length=255, blank=True, verbose_name='Описание акции')
    discount_percent = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(90)],
        verbose_name='Скидка, %'
    )
    valid_until = models.DateField(verbose_name='Действует до')
    is_active = models.BooleanField(default=True, verbose_name='Активен')
    show_on_main = models.BooleanField(default=False, verbose_name='Акция недели на главной')

    class Meta:
        verbose_name = 'Промокод'
        verbose_name_plural = 'Промокоды'
        ordering = ['-valid_until']

    def __str__(self):
        return self.code


class DiscountCard(models.Model):
    user = models.OneToOneField(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='discount_card',
        limit_choices_to={'role': CustomUser.Role.CLIENT},
        verbose_name='Клиент'
    )
    number = models.CharField(max_length=20, unique=True, verbose_name='Номер карты')
    discount_percent = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(50)],
        verbose_name='Скидка, %'
    )
    is_active = models.BooleanField(default=True, verbose_name='Активна')

    class Meta:
        verbose_name = 'Дисконтная карта'
        verbose_name_plural = 'Дисконтные карты'
        ordering = ['number']

    def __str__(self):
        return f'Карта {self.number} ({self.discount_percent}%)'


class Order(models.Model):
    class Status(models.TextChoices):
        NEW = 'NEW', 'Новый'
        PROCESSING = 'PROCESSING', 'В обработке'
        DONE = 'DONE', 'Завершён'
        REJECTED = 'REJECTED', 'Отклонён'

    user = models.ForeignKey(CustomUser, on_delete=models.PROTECT, related_name='orders', verbose_name='Клиент')
    full_name = models.CharField(max_length=150, verbose_name='ФИО получателя')
    phone = models.CharField(max_length=20, verbose_name='Телефон')
    address = models.CharField(max_length=255, verbose_name='Адрес доставки')
    comment = models.TextField(blank=True, verbose_name='Комментарий')
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NEW, verbose_name='Статус')
    promo_code = models.ForeignKey(
        PromoCode,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='orders',
        verbose_name='Промокод'
    )
    discount_percent = models.PositiveSmallIntegerField(default=0, verbose_name='Скидка, %')
    total = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name='Сумма')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='Создан')

    class Meta:
        verbose_name = 'Заказ'
        verbose_name_plural = 'Заказы'
        ordering = ['-created_at']

    def __str__(self):
        return f'Заказ №{self.pk}'

    def subtotal(self):
        return sum(item.cost() for item in self.items.all())

    def discount_amount(self):
        return self.subtotal() - self.total


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items', verbose_name='Заказ')
    variant = models.ForeignKey(Variant, on_delete=models.SET_NULL, null=True, related_name='order_items', verbose_name='Вариант')
    product_name = models.CharField(max_length=300, verbose_name='Товар')
    price = models.DecimalField(max_digits=10, decimal_places=2, verbose_name='Цена')
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)], verbose_name='Количество')

    class Meta:
        verbose_name = 'Позиция заказа'
        verbose_name_plural = 'Позиции заказа'

    def __str__(self):
        return f'{self.product_name} x {self.quantity}'

    def cost(self):
        return self.price * self.quantity
