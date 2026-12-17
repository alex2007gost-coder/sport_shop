from django.urls import path
from . import views

urlpatterns = [
    path('', views.index_view, name='index'),
    path('contacts/', views.contacts_view, name='contacts'),
    path('signup/', views.SignUpView.as_view(), name='signup'),
    path('role-redirect/', views.RoleBasedRedirectView.as_view(), name='role_redirect'),

    path('catalog/', views.CatalogView.as_view(), name='catalog'),
    path('product/<int:pk>/', views.ProductDetailView.as_view(), name='product_detail'),

    path('cart/', views.CartView.as_view(), name='cart'),
    path('cart/update/<int:variant_id>/', views.cart_update, name='cart_update'),
    path('cart/remove/<int:variant_id>/', views.cart_remove, name='cart_remove'),
    path('cart/promo/', views.promo_apply, name='promo_apply'),
    path('cart/promo/remove/', views.promo_remove, name='promo_remove'),
    path('checkout/', views.CheckoutView.as_view(), name='checkout'),

    path('account/', views.AccountView.as_view(), name='account'),
    path('account/order/<int:pk>/', views.OrderDetailView.as_view(), name='order_detail'),
    path('account/logout/', views.LogoutConfirmView.as_view(), name='logout_confirm'),
]
