import re
from typing import Any, Dict, List, Optional

import requests

from ..models import GitHubAnalysis, db


class GitHubAnalyzerService:
    """
    Analyzes public GitHub repositories via official REST API.
    - Never exposes private repositories without explicit OAuth permission.
    - Never treats raw commit/contribution counts as a measure of engineering skill.
    """

    @classmethod
    def extract_username(cls, input_val: str) -> str:
        val = (input_val or '').strip().rstrip('/')
        m = re.search(r'github\.com/([A-Za-z0-9_-]+)', val, re.IGNORECASE)
        if m:
            return m.group(1)
        clean = re.sub(r'[^A-Za-z0-9_-]', '', val)
        if not clean:
            raise ValueError('Please enter a valid GitHub username or profile URL.')
        return clean

    @classmethod
    def analyze_profile(cls, username_or_url: str, user_id: Optional[int] = None, access_token: Optional[str] = None) -> Dict[str, Any]:
        username = cls.extract_username(username_or_url)
        headers = {'Accept': 'application/vnd.github+json', 'User-Agent': 'CareerLense-Analyzer/2.0'}
        if access_token:
            headers['Authorization'] = f'Bearer {access_token}'

        try:
            u_resp = requests.get(f'https://api.github.com/users/{username}', headers=headers, timeout=10)
            if u_resp.status_code == 404:
                raise ValueError(f'GitHub user "{username}" was not found.')
            u_resp.raise_for_status()
            user_meta = u_resp.json()

            r_resp = requests.get(
                f'https://api.github.com/users/{username}/repos',
                headers=headers,
                params={'sort': 'updated', 'per_page': 20, 'type': 'owner'},
                timeout=10,
            )
            r_resp.raise_for_status()
            repos = r_resp.json() if isinstance(r_resp.json(), list) else []
        except ValueError:
            raise
        except Exception as e:
            return {
                'username': username,
                'status': 'unavailable',
                'error': f'Unable to reach GitHub API right now ({str(e)}).',
                'suggestions': ['Verify network connectivity or check the GitHub username spelling.'],
            }

        languages: Dict[str, int] = {}
        repo_summaries = []
        missing_descriptions = 0
        for r in repos:
            if r.get('fork'):
                continue
            lang = r.get('language')
            if lang:
                languages[lang] = languages.get(lang, 0) + 1
            desc = (r.get('description') or '').strip()
            if not desc:
                missing_descriptions += 1
            repo_summaries.append({
                'name': r.get('name'),
                'url': r.get('html_url'),
                'language': lang or 'Mixed',
                'description': desc,
                'stars': r.get('stargazers_count', 0),
                'has_homepage': bool(r.get('homepage')),
                'license': (r.get('license') or {}).get('spdx_id'),
                'topics': r.get('topics') or [],
            })

        suggestions = []
        if missing_descriptions > 0:
            suggestions.append(f'{missing_descriptions} repository(ies) lack a concise description — add problem statements and tech stack summaries.')
        if len(languages) >= 2:
            suggestions.append(f'Good language diversity across {", ".join(list(languages.keys())[:4])}. Pin your top 4–6 projects on your profile.')
        else:
            suggestions.append('Build 2–3 well-documented projects with READMEs, setup steps, and automated tests.')
        suggestions.append('Ensure top repositories include architecture notes, screenshots or API docs, and a test suite.')

        resume_bullets = [
            f"• Built {rs['name']} using {rs['language']}" + (f": {rs['description']}" if rs['description'] else ' (add problem & outcome summary).')
            for rs in repo_summaries[:4]
        ]

        result = {
            'username': username,
            'profile_url': user_meta.get('html_url'),
            'bio': user_meta.get('bio') or '',
            'public_repos_analyzed': len(repo_summaries),
            'languages': languages,
            'top_repositories': repo_summaries[:8],
            'suggestions': suggestions,
            'resume_project_bullets': resume_bullets,
            'disclaimer': 'Analysis focuses on public project documentation, language breadth, and presentation — never raw commit counts.',
        }

        if user_id:
            db.session.add(GitHubAnalysis(user_id=user_id, github_username=username, analysis_json=result))
            db.session.commit()

        return result
