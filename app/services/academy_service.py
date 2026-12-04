import ast
import json
import subprocess
import sys
from datetime import datetime, timezone
from typing import Any, Dict, List

from ..models import AssessmentAttempt, LearningProgress, db


ACADEMY_MODULES = [
    {'slug': 'dsa', 'title': 'Data Structures & Algorithms', 'category': 'Core CS', 'level': 'Beginner–Advanced', 'topics': ['Arrays & Hashing', 'Two Pointers', 'Trees & Graphs', 'Dynamic Programming']},
    {'slug': 'python', 'title': 'Python Engineering', 'category': 'Languages', 'level': 'Beginner–Pro', 'topics': ['Generators & Decorators', 'Asyncio', 'Memory Model', 'Testing with pytest']},
    {'slug': 'java', 'title': 'Java & Spring Foundations', 'category': 'Languages', 'level': 'Beginner–Pro', 'topics': ['JVM & GC', 'Collections', 'Streams', 'Concurrency']},
    {'slug': 'cpp', 'title': 'C & C++', 'category': 'Languages', 'level': 'Core', 'topics': ['Pointers & Memory', 'STL', 'Move Semantics', 'Smart Pointers']},
    {'slug': 'javascript', 'title': 'JavaScript & TypeScript', 'category': 'Languages', 'level': 'Beginner–Pro', 'topics': ['Event Loop', 'Closures', 'Promises & Async', 'Type Narrowing']},
    {'slug': 'web-dev', 'title': 'Full-Stack Web Development', 'category': 'Engineering', 'level': 'Practical', 'topics': ['HTTP & REST', 'Auth & Security', 'Caching', 'Frontend Performance']},
    {'slug': 'ai', 'title': 'Artificial Intelligence Engineering', 'category': 'AI/ML', 'level': 'Applied', 'topics': ['LLM Prompting', 'Tool Calling', 'RAG', 'Evaluation & Guardrails']},
    {'slug': 'ml', 'title': 'Machine Learning', 'category': 'AI/ML', 'level': 'Applied', 'topics': ['Supervised Learning', 'Feature Engineering', 'Cross-Validation', 'Model Metrics']},
    {'slug': 'dbms', 'title': 'Database Management Systems', 'category': 'Core CS', 'level': 'Core', 'topics': ['ACID & Transactions', 'Normalization', 'B-Tree Indexes', 'Isolation Levels']},
    {'slug': 'os', 'title': 'Operating Systems', 'category': 'Core CS', 'level': 'Core', 'topics': ['Processes & Threads', 'Scheduling', 'Deadlocks', 'Virtual Memory']},
    {'slug': 'cn', 'title': 'Computer Networks', 'category': 'Core CS', 'level': 'Core', 'topics': ['TCP vs UDP', 'HTTP/2 & TLS', 'DNS', 'Load Balancing']},
    {'slug': 'oop', 'title': 'Object-Oriented Programming', 'category': 'Core CS', 'level': 'Core', 'topics': ['SOLID Principles', 'Polymorphism', 'Design Patterns', 'Composition']},
    {'slug': 'sql', 'title': 'SQL & Query Optimization', 'category': 'Data', 'level': 'Practical', 'topics': ['Joins & CTEs', 'Window Functions', 'EXPLAIN Plans', 'Indexing']},
    {'slug': 'git', 'title': 'Git & GitHub Workflows', 'category': 'Tooling', 'level': 'Essential', 'topics': ['Branching & Rebase', 'Pull Requests', 'Bisect', 'CI Workflows']},
    {'slug': 'system-design', 'title': 'System Design', 'category': 'Architecture', 'level': 'Intermediate–Senior', 'topics': ['Rate Limiting', 'Queues & Workers', 'Sharding', 'Caching']},
    {'slug': 'aptitude', 'title': 'Quantitative Aptitude', 'category': 'Placements', 'level': 'Campus Prep', 'topics': ['Percentages & Ratios', 'Time & Work', 'Probability', 'Permutations']},
    {'slug': 'logical-reasoning', 'title': 'Logical Reasoning', 'category': 'Placements', 'level': 'Campus Prep', 'topics': ['Seating & Puzzles', 'Syllogisms', 'Data Sufficiency', 'Series']},
    {'slug': 'verbal-ability', 'title': 'Verbal Ability', 'category': 'Placements', 'level': 'Campus Prep', 'topics': ['Reading Comprehension', 'Grammar Correction', 'Para Jumbles', 'Precision']},
    {'slug': 'hr-prep', 'title': 'HR Interview Preparation', 'category': 'Interviews', 'level': 'All Levels', 'topics': ['STAR Method', 'Conflict Resolution', 'Strengths & Growth', 'Salary Talks']},
]

CODING_CHALLENGES = [
    {
        'id': 'two-sum',
        'title': 'Two Sum Indices',
        'module': 'dsa',
        'difficulty': 'Easy',
        'description': 'Write `solve(nums, target)` returning a list `[i, j]` (i < j) such that `nums[i] + nums[j] == target`.',
        'starter_code': 'def solve(nums, target):\n    seen = {}\n    for i, n in enumerate(nums):\n        if target - n in seen:\n            return [seen[target - n], i]\n        seen[n] = i\n    return []\n',
        'tests': [
            {'args': [[2, 7, 11, 15], 9], 'expected': [0, 1]},
            {'args': [[3, 2, 4], 6], 'expected': [1, 2]},
        ],
    },
    {
        'id': 'valid-palindrome',
        'title': 'Valid Alphanumeric Palindrome',
        'module': 'python',
        'difficulty': 'Easy',
        'description': 'Write `solve(s)` returning True if `s` is a palindrome considering only lowercase alphanumeric characters.',
        'starter_code': 'def solve(s):\n    clean = "".join(c.lower() for c in s if c.isalnum())\n    return clean == clean[::-1]\n',
        'tests': [
            {'args': ['A man, a plan, a canal: Panama'], 'expected': True},
            {'args': ['race a car'], 'expected': False},
        ],
    },
]

APTITUDE_QUESTIONS = [
    {
        'id': 'apt-1',
        'category': 'aptitude',
        'question': 'A developer speeds up an API from 250 ms to 150 ms. What is the percentage reduction in latency?',
        'options': ['30%', '40%', '50%', '66.7%'],
        'answer_index': 1,
        'explanation': 'Reduction = (250 - 150) / 250 = 100 / 250 = 40%.',
    },
    {
        'id': 'apt-2',
        'category': 'logical-reasoning',
        'question': 'If all Flask services are Python apps and some Python apps use Redis, which conclusion definitely follows?',
        'options': ['All Flask services use Redis', 'Some Python apps are Flask services (assuming non-empty)', 'No Flask service uses Redis', 'All Redis apps use Flask'],
        'answer_index': 1,
        'explanation': 'From "all A are B" (assuming A exists), it follows that some B are A.',
    },
    {
        'id': 'apt-3',
        'category': 'sql',
        'question': 'Which SQL clause filters groups AFTER aggregation (`GROUP BY`)?',
        'options': ['WHERE', 'HAVING', 'ORDER BY', 'DISTINCT'],
        'answer_index': 1,
        'explanation': 'WHERE filters individual rows before grouping; HAVING filters grouped rows after aggregation.',
    },
]

FORBIDDEN_AST_NAMES = {
    '__import__', 'open', 'eval', 'exec', 'compile', 'globals', 'locals', 'vars', 'dir',
    'getattr', 'setattr', 'delattr', 'input', 'breakpoint', 'exit', 'quit',
}
FORBIDDEN_MODULES = {
    'os', 'sys', 'subprocess', 'socket', 'pathlib', 'shutil', 'importlib', 'ctypes',
    'urllib', 'requests', 'http', 'multiprocessing', 'threading',
}


class AcademyService:
    """CareerLense Academy modules, daily practice, sandboxed Python execution, and progress tracking."""

    @classmethod
    def get_catalog(cls) -> Dict[str, Any]:
        return {
            'modules': ACADEMY_MODULES,
            'daily_coding': CODING_CHALLENGES[0],
            'daily_aptitude': APTITUDE_QUESTIONS[0],
            'coding_challenges': CODING_CHALLENGES,
            'aptitude_questions': APTITUDE_QUESTIONS,
        }

    @classmethod
    def run_python_sandbox(cls, user_code: str, challenge_id: str) -> Dict[str, Any]:
        challenge = next((c for c in CODING_CHALLENGES if c['id'] == challenge_id), None)
        if not challenge:
            raise ValueError('Challenge not found.')
        if len(user_code or '') > 10000:
            raise ValueError('Submitted code exceeds 10KB limit.')

        # 1. Static AST safety audit before execution
        try:
            tree = ast.parse(user_code)
        except SyntaxError as se:
            return {'passed': False, 'error': f'SyntaxError on line {se.lineno}: {se.msg}', 'results': []}

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.split('.')[0] in FORBIDDEN_MODULES:
                        return {'passed': False, 'error': f'Restricted module import: {alias.name}', 'results': []}
            elif isinstance(node, ast.ImportFrom):
                if node.module and node.module.split('.')[0] in FORBIDDEN_MODULES:
                    return {'passed': False, 'error': f'Restricted module import: {node.module}', 'results': []}
            elif isinstance(node, ast.Name) and node.id in FORBIDDEN_AST_NAMES:
                return {'passed': False, 'error': f'Restricted builtin call: {node.id}', 'results': []}
            elif isinstance(node, ast.Attribute) and node.attr.startswith('__'):
                return {'passed': False, 'error': 'Dunder attribute access is disallowed in sandbox.', 'results': []}

        # 2. Isolated subprocess execution with strict timeout & empty environment
        harness = (
            'import json\n'
            f'{user_code}\n'
            f'tests = json.loads({json.dumps(json.dumps(challenge["tests"]))})\n'
            'out = []\n'
            'for t in tests:\n'
            '    actual = solve(*t["args"])\n'
            '    out.append({"expected": t["expected"], "actual": actual, "ok": actual == t["expected"]})\n'
            'print(json.dumps({"results": out}))\n'
        )
        try:
            proc = subprocess.run(
                [sys.executable, '-I', '-c', harness],
                capture_output=True,
                text=True,
                timeout=2.5,
                env={},
            )
        except subprocess.TimeoutExpired:
            return {'passed': False, 'error': 'Execution timed out (2.5s CPU limit).', 'results': []}

        if proc.returncode != 0:
            return {'passed': False, 'error': (proc.stderr or 'Runtime error')[:500], 'results': []}

        try:
            parsed = json.loads(proc.stdout.strip().splitlines()[-1])
            results = parsed.get('results', [])
            all_ok = bool(results) and all(r.get('ok') for r in results)
            return {'passed': all_ok, 'results': results, 'error': None}
        except Exception:
            return {'passed': False, 'error': 'Invalid output produced by solution.', 'results': []}

    @classmethod
    def record_completion(cls, user_id: int, module_slug: str, challenge_id: str, score: int = 100) -> Dict[str, Any]:
        prev = LearningProgress.query.filter_by(user_id=user_id).order_by(LearningProgress.completed_at.desc()).first()
        streak = (prev.streak_days + 1) if prev else 1
        badges = []
        if streak >= 3:
            badges.append('3-Day Practice Streak')
        if streak >= 7:
            badges.append('7-Day Consistency Badge')
        if score == 100:
            badges.append('100% Accuracy')

        lp = LearningProgress(
            user_id=user_id,
            module_slug=module_slug,
            challenge_id=challenge_id,
            status='completed',
            score=score,
            streak_days=streak,
            badges_json=badges,
        )
        db.session.add(lp)
        db.session.commit()
        return {'streak_days': streak, 'badges': badges, 'score': score}

    @classmethod
    def submit_aptitude_assessment(cls, answers: Dict[str, int], user_id: int | None = None) -> Dict[str, Any]:
        correct = 0
        details = []
        for q in APTITUDE_QUESTIONS:
            chosen = answers.get(q['id'])
            is_ok = chosen == q['answer_index']
            if is_ok:
                correct += 1
            details.append({
                'id': q['id'],
                'question': q['question'],
                'correct': is_ok,
                'explanation': q['explanation'],
            })
        pct = int(round((correct / len(APTITUDE_QUESTIONS)) * 100))
        if user_id:
            db.session.add(AssessmentAttempt(
                user_id=user_id,
                title='CareerLense Mock Placement Assessment',
                category='mixed',
                total_questions=len(APTITUDE_QUESTIONS),
                correct_answers=correct,
                score_pct=pct,
                answers_json=answers,
            ))
            db.session.commit()
        return {'score_pct': pct, 'correct': correct, 'total': len(APTITUDE_QUESTIONS), 'details': details}
