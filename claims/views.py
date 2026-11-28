from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.generic import DetailView, ListView, View

from accounts.models import CustomUser
from items.models import ItemReport
from .forms import ClaimAnswerForm
from .models import Claim, ClaimAnswer

Role = CustomUser.Role
STAFF_ROLES = {Role.ADMIN, Role.STAFF}


def is_staff_user(user):
    """True for admins and lost-and-found staff."""
    return user.is_authenticated and (
        user.is_superuser or user.role in STAFF_ROLES)


class ClaimQuerysetMixin(LoginRequiredMixin):
    """Staff/admins see every claim; everyone else sees only their own."""

    def get_queryset(self):
        claims = Claim.objects.select_related(
            "item_report", "item_report__category", "claimant")
        if not is_staff_user(self.request.user):
            claims = claims.filter(claimant=self.request.user)
        return claims


class ClaimListView(ClaimQuerysetMixin, ListView):
    template_name = "claims/claim_list.html"
    context_object_name = "claims"
    paginate_by = 15

    def get_queryset(self):
        claims = super().get_queryset()
        status = self.request.GET.get("status")
        if status in Claim.Status.values:
            claims = claims.filter(status=status)
        return claims

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["statuses"] = Claim.Status.choices
        context["current_status"] = self.request.GET.get("status", "")
        context["is_staff_viewer"] = is_staff_user(self.request.user)
        return context


class ClaimDetailView(ClaimQuerysetMixin, DetailView):
    template_name = "claims/claim_detail.html"
    context_object_name = "claim"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        claim = self.object
        user = self.request.user
        staff = is_staff_user(user)
        context["is_staff_viewer"] = staff
        context["is_owner"] = claim.claimant_id == user.id
        context["answers"] = claim.answers.select_related("question")
        context["can_edit"] = context["is_owner"] and claim.status == Claim.Status.PENDING
        context["can_withdraw"] = context["can_edit"]
        context["can_verify"] = staff and claim.status == Claim.Status.PENDING
        context["can_reject"] = staff and claim.status in {
            Claim.Status.PENDING, Claim.Status.VERIFIED}
        context["can_complete"] = staff and claim.status == Claim.Status.VERIFIED
        context["all_correct"] = claim.all_answers_correct
        return context


class ClaimCreateView(LoginRequiredMixin, View):
    """Answer an item's verification questions to claim it."""

    template_name = "claims/claim_form.html"

    def get_item(self):
        return get_object_or_404(
            ItemReport.objects.select_related("user", "category", "location"),
            pk=self.kwargs["item_pk"])

    def _guard(self, request, item):
        """Return a redirect when this item cannot be claimed, else None."""
        if item.report_type != ItemReport.ReportType.FOUND:
            messages.error(request, "Only found items can be claimed.")
            return redirect("item_detail", pk=item.pk)
        if item.status != ItemReport.Status.OPEN:
            messages.error(request, "This item is no longer open for claims.")
            return redirect("item_detail", pk=item.pk)
        if item.user_id == request.user.id:
            messages.error(request, "You cannot claim an item you reported.")
            return redirect("item_detail", pk=item.pk)
        existing = Claim.objects.filter(
            item_report=item, claimant=request.user).first()
        if existing:
            messages.info(request, "You already have a claim for this item.")
            return redirect("claim_detail", pk=existing.pk)
        if not item.verification_questions.exists():
            messages.error(
                request,
                "This item has no verification questions yet. "
                "Please contact the lost-and-found office.")
            return redirect("item_detail", pk=item.pk)
        return None

    def get(self, request, item_pk):
        item = self.get_item()
        response = self._guard(request, item)
        if response:
            return response
        form = ClaimAnswerForm(questions=item.verification_questions.all())
        return render(request, self.template_name, {"form": form, "item": item})

    def post(self, request, item_pk):
        item = self.get_item()
        response = self._guard(request, item)
        if response:
            return response

        questions = item.verification_questions.all()
        form = ClaimAnswerForm(request.POST, questions=questions)
        if not form.is_valid():
            return render(request, self.template_name, {"form": form, "item": item})

        with transaction.atomic():
            claim = Claim.objects.create(item_report=item, claimant=request.user)
            ClaimAnswer.objects.bulk_create([
                ClaimAnswer(claim=claim, question=question, answer_text=answer)
                for question, answer in form.answers()
            ])
            claim.status = (Claim.Status.VERIFIED if claim.all_answers_correct
                            else Claim.Status.PENDING)
            claim.save(update_fields=["status"])

        if claim.status == Claim.Status.VERIFIED:
            messages.success(
                request,
                "All answers matched. Your claim is verified - bring your "
                "school ID to the lost-and-found office to collect the item.")
        else:
            messages.info(
                request,
                "Claim submitted. Some answers need a manual check, so the "
                "lost-and-found staff will review it.")
        return redirect("claim_detail", pk=claim.pk)


class ClaimUpdateView(LoginRequiredMixin, View):
    """Let a claimant fix their answers while the claim is still pending."""

    template_name = "claims/claim_form.html"

    def get_claim(self):
        return get_object_or_404(
            Claim.objects.select_related("item_report"),
            pk=self.kwargs["pk"], claimant=self.request.user)

    def _guard(self, request, claim):
        if claim.status != Claim.Status.PENDING:
            messages.error(request, "Only claims awaiting review can be edited.")
            return redirect("claim_detail", pk=claim.pk)
        return None

    def get(self, request, pk):
        claim = self.get_claim()
        response = self._guard(request, claim)
        if response:
            return response
        initial = {
            f"question_{answer.question_id}": answer.answer_text
            for answer in claim.answers.all()
        }
        form = ClaimAnswerForm(
            initial=initial,
            questions=claim.item_report.verification_questions.all())
        return render(request, self.template_name,
                      {"form": form, "item": claim.item_report, "claim": claim})

    def post(self, request, pk):
        claim = self.get_claim()
        response = self._guard(request, claim)
        if response:
            return response

        form = ClaimAnswerForm(
            request.POST,
            questions=claim.item_report.verification_questions.all())
        if not form.is_valid():
            return render(request, self.template_name,
                          {"form": form, "item": claim.item_report, "claim": claim})

        with transaction.atomic():
            for question, answer in form.answers():
                ClaimAnswer.objects.update_or_create(
                    claim=claim, question=question,
                    defaults={"answer_text": answer})
            claim.status = (Claim.Status.VERIFIED if claim.all_answers_correct
                            else Claim.Status.PENDING)
            claim.save(update_fields=["status"])

        messages.success(request, "Your answers were updated.")
        return redirect("claim_detail", pk=claim.pk)


class ClaimWithdrawView(LoginRequiredMixin, View):
    """Claimants can delete their own claim while it is still pending."""

    template_name = "claims/claim_confirm_withdraw.html"

    def get_claim(self):
        return get_object_or_404(
            Claim.objects.select_related("item_report"),
            pk=self.kwargs["pk"], claimant=self.request.user)

    def _guard(self, request, claim):
        if claim.status != Claim.Status.PENDING:
            messages.error(request, "Only claims awaiting review can be withdrawn.")
            return redirect("claim_detail", pk=claim.pk)
        return None

    def get(self, request, pk):
        claim = self.get_claim()
        response = self._guard(request, claim)
        if response:
            return response
        return render(request, self.template_name, {"claim": claim})

    def post(self, request, pk):
        claim = self.get_claim()
        response = self._guard(request, claim)
        if response:
            return response
        claim.delete()
        messages.info(request, "Your claim has been withdrawn.")
        return redirect("claim_list")


class ClaimDecisionView(LoginRequiredMixin, UserPassesTestMixin, View):
    """Staff-only verify / reject / complete actions."""

    http_method_names = ["post"]
    action = None

    def test_func(self):
        return is_staff_user(self.request.user)

    def post(self, request, pk):
        claim = get_object_or_404(
            Claim.objects.select_related("item_report"), pk=pk)

        if self.action == "verify":
            if claim.status != Claim.Status.PENDING:
                messages.error(request, "Only pending claims can be verified.")
            else:
                claim.status = Claim.Status.VERIFIED
                claim.save(update_fields=["status"])
                messages.success(
                    request, "Claim verified. The claimant can collect the item.")

        elif self.action == "reject":
            if claim.status not in {Claim.Status.PENDING, Claim.Status.VERIFIED}:
                messages.error(request, "This claim can no longer be rejected.")
            else:
                claim.status = Claim.Status.REJECTED
                claim.save(update_fields=["status"])
                messages.info(request, "Claim rejected.")

        elif self.action == "complete":
            if claim.status != Claim.Status.VERIFIED:
                messages.error(request, "Only verified claims can be completed.")
            else:
                with transaction.atomic():
                    claim.status = Claim.Status.COMPLETED
                    claim.save(update_fields=["status"])
                    item = claim.item_report
                    item.status = ItemReport.Status.RETURNED
                    item.save(update_fields=["status"])
                    item.claims.exclude(pk=claim.pk).filter(
                        status__in=[Claim.Status.PENDING, Claim.Status.VERIFIED]
                    ).update(status=Claim.Status.REJECTED)
                messages.success(
                    request,
                    "Claim completed. The item is now marked as returned and "
                    "other open claims for it were closed.")

        else:
            messages.error(request, "Unknown claim action.")

        return redirect("claim_detail", pk=pk)
