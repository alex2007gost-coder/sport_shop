from datetime import timedelta
from decimal import Decimal

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from users.models import CustomUser
from .forms import validate_phone, CatalogFilterForm, CustomUserCreationForm
from .models import Category, Brand, Goal, Product, Variant, PromoCode, DiscountCard, Order, OrderItem
from .search import search_queryset, get_variants, is_similar
from django import forms


class BaseShopTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.category = Category.objects.create(name='Протеин')
        cls.category2 = Category.objects.create(name='Витамины')
        cls.brand = Brand.objects.create(name='Optimum', country='США')
        cls.brand2 = Brand.objects.create(name='Geneticlab', country='Россия')
        cls.goal = Goal.objects.create(name='Набор массы', color='red')
        cls.goal2 = Goal.objects.create(name='Похудение', color='blue')

        cls.product = Product.objects.create(
            name='Whey Gold', category=cls.category, brand=cls.brand,
            description='Сывороточный протеин', price=Decimal('1000.00'),
        )
        cls.product.goals.add(cls.goal)
        cls.variant = Variant.objects.create(product=cls.product, name='Шоколад', stock=10)
        cls.variant_empty = Variant.objects.create(product=cls.product, name='Ваниль', stock=0)

        cls.product2 = Product.objects.create(
            name='Омега 3', category=cls.category2, brand=cls.brand2,
            description='Рыбий жир', price=Decimal('500.00'),
        )
        cls.product2.goals.add(cls.goal2)
        cls.variant2 = Variant.objects.create(product=cls.product2, name='90 капсул', stock=3)

        cls.hidden = Product.objects.create(
            name='Скрытый товар', category=cls.category, brand=cls.brand,
            description='не показывать', price=Decimal('100.00'), is_active=False,
        )
        cls.hidden_variant = Variant.objects.create(product=cls.hidden, name='X', stock=5)

        cls.client_user = CustomUser.objects.create_user(
            'client', 'client@test.ru', 'Pass12345!x', first_name='Иван', last_name='Петров', phone='+79000000000')
        cls.other_user = CustomUser.objects.create_user('other', 'other@test.ru', 'Pass12345!x')
        cls.manager = CustomUser.objects.create_user('manager', 'm@test.ru', 'Pass12345!x', role=CustomUser.Role.MANAGER)

        today = timezone.localdate()
        cls.promo = PromoCode.objects.create(code='SALE10', discount_percent=10, valid_until=today + timedelta(days=5),
                                             show_on_main=True, description='Акция')
        cls.promo_expired = PromoCode.objects.create(code='OLD', discount_percent=20, valid_until=today - timedelta(days=1))
        cls.promo_inactive = PromoCode.objects.create(code='OFF', discount_percent=20, valid_until=today + timedelta(days=5),
                                                      is_active=False)

    def add_to_cart(self, variant, qty=1, product=None):
        product = product or variant.product
        return self.client.post(reverse('product_detail', args=[product.pk]), {'variant': variant.pk, 'quantity': qty})

    def checkout_data(self, **kw):
        data = {'full_name': 'Петров Иван', 'phone': '+7 900 000-00-00', 'address': 'Чита, ул. Ленина 1', 'comment': ''}
        data.update(kw)
        return data


# ---------- Public pages ----------

class PublicPagesTests(BaseShopTestCase):
    def test_public_pages_ok(self):
        for name in ['index', 'contacts', 'catalog', 'cart', 'signup', 'login']:
            with self.subTest(page=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 200)

    def test_index_shows_only_active_products_and_weekly_offer(self):
        r = self.client.get(reverse('index'))
        self.assertContains(r, 'Whey Gold')
        self.assertNotContains(r, 'Скрытый товар')
        self.assertIn(self.promo, r.context['weekly_offers'])
        self.assertNotIn(self.promo_expired, r.context['weekly_offers'])

    def test_product_detail(self):
        r = self.client.get(reverse('product_detail', args=[self.product.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Шоколад')

    def test_hidden_product_404(self):
        self.assertEqual(self.client.get(reverse('product_detail', args=[self.hidden.pk])).status_code, 404)

    def test_nonexistent_product_404(self):
        self.assertEqual(self.client.get(reverse('product_detail', args=[99999])).status_code, 404)

    def test_nonexistent_url_404(self):
        self.assertEqual(self.client.get('/no-such-page/').status_code, 404)

    def test_out_of_stock_product_message(self):
        p = Product.objects.create(name='Пустой', category=self.category, brand=self.brand, description='d', price=1)
        Variant.objects.create(product=p, name='a', stock=0)
        r = self.client.get(reverse('product_detail', args=[p.pk]))
        self.assertContains(r, 'нет в наличии')

    def test_product_without_variants(self):
        p = Product.objects.create(name='Без вариантов', category=self.category, brand=self.brand, description='d', price=1)
        self.assertEqual(self.client.get(reverse('product_detail', args=[p.pk])).status_code, 200)

    def test_xss_in_product_name_escaped(self):
        p = Product.objects.create(name='<script>alert(1)</script>', category=self.category, brand=self.brand,
                                   description='<img src=x onerror=alert(1)>', price=1)
        Variant.objects.create(product=p, name='<b>v</b>', stock=1)
        for url in [reverse('product_detail', args=[p.pk]), reverse('catalog'), reverse('index')]:
            with self.subTest(url=url):
                r = self.client.get(url)
                self.assertNotContains(r, '<script>alert(1)</script>')
                self.assertNotContains(r, '<img src=x onerror')


# ---------- Catalog ----------

class CatalogTests(BaseShopTestCase):
    def names(self, params):
        r = self.client.get(reverse('catalog'), params)
        self.assertEqual(r.status_code, 200)
        return [p.name for p in r.context['products']]

    def test_hidden_not_in_catalog(self):
        self.assertNotIn('Скрытый товар', self.names({}))

    def test_filter_category_brand_goal(self):
        self.assertEqual(self.names({'category': self.category2.pk}), ['Омега 3'])
        self.assertEqual(self.names({'brand': self.brand.pk}), ['Whey Gold'])
        self.assertEqual(self.names({'goal': self.goal2.pk}), ['Омега 3'])

    def test_price_filter_and_sort(self):
        self.assertEqual(self.names({'price_min': 600}), ['Whey Gold'])
        self.assertEqual(self.names({'price_max': 600}), ['Омега 3'])
        self.assertEqual(self.names({'sort': 'price_asc'}), ['Омега 3', 'Whey Gold'])
        self.assertEqual(self.names({'sort': 'price_desc'}), ['Whey Gold', 'Омега 3'])
        self.assertEqual(self.names({'sort': 'name'}), ['Whey Gold', 'Омега 3'])

    def test_invalid_params_do_not_crash(self):
        for params in [{'category': 'abc'}, {'price_min': 'x'}, {'price_min': -5}, {'sort': 'evil'},
                       {'price_min': 900, 'price_max': 100}, {'page': 999}, {'page': 'abc'}, {'q': "' OR 1=1 --"},
                       {'q': 'a' * 5000}, {'brand': 99999}]:
            with self.subTest(params=params):
                self.assertIn(self.client.get(reverse('catalog'), params).status_code, (200, 404))

    def test_invalid_page_returns_404(self):
        self.assertEqual(self.client.get(reverse('catalog'), {'page': 999}).status_code, 404)

    def test_min_greater_than_max_shows_error(self):
        r = self.client.get(reverse('catalog'), {'price_min': 900, 'price_max': 100})
        self.assertContains(r, 'Минимальная цена не может быть больше максимальной')

    def test_search_exact(self):
        self.assertEqual(self.names({'q': 'whey'}), ['Whey Gold'])
        self.assertEqual(self.names({'q': 'рыбий'}), ['Омега 3'])
        self.assertEqual(self.names({'q': 'geneticlab'}), ['Омега 3'])

    def test_search_wrong_layout(self):
        # "црун" = "whey" typed in Russian layout
        r = self.client.get(reverse('catalog'), {'q': 'црун'})
        self.assertTrue(r.context['fuzzy_search'])
        self.assertIn('Whey Gold', [p.name for p in r.context['products']])

    def test_search_typo(self):
        self.assertIn('Омега 3', self.names({'q': 'омегаа'}))

    def test_search_nothing(self):
        self.assertEqual(self.names({'q': 'zzzzzzzz'}), [])

    def test_pagination(self):
        for i in range(12):
            Product.objects.create(name=f'P{i}', category=self.category, brand=self.brand, description='d', price=1)
        r = self.client.get(reverse('catalog'))
        self.assertEqual(len(r.context['products']), 9)
        self.assertTrue(r.context['is_paginated'])
        r2 = self.client.get(reverse('catalog'), {'page': 2, 'brand': self.brand.pk})
        self.assertEqual(r2.status_code, 200)
        self.assertNotIn('page=', r2.context['query_string'])

    def test_product_with_many_goals_not_duplicated(self):
        self.product.goals.add(self.goal2)
        names = self.names({})
        self.assertEqual(names.count('Whey Gold'), 1)


class SearchUnitTests(TestCase):
    def test_variants(self):
        self.assertIn('протеин', get_variants('ghjntby'))
        self.assertIn('whey', get_variants('црун'))

    def test_is_similar(self):
        self.assertTrue(is_similar('прот', 'протеин'))
        self.assertTrue(is_similar('протеен', 'протеин'))
        self.assertFalse(is_similar('abc', 'xyz'))

    def test_yo_normalization(self):
        cat = Category.objects.create(name='C')
        br = Brand.objects.create(name='B')
        p = Product.objects.create(name='Жёлтый', category=cat, brand=br, description='d', price=1)
        self.assertIn(p, search_queryset(Product.objects.all(), 'желтый', ['name']))

    def test_empty_query_returns_all(self):
        self.assertEqual(search_queryset(Product.objects.all(), '   ', ['name']).count(), Product.objects.count())


# ---------- Cart ----------

class CartTests(BaseShopTestCase):
    def cart(self):
        return self.client.session.get('cart', {})

    def test_add_to_cart(self):
        r = self.add_to_cart(self.variant, 2)
        self.assertRedirects(r, reverse('product_detail', args=[self.product.pk]))
        self.assertEqual(self.cart(), {str(self.variant.pk): 2})
        r = self.client.get(reverse('cart'))
        self.assertContains(r, 'Whey Gold')
        self.assertEqual(r.context['cart_count'], 2)

    def test_add_accumulates(self):
        self.add_to_cart(self.variant, 2)
        self.add_to_cart(self.variant, 3)
        self.assertEqual(self.cart()[str(self.variant.pk)], 5)

    def test_cannot_exceed_stock(self):
        self.add_to_cart(self.variant, 8)
        r = self.add_to_cart(self.variant, 3)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'В наличии только 10')
        self.assertEqual(self.cart()[str(self.variant.pk)], 8)

    def test_cannot_add_out_of_stock_variant(self):
        r = self.add_to_cart(self.variant_empty, 1)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.cart(), {})

    def test_cannot_add_variant_of_other_product(self):
        r = self.add_to_cart(self.variant2, 1, product=self.product)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.cart(), {})

    def test_invalid_quantities(self):
        for qty in [0, -1, 100, 'abc', '']:
            with self.subTest(qty=qty):
                r = self.add_to_cart(self.variant, qty)
                self.assertEqual(r.status_code, 200)
                self.assertEqual(self.cart(), {})

    def test_cannot_add_hidden_product(self):
        r = self.add_to_cart(self.hidden_variant, 1)
        self.assertEqual(r.status_code, 404)

    def test_update_and_remove(self):
        self.add_to_cart(self.variant, 1)
        self.client.post(reverse('cart_update', args=[self.variant.pk]), {'quantity': 4})
        self.assertEqual(self.cart()[str(self.variant.pk)], 4)
        r = self.client.post(reverse('cart_update', args=[self.variant.pk]), {'quantity': 11})
        self.assertEqual(self.cart()[str(self.variant.pk)], 4)
        self.client.post(reverse('cart_update', args=[self.variant.pk]), {'quantity': 0})
        self.assertEqual(self.cart()[str(self.variant.pk)], 4)
        self.client.post(reverse('cart_remove', args=[self.variant.pk]))
        self.assertEqual(self.cart(), {})

    def test_cart_mutations_require_post(self):
        for url in [reverse('cart_update', args=[self.variant.pk]), reverse('cart_remove', args=[self.variant.pk]),
                    reverse('promo_apply'), reverse('promo_remove')]:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 405)

    def test_update_nonexistent_variant_404(self):
        self.assertEqual(self.client.post(reverse('cart_update', args=[99999]), {'quantity': 1}).status_code, 404)

    def test_update_not_in_cart_should_not_add_hidden_product(self):
        """cart_update must not be a back door for adding products that are hidden from the catalog."""
        self.client.post(reverse('cart_update', args=[self.hidden_variant.pk]), {'quantity': 1})
        self.assertNotIn(str(self.hidden_variant.pk), self.cart())

    def test_deleted_variant_in_cart_count(self):
        """After a variant in the cart is deleted, the cart counter must not count it."""
        v = Variant.objects.create(product=self.product, name='Временный', stock=5)
        self.add_to_cart(v, 2)
        v.delete()
        r = self.client.get(reverse('cart'))
        self.assertEqual(r.context['cart_count'], 0)

    def test_cart_total_quantity_limit(self):
        """Adding twice must not let a cart line exceed 99 (the limit enforced by cart_update)."""
        v = Variant.objects.create(product=self.product, name='Большой склад', stock=500)
        self.add_to_cart(v, 99)
        self.add_to_cart(v, 99)
        self.assertLessEqual(self.cart()[str(v.pk)], 99)


class PromoAndDiscountTests(BaseShopTestCase):
    def test_apply_valid_promo_case_insensitive(self):
        self.add_to_cart(self.variant, 2)  # 2000
        self.client.post(reverse('promo_apply'), {'code': '  sale10 '})
        r = self.client.get(reverse('cart'))
        self.assertEqual(r.context['promo_code'], self.promo)
        cart = r.context['cart']
        self.assertEqual(cart.subtotal(), Decimal('2000'))
        self.assertEqual(cart.get_discount(), Decimal('200.00'))
        self.assertEqual(cart.total(), Decimal('1800.00'))

    def test_expired_inactive_unknown_promo_rejected(self):
        for code in ['OLD', 'OFF', 'NOPE', '']:
            with self.subTest(code=code):
                self.client.post(reverse('promo_apply'), {'code': code})
                self.assertNotIn('promo_code_id', self.client.session)

    def test_remove_promo(self):
        self.client.post(reverse('promo_apply'), {'code': 'SALE10'})
        self.client.post(reverse('promo_remove'))
        self.assertNotIn('promo_code_id', self.client.session)

    def test_promo_deactivated_after_apply(self):
        self.add_to_cart(self.variant, 1)
        self.client.post(reverse('promo_apply'), {'code': 'SALE10'})
        PromoCode.objects.filter(pk=self.promo.pk).update(is_active=False)
        r = self.client.get(reverse('cart'))
        self.assertEqual(r.context['cart'].get_discount_percent(), 0)

    def test_card_plus_promo_capped_at_90(self):
        DiscountCard.objects.create(user=self.client_user, number='123456', discount_percent=50)
        big = PromoCode.objects.create(code='BIG', discount_percent=90, valid_until=timezone.localdate())
        self.client.force_login(self.client_user)
        self.add_to_cart(self.variant, 1)
        self.client.post(reverse('promo_apply'), {'code': 'BIG'})
        cart = self.client.get(reverse('cart')).context['cart']
        self.assertEqual(cart.get_discount_percent(), 90)
        self.assertEqual(cart.total(), Decimal('100.00'))

    def test_inactive_card_ignored(self):
        DiscountCard.objects.create(user=self.client_user, number='123456', discount_percent=10, is_active=False)
        self.client.force_login(self.client_user)
        self.add_to_cart(self.variant, 1)
        self.assertEqual(self.client.get(reverse('cart')).context['cart'].get_card_percent(), 0)

    def test_promo_valid_today_is_accepted(self):
        PromoCode.objects.create(code='TODAY', discount_percent=5, valid_until=timezone.localdate())
        self.client.post(reverse('promo_apply'), {'code': 'TODAY'})
        self.assertIn('promo_code_id', self.client.session)

    def test_rounding(self):
        p = Product.objects.create(name='Odd', category=self.category, brand=self.brand, description='d',
                                   price=Decimal('333.33'))
        v = Variant.objects.create(product=p, name='a', stock=10)
        self.add_to_cart(v, 1)
        self.client.post(reverse('promo_apply'), {'code': 'SALE10'})
        cart = self.client.get(reverse('cart')).context['cart']
        self.assertEqual(cart.get_discount(), Decimal('33.33'))
        self.assertEqual(cart.total(), Decimal('300.00'))


# ---------- Checkout / orders ----------

class CheckoutTests(BaseShopTestCase):
    def test_checkout_requires_login(self):
        r = self.client.get(reverse('checkout'))
        self.assertRedirects(r, f"{reverse('login')}?next={reverse('checkout')}")

    def test_empty_cart_redirects(self):
        self.client.force_login(self.client_user)
        self.assertRedirects(self.client.get(reverse('checkout')), reverse('catalog'))
        self.assertRedirects(self.client.post(reverse('checkout'), self.checkout_data()), reverse('catalog'))

    def test_checkout_prefill(self):
        self.client.force_login(self.client_user)
        self.add_to_cart(self.variant, 1)
        r = self.client.get(reverse('checkout'))
        self.assertEqual(r.context['form'].initial['full_name'], 'Петров Иван')
        self.assertEqual(r.context['form'].initial['phone'], '+79000000000')

    def test_successful_checkout(self):
        DiscountCard.objects.create(user=self.client_user, number='123456', discount_percent=5)
        self.client.force_login(self.client_user)
        self.add_to_cart(self.variant, 3)    # 3000
        self.add_to_cart(self.variant2, 2)   # 1000
        self.client.post(reverse('promo_apply'), {'code': 'SALE10'})
        r = self.client.post(reverse('checkout'), self.checkout_data())
        order = Order.objects.get()
        self.assertRedirects(r, reverse('order_detail', args=[order.pk]))
        self.assertEqual(order.user, self.client_user)
        self.assertEqual(order.status, Order.Status.NEW)
        self.assertEqual(order.discount_percent, 15)
        self.assertEqual(order.promo_code, self.promo)
        self.assertEqual(order.subtotal(), Decimal('4000'))
        self.assertEqual(order.total, Decimal('3400.00'))
        self.assertEqual(order.discount_amount(), Decimal('600.00'))
        self.assertEqual(order.items.count(), 2)
        self.variant.refresh_from_db(); self.variant2.refresh_from_db()
        self.assertEqual(self.variant.stock, 7)
        self.assertEqual(self.variant2.stock, 1)
        self.assertEqual(self.client.session.get('cart'), {})
        self.assertNotIn('promo_code_id', self.client.session)
        # order visible in account
        r = self.client.get(reverse('account'))
        self.assertIn(order, r.context['orders'])
        self.assertEqual(self.client.get(reverse('order_detail', args=[order.pk])).status_code, 200)

    def test_stock_changed_before_checkout(self):
        self.client.force_login(self.client_user)
        self.add_to_cart(self.variant, 5)
        Variant.objects.filter(pk=self.variant.pk).update(stock=2)
        r = self.client.post(reverse('checkout'), self.checkout_data())
        self.assertRedirects(r, reverse('cart'))
        self.assertEqual(Order.objects.count(), 0)
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock, 2)

    def test_checkout_form_validation(self):
        self.client.force_login(self.client_user)
        self.add_to_cart(self.variant, 1)
        bad = [
            {'full_name': 'Иван'},
            {'full_name': '   '},
            {'phone': '123'},
            {'phone': 'abc'},
            {'phone': '+7 900 000-00-00-00-00'},
            {'address': ''},
        ]
        for kw in bad:
            with self.subTest(kw=kw):
                r = self.client.post(reverse('checkout'), self.checkout_data(**kw))
                self.assertEqual(r.status_code, 200)
                self.assertTrue(r.context['form'].errors)
        self.assertEqual(Order.objects.count(), 0)

    def test_checkout_with_only_deleted_variants_must_not_create_empty_order(self):
        """If every variant in the cart has been deleted, checkout must not create an empty order for 0 ₽."""
        v = Variant.objects.create(product=self.product, name='Временный', stock=5)
        self.client.force_login(self.client_user)
        self.add_to_cart(v, 1)
        v.delete()
        self.client.post(reverse('checkout'), self.checkout_data())
        self.assertEqual(Order.objects.count(), 0)

    def test_checkout_skips_deleted_variant_but_keeps_others(self):
        v = Variant.objects.create(product=self.product, name='Временный', stock=5)
        self.client.force_login(self.client_user)
        self.add_to_cart(v, 1)
        self.add_to_cart(self.variant2, 1)
        v.delete()
        self.client.post(reverse('checkout'), self.checkout_data())
        order = Order.objects.get()
        self.assertEqual(order.items.count(), 1)
        self.assertEqual(order.total, Decimal('500'))

    def test_cart_update_of_item_not_in_cart_rejected(self):
        self.client.post(reverse('cart_update', args=[self.variant.pk]), {'quantity': 1})
        self.assertEqual(self.client.session.get('cart', {}), {})

    def test_checkout_of_product_hidden_after_adding(self):
        """A product hidden from the catalog after it was added to the cart should not be sold."""
        self.client.force_login(self.client_user)
        self.add_to_cart(self.variant, 1)
        Product.objects.filter(pk=self.product.pk).update(is_active=False)
        self.client.post(reverse('checkout'), self.checkout_data())
        self.assertEqual(Order.objects.count(), 0)

    def test_order_detail_other_user_404(self):
        order = Order.objects.create(user=self.other_user, full_name='a b', phone='1', address='x', total=1)
        self.client.force_login(self.client_user)
        self.assertEqual(self.client.get(reverse('order_detail', args=[order.pk])).status_code, 404)

    def test_account_done_total(self):
        Order.objects.create(user=self.client_user, full_name='a b', phone='1', address='x', total=100,
                             status=Order.Status.DONE)
        Order.objects.create(user=self.client_user, full_name='a b', phone='1', address='x', total=50)
        self.client.force_login(self.client_user)
        self.assertEqual(self.client.get(reverse('account')).context['done_total'], 100)

    def test_order_survives_product_deletion(self):
        order = Order.objects.create(user=self.client_user, full_name='a b', phone='1', address='x', total=100)
        OrderItem.objects.create(order=order, variant=self.variant, product_name='Whey — Шоколад', price=100, quantity=1)
        self.product.delete()
        self.client.force_login(self.client_user)
        r = self.client.get(reverse('order_detail', args=[order.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Whey — Шоколад')


# ---------- Auth ----------

class AuthTests(BaseShopTestCase):
    def signup_data(self, **kw):
        d = {'username': 'newbie', 'first_name': 'Анна', 'last_name': 'Смирнова', 'email': 'anna@test.ru',
             'phone': '+7 914 123-45-67', 'password1': 'Str0ng!Passw0rd', 'password2': 'Str0ng!Passw0rd'}
        d.update(kw)
        return d

    def test_signup_success(self):
        r = self.client.post(reverse('signup'), self.signup_data())
        self.assertRedirects(r, reverse('login'))
        u = CustomUser.objects.get(username='newbie')
        self.assertEqual(u.role, CustomUser.Role.CLIENT)
        self.assertFalse(u.is_staff)

    def test_signup_cannot_set_role(self):
        self.client.post(reverse('signup'), self.signup_data(role='ADMIN', is_superuser='on', is_staff='on'))
        u = CustomUser.objects.get(username='newbie')
        self.assertEqual(u.role, CustomUser.Role.CLIENT)
        self.assertFalse(u.is_superuser)

    def test_signup_validation(self):
        cases = [
            {'email': 'CLIENT@test.ru'},       # duplicate email, case-insensitive
            {'username': 'client'},            # duplicate username
            {'password2': 'other'},
            {'password1': '123', 'password2': '123'},
            {'phone': 'abc'},
            {'email': 'not-an-email'},
            {'first_name': ''},
        ]
        for kw in cases:
            with self.subTest(kw=kw):
                r = self.client.post(reverse('signup'), self.signup_data(**kw))
                self.assertEqual(r.status_code, 200)
                self.assertFalse(CustomUser.objects.filter(username=kw.get('username', 'newbie'),
                                                           email='anna@test.ru').exists())

    def test_login_redirect_by_role(self):
        r = self.client.post(reverse('login'), {'username': 'client', 'password': 'Pass12345!x'}, follow=True)
        self.assertEqual(r.redirect_chain[-1][0], reverse('account'))
        self.client.logout()
        r = self.client.post(reverse('login'), {'username': 'manager', 'password': 'Pass12345!x'}, follow=True)
        self.assertEqual(r.redirect_chain[-1][0], reverse('panel_dashboard'))

    def test_login_wrong_password(self):
        r = self.client.post(reverse('login'), {'username': 'client', 'password': 'wrong'})
        self.assertEqual(r.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_login_open_redirect_blocked(self):
        r = self.client.post(reverse('login') + '?next=https://evil.com',
                             {'username': 'client', 'password': 'Pass12345!x'})
        self.assertNotIn('evil.com', r.url)

    def test_logout_post_only(self):
        self.client.force_login(self.client_user)
        self.assertEqual(self.client.get(reverse('logout')).status_code, 405)
        self.assertEqual(self.client.get(reverse('logout_confirm')).status_code, 200)
        r = self.client.post(reverse('logout'))
        self.assertRedirects(r, '/')
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_login_required_pages(self):
        for name in ['account', 'logout_confirm', 'checkout', 'role_redirect']:
            with self.subTest(page=name):
                r = self.client.get(reverse(name))
                self.assertEqual(r.status_code, 302)
                self.assertIn(reverse('login'), r.url)

    def test_inactive_user_cannot_login(self):
        CustomUser.objects.filter(pk=self.client_user.pk).update(is_active=False)
        self.client.post(reverse('login'), {'username': 'client', 'password': 'Pass12345!x'})
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_password_reset_page(self):
        self.assertEqual(self.client.get(reverse('password_reset')).status_code, 200)


class CsrfTests(BaseShopTestCase):
    def test_csrf_enforced(self):
        from django.test import Client
        c = Client(enforce_csrf_checks=True)
        r = c.post(reverse('product_detail', args=[self.product.pk]), {'variant': self.variant.pk, 'quantity': 1})
        self.assertEqual(r.status_code, 403)
        r = c.post(reverse('promo_apply'), {'code': 'SALE10'})
        self.assertEqual(r.status_code, 403)


class FormUnitTests(TestCase):
    def test_validate_phone(self):
        for ok in ['+79000000000', '8 (900) 000-00-00', '+7 900 000-00-00', '89000000000']:
            with self.subTest(ok=ok):
                self.assertEqual(validate_phone(ok), ok)
        for bad in ['123', 'abc', '+7 900 000-00-00 доб. 1', '+7900000000000000', '++79000000000x']:
            with self.subTest(bad=bad):
                with self.assertRaises(forms.ValidationError):
                    validate_phone(bad)

    def test_catalog_filter_form(self):
        self.assertFalse(CatalogFilterForm({'price_min': 10, 'price_max': 5}).is_valid())
        self.assertTrue(CatalogFilterForm({'price_min': 5, 'price_max': 5}).is_valid())
        self.assertFalse(CatalogFilterForm({'price_min': -1}).is_valid())


class ModelTests(BaseShopTestCase):
    def test_str_and_urls(self):
        self.assertEqual(str(self.variant), 'Whey Gold — Шоколад')
        self.assertEqual(self.product.get_absolute_url(), f'/product/{self.product.pk}/')
        self.assertEqual(self.product.total_stock(), 10)

    def test_user_roles(self):
        self.assertFalse(self.client_user.is_manager)
        self.assertTrue(self.manager.is_manager)
        self.assertFalse(self.manager.is_shop_admin)
        su = CustomUser.objects.create_superuser('su', 'su@x.ru', 'x')
        self.assertTrue(su.is_manager and su.is_shop_admin)


@override_settings(DEBUG=False, ALLOWED_HOSTS=['testserver'])
class ProductionModeTests(BaseShopTestCase):
    def test_404_page_without_debug(self):
        r = self.client.get('/nothing-here/')
        self.assertEqual(r.status_code, 404)
        self.assertNotIn(b'Traceback', r.content)
