from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path, re_path
from django.views.generic import RedirectView
from django.views.static import serve

from users import views as user_views
from users.forms import LoginForm, StyledPasswordResetForm, StyledSetPasswordForm

urlpatterns = [
    path('admin/', admin.site.urls),
    path('i18n/', include('django.conf.urls.i18n')),  # the language switch posts to /i18n/setlang/
    path('', include('listings.urls')),
    path('wishlist/', include('cart.urls')),
    path('cart/', RedirectView.as_view(pattern_name='cart:detail', permanent=True)),  # old address
    path('chat/', include('chat.urls')),
    path('register/', user_views.register, name='register'),
    path('activate/<str:token>/', user_views.activate, name='activate'),
    path('login/', auth_views.LoginView.as_view(
        template_name='users/login.html',
        authentication_form=LoginForm,
        redirect_authenticated_user=True,
    ), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),

    # Forgot password: Django's built-in views, with our templates.
    path('password-reset/', auth_views.PasswordResetView.as_view(
        template_name='users/password_reset_form.html',
        email_template_name='users/password_reset_email.txt',
        subject_template_name='users/password_reset_subject.txt',
        form_class=StyledPasswordResetForm,
        extra_email_context={'reset_hours': settings.PASSWORD_RESET_TIMEOUT // 3600},
    ), name='password_reset'),
    path('password-reset/sent/', auth_views.PasswordResetDoneView.as_view(
        template_name='users/password_reset_done.html',
    ), name='password_reset_done'),
    path('password-reset/<uidb64>/<token>/', auth_views.PasswordResetConfirmView.as_view(
        template_name='users/password_reset_confirm.html',
        form_class=StyledSetPasswordForm,
    ), name='password_reset_confirm'),
    path('password-reset/complete/', auth_views.PasswordResetCompleteView.as_view(
        template_name='users/password_reset_complete.html',
    ), name='password_reset_complete'),
    path('profile/', user_views.profilepage, name='profile'),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)  # only adds a route when DEBUG is on

if not settings.DEBUG:
    # Uploaded photos on the real website. They are public: listings show them to every visitor.
    urlpatterns.append(re_path(
        r'^%s(?P<path>.*)$' % settings.MEDIA_URL.lstrip('/'), serve, {'document_root': settings.MEDIA_ROOT},
    ))
