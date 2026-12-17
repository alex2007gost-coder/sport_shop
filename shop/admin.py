from django.contrib import admin
from .models import Category, Brand, Goal, Product, Variant, PromoCode, DiscountCard, Order, OrderItem


class VariantInline(admin.TabularInline):
    model = Variant
    extra = 1


class ProductAdmin(admin.ModelAdmin):
    list_display = ('name', 'category', 'brand', 'price', 'is_active')
    list_filter = ('category', 'brand', 'is_active')
    search_fields = ('name',)
    filter_horizontal = ('goals',)
    inlines = [VariantInline]


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0


class OrderAdmin(admin.ModelAdmin):
    list_display = ('pk', 'user', 'status', 'total', 'created_at')
    list_filter = ('status',)
    inlines = [OrderItemInline]


admin.site.register(Category)
admin.site.register(Brand)
admin.site.register(Goal)
admin.site.register(Product, ProductAdmin)
admin.site.register(PromoCode)
admin.site.register(DiscountCard)
admin.site.register(Order, OrderAdmin)
