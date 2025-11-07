from django.contrib.auth.models import User
from django.http import JsonResponse
from decimal import Decimal, InvalidOperation
from django.db.models import Q
from django.db import IntegrityError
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
from .forms import TransactionForm, WithdrawForm, DepositForm, BankAccountForm, AddUserForm
from django.views.decorators.csrf import csrf_exempt
from django.views.generic import ListView
import json
from django.contrib.auth import authenticate, login
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from DjangoProject1.utils.helpers import PAGINATION_AMOUNT_TRANSFER_HISTORY, pagination_counter
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Sum


class LoginView(View):
    template_name = "login.html"

    def get(self, request, *args, **kwargs):
        return render(request, self.template_name)

    def post(self, request, *args, **kwargs):
        account_number = request.POST.get("account_number")
        pin = request.POST.get("pin")

        try:
            account = BankAccount.objects.get(account_number=account_number, pin=pin)
            request.session["account_id"] = account.id
            # Agar so‘rov JSON/ajax bo‘lsa — JSON qaytaramiz
            if request.headers.get(
                    'x-requested-with') == 'XMLHttpRequest' or request.content_type == 'application/json':
                return JsonResponse({
                    "status": "ok",
                    "message": f"Xush kelibsiz, {account.full_name}!",
                    "redirect_url": redirect("dashboard", pk=account.user.id).url
                })
            # Aks holda an'anaviy redirect
            messages.success(request, f"Xush kelibsiz, {account.full_name}!")
            return redirect("dashboard", pk=account.user.id)

        except BankAccount.DoesNotExist:
            err_msg = "Hisob raqami yoki PIN noto‘g‘ri!"
            # JSON/ajax so'roviga xato JSON qaytarish
            if request.headers.get(
                    'x-requested-with') == 'XMLHttpRequest' or request.content_type == 'application/json':
                return JsonResponse({"status": "error", "message": err_msg}, status=400)
            # Aks holda an'anaviy messages bilan sahifani qayta yuklash
            messages.error(request, err_msg)
            return render(request, self.template_name)


login_view = LoginView.as_view()


class DashboardView(DetailView):
    model = User
    template_name = "dashboard.html"


home = DashboardView.as_view()


def is_ajax(request):
    return request.headers.get('x-requested-with') == 'XMLHttpRequest' or request.content_type == 'application/json'


# -------------------------------
# Bank Transfer
# -------------------------------
class BankTransferView(FormView):
    template_name = "bank_services/transfer.html"
    form_class = TransactionForm

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        account_id = self.request.session.get("account_id")
        if account_id:
            account = BankAccount.objects.get(id=account_id)
            if account:
                context["user"] = account.user
                context["accounts"] = BankAccount.objects.exclude(id=account_id).select_related("user").all()
        return context

    def form_valid(self, form):
        sender_id = self.request.session.get("account_id")
        if not sender_id:
            msg = _("Sessiya muddati tugagan. Qayta tizimga kiring.")
            if is_ajax(self.request):
                return JsonResponse({"success": False, "message": msg}, status=401)
            messages.error(self.request, msg)
            return redirect("login")

        receiver_id = form.cleaned_data.get("receiver_account_number")
        amount_input = form.cleaned_data.get("amount")

        # 1️⃣ Qabul qiluvchini bazadan olish
        receiver = BankAccount.objects.filter(id=receiver_id).select_related("user").first()
        if not receiver:
            msg = _("Qabul qiluvchi topilmadi.")
            if is_ajax(self.request):
                return JsonResponse({"success": False, "message": msg})
            messages.error(self.request, msg)
            return redirect("transfer", pk=sender_id)

        try:
            amount = Decimal(amount_input)
            if amount <= 0:
                raise ValueError
        except (InvalidOperation, TypeError, ValueError):
            msg = _("Noto‘g‘ri summa.")
            if is_ajax(self.request):
                return JsonResponse({"success": False, "message": msg})
            messages.error(self.request, msg)
            return redirect("transfer", pk=sender_id)

        try:
            with transaction.atomic():
                sender = BankAccount.objects.select_for_update().get(id=sender_id)

                # 2️⃣ Faollikni tekshirish
                if not sender.is_active:
                    msg = _("Sizning hisobingiz faol emas!")
                    if is_ajax(self.request):
                        return JsonResponse({"success": False, "message": msg})
                    messages.error(self.request, msg)
                    return redirect("transfer", pk=sender_id)

                if not receiver.is_active:
                    msg = _("Bu hisob faol emas!")
                    if is_ajax(self.request):
                        return JsonResponse({"success": False, "message": msg})
                    messages.error(self.request, msg)
                    return redirect("transfer", pk=sender_id)

                # 3️⃣ Balans yetarliligi
                if sender.balance < amount:
                    msg = _("Balansingizda yetarli mablag‘ mavjud emas!")
                    if is_ajax(self.request):
                        return JsonResponse({"success": False, "message": msg})
                    messages.error(self.request, msg)
                    return redirect("transfer", pk=sender_id)

                # 4️⃣ Transfer
                sender_balance_before = sender.balance
                receiver_balance_before = receiver.balance

                sender.balance -= amount
                receiver.balance += amount
                sender.save()
                receiver.save()

                TransactionHistory.objects.bulk_create([
                    TransactionHistory(
                        sender=sender, receiver=receiver, amount=amount,
                        action="transfer", balance_before=sender_balance_before,
                        balance_after=sender.balance
                    ),
                    TransactionHistory(
                        sender=sender, receiver=receiver, amount=amount,
                        action="receive", balance_before=receiver_balance_before,
                        balance_after=receiver.balance
                    )
                ])

        except BankAccount.DoesNotExist:
            msg = _("Qabul qiluvchi topilmadi.")
            if is_ajax(self.request):
                return JsonResponse({"success": False, "message": msg})
            messages.error(self.request, msg)
            return redirect("transfer", pk=sender_id)
        except Exception as e:
            msg = _(f"Xatolik yuz berdi: {str(e)}")
            if is_ajax(self.request):
                return JsonResponse({"success": False, "message": msg})
            messages.error(self.request, msg)
            return redirect("transfer", pk=sender_id)

        msg = _(f"{amount} $ {receiver.full_name} hisobiga muvaffaqiyatli o‘tkazildi!")
        if is_ajax(self.request):
            return JsonResponse({"success": True, "message": msg})
        messages.success(self.request, msg)
        return redirect("dashboard", pk=sender_id)


bank_transfer = BankTransferView.as_view()


# -------------------------------
# Deposit
# -------------------------------
class DepositView(FormView):
    template_name = "bank_services/deposit.html"
    form_class = DepositForm

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        account_id = self.request.session.get("account_id")
        if account_id:
            account = BankAccount.objects.select_related("user").filter(id=account_id).first()
            if account:
                context["user"] = account.user
        return context

    def form_valid(self, form):
        receiver_id = self.request.session.get("account_id")
        if not receiver_id:
            msg = _("Sessiya muddati tugagan. Qayta tizimga kiring.")
            if is_ajax(self.request):
                return JsonResponse({"success": False, "message": msg}, status=401)
            messages.error(self.request, msg)
            return redirect("login")

        try:
            amount = Decimal(form.cleaned_data.get("amount"))
            if amount <= 0:
                raise ValueError
        except (InvalidOperation, TypeError, ValueError):
            msg = _("Noto‘g‘ri summa!")
            if is_ajax(self.request):
                return JsonResponse({"success": False, "message": msg})
            messages.error(self.request, msg)
            return redirect("deposit", pk=receiver_id)

        with transaction.atomic():
            account = BankAccount.objects.select_for_update().get(id=receiver_id)
            balance_before = account.balance
            account.balance += amount
            account.save()

            TransactionHistory.objects.create(
                receiver=account,
                amount=amount,
                action="deposit",
                balance_before=balance_before,
                balance_after=account.balance
            )

        msg = _(f"Siz {amount} $ qo‘ydingiz!")
        if is_ajax(self.request):
            return JsonResponse({"success": True, "message": msg})
        messages.success(self.request, msg)
        return redirect("dashboard", pk=receiver_id)


deposit_money = DepositView.as_view()


# -------------------------------
# Withdraw
# -------------------------------
class WithdrawView(FormView):
    template_name = "bank_services/withdraw.html"
    form_class = WithdrawForm

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        account_id = self.request.session.get("account_id")
        if account_id:
            account = BankAccount.objects.select_related("user").filter(id=account_id).first()
            if account:
                context["user"] = account.user
        return context

    def form_valid(self, form):
        sender_id = self.request.session.get("account_id")
        if not sender_id:
            msg = _("Sessiya muddati tugagan. Qayta tizimga kiring.")
            if is_ajax(self.request):
                return JsonResponse({"success": False, "message": msg}, status=401)
            messages.error(self.request, msg)
            return redirect("login")

        try:
            amount = Decimal(form.cleaned_data.get("amount"))
            if amount <= 0:
                raise ValueError
        except (InvalidOperation, TypeError, ValueError):
            msg = _("Noto‘g‘ri summa!")
            if is_ajax(self.request):
                return JsonResponse({"success": False, "message": msg})
            messages.error(self.request, msg)
            return redirect("withdraw", pk=sender_id)

        with transaction.atomic():
            account = BankAccount.objects.select_for_update().get(id=sender_id)
            if account.balance < amount:
                msg = _("Balansingizda yetarli mablag‘ yo‘q!")
                if is_ajax(self.request):
                    return JsonResponse({"success": False, "message": msg})
                messages.error(self.request, msg)
                return redirect("withdraw", pk=sender_id)

            balance_before = account.balance
            account.balance -= amount
            account.save()

            TransactionHistory.objects.create(
                sender=account,
                amount=amount,
                action="withdraw",
                balance_before=balance_before,
                balance_after=account.balance
            )

        msg = _(f"Siz {amount} $ yechib oldingiz!")
        if is_ajax(self.request):
            return JsonResponse({"success": True, "message": msg})
        messages.success(self.request, msg)
        return redirect("dashboard", pk=sender_id)


withdraw_money = WithdrawView.as_view()


# -------------------------------
# Bank Admin (create account)
# -------------------------------
class BankAdminView(ListView):
    model = BankAccount
    template_name = "bank_admin.html"
    context_object_name = "accounts"
    paginate_by = PAGINATION_AMOUNT_TRANSFER_HISTORY

    def get(self, request, pk=None):
        if not request.user.is_staff:
            return redirect("dashboard")

        accounts = BankAccount.objects.all()
        context = {
            "accounts": accounts,
            "active_accounts": accounts.filter(is_active=True).count(),
            "inactive_accounts": accounts.filter(is_active=False).count(),
            "total_accounts": accounts.count(),
            "total_balance": accounts.aggregate(Sum('balance'))['balance__sum'] or 0,
            "form": BankAccountForm(),
            "user_pk": pk,  # kerak bo‘lsa template’da ishlatish uchun
        }
        return render(request, self.template_name, context)

    def post(self, request, pk=None):
        if not request.user.is_staff:
            return redirect("dashboard")

        form = BankAccountForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                username = form.cleaned_data.pop("username")
                password = form.cleaned_data.pop("password")
                email = form.cleaned_data.pop("email")
                user = User.objects.create_user(username=username, password=password, email=email)

                account = form.save(commit=False)
                account.user = user
                account.save()

            msg = f"{account.full_name} hisob muvaffaqiyatli yaratildi!"
            if is_ajax(request):
                return JsonResponse({"success": True, "message": msg})
            messages.success(request, msg)
            return redirect("bank_admin", pk=pk)
        else:
            accounts = BankAccount.objects.all()
            context = {
                "accounts": accounts,
                "active_accounts": accounts.filter(is_active=True).count(),
                "inactive_accounts": accounts.filter(is_active=False).count(),
                "total_accounts": accounts.count(),
                "total_balance": accounts.aggregate(Sum('balance'))['balance__sum'] or 0,
                "form": form,
                "user_pk": pk,
            }
            msg = _("Hisob yaratishda xatolik yuz berdi!")
            if is_ajax(request):
                return JsonResponse({"success": False, "message": msg, "errors": form.errors})
            messages.error(request, msg)
            return render(request, self.template_name, context)


bank_admin = BankAdminView.as_view()


# -------------------------------
# Add User
# -------------------------------
class AddUserView(ListView):
    template_name = 'add_user.html'
    model = BankAccount
    context_object_name = 'accounts'
    paginate_by = PAGINATION_AMOUNT_TRANSFER_HISTORY  # yoki o'zingiz belgilang

    def get_queryset(self):
        return BankAccount.objects.all().order_by('-id')  # so'nggi qo'shilganlar birinchi

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form'] = AddUserForm()
        return context

    def post(self, request, *args, **kwargs):
        form = AddUserForm(request.POST)
        if form.is_valid():
            username = form.cleaned_data['username']
            password = form.cleaned_data['password']
            email = form.cleaned_data['email']
            full_name = form.cleaned_data['full_name']
            account_number = form.cleaned_data['account_number']
            balance = form.cleaned_data['balance']
            pin = form.cleaned_data['pin']

            try:
                with transaction.atomic():
                    user = User.objects.create_user(
                        username=username,
                        password=password,
                        email=email
                    )

                    BankAccount.objects.create(
                        user=user,
                        account_number=account_number,
                        balance=balance,
                        pin=pin,
                        full_name=full_name
                    )

                messages.success(request, _("Foydalanuvchi muvaffaqiyatli qo‘shildi ✅"))
                return redirect('bank_admin')

            except IntegrityError:
                messages.error(request, _("Bu foydalanuvchi yoki hisob raqami allaqachon mavjud!"))

        else:
            messages.error(request, _("Formada xatolik yuz berdi!"))

        context = self.get_context_data()
        context['form'] = form
        return render(request, self.template_name, context)


add_bank_account = AddUserView.as_view()


class TransactionHistoryView(ListView):
    model = TransactionHistory
    template_name = "transaction_history.html"
    context_object_name = "transactions"
    paginate_by = PAGINATION_AMOUNT_TRANSFER_HISTORY

    def get_queryset(self):
        pk = self.kwargs.get("pk")
        account = get_object_or_404(BankAccount, pk=pk)

        transactions = (
            TransactionHistory.objects
            .filter(Q(sender=account) | Q(receiver=account))
            .select_related("sender", "receiver")
            .order_by("-created_at")
        )
        return transactions

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        pk = self.kwargs.get("pk")
        account = get_object_or_404(BankAccount, pk=pk)
        context["user"] = account

        updated_transactions = []
        for tx in context["transactions"]:
            tx_data = tx

            # Agar foydalanuvchi — yuboruvchi (sender)
            if tx.sender == account:
                tx_data.user_balance_before = tx.balance_before
                tx_data.user_balance_after = tx.balance_after

            # Agar foydalanuvchi — qabul qiluvchi (receiver)
            elif tx.receiver == account:
                # receiver uchun oldin/keyin balansni hisoblaymiz
                tx_data.user_balance_before = (
                    tx.balance_before + tx.amount if tx.balance_before is not None else None
                )
                tx_data.user_balance_after = (
                    tx.balance_after + tx.amount if tx.balance_after is not None else None
                )
            else:
                tx_data.user_balance_before = tx.balance_before
                tx_data.user_balance_after = tx.balance_after

            updated_transactions.append(tx_data)

        context["transactions"] = updated_transactions
        return context


transaction_history = TransactionHistoryView.as_view()


class ToggleAccountStatusView(LoginRequiredMixin, View):
    """AJAX orqali accountni aktiv/deaktiv holatga o‘tkazadi"""

    def post(self, request, pk):
        if not (request.user.is_staff or request.user.is_superuser):
            return JsonResponse({"error": _("Permission denied.")}, status=403)

        account = get_object_or_404(BankAccount, pk=pk)
        account.is_active = not account.is_active
        account.save()

        return JsonResponse({
            "success": True,
            "status": "active" if account.is_active else "inactive",
        })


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
