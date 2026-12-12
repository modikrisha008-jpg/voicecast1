from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, LogoutView
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import (
    BootstrapAuthenticationForm,
    BrandProfileForm,
    BriefReviewForm,
    DraftForm,
    IdeaInputForm,
    ProfileSettingsForm,
    SignUpForm,
)
from .models import BrandProfile, IdeaSession, PlatformDraft, Profile
from .services import (
    GeminiError,
    ai_configured,
    demo_brief,
    demo_drafts,
    generate_brief,
    generate_drafts,
    platforms_in,
)


def home(request):
    return render(request, "core/home.html")


def signup(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    form = SignUpForm(request.POST or None)

    if request.method == "POST" and form.is_valid():
        user = form.save()
        Profile.objects.create(user=user, display_name=user.first_name)
        BrandProfile.objects.create(user=user, brand_name="My brand voice", is_default=True)
        login(request, user)
        messages.success(request, "Your VoiceCast workspace is ready.")
        return redirect("dashboard")

    return render(request, "registration/signup.html", {"form": form})


class VoiceCastLoginView(LoginView):
    template_name = "registration/login.html"
    form_class = BootstrapAuthenticationForm
    redirect_authenticated_user = True


class VoiceCastLogoutView(LogoutView):
    next_page = reverse_lazy("home")


@login_required
def dashboard(request):
    sessions = IdeaSession.objects.filter(
        user=request.user,
        archived=False,
    )[:6]

    drafts = PlatformDraft.objects.filter(user=request.user)
    brand = BrandProfile.default_for(request.user)

    return render(
        request,
        "core/dashboard.html",
        {
            "sessions": sessions,
            "draft_count": drafts.count(),
            "approved_count": drafts.filter(status="Approved").count(),
            "scheduled_count": drafts.filter(status="Scheduled").count(),
            "brand": brand,
            "voice_count": BrandProfile.objects.filter(user=request.user).count(),
        },
    )


@login_required
def workspace(request):
    form = IdeaInputForm(request.POST or None, user=request.user)

    if request.method == "POST" and form.is_valid():
        transcript = form.cleaned_data["transcript"].strip()
        language = form.cleaned_data["language"]

        brand = form.cleaned_data["brand_voice"]

        # Clean the spoken transcript into a brief the user can review.
        if ai_configured():
            try:
                brief = generate_brief(transcript, language, brand)
            except GeminiError as exc:
                messages.error(request, f"{exc} Your text is still here.")
                return render(request, "core/workspace.html", _workspace_context(request, form))
        else:
            brief = demo_brief(transcript, language, brand)
            messages.info(request, "Demo mode: no Gemini key is set, so this brief is a simple sample, not AI-written.")

        title = (
            form.cleaned_data["title"].strip()
            or " ".join(transcript.split()[:7]).strip(".,!?;:")
            or "Untitled idea"
        )

        session = IdeaSession.objects.create(
            user=request.user,
            title=title[:180],
            transcript=transcript,
            brief=brief,
            language=language,
            brand_voice=brand,
        )

        return redirect("brief_review", session_id=session.pk)

    return render(request, "core/workspace.html", _workspace_context(request, form))


def _workspace_context(request, form):
    voices = BrandProfile.objects.filter(user=request.user)
    # Picking a voice switches the language to that voice's usual language.
    return {"form": form, "voice_languages": {v.pk: v.preferred_language for v in voices}}


def _save_drafts(session, user, drafts):
    """Store new draft text, keeping drafts the user edited or approved. Returns (updated, kept)."""
    updated, kept = 0, 0

    for platform, content in drafts.items():
        draft = PlatformDraft.objects.filter(idea_session=session, platform=platform).first()

        if draft and (draft.edited_by_user or draft.human_approved):
            kept += 1
            continue

        if draft:
            draft.content = content
            draft.status = "Needs review"
            draft.save(update_fields=["content", "status", "updated_at"])
        else:
            PlatformDraft.objects.create(user=user, idea_session=session, platform=platform, content=content)
        updated += 1

    return updated, kept


@login_required
def brief_review(request, session_id):
    session = get_object_or_404(
        IdeaSession,
        pk=session_id,
        user=request.user,
    )

    if request.method == "POST":
        form = BriefReviewForm(request.POST, user=request.user)

        if form.is_valid():
            session.title = (
                form.cleaned_data.get("title", "").strip()
                or session.title
            )
            session.brief = form.brief(session.brief_data)
            session.brand_voice = brand = form.cleaned_data["brand_voice"]
            session.save()

            # Drafts are written from the reviewed brief, not the raw transcript.
            if ai_configured():
                try:
                    drafts = generate_drafts(
                        session.brief,
                        session.language,
                        brand,
                        transcript=session.transcript,
                    )
                except GeminiError as exc:
                    messages.error(request, f"{exc} Your brief is saved.")
                    return render(request, "core/brief_review.html", {"session": session, "form": form})
            else:
                drafts = demo_drafts(session.transcript, session.language, brand)

            updated, kept = _save_drafts(session, request.user, drafts)

            if not ai_configured():
                messages.info(
                    request,
                    "Demo mode: these are simple sample drafts, not AI-written. "
                    "Add GEMINI_API_KEY to .env for real drafts.",
                )
            elif kept:
                messages.success(
                    request,
                    f"{updated} draft(s) rewritten from your brief. "
                    f"{kept} edited or approved draft(s) were kept as they are.",
                )
            else:
                messages.success(request, "Your four platform drafts are ready for review.")

            return redirect("session_detail", pk=session.pk)
    else:
        form = BriefReviewForm(initial=BriefReviewForm.initial_from(session), user=request.user)

    return render(
        request,
        "core/brief_review.html",
        {
            "session": session,
            "form": form,
        },
    )


@login_required
def session_detail(request, pk):
    session = get_object_or_404(
        IdeaSession,
        pk=pk,
        user=request.user,
    )

    drafts = list(session.drafts.filter(user=request.user))

    return render(
        request,
        "core/session_detail.html",
        {
            "session": session,
            "drafts": drafts,
            "approved_count": sum(1 for draft in drafts if draft.human_approved),
        },
    )


@login_required
@require_POST
def update_brief(request, pk):
    session = get_object_or_404(
        IdeaSession,
        pk=pk,
        user=request.user,
    )

    brief = dict(session.brief_data)

    for field in ("audience", "problem", "solution", "angle"):
        brief[field] = request.POST.get(field, "").strip()[:2000]

    session.brief = brief
    session.save(update_fields=["brief", "updated_at"])
    messages.success(request, "Brief saved.")

    return redirect("session_detail", pk=session.pk)


@login_required
@require_POST
def update_draft(request, pk):
    draft = get_object_or_404(
        PlatformDraft,
        pk=pk,
        user=request.user,
    )

    old_content = draft.content
    form = DraftForm(request.POST, instance=draft)

    if form.is_valid():
        saved = form.save(commit=False)
        saved.edited_by_user = True

        if saved.content != old_content and saved.human_approved:
            saved.status = "Needs review"
            saved.human_approved = False
            saved.approved_at = None
            saved.scheduled_at = None

        saved.save()

        if request.POST.get("action") == "approve":
            saved.status = "Approved"
            saved.human_approved = True
            saved.approved_at = timezone.now()
            saved.scheduled_at = None
            saved.save(
                update_fields=[
                    "status",
                    "human_approved",
                    "approved_at",
                    "scheduled_at",
                    "updated_at",
                ]
            )
            messages.success(
                request,
                f"{saved.get_platform_display()} draft approved.",
            )
        else:
            messages.success(request, "Draft saved.")
    else:
        messages.error(request, "Please check the draft and try again.")

    return _back_to_draft(draft)


def _back_to_draft(draft):
    """The idea page, scrolled to this draft's card."""
    return redirect(reverse("session_detail", args=[draft.idea_session_id]) + f"#draft-card-{draft.pk}")


@login_required
@require_POST
def unschedule_draft(request, pk):
    draft = get_object_or_404(
        PlatformDraft,
        pk=pk,
        user=request.user,
    )

    draft.scheduled_at = None
    draft.status = "Approved" if draft.human_approved else "Needs review"
    draft.save(update_fields=["scheduled_at", "status", "updated_at"])
    messages.success(request, f"{draft.get_platform_display()} removed from your calendar. It's still approved.")

    return _back_to_draft(draft)


@login_required
@require_POST
def schedule_draft(request, pk):
    draft = get_object_or_404(
        PlatformDraft,
        pk=pk,
        user=request.user,
    )

    if not draft.human_approved:
        messages.error(request, "Approve this draft before scheduling it.")
        return _back_to_draft(draft)

    time_zone = request.POST.get("time_zone", "").strip() or "Asia/Kolkata"
    try:
        tz = ZoneInfo(time_zone)
    except (ValueError, ZoneInfoNotFoundError):
        messages.error(request, f"\"{time_zone}\" isn't a time zone we know. Pick one from the list, like Asia/Kolkata.")
        return _back_to_draft(draft)

    try:
        scheduled_at = datetime.fromisoformat(request.POST.get("scheduled_at", "").strip())
    except ValueError:
        messages.error(request, "Enter a date and time to schedule this draft.")
        return _back_to_draft(draft)

    if timezone.is_naive(scheduled_at):
        scheduled_at = timezone.make_aware(scheduled_at, tz)

    # The picker works in whole minutes, so "now" is already a few seconds in the past.
    if scheduled_at <= timezone.now():
        now = timezone.localtime(timezone.now(), tz)
        messages.error(
            request,
            f"That time has already passed. It's {now:%I:%M %p} on {now:%a, %d %b} in {time_zone}; "
            "pick a time at least a minute from now.",
        )
        return _back_to_draft(draft)

    draft.scheduled_at = scheduled_at
    draft.time_zone = time_zone
    draft.status = "Scheduled"
    draft.save(
        update_fields=[
            "scheduled_at",
            "time_zone",
            "status",
            "updated_at",
        ]
    )

    messages.success(
        request,
        f"{draft.get_platform_display()} scheduled for "
        f"{timezone.localtime(scheduled_at, tz):%a, %d %b %Y at %I:%M %p} ({time_zone}). "
        "This saves a calendar entry only; it doesn't publish.",
    )

    return _back_to_draft(draft)


@login_required
@require_POST
def regenerate_session(request, pk):
    session = get_object_or_404(
        IdeaSession,
        pk=pk,
        user=request.user,
    )

    instruction = request.POST.get("instruction", "").strip()[:1000]

    if not instruction:
        messages.info(
            request,
            "Add a short voice-edit or text instruction first.",
        )
        return redirect("session_detail", pk=pk)

    if not ai_configured():
        messages.info(request, "Demo mode: add GEMINI_API_KEY to .env to revise drafts with AI.")
        return redirect("session_detail", pk=pk)

    brand = session.voice

    # Only the platforms the instruction names ("make the LinkedIn post shorter"); all of them if it names none.
    named = platforms_in(instruction)
    drafts = [
        draft
        for draft in session.drafts.filter(user=request.user)
        if not named or draft.platform in named
    ]
    editable = {d.platform: d for d in drafts if not (d.edited_by_user or d.human_approved)}

    if not editable:
        messages.info(
            request,
            "Those drafts are edited or approved, so they were kept as they are. "
            "Edit them directly, or ask for a change to another draft.",
        )
        return redirect("session_detail", pk=pk)

    try:
        revised = generate_drafts(
            session.brief_data,
            session.language,
            brand,
            platforms=tuple(editable),
            transcript=session.transcript,
            instruction=instruction,
            current={p: d.content for p, d in editable.items()},
        )
    except GeminiError as exc:
        messages.error(request, f"{exc} Your drafts are unchanged.")
        return redirect("session_detail", pk=pk)

    for platform, draft in editable.items():
        draft.content = revised[platform]
        draft.save(update_fields=["content", "updated_at"])

    names = ", ".join(d.get_platform_display() for d in editable.values())
    kept = len(drafts) - len(editable)
    messages.success(
        request,
        f"Updated: {names}." + (f" {kept} edited or approved draft(s) were kept." if kept else ""),
    )

    return redirect("session_detail", pk=pk)


@login_required
@require_POST
def toggle_archive(request, pk):
    session = get_object_or_404(
        IdeaSession,
        pk=pk,
        user=request.user,
    )

    session.archived = not session.archived
    session.save(update_fields=["archived", "updated_at"])

    messages.success(
        request,
        "Idea archived." if session.archived else "Idea restored.",
    )

    return redirect("history")


@login_required
@require_POST
def delete_session(request, pk):
    session = get_object_or_404(
        IdeaSession,
        pk=pk,
        user=request.user,
    )

    session.delete()
    messages.success(request, "Idea and its drafts deleted.")

    return redirect("history")


@login_required
def history(request):
    archived = request.GET.get("archived") == "1"
    query = request.GET.get("q", "").strip()

    sessions = IdeaSession.objects.filter(
        user=request.user,
        archived=archived,
    )

    if query:
        sessions = sessions.filter(
            Q(title__icontains=query)
            | Q(transcript__icontains=query)
        )

    return render(
        request,
        "core/history.html",
        {
            "sessions": sessions,
            "query": query,
            "archived": archived,
        },
    )


@login_required
def brand_settings(request):
    """All of the user's brand voices."""
    BrandProfile.default_for(request.user)  # make sure there is at least one
    voices = BrandProfile.objects.filter(user=request.user).annotate(idea_count=Count("sessions")).order_by("-is_default", "brand_name", "pk")
    return render(request, "core/brand_list.html", {"voices": voices})


def _brand_form(request, voice):
    """Add or edit one voice."""
    form = BrandProfileForm(request.POST or None, request.FILES or None, instance=voice)

    if request.method == "POST" and form.is_valid():
        item = form.save(commit=False)
        item.user = request.user

        file_text = form.cleaned_data.get("example_file_text", "").strip()
        if file_text:
            item.sample_content = "\n\n".join(
                part for part in [item.sample_content.strip(), file_text] if part
            )

        if not item.brand_name.strip():
            item.brand_name = "Untitled voice"
        first = not BrandProfile.objects.filter(user=request.user).exclude(pk=item.pk).exists()
        item.save()
        if item.is_default or first:
            item.make_default()
        elif not BrandProfile.objects.filter(user=request.user, is_default=True).exists():
            # Unticking the only default: keep one so new ideas always have a voice.
            BrandProfile.default_for(request.user).make_default()

        messages.success(request, f"\u201c{item}\u201d saved.")
        return redirect("brand_settings")

    return render(request, "core/brand.html", {"form": form, "voice": voice})


@login_required
def brand_create(request):
    return _brand_form(request, BrandProfile(user=request.user))


@login_required
def brand_edit(request, pk):
    return _brand_form(request, get_object_or_404(BrandProfile, pk=pk, user=request.user))


@login_required
@require_POST
def brand_make_default(request, pk):
    voice = get_object_or_404(BrandProfile, pk=pk, user=request.user)
    voice.make_default()
    messages.success(request, f"\u201c{voice}\u201d is now your default voice for new ideas.")
    return redirect("brand_settings")


@login_required
@require_POST
def brand_delete(request, pk):
    voice = get_object_or_404(BrandProfile, pk=pk, user=request.user)
    others = BrandProfile.objects.filter(user=request.user).exclude(pk=pk)

    if not others.exists():
        messages.error(request, "You need at least one brand voice, so this one can't be deleted. Edit it instead.")
        return redirect("brand_settings")

    name, was_default = str(voice), voice.is_default
    replacement = others.filter(is_default=True).first() or others.order_by("pk").first()
    # Ideas written in this voice switch to the replacement for future voice edits.
    IdeaSession.objects.filter(user=request.user, brand_voice=voice).update(brand_voice=replacement)
    voice.delete()
    if was_default:
        replacement.make_default()

    messages.success(request, f"\u201c{name}\u201d deleted. Its ideas now use \u201c{replacement}\u201d.")
    return redirect("brand_settings")


@login_required
def calendar(request):
    drafts = PlatformDraft.objects.filter(
        user=request.user,
        status="Scheduled",
    ).select_related("idea_session")

    return render(request, "core/calendar.html", {"drafts": drafts})


@login_required
def settings_page(request):
    profile, _ = Profile.objects.get_or_create(
        user=request.user,
        defaults={"display_name": request.user.first_name},
    )

    form = ProfileSettingsForm(
        request.POST or None,
        instance=profile,
    )

    if request.method == "POST" and form.is_valid():
        profile = form.save()
        request.user.first_name = profile.display_name
        request.user.save(update_fields=["first_name"])
        messages.success(request, "Profile settings saved.")
        return redirect("settings_page")

    return render(request, "core/settings.html", {"form": form})


@login_required
def export_data(request):
    sessions = []

    for session in (
        IdeaSession.objects.filter(user=request.user)
        .prefetch_related("drafts")
    ):
        sessions.append(
            {
                "title": session.title,
                "transcript": session.transcript,
                "brief": session.brief,
                "brand_voice": str(session.brand_voice) if session.brand_voice else None,
                "archived": session.archived,
                "created_at": session.created_at.isoformat(),
                "drafts": [
                    {
                        "platform": draft.platform,
                        "content": draft.content,
                        "status": draft.status,
                        "scheduled_at": (
                            draft.scheduled_at.isoformat()
                            if draft.scheduled_at
                            else None
                        ),
                    }
                    for draft in session.drafts.all()
                ],
            }
        )

    data = {
        "account": {
            "username": request.user.username,
            "email": request.user.email,
        },
        "brand_voices": [
            {
                "brand_name": brand.brand_name,
                "is_default": brand.is_default,
                "target_audience": brand.target_audience,
                "content_focus": brand.content_focus,
                "preferred_language": brand.preferred_language,
                "tone": brand.tone,
                "phrases_to_use": brand.phrases_to_use,
                "phrases_to_avoid": brand.phrases_to_avoid,
                "sample_content": brand.sample_content,
            }
            for brand in BrandProfile.objects.filter(user=request.user)
        ],
        "ideas": sessions,
    }

    response = JsonResponse(
        data,
        json_dumps_params={
            "ensure_ascii": False,
            "indent": 2,
        },
    )
    response["Content-Disposition"] = (
        'attachment; filename="voicecast-data.json"'
    )

    return response


@login_required
@require_POST
def delete_account(request):
    if request.POST.get("confirm_text", "").strip() != "DELETE":
        messages.error(
            request,
            "Type DELETE exactly to confirm account removal.",
        )
        return redirect("settings_page")

    user = request.user

    if not user.check_password(request.POST.get("password", "")):
        messages.error(
            request,
            "Password did not match. Your account was not deleted.",
        )
        return redirect("settings_page")

    logout(request)
    user.delete()

    return render(request, "core/account_deleted.html")

