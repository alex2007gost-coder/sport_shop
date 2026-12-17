import re
from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.utils import timezone
from users.models import CustomUser
from .models import Category, Brand, Goal, Variant, PromoCode, Order


def validate_phone(value):
    digits = re.sub(r'\D', '', value)
    if not re.fullmatch(r'\+?[\d\s\-()]+', value) or not 10 <= len(digits) <= 12:
        raise forms.ValidationError('Введите телефон в формате +7 900 000-00-00')
    return value


class CustomUserCreationForm(UserCreationForm):
    first_name = forms.CharField(max_length=150, label='Имя')
    last_name = forms.CharField(max_length=150, label='Фамилия')
    email = forms.EmailField(label='Email')
    phone = forms.CharField(max_length=20, label='Телефон')

    class Meta(UserCreationForm.Meta):
        model = CustomUser
        fields = ('username', 'first_name', 'last_name', 'email', 'phone')

    def clean_phone(self):
        return validate_phone(self.cleaned_data['phone'])

    def clean_email(self):
        email = self.cleaned_data['email']
        if CustomUser.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('Пользователь с таким email уже зарегистрирован')
        return email


class CatalogFilterForm(forms.Form):
    SORT_CHOICES = [
        ('new', 'Сначала новые'),
        ('price_asc', 'Сначала дешевле'),
        ('price_desc', 'Сначала дороже'),
        ('name', 'По названию'),
    ]

    q = forms.CharField(required=False, label='Поиск')
    category = forms.ModelChoiceField(queryset=Category.objects.all(), required=False, label='Категория', empty_label='Все категории')
    goal = forms.ModelChoiceField(queryset=Goal.objects.all(), required=False, label='Цель', empty_label='Любая цель')
    brand = forms.ModelChoiceField(queryset=Brand.objects.all(), required=False, label='Бренд', empty_label='Все бренды')
    price_min = forms.DecimalField(required=False, min_value=0, label='Цена от')
    price_max = forms.DecimalField(required=False, min_value=0, label='Цена до')
    sort = forms.ChoiceField(choices=SORT_CHOICES, required=False, label='Сортировка')

    def clean(self):
        cleaned_data = super().clean()
        price_min = cleaned_data.get('price_min')
        price_max = cleaned_data.get('price_max')
        if price_min is not None and price_max is not None and price_min > price_max:
            raise forms.ValidationError('Минимальная цена не может быть больше максимальной')
        return cleaned_data


class VariantRadioSelect(forms.RadioSelect):
    template_name = 'shop/widgets/variant_select.html'
    option_template_name = 'shop/widgets/variant_option.html'

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(name, value, label, selected, index, subindex, attrs)
        variant = getattr(value, 'instance', None)
        option['variant'] = variant
        if variant:
            option['attrs']['data-stock'] = variant.stock
        if variant and variant.stock == 0:
            option['attrs']['disabled'] = True
        return option


class AddToCartForm(forms.Form):
    variant = forms.ModelChoiceField(
        queryset=Variant.objects.none(),
        label='Вкус / размер',
        empty_label=None,
        widget=VariantRadioSelect,
        error_messages={'required': 'Выберите вкус или размер'}
    )
    quantity = forms.IntegerField(
        min_value=1,
        max_value=99,
        initial=1,
        label='Количество',
        widget=forms.NumberInput(attrs={'class': 'qty-input'})
    )

    def __init__(self, *args, product=None, **kwargs):
        super().__init__(*args, **kwargs)
        if product:
            self.fields['variant'].queryset = product.variants.all()
            first = product.variants.filter(stock__gt=0).first()
            if first:
                self.fields['variant'].initial = first.pk
        self.fields['variant'].label_from_instance = lambda variant: variant.name

    def clean_variant(self):
        variant = self.cleaned_data['variant']
        if variant.stock == 0:
            raise forms.ValidationError('Этого варианта сейчас нет в наличии')
        return variant


class CartUpdateForm(forms.Form):
    quantity = forms.IntegerField(
        min_value=1,
        max_value=99,
        label='Количество',
        widget=forms.NumberInput(attrs={'class': 'qty-input'})
    )


class PromoCodeApplyForm(forms.Form):
    code = forms.CharField(max_length=30, label='Промокод')

    def clean_code(self):
        code = self.cleaned_data['code'].strip()
        promo_code = PromoCode.objects.filter(
            code__iexact=code,
            is_active=True,
            valid_until__gte=timezone.localdate()
        ).first()
        if not promo_code:
            raise forms.ValidationError('Промокод не найден или больше не действует')
        self.promo_code = promo_code
        return code


class CheckoutForm(forms.ModelForm):
    class Meta:
        model = Order
        fields = ['full_name', 'phone', 'address', 'comment']
        widgets = {
            'comment': forms.Textarea(attrs={'rows': 3}),
        }

    def clean_phone(self):
        return validate_phone(self.cleaned_data['phone'])

    def clean_full_name(self):
        full_name = self.cleaned_data['full_name'].strip()
        if len(full_name.split()) < 2:
            raise forms.ValidationError('Укажите фамилию и имя')
        return full_name
