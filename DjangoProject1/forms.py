from django import forms
from bank.models import BankAccount
from django.contrib.auth.models import User


class TransactionForm(forms.Form):
    """Transfer uchun forma (boshqa hisobga pul o'tkazish)"""

    receiver_account_number = forms.ModelChoiceField(
        label="Qabul qiluvchi hisob raqami",
        queryset=BankAccount.objects.filter(is_active=True).select_related("user"),
        empty_label="Hisob raqamini tanlang",
        widget=forms.Select(attrs={
            "class": "form-select select2"
        })
    )

    amount = forms.DecimalField(
        label="Summa",
        min_value=0.01,
        widget=forms.NumberInput(attrs={
            "class": "form-control",
            "placeholder": "Miqdor"
        })
    )

    # Agar kerak bo'lsa, receiver va sender bir-birini tekshirish
    def clean_receiver_account_number(self):
        receiver = self.cleaned_data.get("receiver_account_number")
        if receiver.user.is_active is False:
            raise forms.ValidationError("Qabul qiluvchi faqat faol foydalanuvchi bo‘lishi kerak.")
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


class BankAccountForm(forms.ModelForm):
    """Bank hisoblari uchun forma (foydalanuvchi maydonlari alohida olinadi)"""

    class Meta:
        model = BankAccount
        fields = ['full_name', 'account_number', 'pin', 'balance', 'is_active']
        widgets = {
            'full_name': forms.TextInput(
                attrs={'class': 'form-control', 'placeholder': "To‘liq ism", 'required': True}),
            'account_number': forms.TextInput(
                attrs={'class': 'form-control', 'placeholder': "Hisob raqami", 'required': True}),
            'pin': forms.PasswordInput(
                attrs={'class': 'form-control', 'placeholder': "4 raqamli PIN", 'maxlength': 4, 'pattern': "[0-9]{4}",
                       'title': "PIN 4 raqamdan iborat bo‘lishi kerak", 'required': True}),
            'balance': forms.NumberInput(
                attrs={'class': 'form-control', 'placeholder': "Boshlang‘ich balans", 'min': 0, 'step': "0.01",
                       'required': True}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }
        labels = {
            'full_name': "To‘liq ism",
            'account_number': "Hisob raqami",
            'pin': "PIN-kod",
            'balance': "Boshlang‘ich balans",
            'is_active': "Faol hisob",
        }

    def clean_pin(self):
        pin = self.cleaned_data.get('pin')
        if not pin.isdigit() or len(pin) != 4:
            raise forms.ValidationError("PIN faqat 4 ta raqamdan iborat bo‘lishi kerak!")
        return pin

    def clean_balance(self):
        balance = self.cleaned_data.get('balance')
        if balance < 0:
            raise forms.ValidationError("Balans musbat bo‘lishi kerak!")
        return balance


class AddUserForm(forms.Form):
    full_name = forms.CharField(max_length=150, widget=forms.TextInput(attrs={'class': 'form-control'}))
    username = forms.CharField(max_length=150, widget=forms.TextInput(attrs={'class': 'form-control'}))
    password = forms.CharField(widget=forms.PasswordInput(attrs={'class': 'form-control'}))
    email = forms.EmailField(required=False, widget=forms.EmailInput(attrs={'class': 'form-control'}))
    pin = forms.CharField(max_length=6, min_length=4, widget=forms.PasswordInput(attrs={'class': 'form-control'}))
    account_number = forms.CharField(max_length=20, widget=forms.TextInput(attrs={'class': 'form-control'}))
    balance = forms.DecimalField(max_digits=12, decimal_places=2, widget=forms.NumberInput(attrs={'class': 'form-control'}))

    def clean_username(self):
        username = self.cleaned_data.get('username')
        if User.objects.filter(username=username).exists():
            raise forms.ValidationError("Bu username allaqachon mavjud.")
        return username