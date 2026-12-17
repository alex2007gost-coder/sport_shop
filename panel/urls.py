from django.urls import path
from . import views

urlpatterns = [
    path('', views.DashboardView.as_view(), name='panel_dashboard'),

    path('orders/', views.OrderListView.as_view(), name='panel_orders'),
    path('order/<int:pk>/', views.OrderDetailView.as_view(), name='panel_order_detail'),

    path('products/', views.ProductListView.as_view(), name='panel_products'),
    path('product/<int:pk>/', views.ProductDetailView.as_view(), name='panel_product_detail'),
    path('product/add/', views.ProductCreateView.as_view(), name='panel_product_add'),
    path('product/<int:pk>/edit/', views.ProductUpdateView.as_view(), name='panel_product_edit'),
    path('product/<int:pk>/delete/', views.ProductDeleteView.as_view(), name='panel_product_delete'),

    path('product/<int:product_id>/variant/add/', views.VariantCreateView.as_view(), name='panel_variant_add'),
    path('variant/<int:pk>/edit/', views.VariantUpdateView.as_view(), name='panel_variant_edit'),
    path('variant/<int:pk>/delete/', views.VariantDeleteView.as_view(), name='panel_variant_delete'),

    path('categories/', views.CategoryListView.as_view(), name='panel_categories'),
    path('category/add/', views.CategoryCreateView.as_view(), name='panel_category_add'),
    path('category/<int:pk>/edit/', views.CategoryUpdateView.as_view(), name='panel_category_edit'),
    path('category/<int:pk>/delete/', views.CategoryDeleteView.as_view(), name='panel_category_delete'),

    path('brands/', views.BrandListView.as_view(), name='panel_brands'),
    path('brand/add/', views.BrandCreateView.as_view(), name='panel_brand_add'),
    path('brand/<int:pk>/edit/', views.BrandUpdateView.as_view(), name='panel_brand_edit'),
    path('brand/<int:pk>/delete/', views.BrandDeleteView.as_view(), name='panel_brand_delete'),

    path('goals/', views.GoalListView.as_view(), name='panel_goals'),
    path('goal/add/', views.GoalCreateView.as_view(), name='panel_goal_add'),
    path('goal/<int:pk>/edit/', views.GoalUpdateView.as_view(), name='panel_goal_edit'),
    path('goal/<int:pk>/delete/', views.GoalDeleteView.as_view(), name='panel_goal_delete'),

    path('promocodes/', views.PromoCodeListView.as_view(), name='panel_promocodes'),
    path('promocode/add/', views.PromoCodeCreateView.as_view(), name='panel_promocode_add'),
    path('promocode/<int:pk>/edit/', views.PromoCodeUpdateView.as_view(), name='panel_promocode_edit'),
    path('promocode/<int:pk>/delete/', views.PromoCodeDeleteView.as_view(), name='panel_promocode_delete'),

    path('cards/', views.DiscountCardListView.as_view(), name='panel_cards'),
    path('card/add/', views.DiscountCardCreateView.as_view(), name='panel_card_add'),
    path('card/<int:pk>/edit/', views.DiscountCardUpdateView.as_view(), name='panel_card_edit'),
    path('card/<int:pk>/delete/', views.DiscountCardDeleteView.as_view(), name='panel_card_delete'),

    path('users/', views.UserListView.as_view(), name='panel_users'),
    path('user/add/', views.UserCreateView.as_view(), name='panel_user_add'),
    path('user/<int:pk>/edit/', views.UserUpdateView.as_view(), name='panel_user_edit'),
]
