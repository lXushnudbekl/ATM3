from django.contrib.auth.models import User
from django.db import models


class BankAccount(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="bank_account", default="")
    account_number = models.CharField(max_length=20, unique=True)
    pin = models.CharField(max_length=4)
    full_name = models.CharField(max_length=100, blank=True, null=True)
    balance = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    is_active = models.BooleanField(default=True)  # 🔹 yangi maydon

    def __str__(self):
        return f"{self.full_name or self.user.username} ({self.account_number})"


class TransactionHistory(models.Model):
    ACTION_CHOICES = [
        ("deposit", "Deposit"),
        ("withdraw", "Withdraw"),
        ("transfer", "Transfer"),
    ]

    sender = models.ForeignKey(
        BankAccount, on_delete=models.SET_NULL, null=True, blank=True, related_name="sent_transactions"
    )
    receiver = models.ForeignKey(
        BankAccount, on_delete=models.SET_NULL, null=True, blank=True, related_name="received_transactions"
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    action = models.CharField(max_length=20, choices=ACTION_CHOICES)
    balance_before = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    balance_after = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.action.title()} - {self.amount}$ ({self.created_at.strftime('%Y-%m-%d %H:%M')})"
