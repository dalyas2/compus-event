from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.forms import SignUpForm


User = get_user_model()


class AuthenticationTests(TestCase):
    def test_sign_up_creates_a_student(self):
        response = self.client.post(
            reverse("signup"),
            {
                "username": "newstudent",
                "email": "newstudent@example.com",
                "password1": "A-unique-password-123!",
                "password2": "A-unique-password-123!",
            },
        )

        self.assertRedirects(response, reverse("login"))
        user = User.objects.get(username="newstudent")
        self.assertEqual(user.role, User.Role.STUDENT)

    def test_sign_up_ignores_submitted_role(self):
        self.assertNotIn("role", SignUpForm.base_fields)

        self.client.post(
            reverse("signup"),
            {
                "username": "rolehacker",
                "email": "rolehacker@example.com",
                "password1": "A-unique-password-123!",
                "password2": "A-unique-password-123!",
                "role": User.Role.ADMIN,
            },
        )

        user = User.objects.get(username="rolehacker")
        self.assertEqual(user.role, User.Role.STUDENT)

    def test_login_redirects_to_event_list(self):
        User.objects.create_user(
            username="student",
            email="student@example.com",
            password="A-unique-password-123!",
        )

        response = self.client.post(
            reverse("login"),
            {
                "username": "student",
                "password": "A-unique-password-123!",
            },
        )

        self.assertRedirects(response, reverse("event_list"))

    def test_logout_uses_post_and_clears_session(self):
        user = User.objects.create_user(
            username="student",
            email="student@example.com",
            password="A-unique-password-123!",
        )
        self.assertEqual(self.client.get(reverse("logout")).status_code, 405)
        self.client.force_login(user)

        response = self.client.post(reverse("logout"))

        self.assertRedirects(response, reverse("login"))
        event_response = self.client.get(reverse("event_list"))
        self.assertRedirects(
            event_response,
            f"{reverse('login')}?next={reverse('event_list')}",
        )

    def test_navbar_shows_guest_and_authenticated_actions(self):
        guest_response = self.client.get(reverse("signup"))
        self.assertContains(guest_response, reverse("login"))
        self.assertContains(guest_response, reverse("signup"))
        self.assertContains(guest_response, 'class="form-control"')

        login_response = self.client.get(reverse("login"))
        self.assertContains(login_response, 'class="form-control"')
        self.assertNotContains(login_response, "form-text")

    def test_signup_renders_field_errors_under_bootstrap_fields(self):
        response = self.client.post(reverse("signup"), {})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'class="form-control"')
        self.assertContains(response, "invalid-feedback d-block")

        user = User.objects.create_user(
            username="student",
            email="student@example.com",
            password="A-unique-password-123!",
        )
        self.client.force_login(user)
        user_response = self.client.get(reverse("event_list"))

        self.assertContains(user_response, "student")
        self.assertContains(user_response, 'class="badge role-badge">Student</span>')
        self.assertContains(user_response, 'method="post"')
        self.assertContains(user_response, reverse("logout"))

    def test_event_list_requires_login(self):
        response = self.client.get(reverse("event_list"))

        self.assertRedirects(
            response,
            f"{reverse('login')}?next={reverse('event_list')}",
        )
