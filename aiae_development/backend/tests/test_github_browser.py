"""Exercise the browser-facing GitHub connect, callback and binding contracts."""

from urllib.parse import parse_qs, urlsplit

from model.database.v1 import GitHubAuthFlow
from tests.github_fixture import GitHubDatabaseCase


class GitHubBrowserTests(GitHubDatabaseCase):
    async def test_browser_flow_selects_repository_and_binds_existing_development(self):
        start = await self.browser.post(self.prefix + "/connect")
        self.assertEqual(start.status_code, 200, start.text)
        cookie = start.headers["set-cookie"]
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=lax", cookie)
        self.assertEqual(start.headers["cache-control"], "no-store")
        data = start.json()["data"]
        state = parse_qs(urlsplit(data["authorization_url"]).query)["state"][0]
        setup = await self.browser.get(
            "/api/v1/integrations/github/setup",
            params={"state": state, "installation_id": 55},
        )
        self.assertEqual(setup.status_code, 303)
        oauth = parse_qs(urlsplit(setup.headers["location"]).query)
        self.assertEqual(oauth["code_challenge_method"], ["S256"])
        self.assertNotEqual(oauth["state"], [state])
        callback = await self.browser.get(
            "/api/v1/integrations/github/callback",
            params={"code": "one-time-code", "state": oauth["state"][0]},
        )
        self.assertEqual(callback.status_code, 200, callback.text)
        self.assertEqual(list(callback.json())[-1], "status_code")
        self.assertNotIn("token", callback.text)
        completed = await self.browser.post(
            self.prefix + "/complete", json={"flow_id": data["flow_id"]}
        )
        self.assertEqual(completed.status_code, 200, completed.text)
        repos = await self.browser.get(self.prefix + "/repositories")
        self.assertEqual([item["id"] for item in repos.json()["data"]], [101])
        binding = await self.browser.put(
            self.prefix + "/repository", json={"repository_id": 101}
        )
        self.assertEqual(binding.status_code, 200, binding.text)
        self.assertEqual(binding.json()["data"]["base_branch"], "development")
        self.assertEqual(binding.json()["data"]["base_sha"], "a" * 40)
        writes = [req for req in self.transport.requests if req.method != "GET"]
        self.assertTrue(
            all(
                req.url.path
                in {"/login/oauth/access_token", "/app/installations/55/access_tokens"}
                for req in writes
            )
        )
        flow = await self.session.get(GitHubAuthFlow, data["flow_id"])
        self.assertIsNone(flow.verified_metadata)
        self.assertEqual(flow.stage, "complete")
        self.assertNotIn("test-user-token", str(flow.__dict__))
        self.assertNotIn("test-installation-token", binding.text)
        self.assertIn("code_verifier", self.transport.requests[0].content.decode())

    async def test_disabled_status_is_available_but_connect_does_not_start(self):
        self.settings.GITHUB_ENABLED = False
        response = await self.browser.get(self.prefix)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["data"]["enabled"])
        response = await self.browser.post(self.prefix + "/connect")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.transport.requests, [])

    async def test_api_rejects_protected_branch_before_provider_calls(self):
        result = await self.browser.put(
            self.prefix + "/repository",
            json={"repository_id": 101, "base_branch": "main"},
        )
        self.assertEqual(result.status_code, 422)
        self.assertEqual(self.transport.requests, [])
