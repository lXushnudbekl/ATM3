from django.contrib.auth.models import User
from django.http import JsonResponse
from decimal import Decimal, InvalidOperation
from django.db import transaction
from django.views.generic.edit import FormView
from django.views.generic import DetailView, TemplateView
from django.utils.translation import gettext_lazy as _
from django.views import View
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from bank.models import BankAccount, TransactionHistory
from datetime import datetime
from django.utils import timezone
from .forms import TransactionForm, WithdrawForm, DepositForm
from django.views.decorators.csrf import csrf_exempt
from django.views.generic import ListView
import json
from django.contrib.auth import authenticate, login
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from DjangoProject1.utils.helpers import PAGINATION_AMOUNT_TRANSFER_HISTORY,pagination_counter



class LoginView(View):
    template_name = "login.html"

    def get(self, request, *args, **kwargs):
        # Login sahifasini ochish
        return render(request, self.template_name)

    def post(self, request, *args, **kwargs):
        account_number = request.POST.get("account_number")
        pin = request.POST.get("pin")

        try:
            account = BankAccount.objects.get(account_number=account_number, pin=pin)
            # Agar topilsa, sessiyaga saqlaymiz
            request.session["account_id"] = account.id
            messages.success(request, f"Welcome, {account.full_name}!")
            return redirect("dashboard", pk=account.user.id)
        except BankAccount.DoesNotExist:
            messages.error(request, "Invalid account number or PIN!")
            return render(request, self.template_name)


login_view = LoginView.as_view()


class DashboardView(DetailView):
    model = User
    template_name = "dashboard.html"



home = DashboardView.as_view()


class BankTransferView(DetailView):
    template_name = "bank_services/transfer.html"
    form_class = TransactionForm

    def form_valid(self, form):
        sender_id = self.request.session.get("account_id")
        if not sender_id:
            messages.error(self.request, _("Sessiya muddati tugagan. Qaytadan tizimga kiring."))
            return redirect("login")

        # amount va receiver obyektini aniqlash
        receiver = form.cleaned_data.get(
            "receiver_account_number")  # clean() qaytargan BankAccount obyekti bo'lsa yaxshi
        amount = form.cleaned_data.get("amount")

        # ensure amount is Decimal
        try:
            amount = Decimal(amount)
        except (InvalidOperation, TypeError):
            messages.error(self.request, _("Noto'g'ri summa"))
            return redirect("transfer", pk=sender_id)

        if amount <= 0:
            messages.error(self.request, _("Summa musbat bo'lishi kerak"))
            return redirect("transfer", pk=sender_id)

        # LOCK sender and receiver rows to avoid race conditions
        try:
            with transaction.atomic():
                sender = BankAccount.objects.select_for_update().get(id=sender_id)
                # If receiver is a BankAccount returned from clean(), keep it; otherwise fetch
                if isinstance(receiver, BankAccount):
                    receiver = BankAccount.objects.select_for_update().get(id=receiver.id)
                else:
                    receiver = BankAccount.objects.select_for_update().get(account_number=receiver)

                if sender.balance < amount:
                    messages.error(self.request, _("Balansingizda yetarli mablag‘ mavjud emas!"))
                    return redirect("transfer", pk=sender_id)

                # Update balances
                sender.balance = sender.balance - amount
                receiver.balance = receiver.balance + amount

                # Save changes
                sender.save()
                receiver.save()

                # Create transaction history
                TransactionHistory.objects.create(
                    sender=sender,
                    receiver=receiver,
                    amount=amount,
                    action="transfer"
                )
        except BankAccount.DoesNotExist:
            messages.error(self.request, _("Qabul qiluvchi topilmadi"))
            return redirect("transfer", pk=sender_id)

        messages.success(self.request, _(f"{amount} so'm {receiver.full_name} hisobiga muvaffaqiyatli o'tkazildi!"))
        return redirect("dashboard", pk=sender_id)


bank_transfer = BankTransferView.as_view()


class TransactionHistoryView(ListView):
    model = TransactionHistory
    template_name = "transaction_history.html"
    context_object_name = "transactions"
    paginate_by = PAGINATION_AMOUNT_TRANSFER_HISTORY

    def get_queryset(self):
        pk = self.kwargs.get("pk")
        account = get_object_or_404(BankAccount, pk=pk)

        # Foydalanuvchining barcha tranzaksiyalari (jo‘natuvchi yoki qabul qiluvchi sifatida)
        transactions = (
            TransactionHistory.objects.filter(sender=account)
            .union(TransactionHistory.objects.filter(receiver=account))
            .order_by("-created_at")
        )
        return transactions

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        pk = self.kwargs.get("pk")
        account = get_object_or_404(BankAccount, pk=pk)

        # Asosiy account (tranzaksiya uchun)
        context["object"] = account

        # Navbar uchun (masalan, session’dagi user)
        if "account_id" in self.request.session:
            current_account = BankAccount.objects.get(id=self.request.session["account_id"])
            context["current_account"] = current_account
        else:
            context["current_account"] = None

        # Pagination uchun
        context["start_count"] = pagination_counter(self) if hasattr(self, "pagination_counter") else None

        return context


transaction_history = TransactionHistoryView.as_view()


class WithdrawView(FormView):
    template_name = "bank_services/withdraw.html"
    form_class = WithdrawForm

    def form_valid(self, form):
        sender_id = self.request.session.get("account_id")
        if not sender_id:
            messages.error(self.request, _("Sessiya muddati tugagan. Qayta kiring."))
            return redirect("login")

        amount = form.cleaned_data.get("amount")

        try:
            amount = Decimal(amount)
        except (InvalidOperation, TypeError):
            messages.error(self.request, _("Noto'g'ri summa!"))
            return redirect("withdraw", pk=sender_id)

        if amount <= 0:
            messages.error(self.request, _("Summa musbat bo‘lishi kerak"))
            return redirect("withdraw", pk=sender_id)

        with transaction.atomic():
            account = BankAccount.objects.select_for_update().get(id=sender_id)

            if account.balance < amount:
                messages.error(self.request, _("Balansingizda yetarli mablag‘ yo‘q!"))
                return redirect("withdraw", pk=sender_id)

            account.balance -= amount
            account.save()

            TransactionHistory.objects.create(
                sender=account,
                amount=amount,
                action="withdraw"
            )

        messages.success(self.request, _(f"Siz {amount} $ yechib oldingiz!"))
        return redirect("dashboard", pk=sender_id)


withdraw_money = WithdrawView.as_view()


class DepositView(FormView):
    template_name = "bank_services/deposit.html"
    form_class = DepositForm

    def form_valid(self, form):
        receiver_id = self.request.session.get("account_id")
        if not receiver_id:
            messages.error(self.request, _("Sessiya muddati tugagan. Qayta kiring."))
            return redirect("login")

        amount = form.cleaned_data.get("amount")

        try:
            amount = Decimal(amount)
        except (InvalidOperation, TypeError):
            messages.error(self.request, _("Noto'g'ri summa!"))
            return redirect("deposit", pk=receiver_id)

        if amount <= 0:
            messages.error(self.request, _("Summa musbat bo‘lishi kerak"))
            return redirect("deposit", pk=receiver_id)

        with transaction.atomic():
            account = BankAccount.objects.select_for_update().get(id=receiver_id)
            account.balance += amount
            account.save()

            TransactionHistory.objects.create(
                receiver=account,
                amount=amount,
                action="deposit"
            )

        messages.success(self.request, _(f"Siz {amount} $ qo‘ydingiz!"))
        return redirect("dashboard", pk=receiver_id)


deposit_money = DepositView.as_view()


@method_decorator(csrf_protect, name='dispatch')
class AdminModalLoginView(View):
    """
    AJAX orqali admin modal login.
    Faqat POST so‘rovni qabul qiladi.
    """

    def post(self, request, *args, **kwargs):
        # JSON o‘qish
        try:
            data = json.loads(request.body.decode('utf-8'))
        except Exception:
            return JsonResponse({'success': False, 'error': 'Invalid request format.'}, status=400)

        username = data.get('username', '').strip()
        password = data.get('password', '')

        if not username or not password:
            return JsonResponse({'success': False, 'error': 'Iltimos barcha maydonlarni to‘ldiring.'}, status=400)

        # Foydalanuvchini tekshirish
        user = authenticate(request, username=username, password=password)
        if user is None:
            return JsonResponse({'success': False, 'error': 'Username yoki parol noto‘g‘ri.'}, status=401)

        # Faqat superuserga ruxsat
        if not user.is_superuser:
            return JsonResponse({'success': False, 'error': 'Foydalanuvchi admin emas.'}, status=403)

        # Sessiyani yaratish
        login(request, user)

        # Redirect manzil (masalan: Django admin sahifasi)
        redirect_url = reverse('admin:index')

        return JsonResponse({
            'success': True,
            'message': 'Admin sifatida muvaffaqiyatli tizimga kirdingiz.',
            'redirect': redirect_url
        })


@method_decorator(csrf_exempt, name="dispatch")
class AdminModalLoginView(View):
    """
    Admin modal orqali AJAX login qilish.
    Admin bo‘lsa, barcha kartalarni JSON shaklda qaytaradi.
    """

    def post(self, request):
        try:
            data = json.loads(request.body.decode("utf-8"))
        except json.JSONDecodeError:
            return JsonResponse({"success": False, "error": "Invalid request format"}, status=400)

        username = data.get("username")
        password = data.get("password")

        if not username or not password:
            return JsonResponse({"success": False, "error": "Iltimos, username va parolni kiriting."}, status=400)

        user = authenticate(request, username=username, password=password)
        if user is None:
            return JsonResponse({"success": False, "error": "Noto‘g‘ri username yoki parol."}, status=401)

        if not user.is_superuser:
            return JsonResponse({"success": False, "error": "Foydalanuvchi admin emas."}, status=403)

        # ✅ Admin sifatida tizimga kiritamiz
        login(request, user)

        # 🔹 Barcha kartalarni JSON shaklida qaytaramiz
        accounts = list(BankAccount.objects.values("id", "full_name", "account_number", "balance", "is_active"))
        return JsonResponse(
            {"success": True, "message": "Admin sifatida muvaffaqiyatli kirdingiz.", "cards": accounts},
            status=200,
        )


@method_decorator(csrf_exempt, name="dispatch")
class ToggleCardStatusView(View):
    """
    BankAccount obyektini aktiv/deaktiv qilish uchun API.
    """

    def post(self, request, pk):
        try:
            account = BankAccount.objects.get(pk=pk)
        except BankAccount.DoesNotExist:
            return JsonResponse({"success": False, "error": "Karta topilmadi."}, status=404)

        # 🔁 Holatini almashtiramiz
        account.is_active = not account.is_active
        account.save()

        return JsonResponse(
            {
                "success": True,
                "new_status": account.is_active,
                "message": f"Karta {'aktiv' if account.is_active else 'deaktiv'} qilindi.",
            },
            status=200,
        )
