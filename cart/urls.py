from django.urls import path

from . import views

app_name = 'cart'

urlpatterns = [
    path('', views.cart_detail, name='detail'),
    path('add/<int:pk>/', views.add_to_cart, name='add'),
    path('remove/<int:pk>/', views.remove_from_cart, name='remove'),
    path('buy/<int:pk>/', views.request_item, name='request'),
    path('buy-from/<int:seller_pk>/', views.request_bundle, name='request_bundle'),
    path('clear-sold/', views.clear_sold, name='clear_sold'),
]
