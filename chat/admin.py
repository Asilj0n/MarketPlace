from django.contrib import admin

from .models import Conversation, Message


class MessageInline(admin.TabularInline):
    model = Message
    extra = 0
    fields = ['created_at', 'sender', 'kind', 'listings', 'body']
    readonly_fields = ['created_at']
    raw_id_fields = ['listings']


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    list_display = ['__str__', 'updated_at']
    list_select_related = ['user1', 'user2']
    search_fields = ['user1__username', 'user2__username']
    inlines = [MessageInline]


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ['sender', 'conversation', 'kind', 'created_at']
    list_filter = ['kind']
    list_select_related = ['sender', 'conversation__user1', 'conversation__user2']
    search_fields = ['body', 'sender__username']
