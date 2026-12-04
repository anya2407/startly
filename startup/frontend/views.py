from django.shortcuts import render, redirect
from django.views import View
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.http import Http404

from student.models import Student
from startups.models import JobOpening, Startup
from fundraising.models import FundraisingProfile
from investors.models import InvestorProfile
from investors.serializers import InvestorProfileSerializer


def has_student_profile(user):
    return Student.objects.filter(user=user).exists()


def has_startup_profile(user):
    return Startup.objects.filter(owner=user).exists()


def has_investor_profile(user):
    return InvestorProfile.objects.filter(user=user).exists()


class HomeView(View):

    def get(self, request):

        if not request.user.is_authenticated:
            return redirect("/login/")

        if Student.objects.filter(user=request.user).exists():
            return redirect("/student/")

        if Startup.objects.filter(owner=request.user).exists():
            return redirect("/startup-dashboard/")

        if has_investor_profile(request.user):
            return redirect("/investor-dashboard/")

        return redirect("/login/")

class StudentDashboardView(LoginRequiredMixin, View):
    login_url = "/login/"

    def get(self, request):
        if has_startup_profile(request.user):
            return redirect("/startup-dashboard/")
        if has_investor_profile(request.user):
            return redirect("/investor-dashboard/")
        student = Student.objects.filter(user=request.user).first()
        if student is None:
            return redirect("/login/")
        return render(
            request,
            "frontend/student_dashboard.html",
            {
                "student_id": student.id,
                "welcome_name": request.user.get_full_name() or request.user.username,
            }
        )


class StudentProfileView(LoginRequiredMixin, View):
    login_url = "/login/"

    def get(self, request, student_id):
        if has_investor_profile(request.user):
            return redirect("/investor-dashboard/")
        if not has_startup_profile(request.user) and not has_student_profile(request.user):
            return redirect("/login/")
        if not Student.objects.filter(pk=student_id).exists():
            raise Http404("Student profile not found")
        viewer_startup = Startup.objects.filter(owner=request.user).first()

        return render(
            request,
            "frontend/student_profile.html",
            {
                "student_id": student_id,
                "is_profile_owner": Student.objects.filter(
                    pk=student_id,
                    user=request.user
                ).exists(),
                "can_match_student": viewer_startup is not None,
                "matching_startup_id": (
                    viewer_startup.id if viewer_startup is not None else None
                ),
            }
        )


class StartupListView(LoginRequiredMixin, View):
    login_url = "/login/"

    def get(self, request):
        if has_startup_profile(request.user):
            return redirect("/students/")
        if has_investor_profile(request.user):
            return redirect("/investor-dashboard/")
        if not has_student_profile(request.user):
            return redirect("/login/")
        return render(
            request,
            "frontend/startups.html"
        )


class StartupDetailView(LoginRequiredMixin, View):
    login_url = "/login/"
    def get(self, request, startup_id):
        if has_startup_profile(request.user):
            return redirect("/students/")
        if has_investor_profile(request.user):
            return redirect("/investor-dashboard/")
        if not has_student_profile(request.user):
            return redirect("/login/")
        return render(
            request,
            "frontend/startup_detail.html",
            {
                "startup_id": startup_id,
                "can_bookmark_startup": has_student_profile(request.user),
            },
        )


class JobListView(LoginRequiredMixin, View):
    login_url = "/login/"
    def get(self, request):
        if has_startup_profile(request.user):
            return redirect("/students/")
        if has_investor_profile(request.user):
            return redirect("/investor-dashboard/")
        if not has_student_profile(request.user):
            return redirect("/login/")
        return render(request, "frontend/jobs.html")

class JobDetailView(LoginRequiredMixin, View):
    login_url = "/login/"
    def get(self, request, job_id):
        if has_startup_profile(request.user):
            return redirect("/students/")
        if has_investor_profile(request.user):
            return redirect("/investor-dashboard/")
        if not has_student_profile(request.user):
            return redirect("/login/")
        student_id = Student.objects.filter(
            user=request.user
        ).values_list("id", flat=True).first()
        return render(
            request,
            "frontend/job_detail.html",
            {
                "job_id": job_id,
                "student_id": student_id,
            },
        )


class StudentDirectoryView(LoginRequiredMixin, View):
    login_url = "/login/"

    def get(self, request):
        if has_investor_profile(request.user):
            return redirect("/investor-dashboard/")
        if not has_startup_profile(request.user):
            return redirect("/student/")
        return render(request, "frontend/student_directory.html")


class StartupDashboardView(LoginRequiredMixin, View):
    login_url = "/login/"
    def get(self, request):
        if has_investor_profile(request.user):
            return redirect("/investor-dashboard/")
        startup = Startup.objects.filter(owner=request.user).first()
        if startup is None:
            return redirect("/student/")
        return render(
            request,
            "frontend/startup_dashboard.html",
            {"welcome_name": startup.name},
        )


class ProfilePageView(LoginRequiredMixin, View):
    login_url = "/login/"

    def get(self, request):
        student = Student.objects.filter(user=request.user).first()
        if student:
            return render(
                request,
                "frontend/student_profile.html",
                {
                    "student_id": student.id,
                    "is_profile_owner": True,
                },
            )

        startup = Startup.objects.filter(owner=request.user).first()
        if startup:
            return render(request, "frontend/startup_profile.html")

        investor = InvestorProfile.objects.filter(user=request.user).first()
        if investor:
            return render(request, "frontend/investor_profile.html")

        return redirect("/login/")


class NotificationsPageView(LoginRequiredMixin, View):
    login_url = "/login/"

    def get(self, request):
        if not (
            has_student_profile(request.user)
            or has_startup_profile(request.user)
            or has_investor_profile(request.user)
        ):
            return redirect("/login/")
        return render(request, "frontend/notifications.html")


class AnalyticsPageView(LoginRequiredMixin, View):
    login_url = "/login/"

    def get(self, request):
        if not (
            has_student_profile(request.user)
            or has_startup_profile(request.user)
            or has_investor_profile(request.user)
        ):
            return redirect("/login/")
        return render(request, "frontend/analytics.html")


class ProfileEngagementPageView(LoginRequiredMixin, View):
    login_url = "/login/"

    def get(self, request):
        if has_student_profile(request.user) or has_startup_profile(request.user):
            return render(request, "frontend/profile_engagement.html")
        raise Http404("Profile engagement is available to student and startup owners.")


class BookmarkedProfilesPageView(LoginRequiredMixin, View):
    login_url = "/login/"

    def get(self, request):
        if not (
            has_student_profile(request.user)
            or has_startup_profile(request.user)
        ):
            raise Http404("Bookmarks are available to student and startup accounts.")
        return render(
            request,
            "frontend/bookmarked_profiles.html",
            {
                "bookmark_profile_type": (
                    "startup"
                    if has_student_profile(request.user)
                    else "student"
                ),
            },
        )


class StartupApplicationsView(LoginRequiredMixin, View):
    login_url = "/login/"
    def get(self, request, startup_id):
        if not Startup.objects.filter(
            owner=request.user,
            id=startup_id
        ).exists():
            return redirect("/startup-dashboard/")
        return render(
            request,
            "frontend/startup_applications.html",
            {"startup_id": startup_id},
        )


class StartupInvestmentInterestRequestsPageView(LoginRequiredMixin, View):
    login_url = "/login/"

    def get(self, request):
        if not has_startup_profile(request.user):
            if has_investor_profile(request.user):
                return redirect("/investor-dashboard/")
            return redirect("/student/")
        return render(request, "frontend/startup_investor_requests.html")


class StartupJobDetailView(LoginRequiredMixin, View):
    login_url = "/login/"

    def get(self, request, startup_id, job_id):
        job = JobOpening.objects.filter(
            id=job_id,
            startup_id=startup_id,
            startup__owner=request.user,
        ).first()
        if job is None:
            raise Http404("Job opening not found.")
        return render(
            request,
            "frontend/startup_applications.html",
            {
                "startup_id": startup_id,
                "job_id": job_id,
            },
        )


class FundraisingProfileView(LoginRequiredMixin, View):
    login_url = "/login/"

    def get(self, request):
        if has_investor_profile(request.user):
            return redirect("/investor-dashboard/")
        if not has_startup_profile(request.user):
            return redirect("/student/")
        return render(request, "frontend/fundraising_profile.html")


class FundingRequirementsView(LoginRequiredMixin, View):
    login_url = "/login/"

    def get(self, request):
        if not has_startup_profile(request.user):
            return redirect("/student/")
        if not FundraisingProfile.objects.filter(
            startup__owner=request.user
        ).exists():
            return redirect("/fundraising-profile/")
        return render(request, "frontend/funding_requirements.html")


class FundraisingPublishingView(LoginRequiredMixin, View):
    login_url = "/login/"

    def get(self, request):
        if not has_startup_profile(request.user):
            return redirect("/student/")
        if not FundraisingProfile.objects.filter(startup__owner=request.user).exists():
            return redirect("/fundraising-profile/")
        return render(request, "frontend/fundraising_publishing.html")


class PublicFundraisingProfilePageView(View):
    def get(self, request, profile_slug):
        if not FundraisingProfile.objects.filter(
            profile_slug=profile_slug,
            status="PUBLISHED",
        ).exists():
            raise Http404("Published fundraising profile not found")
        return render(
            request,
            "frontend/public_fundraising_profile.html",
            {"profile_slug": profile_slug},
        )


class InvestorPublicProfilePageView(View):
    def get(self, request, public_id):
        if not InvestorProfile.objects.filter(
            public_id=public_id,
            visibility="PUBLIC",
            account_status="ACTIVE",
        ).exists():
            raise Http404("Public investor profile not found")
        return render(
            request,
            "frontend/investor_public_profile.html",
            {"public_id": public_id},
        )


class LoginView(View):

    def get(self, request):
        return render(request, "frontend/login.html")

    def post(self, request):

        username = request.POST.get("username")
        password = request.POST.get("password")

        user = authenticate(
            request,
            username=username,
            password=password
        )

        if user is None:

            return render(
                request,
                "frontend/login.html",
                {
                    "error": "Invalid username or password."
                }
            )

        login(request, user)
        
        if Student.objects.filter(user=user).exists():
            return redirect("/student/")

        # Check if this user owns a startup
        if Startup.objects.filter(owner=user).exists():
            return redirect("/startup-dashboard/")

        if has_investor_profile(user):
            return redirect("/investor-dashboard/")

        # User exists but has no role profile.
        return redirect("/")

class LogoutView(View):

    def get(self, request):

        logout(request)

        return redirect("/login/")

class RegisterView(View):

    def get(self, request):
        return render(request, "frontend/register.html")

    def post(self, request):

        account_type = request.POST.get("account_type")

        username = request.POST.get("username")
        password = request.POST.get("password")
        confirm_password = request.POST.get("confirm_password", "")
        full_name = request.POST.get("full_name", "").strip()
        name_parts = full_name.split(maxsplit=1)
        first_name = name_parts[0] if name_parts else request.POST.get("first_name", "").strip()
        last_name = name_parts[1] if len(name_parts) > 1 else request.POST.get("last_name", "").strip()
        email = request.POST.get("email", "")

        if not username or not password:
            return render(
                request,
                "frontend/register.html",
                {"error": "Username and password are required."}
            )

        if email:
            try:
                validate_email(email)
            except ValidationError:
                return render(
                    request,
                    "frontend/register.html",
                    {"error": "Enter a valid email address."}
                )

        if account_type == "investor" and not email:
            return render(
                request,
                "frontend/register.html",
                {"error": "Email is required for investor accounts."}
            )

        if account_type == "investor" and User.objects.filter(
            email__iexact=email
        ).exists():
            return render(
                request,
                "frontend/register.html",
                {"error": "An account with this email already exists."}
            )

        if confirm_password and password != confirm_password:
            return render(
                request,
                "frontend/register.html",
                {"error": "Passwords do not match."}
            )

        if User.objects.filter(username=username).exists():
            return render(
                request,
                "frontend/register.html",
                {"error": "Username already exists."}
            )

        if account_type not in ["student", "startup", "investor"]:
            return render(
                request,
                "frontend/register.html",
                {"error": "Please select Student, Startup, or Investor."}
            )

        investor_data = {}
        if account_type == "investor":
            category = request.POST.get("investor_category", "INDIVIDUAL") or "INDIVIDUAL"
            investor_type = request.POST.get("investor_type", "OTHER") or "OTHER"
            organization_name = request.POST.get("organization_name", "").strip()
            contact_number = request.POST.get("contact_number", "").strip()
            if category not in {"INDIVIDUAL", "ORGANIZATION"}:
                return render(
                    request,
                    "frontend/register.html",
                    {"error": "Choose an individual or organization investor account."}
                )
            valid_investor_types = {
                choice[0] for choice in InvestorProfile.INVESTOR_TYPES
            }
            if investor_type not in valid_investor_types:
                return render(
                    request,
                    "frontend/register.html",
                    {"error": "Choose a valid investor type."}
                )
            if category == "ORGANIZATION" and not organization_name:
                return render(
                    request,
                    "frontend/register.html",
                    {"error": "Organization name is required for organization accounts."}
                )
            investor_data = {
                "category": category,
                "investor_type": investor_type,
                "full_name": " ".join(
                    part for part in (first_name, last_name) if part
                ) or username,
                "organization_name": organization_name,
                "designation": request.POST.get("designation", "").strip(),
                "contact_number": contact_number,
                "city": request.POST.get("city", "").strip(),
                "state": request.POST.get("state", "").strip(),
                "country": request.POST.get("country", "").strip(),
                "website": request.POST.get("investor_website", "").strip(),
                "linkedin_url": request.POST.get("investor_linkedin_url", "").strip(),
                "short_description": request.POST.get("short_description", "").strip(),
                "description": request.POST.get("investor_description", "").strip(),
            }
            investor_serializer = InvestorProfileSerializer(data=investor_data)
            if not investor_serializer.is_valid():
                error_messages = [
                    str(message)
                    for field_errors in investor_serializer.errors.values()
                    for message in field_errors
                ]
                return render(
                    request,
                    "frontend/register.html",
                    {"error": " ".join(error_messages)}
                )
            investor_data = investor_serializer.validated_data

        startup_name = request.POST.get("startup_name", "").strip()
        if account_type == "startup" and not startup_name:
            return render(
                request,
                "frontend/register.html",
                {"error": "Startup name is required."}
            )

        with transaction.atomic():
            user = User.objects.create_user(
                username=username,
                password=password,
                first_name=first_name,
                last_name=last_name
            )
            user.email = email
            user.save(update_fields=["email"])

            if account_type == "student":

                college = request.POST.get("college", "")
                course = request.POST.get("course", "")
                try:
                    year = int(request.POST.get("year") or 1)
                except (TypeError, ValueError):
                    year = 1
                bio = request.POST.get("bio", "")

                Student.objects.create(
                    user=user,
                    college=college,
                    course=course,
                    year=year,
                    bio=bio
                )

            elif account_type == "startup":

                description = request.POST.get("description", "")
                website = request.POST.get("website", "")
                location = request.POST.get("location", "")
                industry = request.POST.get("industry", "")

                Startup.objects.create(
                    owner=user,
                    name=startup_name,
                    description=description,
                    website=website,
                    location=location,
                    industry=industry
                )
            else:
                InvestorProfile.objects.create(user=user, **investor_data)

        login(request, user)

        if account_type == "student":
            return redirect("/student/")

        if account_type == "investor":
            return redirect("/investor-dashboard/")

        return redirect("/startup-dashboard/")


class InvestorDashboardView(LoginRequiredMixin, View):
    login_url = "/login/"

    def get(self, request):
        if not has_investor_profile(request.user):
            if has_startup_profile(request.user):
                return redirect("/startup-dashboard/")
            if has_student_profile(request.user):
                return redirect("/student/")
            return redirect("/login/")
        investor = InvestorProfile.objects.get(user=request.user)
        return render(
            request,
            "frontend/investor_dashboard.html",
            {
                "welcome_name": investor.organization_name or investor.full_name,
            },
        )


