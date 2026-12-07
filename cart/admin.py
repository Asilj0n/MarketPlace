from django.contrib import admin

from .models import CartItem


@admin.register(CartItem)
class CartItemAdmin(admin.ModelAdmin):
    list_display = ['user', 'listing', 'added_at']
    list_select_related = ['user', 'listing']
    search_fields = ['user__username', 'listing__title']
