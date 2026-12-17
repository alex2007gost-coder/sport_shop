from django.contrib import messages
from django.db import transaction
from django.db.models import Sum, Count, F
from django.db.models.deletion import ProtectedError
from django.shortcuts import redirect, get_object_or_404
from django.urls import reverse_lazy, reverse
from django.utils import timezone
from django.utils.functional import cached_property
from django.views.generic import ListView, DetailView, CreateView, UpdateView, DeleteView, TemplateView
from shop.search import search_queryset
from shop.models import Category, Brand, Goal, Product, Variant, PromoCode, DiscountCard, Order
from users.models import CustomUser
from .forms import (
    CategoryForm, BrandForm, GoalForm, ProductForm, VariantForm, PromoCodeForm,
    DiscountCardForm, OrderStatusForm, UserUpdateForm, PanelUserCreationForm
)
from .mixins import ManagerRequiredMixin, AdminRequiredMixin


class DashboardView(ManagerRequiredMixin, TemplateView):
    template_name = 'panel/dashboard.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        today = timezone.localdate()
        status_counts = dict(Order.objects.values_list('status').annotate(count=Count('pk')))

        context['status_stats'] = [
            {'value': value, 'label': label, 'count': status_counts.get(value, 0)}
            for value, label in Order.Status.choices
        ]
        context['orders_total'] = Order.objects.count()
        context['orders_today'] = Order.objects.filter(created_at__date=today).count()
        context['revenue'] = Order.objects.filter(status=Order.Status.DONE).aggregate(total=Sum('total'))['total'] or 0
        context['revenue_month'] = Order.objects.filter(
            status=Order.Status.DONE,
            created_at__year=today.year,
            created_at__month=today.month
        ).aggregate(total=Sum('total'))['total'] or 0
        context['products_count'] = Product.objects.count()
        context['clients_count'] = CustomUser.objects.filter(role=CustomUser.Role.CLIENT).count()
        context['last_orders'] = Order.objects.select_related('user')[:5]
        context['low_stock'] = Variant.objects.filter(stock__lt=5).select_related('product').order_by('stock')[:10]
        return context


class OrderListView(ManagerRequiredMixin, ListView):
    model = Order
    template_name = 'panel/order_list.html'
    context_object_name = 'orders'
    paginate_by = 20

    def get_queryset(self):
        queryset = Order.objects.select_related('user')
        status = self.request.GET.get('status')
        q = self.request.GET.get('q', '').strip()
        if status in Order.Status.values:
            queryset = queryset.filter(status=status)
        if q:
            queryset = search_queryset(queryset, q, ['pk', 'full_name', 'phone', 'user.username'])
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['statuses'] = Order.Status.choices
        context['current_status'] = self.request.GET.get('status', '')
        context['q'] = self.request.GET.get('q', '')
        params = self.request.GET.copy()
        params.pop('page', None)
        context['query_string'] = params.urlencode()
        return context


class OrderDetailView(ManagerRequiredMixin, UpdateView):
    model = Order
    form_class = OrderStatusForm
    template_name = 'panel/order_detail.html'
    context_object_name = 'order'

    def get_success_url(self):
        return reverse('panel_order_detail', kwargs={'pk': self.object.pk})

    def form_valid(self, form):
        rejected = Order.Status.REJECTED
        new_status = form.cleaned_data['status']
        with transaction.atomic():
            old_status = Order.objects.select_for_update().get(pk=self.object.pk).status
            items = [item for item in self.object.items.all() if item.variant_id]

            if old_status != rejected and new_status == rejected:
                # Отклонённый заказ возвращает товар на склад
                for item in items:
                    Variant.objects.filter(pk=item.variant_id).update(stock=F('stock') + item.quantity)

            elif old_status == rejected and new_status != rejected:
                # Возобновлённый заказ снова списывает товар, если его хватает
                variants = Variant.objects.select_for_update().in_bulk([item.variant_id for item in items])
                for item in items:
                    variant = variants[item.variant_id]
                    if item.quantity > variant.stock:
                        form.add_error('status', f"Нельзя возобновить заказ: '{variant}' в наличии только {variant.stock} шт.")
                        return self.form_invalid(form)
                for item in items:
                    Variant.objects.filter(pk=item.variant_id).update(stock=F('stock') - item.quantity)

            response = super().form_valid(form)
        messages.success(self.request, f"Статус заказа №{self.object.pk} изменён на '{self.object.get_status_display()}'.")
        return response


class ProductListView(ManagerRequiredMixin, ListView):
    model = Product
    template_name = 'panel/product_list.html'
    context_object_name = 'products'
    paginate_by = 20

    def get_queryset(self):
        queryset = Product.objects.select_related('category', 'brand').prefetch_related('variants')
        q = self.request.GET.get('q', '').strip()
        category = self.request.GET.get('category')
        brand = self.request.GET.get('brand')
        if q:
            queryset = search_queryset(queryset, q, ['name', 'brand.name'])
        if category and category.isdigit():
            queryset = queryset.filter(category_id=category)
        if brand and brand.isdigit():
            queryset = queryset.filter(brand_id=brand)
        return queryset.order_by('name')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['categories'] = Category.objects.all()
        context['brands'] = Brand.objects.all()
        context['q'] = self.request.GET.get('q', '')
        context['current_category'] = self.request.GET.get('category', '')
        context['current_brand'] = self.request.GET.get('brand', '')
        params = self.request.GET.copy()
        params.pop('page', None)
        context['query_string'] = params.urlencode()
        return context


class ProductDetailView(ManagerRequiredMixin, DetailView):
    model = Product
    template_name = 'panel/product_detail.html'
    context_object_name = 'product'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['variants'] = self.object.variants.all()
        return context


class ProductCreateView(ManagerRequiredMixin, CreateView):
    model = Product
    form_class = ProductForm
    template_name = 'panel/form.html'
    extra_context = {'title': 'Добавить товар'}

    def get_success_url(self):
        return reverse('panel_product_detail', kwargs={'pk': self.object.pk})

    def form_valid(self, form):
        messages.success(self.request, f"Товар '{form.instance.name}' добавлен! Теперь добавьте вкусы или размеры.")
        return super().form_valid(form)


class ProductUpdateView(ManagerRequiredMixin, UpdateView):
    model = Product
    form_class = ProductForm
    template_name = 'panel/form.html'
    extra_context = {'title': 'Редактирование товара'}

    def get_success_url(self):
        return reverse('panel_product_detail', kwargs={'pk': self.object.pk})

    def form_valid(self, form):
        messages.success(self.request, f"Товар '{form.instance.name}' обновлён!")
        return super().form_valid(form)


class ProductDeleteView(ManagerRequiredMixin, DeleteView):
    model = Product
    template_name = 'panel/confirm_delete.html'
    success_url = reverse_lazy('panel_products')
    extra_context = {'title': 'Удаление товара'}

    def form_valid(self, form):
        messages.success(self.request, f"Товар '{self.object.name}' удалён!")
        return super().form_valid(form)


class VariantCreateView(ManagerRequiredMixin, CreateView):
    model = Variant
    form_class = VariantForm
    template_name = 'panel/form.html'

    @cached_property
    def product(self):
        # Загружается только после проверки прав, чтобы гость не узнавал, какие товары существуют
        return get_object_or_404(Product, pk=self.kwargs['product_id'])

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['product'] = self.product
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = f'Новый вкус / размер: {self.product.name}'
        return context

    def get_success_url(self):
        return reverse('panel_product_detail', kwargs={'pk': self.product.pk})

    def form_valid(self, form):
        form.instance.product = self.product
        messages.success(self.request, f"Вариант '{form.instance.name}' добавлен!")
        return super().form_valid(form)


class VariantUpdateView(ManagerRequiredMixin, UpdateView):
    model = Variant
    form_class = VariantForm
    template_name = 'panel/form.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = f'Редактирование варианта: {self.object}'
        return context

    def get_success_url(self):
        return reverse('panel_product_detail', kwargs={'pk': self.object.product.pk})

    def form_valid(self, form):
        messages.success(self.request, f"Вариант '{form.instance.name}' обновлён!")
        return super().form_valid(form)


class VariantDeleteView(ManagerRequiredMixin, DeleteView):
    model = Variant
    template_name = 'panel/confirm_delete.html'
    extra_context = {'title': 'Удаление варианта'}

    def get_success_url(self):
        return reverse('panel_product_detail', kwargs={'pk': self.object.product.pk})

    def form_valid(self, form):
        messages.success(self.request, f"Вариант '{self.object.name}' удалён!")
        return super().form_valid(form)


class ProtectedDeleteView(ManagerRequiredMixin, DeleteView):
    template_name = 'panel/confirm_delete.html'

    def form_valid(self, form):
        try:
            response = super().form_valid(form)
        except ProtectedError:
            messages.error(self.request, f"Нельзя удалить '{self.object}': к нему привязаны товары.")
            return redirect(self.success_url)
        messages.success(self.request, f"'{self.object}' удалено!")
        return response


class CategoryListView(ManagerRequiredMixin, ListView):
    template_name = 'panel/category_list.html'
    context_object_name = 'categories'

    def get_queryset(self):
        return Category.objects.annotate(products_count=Count('products'))


class CategoryCreateView(ManagerRequiredMixin, CreateView):
    model = Category
    form_class = CategoryForm
    template_name = 'panel/form.html'
    success_url = reverse_lazy('panel_categories')
    extra_context = {'title': 'Добавить категорию'}

    def form_valid(self, form):
        messages.success(self.request, f"Категория '{form.instance.name}' добавлена!")
        return super().form_valid(form)


class CategoryUpdateView(ManagerRequiredMixin, UpdateView):
    model = Category
    form_class = CategoryForm
    template_name = 'panel/form.html'
    success_url = reverse_lazy('panel_categories')
    extra_context = {'title': 'Редактирование категории'}

    def form_valid(self, form):
        messages.success(self.request, f"Категория '{form.instance.name}' обновлена!")
        return super().form_valid(form)


class CategoryDeleteView(ProtectedDeleteView):
    model = Category
    success_url = reverse_lazy('panel_categories')
    extra_context = {'title': 'Удаление категории'}


class BrandListView(ManagerRequiredMixin, ListView):
    template_name = 'panel/brand_list.html'
    context_object_name = 'brands'

    def get_queryset(self):
        return Brand.objects.annotate(products_count=Count('products'))


class BrandCreateView(ManagerRequiredMixin, CreateView):
    model = Brand
    form_class = BrandForm
    template_name = 'panel/form.html'
    success_url = reverse_lazy('panel_brands')
    extra_context = {'title': 'Добавить бренд'}

    def form_valid(self, form):
        messages.success(self.request, f"Бренд '{form.instance.name}' добавлен!")
        return super().form_valid(form)


class BrandUpdateView(ManagerRequiredMixin, UpdateView):
    model = Brand
    form_class = BrandForm
    template_name = 'panel/form.html'
    success_url = reverse_lazy('panel_brands')
    extra_context = {'title': 'Редактирование бренда'}

    def form_valid(self, form):
        messages.success(self.request, f"Бренд '{form.instance.name}' обновлён!")
        return super().form_valid(form)


class BrandDeleteView(ProtectedDeleteView):
    model = Brand
    success_url = reverse_lazy('panel_brands')
    extra_context = {'title': 'Удаление бренда'}


class GoalListView(ManagerRequiredMixin, ListView):
    template_name = 'panel/goal_list.html'
    context_object_name = 'goals'

    def get_queryset(self):
        return Goal.objects.annotate(products_count=Count('products'))


class GoalCreateView(ManagerRequiredMixin, CreateView):
    model = Goal
    form_class = GoalForm
    template_name = 'panel/form.html'
    success_url = reverse_lazy('panel_goals')
    extra_context = {'title': 'Добавить цель'}

    def form_valid(self, form):
        messages.success(self.request, f"Цель '{form.instance.name}' добавлена!")
        return super().form_valid(form)


class GoalUpdateView(ManagerRequiredMixin, UpdateView):
    model = Goal
    form_class = GoalForm
    template_name = 'panel/form.html'
    success_url = reverse_lazy('panel_goals')
    extra_context = {'title': 'Редактирование цели'}

    def form_valid(self, form):
        messages.success(self.request, f"Цель '{form.instance.name}' обновлена!")
        return super().form_valid(form)


class GoalDeleteView(ProtectedDeleteView):
    model = Goal
    success_url = reverse_lazy('panel_goals')
    extra_context = {'title': 'Удаление цели'}


class PromoCodeListView(ManagerRequiredMixin, ListView):
    template_name = 'panel/promocode_list.html'
    context_object_name = 'promo_codes'

    def get_queryset(self):
        return PromoCode.objects.annotate(orders_count=Count('orders'))

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['today'] = timezone.localdate()
        return context


class PromoCodeCreateView(ManagerRequiredMixin, CreateView):
    model = PromoCode
    form_class = PromoCodeForm
    template_name = 'panel/form.html'
    success_url = reverse_lazy('panel_promocodes')
    extra_context = {'title': 'Добавить промокод'}

    def form_valid(self, form):
        messages.success(self.request, f"Промокод '{form.instance.code}' добавлен!")
        return super().form_valid(form)


class PromoCodeUpdateView(ManagerRequiredMixin, UpdateView):
    model = PromoCode
    form_class = PromoCodeForm
    template_name = 'panel/form.html'
    success_url = reverse_lazy('panel_promocodes')
    extra_context = {'title': 'Редактирование промокода'}

    def form_valid(self, form):
        messages.success(self.request, f"Промокод '{form.instance.code}' обновлён!")
        return super().form_valid(form)


class PromoCodeDeleteView(ManagerRequiredMixin, DeleteView):
    model = PromoCode
    template_name = 'panel/confirm_delete.html'
    success_url = reverse_lazy('panel_promocodes')
    extra_context = {'title': 'Удаление промокода'}

    def form_valid(self, form):
        messages.success(self.request, f"Промокод '{self.object.code}' удалён!")
        return super().form_valid(form)


class DiscountCardListView(ManagerRequiredMixin, ListView):
    template_name = 'panel/discountcard_list.html'
    context_object_name = 'cards'

    def get_queryset(self):
        queryset = DiscountCard.objects.select_related('user')
        q = self.request.GET.get('q', '').strip()
        if q:
            queryset = search_queryset(queryset, q, ['number', 'user.username', 'user.last_name', 'user.first_name'])
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['q'] = self.request.GET.get('q', '')
        return context


class DiscountCardCreateView(ManagerRequiredMixin, CreateView):
    model = DiscountCard
    form_class = DiscountCardForm
    template_name = 'panel/form.html'
    success_url = reverse_lazy('panel_cards')
    extra_context = {'title': 'Выдать дисконтную карту'}

    def form_valid(self, form):
        messages.success(self.request, f"Карта {form.instance.number} выдана клиенту {form.instance.user}!")
        return super().form_valid(form)


class DiscountCardUpdateView(ManagerRequiredMixin, UpdateView):
    model = DiscountCard
    form_class = DiscountCardForm
    template_name = 'panel/form.html'
    success_url = reverse_lazy('panel_cards')
    extra_context = {'title': 'Редактирование дисконтной карты'}

    def form_valid(self, form):
        messages.success(self.request, f"Карта {form.instance.number} обновлена!")
        return super().form_valid(form)


class DiscountCardDeleteView(ManagerRequiredMixin, DeleteView):
    model = DiscountCard
    template_name = 'panel/confirm_delete.html'
    success_url = reverse_lazy('panel_cards')
    extra_context = {'title': 'Удаление дисконтной карты'}

    def form_valid(self, form):
        messages.success(self.request, f"Карта {self.object.number} удалена!")
        return super().form_valid(form)


class UserListView(AdminRequiredMixin, ListView):
    template_name = 'panel/user_list.html'
    context_object_name = 'users_list'
    paginate_by = 20

    def get_queryset(self):
        queryset = CustomUser.objects.annotate(orders_count=Count('orders')).order_by('username')
        q = self.request.GET.get('q', '').strip()
        role = self.request.GET.get('role')
        if q:
            queryset = search_queryset(queryset, q, ['username', 'last_name', 'first_name', 'email', 'phone'])
        if role in CustomUser.Role.values:
            queryset = queryset.filter(role=role)
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['roles'] = CustomUser.Role.choices
        context['current_role'] = self.request.GET.get('role', '')
        context['q'] = self.request.GET.get('q', '')
        params = self.request.GET.copy()
        params.pop('page', None)
        context['query_string'] = params.urlencode()
        return context


class UserCreateView(AdminRequiredMixin, CreateView):
    model = CustomUser
    form_class = PanelUserCreationForm
    template_name = 'panel/form.html'
    success_url = reverse_lazy('panel_users')
    extra_context = {'title': 'Добавить пользователя'}

    def form_valid(self, form):
        messages.success(self.request, f"Пользователь '{form.instance.username}' добавлен!")
        return super().form_valid(form)


class UserUpdateView(AdminRequiredMixin, UpdateView):
    model = CustomUser
    form_class = UserUpdateForm
    template_name = 'panel/form.html'
    success_url = reverse_lazy('panel_users')
    extra_context = {'title': 'Редактирование пользователя'}

    def form_valid(self, form):
        if form.instance.pk == self.request.user.pk:
            if not form.cleaned_data['is_active']:
                form.add_error('is_active', 'Нельзя заблокировать самого себя')
                return self.form_invalid(form)
            if not form.instance.is_shop_admin:
                form.add_error('role', 'Нельзя снять с себя роль администратора')
                return self.form_invalid(form)
        messages.success(self.request, f"Пользователь '{form.instance.username}' обновлён!")
        return super().form_valid(form)
