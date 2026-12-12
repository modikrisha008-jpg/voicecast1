import ast

from django.conf import settings
from django.db import models

class Profile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="voicecast_profile")
    display_name = models.CharField(max_length=120, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.display_name or self.user.get_username()

class BrandProfile(models.Model):
    LANGUAGES = [("English", "English"), ("Hindi", "Hindi"), ("Hinglish", "Hinglish")]
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="brand_profiles")
    brand_name = models.CharField(max_length=140, blank=True, verbose_name="Voice name", help_text="For example: Personal brand, Company page, Tech tips.")
    is_default = models.BooleanField(default=False, verbose_name="Use this voice by default for new ideas")
    target_audience = models.CharField(max_length=240, blank=True)
    content_focus = models.CharField(max_length=240, blank=True)
    preferred_language = models.CharField(max_length=20, choices=LANGUAGES, default="English")
    tone = models.CharField(max_length=120, default="Warm and clear")
    phrases_to_use = models.TextField(blank=True)
    phrases_to_avoid = models.TextField(blank=True)
    sample_content = models.TextField(blank=True, help_text="Paste a few examples of your brand's writing.")
    use_emoji = models.BooleanField(default=True)
    hinglish_level = models.PositiveSmallIntegerField(default=35)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-is_default", "brand_name", "pk"]

    def __str__(self):
        return self.brand_name or "Untitled voice"

    @classmethod
    def default_for(cls, user):
        """The user's default voice: the one marked default, else the oldest, else a new one."""
        voices = cls.objects.filter(user=user)
        voice = voices.filter(is_default=True).first() or voices.order_by("pk").first()
        if voice is None:
            voice = cls.objects.create(user=user, brand_name="My brand voice", is_default=True)
        return voice

    def make_default(self):
        BrandProfile.objects.filter(user=self.user).exclude(pk=self.pk).update(is_default=False)
        if not self.is_default:
            self.is_default = True
            self.save(update_fields=["is_default", "updated_at"])

class IdeaSession(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="idea_sessions")
    title = models.CharField(max_length=180, default="Untitled idea")
    transcript = models.TextField(blank=True)
    brief = models.JSONField(default=dict, blank=True)
    language = models.CharField(
    max_length=20,
    default="English",
)
    brand_voice = models.ForeignKey("BrandProfile", null=True, blank=True, on_delete=models.SET_NULL, related_name="sessions")
    archived = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    @property
    def voice(self):
        """The voice to write this idea's drafts in; the default if none was picked or it was deleted."""
        return self.brand_voice or BrandProfile.default_for(self.user)

    def __str__(self):
        return self.title

    @property
    def brief_data(self):
        """The brief as a dict. Briefs saved from the review page are stored as the
        text of a Python dict, so read those back as a dict too."""
        if isinstance(self.brief, dict):
            return self.brief
        try:
            value = ast.literal_eval(self.brief or "{}")
        except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
            return {}
        return value if isinstance(value, dict) else {}

class PlatformDraft(models.Model):
    PLATFORMS = [("linkedin", "LinkedIn"), ("x", "X thread"), ("instagram", "Reel script"), ("blog", "Blog post")]
    STATUSES = [("Draft", "Draft"), ("Needs review", "Needs review"), ("Approved", "Approved"), ("Scheduled", "Scheduled"), ("Published", "Published")]
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="platform_drafts")
    idea_session = models.ForeignKey(IdeaSession, on_delete=models.CASCADE, related_name="drafts")
    platform = models.CharField(max_length=20, choices=PLATFORMS)
    content = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=STATUSES, default="Needs review")
    edited_by_user = models.BooleanField(default=False)
    human_approved = models.BooleanField(default=False)
    scheduled_at = models.DateTimeField(null=True, blank=True)
    time_zone = models.CharField(max_length=80, default="Asia/Kolkata")
    approved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    evidence = models.JSONField(default=list, blank=True)
    needs_confirmation = models.BooleanField(default=False)

    class Meta:
        ordering = ["created_at"]
        constraints = [models.UniqueConstraint(fields=["idea_session", "platform"], name="one_draft_per_platform_session")]

    def __str__(self):
        return f"{self.get_platform_display()} - {self.idea_session.title}"
