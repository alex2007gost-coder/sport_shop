from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import transaction
from django.db.models import Q, Count
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse_lazy, reverse
from django.utils import timezone
from django.views import View
from django.views.decorators.http import require_POST
from django.views.generic import ListView, DetailView, CreateView, TemplateView, RedirectView
from .cart import Cart
from .forms import CustomUserCreationForm, CatalogFilterForm, AddToCartForm, CartUpdateForm, PromoCodeApplyForm, CheckoutForm
from .search import search_queryset
from .models import Category, Brand, Goal, Product, Variant, PromoCode, Order, OrderItem

MAX_CART_QUANTITY = 99


def index_view(request):
    context = {
        'new_products': Product.objects.filter(is_active=True).select_related('brand')[:6],
        'weekly_offers': PromoCode.objects.filter(
            is_active=True,
            show_on_main=True,
            valid_until__gte=timezone.localdate()
        ),
        'goals': Goal.objects.annotate(products_count=Count('products', filter=Q(products__is_active=True))),
        'categories': Category.objects.all(),
        'brands': Brand.objects.annotate(products_count=Count('products', filter=Q(products__is_active=True))).filter(products_count__gt=0),
    }
    return render(request, 'shop/index.html', context)


def contacts_view(request):
    return render(request, 'shop/contacts.html')


class SignUpView(CreateView):
    form_class = CustomUserCreationForm
    success_url = reverse_lazy('login')
    template_name = 'registration/signup.html'

    def form_valid(self, form):
        messages.success(self.request, 'Регистрация прошла успешно! Теперь войдите на сайт.')
        return super().form_valid(form)


class RoleBasedRedirectView(LoginRequiredMixin, RedirectView):
    def get_redirect_url(self, *args, **kwargs):
        if self.request.user.is_manager:
            return reverse('panel_dashboard')
        return reverse('account')


class CatalogView(ListView):
    model = Product
    template_name = 'shop/catalog.html'
    context_object_name = 'products'
    paginate_by = 9

    def get_queryset(self):
        queryset = Product.objects.filter(is_active=True).select_related('brand', 'category')
        self.form = CatalogFilterForm(self.request.GET or None)
        self.fuzzy_search = False

        if self.form.is_valid():
            data = self.form.cleaned_data
            if data['q']:
                fields = ['name', 'description', 'brand.name', 'category.name']
                exact = search_queryset(queryset, data['q'], fields)
                if exact.exists():
                    queryset = exact
                else:
                    queryset = search_queryset(queryset, data['q'], fields, fuzzy=True)
                    self.fuzzy_search = True
            if data['category']:
                queryset = queryset.filter(category=data['category'])
            if data['goal']:
                queryset = queryset.filter(goals=data['goal'])
            if data['brand']:
                queryset = queryset.filter(brand=data['brand'])
            if data['price_min'] is not None:
                queryset = queryset.filter(price__gte=data['price_min'])
            if data['price_max'] is not None:
                queryset = queryset.filter(price__lte=data['price_max'])

            sort = data['sort']
            if sort == 'price_asc':
                queryset = queryset.order_by('price')
            elif sort == 'price_desc':
                queryset = queryset.order_by('-price')
            elif sort == 'name':
                queryset = queryset.order_by('name')

        return queryset.distinct()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form'] = self.form
        context['fuzzy_search'] = self.fuzzy_search
        params = self.request.GET.copy()
        params.pop('page', None)
        context['query_string'] = params.urlencode()
        return context


class ProductDetailView(DetailView):
    model = Product
    template_name = 'shop/product_detail.html'
    context_object_name = 'product'

    def get_queryset(self):
        return Product.objects.filter(is_active=True).select_related('brand', 'category').prefetch_related('goals', 'variants')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if 'form' not in context:
            context['form'] = AddToCartForm(product=self.object)
        context['variants'] = self.object.variants.all()
        return context

    def post(self, request, *args, **kwargs):
        self.object = self.get_object()
        form = AddToCartForm(request.POST, product=self.object)

        if form.is_valid():
            cart = Cart(request)
            variant = form.cleaned_data['variant']
            quantity = form.cleaned_data['quantity']
            in_cart = cart.get_quantity(variant)
            if in_cart + quantity > variant.stock:
                form.add_error('quantity', f'В наличии только {variant.stock} шт. с учётом корзины')
            elif in_cart + quantity > MAX_CART_QUANTITY:
                form.add_error('quantity', f'В одной позиции корзины может быть не больше {MAX_CART_QUANTITY} шт. '
                                           f'(сейчас в корзине {in_cart})')
            else:
                cart.add(variant, quantity)
                messages.success(request, f"Товар '{variant}' добавлен в корзину!")
                return redirect('product_detail', pk=self.object.pk)

        return self.render_to_response(self.get_context_data(form=form))


class CartView(View):
    template_name = 'shop/cart.html'

    def get(self, request):
        cart = Cart(request)
        items = []
        for item in cart:
            item['form'] = CartUpdateForm(initial={'quantity': item['quantity']})
            items.append(item)
        context = {
            'cart': cart,
            'items': items,
            'promo_form': PromoCodeApplyForm(),
            'promo_code': cart.get_promo_code(),
        }
        return render(request, self.template_name, context)


@require_POST
def cart_update(request, variant_id):
    variant = get_object_or_404(Variant, pk=variant_id, product__is_active=True)
    cart = Cart(request)
    if not cart.get_quantity(variant):
        messages.error(request, 'Этого товара нет в корзине.')
        return redirect('cart')
    form = CartUpdateForm(request.POST)
    if form.is_valid():
        quantity = form.cleaned_data['quantity']
        if quantity > variant.stock:
            messages.error(request, f"Для '{variant}' в наличии только {variant.stock} шт.")
        else:
            cart.set(variant, quantity)
            messages.success(request, 'Количество обновлено.')
    else:
        messages.error(request, 'Количество должно быть от 1 до 99.')
    return redirect('cart')


@require_POST
def cart_remove(request, variant_id):
    variant = get_object_or_404(Variant, pk=variant_id)
    Cart(request).remove(variant)
    messages.success(request, f"Товар '{variant}' удалён из корзины.")
    return redirect('cart')


@require_POST
def promo_apply(request):
    form = PromoCodeApplyForm(request.POST)
    if form.is_valid():
        Cart(request).set_promo_code(form.promo_code)
        messages.success(request, f"Промокод '{form.promo_code.code}' применён!")
    else:
        messages.error(request, form.errors['code'][0])
    return redirect('cart')


@require_POST
def promo_remove(request):
    Cart(request).remove_promo_code()
    messages.success(request, 'Промокод убран.')
    return redirect('cart')


class CheckoutView(LoginRequiredMixin, View):
    template_name = 'shop/checkout.html'

    def get_initial(self):
        user = self.request.user
        return {
            'full_name': f'{user.last_name} {user.first_name}'.strip(),
            'phone': user.phone,
        }

    def get(self, request):
        cart = Cart(request)
        if len(cart) == 0:
            messages.error(request, 'Корзина пуста.')
            return redirect('catalog')
        form = CheckoutForm(initial=self.get_initial())
        return render(request, self.template_name, {'form': form, 'cart': cart})

    def post(self, request):
        cart = Cart(request)
        if len(cart) == 0:
            messages.error(request, 'Корзина пуста.')
            return redirect('catalog')

        form = CheckoutForm(request.POST)
        if not form.is_valid():
            return render(request, self.template_name, {'form': form, 'cart': cart})

        items = list(cart)
        if not items:
            messages.error(request, 'Товары в корзине больше недоступны.')
            return redirect('cart')

        with transaction.atomic():
            for item in items:
                variant = Variant.objects.select_for_update().filter(
                    pk=item['variant'].pk, product__is_active=True
                ).first()
                if variant is None:
                    messages.error(request, f"Товар '{item['variant']}' больше недоступен. Удалите его из корзины.")
                    return redirect('cart')
                if item['quantity'] > variant.stock:
                    messages.error(request, f"Для '{variant}' в наличии только {variant.stock} шт. Измените количество.")
                    return redirect('cart')
                item['variant'] = variant

            order = form.save(commit=False)
            order.user = request.user
            order.promo_code = cart.get_promo_code()
            order.discount_percent = cart.get_discount_percent()
            order.total = cart.total()
            order.save()

            for item in items:
                OrderItem.objects.create(
                    order=order,
                    variant=item['variant'],
                    product_name=str(item['variant']),
                    price=item['price'],
                    quantity=item['quantity'],
                )
                variant = item['variant']
                variant.stock -= item['quantity']
                variant.save()

        cart.clear()
        messages.success(request, f'Заказ №{order.pk} оформлен! Менеджер свяжется с вами.')
        return redirect('order_detail', pk=order.pk)


class AccountView(LoginRequiredMixin, TemplateView):
    template_name = 'shop/account.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        orders = user.orders.all()
        context['orders'] = orders
        context['done_total'] = sum(order.total for order in orders if order.status == Order.Status.DONE)
        context['discount_card'] = getattr(user, 'discount_card', None)
        return context


class LogoutConfirmView(LoginRequiredMixin, TemplateView):
    template_name = 'shop/logout_confirm.html'


class OrderDetailView(LoginRequiredMixin, DetailView):
    model = Order
    template_name = 'shop/order_detail.html'
    context_object_name = 'order'

    def get_queryset(self):
        return Order.objects.filter(user=self.request.user).prefetch_related('items')
