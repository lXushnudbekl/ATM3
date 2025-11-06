from django.contrib import admin
from django.urls import path
from . import views
from .views import login_view, bank_transfer, transaction_history, withdraw_money, deposit_money, AdminModalLoginView, \
    ToggleCardStatusView, bank_admin, ToggleAccountStatusView, add_bank_account

urlpatterns = [
    path("admin/", admin.site.urls),

    # Auth routes
    path("", login_view, name="login"),
    path("logout/", login_view, name="logout"),
    path('accounts/add/', add_bank_account, name='add_user'),

    path("<int:pk>/accounts/profile/bank_admin/", bank_admin, name="bank_admin"),
    path("toggle-status/<int:pk>/", ToggleAccountStatusView.as_view(), name="toggle_account_status"),

    # Dashboard
    path("<int:pk>/accounts/profile/", views.home, name="dashboard"),

    # Bank operations
    path("<int:pk>/accounts/profile/transfer/", bank_transfer, name="transfer"),
    path("<int:pk>/accounts/profile/withdraw/", withdraw_money, name="withdraw"),
    path("<int:pk>/accounts/profile/deposit/", deposit_money, name="deposit"),

    # Transaction History
    path("<int:pk>/accounts/profile/history/", transaction_history, name="transaction_history"),
    path("ajax/admin-login/", AdminModalLoginView.as_view(), name="admin_modal_login"),
    path("toggle-card-status/<int:pk>/", ToggleCardStatusView.as_view(), name="toggle_card_status"),

]
