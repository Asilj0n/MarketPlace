from django.urls import path

from . import views

app_name = 'cart'

urlpatterns = [
    path('', views.cart_detail, name='detail'),
    path('add/<int:pk>/', views.add_to_cart, name='add'),
    path('remove/<int:pk>/', views.remove_from_cart, name='remove'),
    path('remove-unavailable/', views.remove_unavailable, name='remove_unavailable'),
]
