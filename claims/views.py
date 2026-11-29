from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.generic import DetailView, ListView, View

from accounts.models import CustomUser
from dashboard.mixins import RoleRequiredMixin
from items.models import ItemReport
from .forms import ClaimAnswerForm, ClaimReviewForm
from .models import Claim, ClaimAnswer

Role = CustomUser.Role
STAFF_ROLES = {Role.ADMIN, Role.STAFF}
OPEN_STATUSES = [Claim.Status.PENDING, Claim.Status.VERIFIED]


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

    def get_unfiltered_queryset(self):
        """All claims the viewer may see, before the status filter is applied."""
        return super().get_queryset()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        counts = dict(self.get_unfiltered_queryset().order_by().values_list(
            "status").annotate(n=Count("id")))
        context["status_cards"] = [
            {"value": value, "label": label, "count": counts.get(value, 0)}
            for value, label in Claim.Status.choices]
        context["total_count"] = sum(counts.values())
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
        context["history"] = claim.history.select_related("changed_by")
        context["can_edit"] = context["is_owner"] and claim.status == Claim.Status.PENDING
        context["can_withdraw"] = context["can_edit"]
        context["can_review"] = (
            user.role == Role.ADMIN and claim.status in OPEN_STATUSES)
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
            claim.record_status(
                changed_by=request.user, note="Claim submitted.")
            claim.status = (Claim.Status.VERIFIED if claim.all_answers_correct
                            else Claim.Status.PENDING)
            claim.save(update_fields=["status"])
            if claim.status == Claim.Status.VERIFIED:
                claim.record_status(
                    changed_by=request.user, note="All answers matched.")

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
            new_status = (Claim.Status.VERIFIED if claim.all_answers_correct
                          else Claim.Status.PENDING)
            status_changed = new_status != claim.status
            claim.status = new_status
            claim.save(update_fields=["status"])
            if status_changed:
                claim.record_status(
                    changed_by=request.user, note="Answers updated.")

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


class AdminOnlyMixin(RoleRequiredMixin):
    """Only administrators may review claims. Others get a 403 page."""
    allowed_roles = [Role.ADMIN]


class ClaimReviewQueueView(AdminOnlyMixin, ListView):
    """Admin work queue: claims that still need a decision."""

    template_name = "claims/review_queue.html"
    context_object_name = "claims"
    paginate_by = 15

    def get_queryset(self):
        claims = Claim.objects.select_related(
            "item_report", "item_report__category", "claimant", "reviewed_by")
        status = self.request.GET.get("status", "open")
        if status == "open":
            claims = claims.filter(status__in=OPEN_STATUSES)
        elif status in Claim.Status.values:
            claims = claims.filter(status=status)
        query = self.request.GET.get("q", "").strip()
        if query:
            claims = claims.filter(
                Q(item_report__item_name__icontains=query)
                | Q(claimant__username__icontains=query)
                | Q(claimant__first_name__icontains=query)
                | Q(claimant__last_name__icontains=query))
        return claims.order_by("created_at")  # oldest first

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        counts = dict(Claim.objects.values_list("status").annotate(n=Count("id")))
        context["counts"] = {
            "pending": counts.get(Claim.Status.PENDING, 0),
            "verified": counts.get(Claim.Status.VERIFIED, 0),
            "completed": counts.get(Claim.Status.COMPLETED, 0),
            "rejected": counts.get(Claim.Status.REJECTED, 0),
        }
        context["statuses"] = Claim.Status.choices
        context["current_status"] = self.request.GET.get("status", "open")
        context["query"] = self.request.GET.get("q", "").strip()
        return context


class ClaimReviewView(AdminOnlyMixin, View):
    """Compare answers with the right answers, then approve / reject / complete."""

    template_name = "claims/claim_review.html"

    def get_claim(self, lock=False):
        claims = Claim.objects.select_related(
            "item_report", "item_report__category", "item_report__location",
            "item_report__user", "claimant", "reviewed_by")
        if lock:
            claims = claims.select_for_update(of=("self",))
        return get_object_or_404(claims, pk=self.kwargs["pk"])

    def render_page(self, request, claim, form, status=200):
        answers = list(claim.answers.select_related("question"))
        return render(request, self.template_name, {
            "claim": claim,
            "item": claim.item_report,
            "answers": answers,
            "correct_count": sum(1 for a in answers if a.is_correct),
            "total_count": len(answers),
            "form": form,
            "is_final": claim.status not in OPEN_STATUSES,
            "other_open_claims": claim.item_report.claims.filter(
                status__in=OPEN_STATUSES).exclude(pk=claim.pk).count(),
        }, status=status)

    def get(self, request, pk):
        claim = self.get_claim()
        return self.render_page(
            request, claim, ClaimReviewForm(claim=claim, initial={"remarks": ""}))

    def post(self, request, pk):
        with transaction.atomic():
            claim = self.get_claim(lock=True)   # two admins cannot decide at once
            if claim.status not in OPEN_STATUSES:
                messages.error(
                    request,
                    f"This claim was already {claim.get_status_display().lower()}.")
                return redirect("claim_review", pk=claim.pk)

            form = ClaimReviewForm(request.POST, claim=claim)
            if not form.is_valid():
                return self.render_page(request, claim, form, status=400)

            decision = form.cleaned_data["decision"]
            remarks = form.cleaned_data["remarks"]
            claim.remarks = remarks
            claim.reviewed_by = request.user
            claim.reviewed_at = timezone.now()

            if decision == ClaimReviewForm.APPROVE:
                claim.status = Claim.Status.VERIFIED
                success = ("Claim approved. The claimant can now collect the item "
                           "at the lost-and-found office.")
            elif decision == ClaimReviewForm.REJECT:
                claim.status = Claim.Status.REJECTED
                success = "Claim rejected and the claimant can see your remarks."
            else:  # complete
                claim.status = Claim.Status.COMPLETED
                success = ("Claim completed. The item is now marked as returned "
                           "and the other open claims for it were closed.")
            claim.save()
            claim.record_status(
                changed_by=request.user, note=remarks or success)

            if claim.status == Claim.Status.COMPLETED:
                item = claim.item_report
                item.status = ItemReport.Status.RETURNED
                item.save(update_fields=["status", "updated_at"])
                auto_remarks = ("Closed automatically: the item was returned to "
                                "another claimant.")
                other_claims = item.claims.exclude(pk=claim.pk).filter(
                    status__in=OPEN_STATUSES)
                for other in other_claims:
                    other.status = Claim.Status.REJECTED
                    other.remarks = auto_remarks
                    other.reviewed_by = request.user
                    other.reviewed_at = claim.reviewed_at
                    other.save(update_fields=[
                        "status", "remarks", "reviewed_by", "reviewed_at"])
                    other.record_status(
                        changed_by=request.user, note=auto_remarks)

        messages.success(request, success)
        return redirect("claim_review_queue")
