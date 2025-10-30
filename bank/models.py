from django.contrib.auth.models import User
from django.db import models


class BankAccount(models.Model):
    account_number = models.CharField(max_length=20, unique=True)
    pin = models.CharField(max_length=4)
    full_name = models.CharField(max_length=100, blank=True, null=True)
    balance = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    is_active = models.BooleanField(default=True)  # 🔹 yangi maydon

    def __str__(self):
        return f"{self.full_name} ({self.account_number})"


class TransactionHistory(models.Model):
    """Pul o‘tkazmalar, yechish va qo‘yish tarixi"""
    sender = models.ForeignKey(
        BankAccount,
        on_delete=models.CASCADE,
        related_name="sent_transactions",
        null=True, blank=True
    )
    receiver = models.ForeignKey(
        BankAccount,
        on_delete=models.CASCADE,
        related_name="received_transactions",
        null=True, blank=True
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)

    ACTION_CHOICES = [
        ("transfer", "Transfer Money"),
        ("withdraw", "Withdraw Cash"),
        ("deposit", "Deposit Money"),
    ]
    action = models.CharField(max_length=20, choices=ACTION_CHOICES, default="transfer")

    def __str__(self):
        if self.action == "transfer":
            return f"{self.sender.full_name} → {self.receiver.full_name} ({self.amount} so'm)"
        elif self.action == "withdraw":
            return f"{self.sender.full_name} withdrew {self.amount} so'm"
        elif self.action == "deposit":
            return f"{self.receiver.full_name} deposited {self.amount} so'm"
        return str(self.id)
