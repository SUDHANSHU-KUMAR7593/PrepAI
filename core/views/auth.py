"""Authentication, landing, and profile views."""

from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from core.forms import ProfileForm, SignInForm, SignUpForm
from core.models import User


@require_GET
def index(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    return render(request, "index.html")


@require_http_methods(["GET", "POST"])
def auth_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    mode = request.GET.get("mode", "signin")
    if request.method == "POST":
        mode = request.POST.get("mode", "signin")
        if mode == "signup":
            raw_email = request.POST.get("email", "").strip()
            raw_password = request.POST.get("password", "")
            if not raw_email or not raw_password:
                messages.error(request, "Email and password are required.")
                return redirect(f"{reverse('auth')}?mode=signup")
            if len(raw_password) < 6:
                messages.error(request, "Password must be at least 6 characters.")
                return redirect(f"{reverse('auth')}?mode=signup")

            form = SignUpForm(request.POST)
            if not form.is_valid():
                messages.error(request, "Please provide a valid email and password (min 6 characters).")
                return redirect(f"{reverse('auth')}?mode=signup")

            try:
                user = User.objects.create_user(
                    email=form.cleaned_data["email"],
                    password=form.cleaned_data["password"],
                    full_name=form.cleaned_data["full_name"],
                )
                login(request, user)
                messages.success(request, "Account created. Welcome!")
                return redirect("dashboard")
            except IntegrityError:
                messages.error(request, "An account already exists for that email.")
        else:
            form = SignInForm(request.POST)
            if form.is_valid():
                email = form.cleaned_data["email"]
                password = form.cleaned_data["password"]
                user = User.objects.filter(email=email).first()
                if user and user.is_active and user.check_password(password):
                    login(request, user)
                    messages.success(request, "Signed in.")
                    next_url = request.POST.get("next") or request.GET.get("next")
                    if next_url and url_has_allowed_host_and_scheme(
                        next_url, allowed_hosts={request.get_host()}
                    ):
                        return redirect(next_url)
                    return redirect("dashboard")
            messages.error(request, "Invalid email or password.")

    return render(request, "auth.html", {"mode": mode})


@require_POST
def logout_view(request):
    logout(request)
    messages.success(request, "Signed out.")
    return redirect("index")


@login_required
@require_http_methods(["GET", "POST"])
def profile(request):
    if request.method == "POST":
        form = ProfileForm(request.POST)
        if form.is_valid():
            request.user.full_name = form.cleaned_data["full_name"]
            request.user.target_role = form.cleaned_data["target_role"]
            request.user.save(update_fields=["full_name", "target_role", "updated_at"])
            messages.success(request, "Profile updated.")
            return redirect("profile")
        messages.error(request, "Please check your profile inputs.")
    return render(request, "profile.html")

