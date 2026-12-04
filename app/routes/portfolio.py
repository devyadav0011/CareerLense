from flask import Blueprint, jsonify, request, session

from ..models import CommunityPost, OAuthAccount, PortfolioSite, User, UserConnection, UserProfile, db
from ..services.github_analyzer import GitHubAnalyzerService
from ..utils.helpers import slugify
from ..utils.security import decrypt_secret, rate_limit

portfolio_bp = Blueprint('portfolio', __name__, url_prefix='/api')


@portfolio_bp.route('/github/analyze', methods=['POST'])
@rate_limit(limit=20, window_seconds=300, scope='github_analyze')
def analyze_github():
    data = request.get_json(silent=True) or {}
    username_or_url = (data.get('username') or data.get('url') or '').strip()
    if not username_or_url:
        return jsonify({'error': 'Provide a GitHub username or profile URL.'}), 400
    uid = session.get('user_id')
    token = None
    if uid:
        oauth = OAuthAccount.query.filter_by(user_id=uid, provider='github').first()
        if oauth and oauth.access_token_enc:
            token = decrypt_secret(oauth.access_token_enc)
    try:
        res = GitHubAnalyzerService.analyze_profile(username_or_url, user_id=uid, access_token=token)
        return jsonify({'success': True, 'analysis': res})
    except ValueError as ve:
        return jsonify({'error': str(ve)}), 400


@portfolio_bp.route('/portfolio', methods=['GET', 'PUT'])
def manage_portfolio():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    user = db.session.get(User, uid)
    site = PortfolioSite.query.filter_by(user_id=uid).first()

    if request.method == 'GET':
        if not site:
            profile = UserProfile.query.filter_by(user_id=uid).first()
            default_data = profile.confirmed_json if (profile and profile.confirmed_json) else {
                'personal_info': {'full_name': user.name, 'title': profile.headline if profile else ''},
                'skills': {'all': []},
                'projects': [],
                'experience': [],
                'education': [],
            }
            return jsonify({'portfolio': {'slug': user.username or slugify(user.name), 'template': 'modern', 'is_published': False, 'allow_indexing': False, 'data': default_data}})
        return jsonify({'portfolio': site.to_dict()})

    data = request.get_json(silent=True) or {}
    slug = slugify(data.get('slug') or (site.slug if site else None) or user.username or user.name)
    conflict = PortfolioSite.query.filter(PortfolioSite.slug == slug, PortfolioSite.user_id != uid).first()
    if conflict:
        return jsonify({'error': f'Slug "{slug}" is already taken.'}), 409

    if not site:
        site = PortfolioSite(user_id=uid, slug=slug, data_json=data.get('data') or {})
        db.session.add(site)
    else:
        site.slug = slug
        if 'data' in data:
            site.data_json = data['data']
    if 'template' in data:
        site.template = data['template']
    if 'is_published' in data:
        site.is_published = bool(data['is_published'])
    if 'allow_indexing' in data:
        site.allow_indexing = bool(data['allow_indexing'])
    db.session.commit()
    return jsonify({'success': True, 'portfolio': site.to_dict(), 'public_url': f'/p/{site.slug}' if site.is_published else None})


# --- Professional Networking & Community ---

@portfolio_bp.route('/community/posts', methods=['GET', 'POST'])
def community_posts():
    if request.method == 'GET':
        topic = request.args.get('topic')
        q = CommunityPost.query.filter_by(is_hidden=False)
        if topic:
            q = q.filter_by(topic=topic)
        posts = q.order_by(CommunityPost.created_at.desc()).limit(30).all()
        out = []
        for p in posts:
            author = db.session.get(User, p.user_id)
            out.append({
                'id': p.id,
                'title': p.title,
                'body': p.body,
                'topic': p.topic,
                'is_mentorship_offer': p.is_mentorship_offer,
                'author_name': author.name if author else 'Member',
                'author_username': author.username if author else None,
                'created_at': p.created_at.isoformat() if p.created_at else None,
            })
        return jsonify({'posts': out})

    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Sign in to post in CareerLense Community.'}), 401
    data = request.get_json(silent=True) or {}
    title = (data.get('title') or '').strip()
    body = (data.get('body') or '').strip()
    if len(title) < 4 or len(body) < 10:
        return jsonify({'error': 'Title (4+ chars) and body (10+ chars) are required.'}), 400
    post = CommunityPost(
        user_id=uid,
        title=title[:200],
        body=body[:4000],
        topic=(data.get('topic') or 'career')[:60],
        is_mentorship_offer=bool(data.get('is_mentorship_offer', False)),
    )
    db.session.add(post)
    db.session.commit()
    return jsonify({'success': True, 'post_id': post.id}), 201


@portfolio_bp.route('/community/posts/<int:post_id>/report', methods=['POST'])
def report_post(post_id: int):
    post = db.session.get(CommunityPost, post_id)
    if not post:
        return jsonify({'error': 'Post not found.'}), 404
    post.report_count = (post.report_count or 0) + 1
    if post.report_count >= 5:
        post.is_hidden = True
    db.session.commit()
    return jsonify({'success': True, 'message': 'Post flagged for moderation review.'})


@portfolio_bp.route('/network/connect', methods=['POST'])
def connect_user():
    uid = session.get('user_id')
    if not uid:
        return jsonify({'error': 'Authentication required.'}), 401
    data = request.get_json(silent=True) or {}
    target_id = data.get('target_user_id')
    if not target_id or int(target_id) == uid:
        return jsonify({'error': 'Valid target user required.'}), 400
    action = data.get('action', 'connect')
    status = 'blocked' if action == 'block' else 'pending'
    existing = UserConnection.query.filter_by(requester_id=uid, recipient_id=target_id).first()
    if not existing:
        existing = UserConnection(requester_id=uid, recipient_id=target_id, status=status)
        db.session.add(existing)
    else:
        existing.status = status
    db.session.commit()
    return jsonify({'success': True, 'status': existing.status})
