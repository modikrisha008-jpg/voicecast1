"""Smoke tests for the demo path. Run with: python manage.py test

Gemini is never called: each test runs in demo mode or with a fake Gemini, and any
real network request fails the test, so these are fast and use no API quota.
"""
from datetime import timedelta
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import BrandProfile, IdeaSession, PlatformDraft
from .services import GeminiError, platforms_in

TRANSCRIPT = (
    "I learned SQL joins this week. Inner join keeps only the matches, left join keeps "
    "everything on the left. Beginners mix them up all the time."
)

FAKE_BRIEF = {
    "hook": "Most beginners pick the wrong SQL join.",
    "story": "This week I finally understood joins.",
    "key_points": ["Inner join keeps matches", "Left join keeps the left table"],
    "takeaway": "Draw the two tables before you write the join.",
    "audience": "SQL beginners",
    "problem": "Joins are confusing",
    "solution": "Picture the tables",
    "angle": "A simple mental model",
    "cta": "Which join confused you most?",
    "tone": "friendly",
    "sensitive": False,
}

FAKE_DRAFTS = {
    "linkedin": "LinkedIn draft about SQL joins.",
    "x": "1/2 post\n\n2/2 post",
    "instagram": "[0:00-0:03]\nVO: Joins!\nON-SCREEN: Joins",
    "blog": "Title: SQL joins\nMeta description: Joins made simple\n\nBody",
}


def no_network(*args, **kwargs):
    raise AssertionError("A test tried to call Gemini over the network.")


class SmokeTestCase(TestCase):
    """Logs in a fresh user. Demo mode (no Gemini) unless a test says otherwise."""

    def setUp(self):
        # Started here, not as a class decorator: a class decorator doesn't reach subclasses' tests.
        for patcher in [
            mock.patch("core.services.urlopen", no_network),
            mock.patch("core.views.ai_configured", return_value=False),
        ]:
            patcher.start()
            self.addCleanup(patcher.stop)
        self.client.post(reverse("signup"), {
            "first_name": "Asha", "username": "asha", "email": "asha@example.com",
            "password1": "Zx!93kdLq0", "password2": "Zx!93kdLq0",
        })
        self.user = User.objects.get(username="asha")

    def use_fake_gemini(self, brief=FAKE_BRIEF, drafts=FAKE_DRAFTS):
        for target, value in [
            ("core.views.ai_configured", mock.DEFAULT),
            ("core.views.generate_brief", mock.DEFAULT),
            ("core.views.generate_drafts", mock.DEFAULT),
        ]:
            patcher = mock.patch(target)
            mocked = patcher.start()
            self.addCleanup(patcher.stop)
            if target.endswith("ai_configured"):
                mocked.return_value = True
            elif target.endswith("generate_brief"):
                mocked.return_value = dict(brief)
                self.fake_brief = mocked
            else:
                mocked.return_value = dict(drafts)
                self.fake_drafts = mocked

    def new_idea(self, voice=None, language="English"):
        voice = voice or BrandProfile.default_for(self.user)
        response = self.client.post(reverse("workspace"), {
            "title": "SQL joins", "transcript": TRANSCRIPT,
            "language": language, "brand_voice": voice.pk,
        })
        session = IdeaSession.objects.filter(user=self.user).latest("created_at")
        self.assertRedirects(response, reverse("brief_review", args=[session.pk]))
        return session

    def confirm_brief(self, session, voice=None, **changes):
        data = {
            "title": session.title, "hook": "A hook", "story": "A story",
            "key_points": "One\nTwo", "takeaway": "A takeaway", "audience": "Beginners",
            "problem": "", "solution": "", "angle": "", "cta": "Tell me yours",
            "brand_voice": (voice or session.voice).pk,
        }
        data.update(changes)
        return self.client.post(reverse("brief_review", args=[session.pk]), data)

    def make_drafts(self):
        session = self.new_idea()
        self.confirm_brief(session)
        return session


class AccountTests(SmokeTestCase):
    def test_signup_creates_a_default_voice(self):
        voices = BrandProfile.objects.filter(user=self.user)
        self.assertEqual(voices.count(), 1)
        self.assertTrue(voices.get().is_default)

    def test_app_pages_load(self):
        session = self.make_drafts()
        for name, args in [
            ("dashboard", []), ("workspace", []), ("history", []), ("calendar", []),
            ("brand_settings", []), ("brand_create", []), ("settings_page", []),
            ("session_detail", [session.pk]), ("brief_review", [session.pk]),
        ]:
            with self.subTest(page=name):
                self.assertEqual(self.client.get(reverse(name, args=args)).status_code, 200)

    def test_logged_out_users_are_sent_to_login(self):
        self.client.logout()
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response["Location"])

    def test_users_cannot_open_each_others_data(self):
        session = self.make_drafts()
        draft = session.drafts.first()
        voice = BrandProfile.default_for(self.user)

        self.client.logout()
        stranger = User.objects.create_user("stranger", password="Zx!93kdLq0")
        self.client.force_login(stranger)

        for url in [
            reverse("session_detail", args=[session.pk]),
            reverse("brief_review", args=[session.pk]),
            reverse("brand_edit", args=[voice.pk]),
        ]:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(reverse("update_draft", args=[draft.pk]), {"content": "x"}).status_code, 404)
        self.assertEqual(self.client.post(reverse("brand_delete", args=[voice.pk])).status_code, 404)
        self.assertTrue(BrandProfile.objects.filter(pk=voice.pk).exists())


class IdeaFlowTests(SmokeTestCase):
    def test_demo_mode_makes_a_brief_and_four_drafts(self):
        session = self.new_idea()
        self.assertTrue(session.brief_data.get("hook"))

        response = self.confirm_brief(session, hook="My own hook")
        self.assertRedirects(response, reverse("session_detail", args=[session.pk]))
        session.refresh_from_db()
        self.assertEqual(session.brief_data["hook"], "My own hook")
        self.assertEqual(session.drafts.count(), 4)

    def test_fake_gemini_brief_and_drafts_are_saved(self):
        self.use_fake_gemini()
        session = self.new_idea()
        self.assertEqual(session.brief_data["hook"], FAKE_BRIEF["hook"])

        self.confirm_brief(session)
        saved = {d.platform: d.content for d in session.drafts.all()}
        self.assertEqual(saved, FAKE_DRAFTS)

    def test_gemini_error_keeps_the_users_text(self):
        self.use_fake_gemini()
        self.fake_brief.side_effect = GeminiError("Gemini is busy right now.")
        response = self.client.post(reverse("workspace"), {
            "title": "", "transcript": TRANSCRIPT, "language": "English",
            "brand_voice": BrandProfile.default_for(self.user).pk,
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Gemini is busy right now.")
        self.assertContains(response, "Inner join keeps only the matches")
        self.assertFalse(IdeaSession.objects.filter(user=self.user).exists())

    def test_voice_edit_changes_only_the_named_platform(self):
        self.use_fake_gemini()
        session = self.make_drafts()
        self.fake_drafts.return_value = {"linkedin": "Shorter LinkedIn post."}

        self.client.post(reverse("regenerate_session", args=[session.pk]), {
            "instruction": "make the LinkedIn post shorter",
        })
        self.assertEqual(self.fake_drafts.call_args.kwargs["platforms"], ("linkedin",))
        drafts = {d.platform: d.content for d in session.drafts.all()}
        self.assertEqual(drafts["linkedin"], "Shorter LinkedIn post.")
        self.assertEqual(drafts["x"], FAKE_DRAFTS["x"])

    def test_voice_edit_keeps_approved_drafts(self):
        self.use_fake_gemini()
        session = self.make_drafts()
        linkedin = session.drafts.get(platform="linkedin")
        self.client.post(reverse("update_draft", args=[linkedin.pk]), {"content": linkedin.content, "action": "approve"})

        self.client.post(reverse("regenerate_session", args=[session.pk]), {"instruction": "make the LinkedIn post shorter"})
        linkedin.refresh_from_db()
        self.assertEqual(linkedin.content, FAKE_DRAFTS["linkedin"])
        self.assertEqual(self.fake_drafts.call_count, 1)  # only the first drafts call

    def test_platforms_in_reads_the_instruction(self):
        self.assertEqual(platforms_in("make the LinkedIn post shorter"), ("linkedin",))
        self.assertIn("x", platforms_in("X thread mein ek joke daalo"))
        self.assertEqual(platforms_in("make everything friendlier"), ())


class DraftTests(SmokeTestCase):
    def setUp(self):
        super().setUp()
        self.session = self.make_drafts()
        self.draft = self.session.drafts.get(platform="linkedin")

    def approve(self):
        self.client.post(reverse("update_draft", args=[self.draft.pk]), {"content": self.draft.content, "action": "approve"})
        self.draft.refresh_from_db()

    def schedule(self, when, zone="Asia/Kolkata"):
        response = self.client.post(reverse("schedule_draft", args=[self.draft.pk]), {
            "scheduled_at": when, "time_zone": zone,
        }, follow=True)
        self.draft.refresh_from_db()
        return response

    def future(self, minutes=60):
        return (timezone.localtime() + timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M")

    def test_approve_schedule_and_remove(self):
        self.approve()
        self.assertEqual(self.draft.status, "Approved")
        self.assertTrue(self.draft.human_approved)

        response = self.schedule(self.future())
        self.assertEqual(self.draft.status, "Scheduled")
        self.assertContains(response, "Scheduled for")

        self.client.post(reverse("unschedule_draft", args=[self.draft.pk]))
        self.draft.refresh_from_db()
        self.assertIsNone(self.draft.scheduled_at)
        self.assertEqual(self.draft.status, "Approved")

    def test_editing_an_approved_draft_sends_it_back_for_review(self):
        self.approve()
        self.client.post(reverse("update_draft", args=[self.draft.pk]), {"content": "New text"})
        self.draft.refresh_from_db()
        self.assertEqual(self.draft.status, "Needs review")
        self.assertFalse(self.draft.human_approved)

    def test_cannot_schedule_before_approving(self):
        response = self.schedule(self.future())
        self.assertIsNone(self.draft.scheduled_at)
        self.assertContains(response, "Approve this draft before scheduling it.")

    def test_bad_schedule_times_are_explained(self):
        self.approve()
        now = timezone.localtime().strftime("%Y-%m-%dT%H:%M")
        for when, zone, message in [
            (now, "Asia/Kolkata", "That time has already passed."),
            ("", "Asia/Kolkata", "Enter a date and time"),
            (self.future(), "Mars/Base", "isn&#x27;t a time zone we know"),
        ]:
            with self.subTest(when=when, zone=zone):
                response = self.schedule(when, zone)
                self.assertContains(response, message)
                self.assertContains(response, "alert-danger")
                self.assertIsNone(self.draft.scheduled_at)

    def test_scheduled_draft_shows_on_calendar(self):
        self.approve()
        self.schedule(self.future())
        self.assertContains(self.client.get(reverse("calendar")), self.session.title)


class BrandVoiceTests(SmokeTestCase):
    def add_voice(self, name, language="English", default=False):
        data = {
            "brand_name": name, "target_audience": "", "content_focus": "",
            "preferred_language": language, "tone": "Friendly", "phrases_to_use": "",
            "phrases_to_avoid": "", "sample_content": "", "hinglish_level": 35,
        }
        if default:
            data["is_default"] = "on"
        self.client.post(reverse("brand_create"), data)
        return BrandProfile.objects.get(user=self.user, brand_name=name)

    def test_add_voice_and_make_it_default(self):
        company = self.add_voice("Company page")
        self.assertFalse(company.is_default)

        self.client.post(reverse("brand_make_default", args=[company.pk]))
        self.assertEqual(BrandProfile.default_for(self.user), company)
        self.assertEqual(BrandProfile.objects.filter(user=self.user, is_default=True).count(), 1)

    def test_chosen_voice_is_used_for_brief_and_drafts(self):
        self.use_fake_gemini()
        company = self.add_voice("Company page")
        tech = self.add_voice("Tech tips", language="Hinglish")

        session = self.new_idea(voice=company)
        self.assertEqual(session.brand_voice, company)
        self.assertEqual(self.fake_brief.call_args.args[2], company)

        self.confirm_brief(session, voice=tech)  # switched on the review page
        session.refresh_from_db()
        self.assertEqual(session.brand_voice, tech)
        self.assertEqual(self.fake_drafts.call_args.args[2], tech)

    def test_deleting_a_voice_moves_its_ideas(self):
        company = self.add_voice("Company page", default=True)
        session = self.new_idea(voice=company)

        self.client.post(reverse("brand_delete", args=[company.pk]))
        session.refresh_from_db()
        remaining = BrandProfile.objects.get(user=self.user)
        self.assertEqual(session.brand_voice, remaining)
        self.assertTrue(remaining.is_default)

    def test_last_voice_cannot_be_deleted(self):
        voice = BrandProfile.default_for(self.user)
        response = self.client.post(reverse("brand_delete", args=[voice.pk]), follow=True)
        self.assertTrue(BrandProfile.objects.filter(pk=voice.pk).exists())
        self.assertContains(response, "You need at least one brand voice")

    def test_cannot_pick_someone_elses_voice(self):
        other = User.objects.create_user("other", password="Zx!93kdLq0")
        their_voice = BrandProfile.default_for(other)
        response = self.client.post(reverse("workspace"), {
            "title": "", "transcript": TRANSCRIPT, "language": "English", "brand_voice": their_voice.pk,
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(IdeaSession.objects.filter(user=self.user).exists())


class LibraryTests(SmokeTestCase):
    def test_archive_delete_and_export(self):
        session = self.make_drafts()

        self.client.post(reverse("toggle_archive", args=[session.pk]))
        session.refresh_from_db()
        self.assertTrue(session.archived)

        export = self.client.get(reverse("export_data")).json()
        self.assertEqual(export["ideas"][0]["title"], session.title)
        self.assertEqual(len(export["ideas"][0]["drafts"]), 4)
        self.assertEqual(len(export["brand_voices"]), 1)

        self.client.post(reverse("delete_session", args=[session.pk]))
        self.assertFalse(IdeaSession.objects.filter(pk=session.pk).exists())
        self.assertFalse(PlatformDraft.objects.filter(idea_session_id=session.pk).exists())
