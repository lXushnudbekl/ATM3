from django import forms
from bank.models import BankAccount


class TransactionForm(forms.Form):
    """Transfer uchun forma (boshqa hisobga pul o'tkazish)"""
    receiver_account_number = forms.CharField(
        label="Receiver Account Number",
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "Enter receiver account number",
        })
    )
    amount = forms.DecimalField(
        label="Amount",
        min_value=0.01,
        widget=forms.NumberInput(attrs={
            "class": "form-control",
            "placeholder": "Enter amount",
        })
    )

    def clean_receiver_account_number(self):
        account_number = self.cleaned_data.get("receiver_account_number")
        try:
            receiver = BankAccount.objects.get(account_number=account_number)
        except BankAccount.DoesNotExist:
            raise forms.ValidationError("Bunday hisob raqami mavjud emas.")
        return receiver


class WithdrawForm(forms.Form):
    """Pul yechish uchun forma"""
    amount = forms.DecimalField(
        label="Amount",
        min_value=0.01,
        widget=forms.NumberInput(attrs={
            "class": "form-control",
            "placeholder": "Enter amount to withdraw",
        })
    )


class DepositForm(forms.Form):
    """Pul qo‘yish uchun forma"""
    amount = forms.DecimalField(
        label="Amount",
        min_value=0.01,
        widget=forms.NumberInput(attrs={
            "class": "form-control",
            "placeholder": "Enter amount to deposit",
        })
    )
