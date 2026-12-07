from django.urls import path

from . import views

app_name = 'chat'

urlpatterns = [
    path('', views.inbox, name='inbox'),
    path('<int:pk>/', views.conversation_detail, name='conversation'),
    path('<int:pk>/new/', views.new_messages, name='new_messages'),
    path('start/<int:listing_pk>/', views.start_conversation, name='start'),
]
