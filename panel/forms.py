import re
from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.core.validators import FileExtensionValidator
from django.utils import timezone
from shop.forms import validate_phone
from shop.models import Category, Brand, Goal, Product, Variant, PromoCode, DiscountCard, Order
from users.models import CustomUser


def validate_unique_email(email, instance=None):
    if not email:
        return email
    users = CustomUser.objects.filter(email__iexact=email)
    if instance is not None and instance.pk:
        users = users.exclude(pk=instance.pk)
    if users.exists():
        raise forms.ValidationError('Пользователь с таким email уже зарегистрирован')
    return email


class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ['name', 'description', 'image']


class BrandForm(forms.ModelForm):
    class Meta:
        model = Brand
        fields = ['name', 'country', 'description']


class GoalForm(forms.ModelForm):
    class Meta:
        model = Goal
        fields = ['name', 'color']


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = ['name', 'category', 'brand', 'goals', 'price', 'description', 'composition', 'image', 'certificate', 'is_active']
        widgets = {
            'goals': forms.CheckboxSelectMultiple,
            'description': forms.Textarea(attrs={'rows': 4}),
            'composition': forms.Textarea(attrs={'rows': 3}),
        }

    def clean_certificate(self):
        certificate = self.cleaned_data.get('certificate')
        if certificate:
            FileExtensionValidator(['pdf', 'jpg', 'jpeg', 'png'])(certificate)
        return certificate


class VariantForm(forms.ModelForm):
    class Meta:
        model = Variant
        fields = ['name', 'stock']

    def __init__(self, *args, product=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.product = product or self.instance.product

    def clean_name(self):
        name = self.cleaned_data['name'].strip()
        variants = Variant.objects.filter(product=self.product).exclude(pk=self.instance.pk)
        if any(variant.name.lower() == name.lower() for variant in variants):
            raise forms.ValidationError('У этого товара уже есть такой вариант')
        return name


class PromoCodeForm(forms.ModelForm):
    class Meta:
        model = PromoCode
        fields = ['code', 'description', 'discount_percent', 'valid_until', 'is_active', 'show_on_main']
        widgets = {
            'valid_until': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
        }

    def clean_code(self):
        code = self.cleaned_data['code'].strip().upper()
        if not re.fullmatch(r'[A-Z0-9]{3,30}', code):
            raise forms.ValidationError('Код — от 3 до 30 латинских букв и цифр')
        return code

    def clean_valid_until(self):
        valid_until = self.cleaned_data['valid_until']
        # Проверяем только новую дату: у истёкшего промокода можно править остальные поля
        if valid_until < timezone.localdate() and 'valid_until' in self.changed_data:
            raise forms.ValidationError('Дата окончания не может быть в прошлом')
        return valid_until


class DiscountCardForm(forms.ModelForm):
    class Meta:
        model = DiscountCard
        fields = ['user', 'number', 'discount_percent', 'is_active']

    def clean_number(self):
        number = self.cleaned_data['number'].strip()
        if not re.fullmatch(r'\d{6,20}', number):
            raise forms.ValidationError('Номер карты — от 6 до 20 цифр')
        return number


class OrderStatusForm(forms.ModelForm):
    class Meta:
        model = Order
        fields = ['status']


class UserUpdateForm(forms.ModelForm):
    class Meta:
        model = CustomUser
        fields = ['first_name', 'last_name', 'email', 'phone', 'role', 'is_active']

    def clean_email(self):
        return validate_unique_email(self.cleaned_data['email'], self.instance)

    def clean_phone(self):
        phone = self.cleaned_data['phone']
        if phone:
            validate_phone(phone)
        return phone


class PanelUserCreationForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = CustomUser
        fields = ('username', 'first_name', 'last_name', 'email', 'phone', 'role')

    def clean_email(self):
        return validate_unique_email(self.cleaned_data['email'])

    def clean_phone(self):
        phone = self.cleaned_data['phone']
        if phone:
            validate_phone(phone)
        return phone
