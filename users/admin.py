from django.contrib import admin

from .models import PendingRegistration, Profile


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ['user', 'campus', 'whatsapp_number']
    list_filter = ['campus']
    search_fields = ['user__username', 'user__email', 'whatsapp_number']


@admin.register(PendingRegistration)
class PendingRegistrationAdmin(admin.ModelAdmin):
    """Sign-ups that haven't verified their email yet."""
    list_display = ['username', 'email', 'campus', 'created_at']
    search_fields = ['username', 'email']
    exclude = ['password', 'token_hash']
