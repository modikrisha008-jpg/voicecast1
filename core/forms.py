from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import User
from .models import BrandProfile, PlatformDraft, Profile

class BootstrapFieldsMixin:
    def style_fields(self):
        for field in self.fields.values():
            widget = field.widget
            css = "form-check-input" if isinstance(widget, forms.CheckboxInput) else "form-select" if isinstance(widget, forms.Select) else "form-control"
            widget.attrs["class"] = (widget.attrs.get("class", "") + " " + css).strip()

class SignUpForm(BootstrapFieldsMixin, UserCreationForm):
    first_name = forms.CharField(max_length=150, required=True, label="Your name")
    email = forms.EmailField(required=True)

    class Meta:
        model = User
        fields = ("first_name", "username", "email", "password1", "password2")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.style_fields()

class BootstrapAuthenticationForm(BootstrapFieldsMixin, AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.style_fields()

class IdeaInputForm(BootstrapFieldsMixin, forms.Form):
    title = forms.CharField(max_length=180, required=False, label="Idea title", widget=forms.TextInput(attrs={"placeholder": "A short name for this idea"}))
    transcript = forms.CharField(label="Your idea", widget=forms.Textarea(attrs={"rows": 7, "placeholder": "Speak or type your brain-dump here..."}))
    brand_voice = forms.ModelChoiceField(queryset=BrandProfile.objects.none(), empty_label=None, label="Brand voice")
    language = forms.ChoiceField(choices=[("English", "English"), ("Hindi", "Hindi"), ("Hinglish", "Hinglish")], initial="Hinglish")

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        default = BrandProfile.default_for(user)
        self.fields["brand_voice"].queryset = BrandProfile.objects.filter(user=user)
        self.fields["brand_voice"].initial = default.pk
        self.fields["language"].initial = default.preferred_language
        self.style_fields()

class BrandProfileForm(BootstrapFieldsMixin, forms.ModelForm):
    example_file = forms.FileField(required=False, label="Import writing examples", help_text="Optional .txt or .md file, up to 1 MB. Its text is added to your examples; the uploaded file is not kept.")
    class Meta:
        model = BrandProfile
        exclude = ("user", "created_at", "updated_at")
        widgets = {
            "sample_content": forms.Textarea(attrs={"rows": 5}),
            "phrases_to_use": forms.Textarea(attrs={"rows": 2}),
            "phrases_to_avoid": forms.Textarea(attrs={"rows": 2}),
            "hinglish_level": forms.NumberInput(attrs={"min": 0, "max": 100}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Name first, the default switch last.
        self.order_fields(["brand_name"] + [f for f in self.fields if f not in ("brand_name", "is_default")] + ["is_default"])
        self.fields["preferred_language"].label = "Usual language"
        self.fields["hinglish_level"].min_value = 0
        self.fields["hinglish_level"].max_value = 100
        self.style_fields()

    def clean_example_file(self):
        file = self.cleaned_data.get("example_file")
        if not file:
            return file
        if not file.name.lower().endswith((".txt", ".md")):
            raise forms.ValidationError("Upload a plain text .txt or .md file.")
        if file.size > 1_000_000:
            raise forms.ValidationError("The example file must be smaller than 1 MB.")
        try:
            file.seek(0)
            content = file.read().decode("utf-8")
        except UnicodeDecodeError as exc:
            raise forms.ValidationError("The example file must use UTF-8 text.") from exc
        finally:
            file.seek(0)
        self.cleaned_data["example_file_text"] = content
        return file

class DraftForm(BootstrapFieldsMixin, forms.ModelForm):
    class Meta:
        model = PlatformDraft
        fields = ("content",)
        widgets = {"content": forms.Textarea(attrs={"rows": 9})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.style_fields()

class ProfileSettingsForm(BootstrapFieldsMixin, forms.ModelForm):
    class Meta:
        model = Profile
        fields = ("display_name",)
        widgets = {"display_name": forms.TextInput(attrs={"placeholder": "Your name"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.style_fields()

class BriefReviewForm(BootstrapFieldsMixin, forms.Form):
    """The cleaned-up brief, one field each, so the creator can fix it before drafts are written."""

    title = forms.CharField(max_length=180, required=False, label="Title")
    hook = forms.CharField(max_length=300, label="Hook", help_text="The opening line that makes people stop scrolling.")
    story = forms.CharField(label="Story", widget=forms.Textarea(attrs={"rows": 4}))
    key_points = forms.CharField(label="Key points", help_text="One per line.", widget=forms.Textarea(attrs={"rows": 4}))
    takeaway = forms.CharField(max_length=500, label="Takeaway")
    audience = forms.CharField(max_length=300, label="Audience")
    problem = forms.CharField(required=False, label="Problem", widget=forms.Textarea(attrs={"rows": 2}))
    solution = forms.CharField(required=False, label="Solution", widget=forms.Textarea(attrs={"rows": 2}))
    angle = forms.CharField(required=False, max_length=500, label="Angle")
    cta = forms.CharField(max_length=300, label="Call to action")

    brand_voice = forms.ModelChoiceField(queryset=BrandProfile.objects.none(), empty_label=None, label="Write the drafts in this voice")

    BRIEF_FIELDS = ("hook", "story", "key_points", "takeaway", "audience", "problem", "solution", "angle", "cta")

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["brand_voice"].queryset = BrandProfile.objects.filter(user=user)
        self.style_fields()

    @classmethod
    def initial_from(cls, session):
        brief = session.brief_data
        initial = {"title": session.title, "brand_voice": session.voice.pk}
        for field in cls.BRIEF_FIELDS:
            value = brief.get(field, "")
            initial[field] = "\n".join(value) if isinstance(value, list) else value
        return initial

    def brief(self, existing):
        """The existing brief updated with the reviewed fields."""
        brief = dict(existing)
        for field in self.BRIEF_FIELDS:
            brief[field] = self.cleaned_data[field].strip()
        brief["key_points"] = [line.strip(" -•\t") for line in brief["key_points"].splitlines() if line.strip(" -•\t")]
        return brief
