import shutil
import tempfile
from datetime import timedelta
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from shop.models import Category, Brand, Goal, Product, Variant, PromoCode, DiscountCard, Order, OrderItem
from users.models import CustomUser

TMP_MEDIA = tempfile.mkdtemp()

# 1x1 GIF
GIF = (b'GIF87a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff,\x00\x00\x00\x00'
       b'\x01\x00\x01\x00\x00\x02\x02D\x01\x00;')


@override_settings(MEDIA_ROOT=TMP_MEDIA)
class PanelBase(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TMP_MEDIA, ignore_errors=True)

    @classmethod
    def setUpTestData(cls):
        cls.category = Category.objects.create(name='Протеин')
        cls.brand = Brand.objects.create(name='Optimum')
        cls.goal = Goal.objects.create(name='Масса')
        cls.product = Product.objects.create(name='Whey', category=cls.category, brand=cls.brand,
                                             description='d', price=Decimal('1000'))
        cls.variant = Variant.objects.create(product=cls.product, name='Шоколад', stock=3)
        cls.client_user = CustomUser.objects.create_user('client', 'c@t.ru', 'Pass12345!x')
        cls.manager = CustomUser.objects.create_user('manager', 'm@t.ru', 'Pass12345!x', role=CustomUser.Role.MANAGER)
        cls.admin = CustomUser.objects.create_user('admin', 'a@t.ru', 'Pass12345!x', role=CustomUser.Role.ADMIN)
        cls.promo = PromoCode.objects.create(code='SALE', discount_percent=10,
                                             valid_until=timezone.localdate() + timedelta(days=3))
        cls.card = DiscountCard.objects.create(user=cls.client_user, number='111111', discount_percent=5)
        cls.order = Order.objects.create(user=cls.client_user, full_name='Петров Иван', phone='+79000000000',
                                         address='Чита', total=Decimal('2000'))
        OrderItem.objects.create(order=cls.order, variant=cls.variant, product_name='Whey — Шоколад',
                                 price=Decimal('1000'), quantity=2)


MANAGER_URLS = [
    ('panel_dashboard', []), ('panel_orders', []), ('panel_products', []), ('panel_product_add', []),
    ('panel_categories', []), ('panel_category_add', []), ('panel_brands', []), ('panel_brand_add', []),
    ('panel_goals', []), ('panel_goal_add', []), ('panel_promocodes', []), ('panel_promocode_add', []),
    ('panel_cards', []), ('panel_card_add', []),
]
ADMIN_URLS = [('panel_users', []), ('panel_user_add', [])]


class PanelAccessTests(PanelBase):
    def object_urls(self):
        return [
            reverse('panel_order_detail', args=[self.order.pk]),
            reverse('panel_product_detail', args=[self.product.pk]),
            reverse('panel_product_edit', args=[self.product.pk]),
            reverse('panel_product_delete', args=[self.product.pk]),
            reverse('panel_variant_add', args=[self.product.pk]),
            reverse('panel_variant_edit', args=[self.variant.pk]),
            reverse('panel_variant_delete', args=[self.variant.pk]),
            reverse('panel_category_edit', args=[self.category.pk]),
            reverse('panel_category_delete', args=[self.category.pk]),
            reverse('panel_brand_edit', args=[self.brand.pk]),
            reverse('panel_brand_delete', args=[self.brand.pk]),
            reverse('panel_goal_edit', args=[self.goal.pk]),
            reverse('panel_goal_delete', args=[self.goal.pk]),
            reverse('panel_promocode_edit', args=[self.promo.pk]),
            reverse('panel_promocode_delete', args=[self.promo.pk]),
            reverse('panel_card_edit', args=[self.card.pk]),
            reverse('panel_card_delete', args=[self.card.pk]),
        ]

    def manager_urls(self):
        return [reverse(n, args=a) for n, a in MANAGER_URLS] + self.object_urls()

    def admin_urls(self):
        return [reverse(n, args=a) for n, a in ADMIN_URLS] + [reverse('panel_user_edit', args=[self.client_user.pk])]

    def test_anonymous_redirected_to_login(self):
        for url in self.manager_urls() + self.admin_urls():
            with self.subTest(url=url):
                r = self.client.get(url)
                self.assertEqual(r.status_code, 302)
                self.assertIn(reverse('login'), r.url)

    def test_client_forbidden(self):
        self.client.force_login(self.client_user)
        for url in self.manager_urls() + self.admin_urls():
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 403)

    def test_client_cannot_post_destructive_actions(self):
        self.client.force_login(self.client_user)
        self.client.post(reverse('panel_product_delete', args=[self.product.pk]))
        self.client.post(reverse('panel_order_detail', args=[self.order.pk]), {'status': 'DONE'})
        self.assertTrue(Product.objects.filter(pk=self.product.pk).exists())
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.NEW)

    def test_manager_access(self):
        self.client.force_login(self.manager)
        for url in self.manager_urls():
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)
        for url in self.admin_urls():
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 403)

    def test_admin_access(self):
        self.client.force_login(self.admin)
        for url in self.manager_urls() + self.admin_urls():
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_anonymous_variant_add_nonexistent_product(self):
        """Anonymous request should get a login redirect, not leak object existence via 404."""
        r = self.client.get(reverse('panel_variant_add', args=[99999]))
        self.assertEqual(r.status_code, 302)

    def test_django_admin_not_open_to_client(self):
        self.client.force_login(self.client_user)
        r = self.client.get('/admin/')
        self.assertEqual(r.status_code, 302)


class PanelCrudTests(PanelBase):
    def setUp(self):
        self.client.force_login(self.manager)

    def test_dashboard_stats(self):
        Order.objects.create(user=self.client_user, full_name='a b', phone='1', address='x', total=500,
                             status=Order.Status.DONE)
        r = self.client.get(reverse('panel_dashboard'))
        self.assertEqual(r.context['orders_total'], 2)
        self.assertEqual(r.context['revenue'], 500)
        self.assertEqual(r.context['clients_count'], 1)
        self.assertIn(self.variant, r.context['low_stock'])

    def test_order_list_filters(self):
        r = self.client.get(reverse('panel_orders'), {'status': 'NEW'})
        self.assertIn(self.order, r.context['orders'])
        r = self.client.get(reverse('panel_orders'), {'status': 'DONE'})
        self.assertNotIn(self.order, r.context['orders'])
        r = self.client.get(reverse('panel_orders'), {'q': 'Петров'})
        self.assertIn(self.order, r.context['orders'])
        r = self.client.get(reverse('panel_orders'), {'status': 'garbage', 'q': "'; DROP TABLE"})
        self.assertEqual(r.status_code, 200)

    def test_change_order_status(self):
        r = self.client.post(reverse('panel_order_detail', args=[self.order.pk]), {'status': 'PROCESSING'})
        self.assertRedirects(r, reverse('panel_order_detail', args=[self.order.pk]))
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.PROCESSING)
        self.client.post(reverse('panel_order_detail', args=[self.order.pk]), {'status': 'HACKED'})
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.PROCESSING)

    def test_rejecting_order_returns_stock(self):
        """Rejecting an order should return the reserved items to stock."""
        self.client.post(reverse('panel_order_detail', args=[self.order.pk]), {'status': 'REJECTED'})
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock, 5)

    def test_resuming_rejected_order_takes_stock_again(self):
        url = reverse('panel_order_detail', args=[self.order.pk])
        self.client.post(url, {'status': 'REJECTED'})
        self.client.post(url, {'status': 'REJECTED'})  # повторное сохранение не возвращает товар дважды
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock, 5)
        self.client.post(url, {'status': 'PROCESSING'})
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock, 3)

    def test_cannot_resume_rejected_order_without_stock(self):
        url = reverse('panel_order_detail', args=[self.order.pk])
        self.client.post(url, {'status': 'REJECTED'})
        Variant.objects.filter(pk=self.variant.pk).update(stock=1)
        r = self.client.post(url, {'status': 'NEW'})
        self.assertEqual(r.status_code, 200)
        self.order.refresh_from_db(); self.variant.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.REJECTED)
        self.assertEqual(self.variant.stock, 1)

    def test_product_create_edit_delete(self):
        data = {'name': 'Креатин', 'category': self.category.pk, 'brand': self.brand.pk, 'goals': [self.goal.pk],
                'price': '799.90', 'description': 'Моногидрат', 'composition': '', 'is_active': 'on',
                'image': SimpleUploadedFile('a.gif', GIF, content_type='image/gif')}
        r = self.client.post(reverse('panel_product_add'), data)
        p = Product.objects.get(name='Креатин')
        self.assertRedirects(r, reverse('panel_product_detail', args=[p.pk]))
        self.assertTrue(p.image)
        self.assertEqual(list(p.goals.all()), [self.goal])

        data.pop('image')
        data['price'] = '899'
        self.client.post(reverse('panel_product_edit', args=[p.pk]), data)
        p.refresh_from_db()
        self.assertEqual(p.price, Decimal('899'))

        self.client.post(reverse('panel_product_delete', args=[p.pk]))
        self.assertFalse(Product.objects.filter(pk=p.pk).exists())

    def test_product_validation(self):
        base = {'name': 'X', 'category': self.category.pk, 'brand': self.brand.pk, 'price': '10', 'description': 'd'}
        cases = [
            {'price': '0'}, {'price': '-5'}, {'price': 'abc'}, {'name': ''}, {'description': ''},
            {'category': 9999},
            {'image': SimpleUploadedFile('a.jpg', b'not an image', content_type='image/jpeg')},
            {'certificate': SimpleUploadedFile('a.exe', b'MZ', content_type='application/octet-stream')},
            {'certificate': SimpleUploadedFile('a.html', b'<script>', content_type='text/html')},
        ]
        for kw in cases:
            with self.subTest(kw=list(kw)):
                data = dict(base, **kw)
                r = self.client.post(reverse('panel_product_add'), data)
                self.assertEqual(r.status_code, 200)
        self.assertFalse(Product.objects.filter(name='X').exists())

    def test_certificate_pdf_ok(self):
        data = {'name': 'Cert', 'category': self.category.pk, 'brand': self.brand.pk, 'price': '10',
                'description': 'd', 'certificate': SimpleUploadedFile('c.pdf', b'%PDF-1.4', content_type='application/pdf')}
        self.client.post(reverse('panel_product_add'), data)
        self.assertTrue(Product.objects.get(name='Cert').certificate)

    def test_deleting_product_with_orders_keeps_order(self):
        self.client.post(reverse('panel_product_delete', args=[self.product.pk]))
        self.assertFalse(Product.objects.filter(pk=self.product.pk).exists())
        item = self.order.items.get()
        self.assertIsNone(item.variant)
        self.assertEqual(self.client.get(reverse('panel_order_detail', args=[self.order.pk])).status_code, 200)

    def test_variant_crud_and_duplicate(self):
        url = reverse('panel_variant_add', args=[self.product.pk])
        self.client.post(url, {'name': 'Ваниль', 'stock': 5})
        self.assertTrue(self.product.variants.filter(name='Ваниль').exists())
        r = self.client.post(url, {'name': ' шоколад ', 'stock': 1})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'уже есть такой вариант')
        r = self.client.post(url, {'name': 'Клубника', 'stock': -1})
        self.assertEqual(r.status_code, 200)
        v = self.product.variants.get(name='Ваниль')
        self.client.post(reverse('panel_variant_edit', args=[v.pk]), {'name': 'Ваниль', 'stock': 50})
        v.refresh_from_db()
        self.assertEqual(v.stock, 50)
        self.client.post(reverse('panel_variant_delete', args=[v.pk]))
        self.assertFalse(Variant.objects.filter(pk=v.pk).exists())

    def test_protected_delete(self):
        r = self.client.post(reverse('panel_category_delete', args=[self.category.pk]))
        self.assertRedirects(r, reverse('panel_categories'))
        self.assertTrue(Category.objects.filter(pk=self.category.pk).exists())
        r = self.client.post(reverse('panel_brand_delete', args=[self.brand.pk]))
        self.assertTrue(Brand.objects.filter(pk=self.brand.pk).exists())
        empty = Category.objects.create(name='Пустая')
        self.client.post(reverse('panel_category_delete', args=[empty.pk]))
        self.assertFalse(Category.objects.filter(pk=empty.pk).exists())

    def test_goal_delete_with_products(self):
        self.product.goals.add(self.goal)
        self.client.post(reverse('panel_goal_delete', args=[self.goal.pk]))
        # M2M is not protected: goal is removed and product stays
        self.assertTrue(Product.objects.filter(pk=self.product.pk).exists())

    def test_category_brand_goal_create_and_unique(self):
        self.client.post(reverse('panel_category_add'), {'name': 'Гейнеры'})
        self.assertTrue(Category.objects.filter(name='Гейнеры').exists())
        r = self.client.post(reverse('panel_category_add'), {'name': 'Протеин'})
        self.assertEqual(r.status_code, 200)
        self.client.post(reverse('panel_brand_add'), {'name': 'BSN', 'country': 'США'})
        self.assertTrue(Brand.objects.filter(name='BSN').exists())
        self.client.post(reverse('panel_goal_add'), {'name': 'Сила', 'color': 'green'})
        self.assertTrue(Goal.objects.filter(name='Сила', color='green').exists())
        r = self.client.post(reverse('panel_goal_add'), {'name': 'Выносливость', 'color': 'purple'})
        self.assertEqual(r.status_code, 200)

    def test_promocode_form(self):
        today = timezone.localdate()
        url = reverse('panel_promocode_add')
        self.client.post(url, {'code': 'winter25', 'discount_percent': 25, 'valid_until': today.isoformat()})
        self.assertTrue(PromoCode.objects.filter(code='WINTER25').exists())
        bad = [
            {'code': 'ab'}, {'code': 'скидка'}, {'code': 'WITH SPACE'}, {'code': 'sale'},  # dup after upper
            {'discount_percent': 0}, {'discount_percent': 91},
            {'valid_until': (today - timedelta(days=1)).isoformat()},
        ]
        for kw in bad:
            with self.subTest(kw=kw):
                data = dict({'code': 'GOOD1', 'discount_percent': 10, 'valid_until': today.isoformat()}, **kw)
                r = self.client.post(url, data)
                self.assertEqual(r.status_code, 200)
        self.assertFalse(PromoCode.objects.filter(code='GOOD1').exists())

    def test_deactivate_expired_promocode(self):
        """A manager must be able to switch off an already expired promo code without changing its date."""
        old = PromoCode.objects.create(code='EXPIRED', discount_percent=5,
                                       valid_until=timezone.localdate() - timedelta(days=10))
        r = self.client.post(reverse('panel_promocode_edit', args=[old.pk]), {
            'code': 'EXPIRED', 'discount_percent': 5, 'valid_until': old.valid_until.isoformat(), 'description': ''})
        old.refresh_from_db()
        self.assertFalse(old.is_active, r.context['form'].errors if r.context else '')

    def test_promocode_delete_keeps_orders(self):
        self.order.promo_code = self.promo
        self.order.save()
        self.client.post(reverse('panel_promocode_delete', args=[self.promo.pk]))
        self.order.refresh_from_db()
        self.assertIsNone(self.order.promo_code)

    def test_discount_card(self):
        new_client = CustomUser.objects.create_user('c2', 'c2@t.ru', 'x')
        url = reverse('panel_card_add')
        for kw in [{'number': '12ab'}, {'number': '123'}, {'discount_percent': 51}, {'user': self.manager.pk},
                   {'user': self.client_user.pk}, {'number': '111111'}]:
            with self.subTest(kw=kw):
                data = dict({'user': new_client.pk, 'number': '222222', 'discount_percent': 10, 'is_active': 'on'}, **kw)
                self.assertEqual(self.client.post(url, data).status_code, 200)
        self.client.post(url, {'user': new_client.pk, 'number': '222222', 'discount_percent': 10, 'is_active': 'on'})
        self.assertTrue(DiscountCard.objects.filter(user=new_client).exists())
        r = self.client.get(reverse('panel_cards'), {'q': '2222'})
        self.assertEqual(len(r.context['cards']), 1)

    def test_product_list_filters(self):
        r = self.client.get(reverse('panel_products'), {'q': 'whey', 'category': self.category.pk, 'brand': 'x'})
        self.assertIn(self.product, r.context['products'])

    def test_nonexistent_objects_404(self):
        for name in ['panel_order_detail', 'panel_product_detail', 'panel_product_edit', 'panel_variant_edit',
                     'panel_category_edit', 'panel_promocode_delete', 'panel_card_edit']:
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(name, args=[99999])).status_code, 404)


class PanelUserTests(PanelBase):
    def setUp(self):
        self.client.force_login(self.admin)

    def test_create_user(self):
        r = self.client.post(reverse('panel_user_add'), {
            'username': 'newmgr', 'first_name': 'A', 'last_name': 'B', 'email': 'n@t.ru', 'phone': '',
            'role': 'MANAGER', 'password1': 'Str0ng!Passw0rd', 'password2': 'Str0ng!Passw0rd'})
        self.assertRedirects(r, reverse('panel_users'))
        u = CustomUser.objects.get(username='newmgr')
        self.assertTrue(u.is_manager)
        self.assertTrue(u.check_password('Str0ng!Passw0rd'))

    def test_edit_user_role_and_block(self):
        url = reverse('panel_user_edit', args=[self.client_user.pk])
        self.client.post(url, {'first_name': '', 'last_name': '', 'email': 'c@t.ru', 'phone': '', 'role': 'MANAGER'})
        self.client_user.refresh_from_db()
        self.assertEqual(self.client_user.role, 'MANAGER')
        self.assertFalse(self.client_user.is_active)

    def test_cannot_block_self(self):
        r = self.client.post(reverse('panel_user_edit', args=[self.admin.pk]),
                             {'email': 'a@t.ru', 'role': 'ADMIN', 'phone': ''})
        self.assertEqual(r.status_code, 200)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)

    def test_cannot_demote_self(self):
        """Admin should not be able to remove their own admin role and lock themselves out."""
        self.client.post(reverse('panel_user_edit', args=[self.admin.pk]),
                         {'email': 'a@t.ru', 'role': 'CLIENT', 'phone': '', 'is_active': 'on'})
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.role, CustomUser.Role.ADMIN)

    def test_edit_email_must_be_unique(self):
        """Signup rejects duplicate emails; the panel should too."""
        self.client.post(reverse('panel_user_edit', args=[self.client_user.pk]),
                         {'email': 'M@T.RU', 'role': 'CLIENT', 'phone': '', 'is_active': 'on'})
        self.client_user.refresh_from_db()
        self.assertNotEqual(self.client_user.email.lower(), 'm@t.ru')

    def test_user_list_filters(self):
        r = self.client.get(reverse('panel_users'), {'role': 'MANAGER'})
        self.assertEqual(list(r.context['users_list']), [self.manager])
        r = self.client.get(reverse('panel_users'), {'q': 'admin'})
        self.assertIn(self.admin, r.context['users_list'])
