from decimal import Decimal
from django.conf import settings
from django.utils import timezone
from .models import Variant, PromoCode


class Cart:
    def __init__(self, request):
        self.session = request.session
        self.user = request.user
        cart = self.session.get(settings.CART_SESSION_ID)
        if not cart:
            cart = self.session[settings.CART_SESSION_ID] = {}
        self.cart = cart

    def save(self):
        self.session.modified = True

    def add(self, variant, quantity):
        key = str(variant.pk)
        current = self.cart.get(key, 0)
        self.cart[key] = current + quantity
        self.save()

    def set(self, variant, quantity):
        self.cart[str(variant.pk)] = quantity
        self.save()

    def get_quantity(self, variant):
        return self.cart.get(str(variant.pk), 0)

    def remove(self, variant):
        key = str(variant.pk)
        if key in self.cart:
            del self.cart[key]
            self.save()

    def clear(self):
        self.session[settings.CART_SESSION_ID] = {}
        self.session.pop('promo_code_id', None)
        self.save()

    def _valid_variants(self):
        """Варианты из корзины, которые ещё существуют и продаются. Устаревшие позиции удаляются."""
        variants = list(
            Variant.objects.filter(pk__in=self.cart.keys(), product__is_active=True).select_related('product')
        )
        valid_keys = {str(variant.pk) for variant in variants}
        stale_keys = [key for key in self.cart if key not in valid_keys]
        if stale_keys:
            for key in stale_keys:
                del self.cart[key]
            self.save()
        return variants

    def __iter__(self):
        for variant in self._valid_variants():
            quantity = self.cart[str(variant.pk)]
            yield {
                'variant': variant,
                'product': variant.product,
                'quantity': quantity,
                'price': variant.product.price,
                'cost': variant.product.price * quantity,
            }

    def __len__(self):
        if not self.cart:
            return 0
        self._valid_variants()
        return sum(self.cart.values())

    def subtotal(self):
        return sum((item['cost'] for item in self), Decimal('0'))

    def get_promo_code(self):
        promo_id = self.session.get('promo_code_id')
        if not promo_id:
            return None
        return PromoCode.objects.filter(
            pk=promo_id,
            is_active=True,
            valid_until__gte=timezone.localdate()
        ).first()

    def set_promo_code(self, promo_code):
        self.session['promo_code_id'] = promo_code.pk
        self.save()

    def remove_promo_code(self):
        self.session.pop('promo_code_id', None)
        self.save()

    def get_card_percent(self):
        if self.user.is_authenticated and hasattr(self.user, 'discount_card') and self.user.discount_card.is_active:
            return self.user.discount_card.discount_percent
        return 0

    def get_discount_percent(self):
        promo_code = self.get_promo_code()
        promo_percent = promo_code.discount_percent if promo_code else 0
        return min(promo_percent + self.get_card_percent(), 90)

    def get_discount(self):
        return (self.subtotal() * self.get_discount_percent() / 100).quantize(Decimal('0.01'))

    def total(self):
        return self.subtotal() - self.get_discount()
