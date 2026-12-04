from datetime import datetime, timezone
from flask import Blueprint, Response, abort, render_template, request, session

from ..models import BlogPost, Company, Job, PortfolioSite, Resume, db
from .tools import PUBLIC_TOOLS_CATALOG

main_bp = Blueprint('main', __name__)


# --- Core Public & SEO Landing Pages ---

@main_bp.route('/')
def index():
    latest_jobs = Job.query.filter_by(status='active', is_flagged=False).order_by(Job.posted_at.desc()).limit(6).all()
    metrics = {
        'active_jobs': Job.query.filter_by(status='active').count(),
        'companies_tracked': Company.query.count(),
        'tools_count': len(PUBLIC_TOOLS_CATALOG),
    }
    return render_template('index.html', latest_jobs=latest_jobs, platform_metrics=metrics)


@main_bp.route('/features')
def features():
    return render_template('features.html')


@main_bp.route('/how-it-works')
def how_it_works():
    return render_template('how_it_works.html')


@main_bp.route('/about')
def about():
    return render_template('about.html')


@main_bp.route('/privacy')
def privacy():
    return render_template('privacy.html')


@main_bp.route('/terms')
def terms():
    return render_template('terms.html')


@main_bp.route('/builder')
@main_bp.route('/resume-builder')
def builder():
    return render_template('builder.html')


@main_bp.route('/analyzer')
@main_bp.route('/resume-analyzer')
def analyzer():
    return render_template('analyzer.html')


@main_bp.route('/ats-resume-checker')
@main_bp.route('/ats-checker')
def ats_resume_checker():
    return render_template('ats_checker.html')


@main_bp.route('/job-matcher')
def job_matcher():
    return render_template('job_matcher.html')


@main_bp.route('/skill-gap-analysis')
def skill_gap_analysis():
    return render_template('skill_gap_analysis.html')


@main_bp.route('/improver')
@main_bp.route('/ai-resume-writer')
def improver():
    return render_template('improver.html')


# --- New CareerLense 2.0 Public SEO Pages ---

@main_bp.route('/jobs')
@main_bp.route('/jobs/<category_slug>')
def jobs_directory(category_slug=None):
    preset_filters = {}
    seo_title = 'Explore Verified Tech Jobs & Career Opportunities — CareerLense'
    seo_desc = 'Search verified software engineering, AI, fresher, and remote job opportunities with explainable AI compatibility scoring.'
    heading = 'Explore Verified Jobs'

    if category_slug == 'remote':
        preset_filters['work_mode'] = 'remote'
        seo_title = 'Remote Software & AI Jobs — CareerLense'
        heading = 'Remote Jobs'
    elif category_slug == 'freshers':
        preset_filters['freshers'] = '1'
        seo_title = 'Fresher & Entry-Level Tech Jobs — CareerLense'
        heading = 'Fresher & Entry-Level Jobs'
    elif category_slug == 'software-engineering':
        preset_filters['q'] = 'Software Engineer'
        seo_title = 'Software Engineering Jobs — CareerLense'
        heading = 'Software Engineering Jobs'
    elif category_slug == 'artificial-intelligence':
        preset_filters['q'] = 'AI Machine Learning'
        seo_title = 'Artificial Intelligence & ML Jobs — CareerLense'
        heading = 'Artificial Intelligence Jobs'
    elif category_slug:
        # Individual job detail page by slug!
        job = Job.query.filter_by(slug=category_slug).first()
        if not job:
            abort(404)
        return render_template('job_detail.html', job=job)

    jobs = Job.query.filter_by(status='active', is_flagged=False).order_by(Job.posted_at.desc()).limit(20).all()
    return render_template(
        'jobs.html',
        initial_jobs=jobs,
        preset_filters=preset_filters,
        seo_title=seo_title,
        seo_desc=seo_desc,
        page_heading=heading,
        is_internships=False,
    )


@main_bp.route('/internships')
@main_bp.route('/internships/<filter_slug>')
def internships_directory(filter_slug=None):
    preset_filters = {'category': 'internship'}
    heading = 'Explore Tech & Engineering Internships'
    seo_title = 'Tech & Engineering Internships — Paid & Remote | CareerLense'
    if filter_slug == 'paid':
        preset_filters['paid_only'] = '1'
        heading = 'Paid Internships'
        seo_title = 'Paid Tech & AI Internships — CareerLense'
    elif filter_slug == 'remote':
        preset_filters['work_mode'] = 'remote'
        heading = 'Remote Internships'
        seo_title = 'Remote Software & AI Internships — CareerLense'

    jobs = Job.query.filter(Job.status == 'active', Job.category.in_(['internship', 'paid_internship'])).order_by(Job.posted_at.desc()).limit(20).all()
    return render_template(
        'jobs.html',
        initial_jobs=jobs,
        preset_filters=preset_filters,
        seo_title=seo_title,
        seo_desc='Discover verified paid, remote, and campus internship opportunities matched to your skills.',
        page_heading=heading,
        is_internships=True,
    )


@main_bp.route('/companies')
@main_bp.route('/companies/<slug>')
def companies_page(slug=None):
    if slug:
        from ..services.company_research import CompanyResearchService
        company = CompanyResearchService.get_or_generate_profile(slug.replace('-', ' ').title())
        return render_template('company_detail.html', company=company)
    companies = Company.query.order_by(Company.name.asc()).limit(50).all()
    return render_template('companies.html', companies=companies)


@main_bp.route('/resume-templates')
def resume_templates():
    return render_template('resume_templates.html')


@main_bp.route('/ai-auto-apply')
def ai_auto_apply_landing():
    return render_template('ai_auto_apply_landing.html')


@main_bp.route('/cover-letter-generator')
def cover_letter_generator():
    return render_template('writing_tools.html', default_tool='cover_letter')


@main_bp.route('/interview-preparation')
def interview_preparation():
    return render_template('interview_coach.html', is_public_landing=True)


@main_bp.route('/career-roadmap')
def career_roadmap_page():
    return render_template('career_roadmap.html')


@main_bp.route('/salary-calculator')
def salary_calculator_page():
    return render_template('tools_hub.html', tools=PUBLIC_TOOLS_CATALOG, active_tool='ctc-to-inhand-estimator')


@main_bp.route('/portfolio-builder')
def portfolio_builder_page():
    return render_template('portfolio_builder.html')


@main_bp.route('/tools')
@main_bp.route('/tools/<tool_slug>')
def tools_hub(tool_slug=None):
    return render_template('tools_hub.html', tools=PUBLIC_TOOLS_CATALOG, active_tool=tool_slug)


@main_bp.route('/blog')
@main_bp.route('/blog/<slug>')
def blog_page(slug=None):
    if slug:
        post = BlogPost.query.filter_by(slug=slug, status='published').first()
        if not post:
            abort(404)
        related = BlogPost.query.filter(BlogPost.status == 'published', BlogPost.id != post.id).limit(3).all()
        return render_template('blog_detail.html', post=post, related=related)
    category = request.args.get('category')
    q = BlogPost.query.filter_by(status='published')
    if category:
        q = q.filter_by(category=category)
    posts = q.order_by(BlogPost.published_at.desc()).limit(30).all()
    return render_template('blog.html', posts=posts, active_category=category)


@main_bp.route('/pricing')
def pricing_page():
    from ..services.payment_service import PaymentService
    return render_template('pricing.html', plans=PaymentService.get_plans())


@main_bp.route('/for-employers')
def for_employers():
    return render_template('employer_portal.html')


@main_bp.route('/for-colleges')
def for_colleges():
    return render_template('college_portal.html')


@main_bp.route('/nimblux')
def nimblux_partnership():
    return render_template('nimblux.html')


@main_bp.route('/p/<slug>')
def public_portfolio(slug: str):
    site = PortfolioSite.query.filter_by(slug=slug, is_published=True).first()
    if not site:
        abort(404)
    return render_template('public_portfolio.html', site=site)


@main_bp.route('/r/<slug>')
def public_shared_resume(slug: str):
    resume = Resume.query.filter_by(share_slug=slug, is_public_shared=True).first()
    if not resume:
        abort(404)
    return render_template('public_resume.html', resume=resume)


# --- Private / Workspace Pages (noindex, nofollow) ---

@main_bp.route('/results')
def results():
    return render_template('results.html')


@main_bp.route('/preview')
def preview():
    return render_template('preview.html')


@main_bp.route('/login')
def login():
    return render_template('login.html')


@main_bp.route('/register')
def register():
    return render_template('register.html')


@main_bp.route('/saved-resumes')
def saved_resumes():
    return render_template('saved_resumes.html')


@main_bp.route('/history')
def history():
    return render_template('history.html')


@main_bp.route('/dashboard')
def dashboard():
    return render_template('dashboard.html')


@main_bp.route('/onboarding')
def onboarding_page():
    return render_template('onboarding.html')


@main_bp.route('/agent')
def agent_page():
    return render_template('agent.html')


@main_bp.route('/auto-apply')
def auto_apply_page():
    return render_template('auto_apply.html')


@main_bp.route('/applications')
def applications_page():
    return render_template('applications.html')


@main_bp.route('/profile')
def profile_page():
    return render_template('profile.html')


@main_bp.route('/resume-tailor')
def resume_tailor_page():
    return render_template('resume_tailor.html')


@main_bp.route('/interview-coach')
def interview_coach_page():
    return render_template('interview_coach.html', is_public_landing=False)


@main_bp.route('/academy')
@main_bp.route('/coding-practice')
def academy_page():
    return render_template('academy.html')


@main_bp.route('/github-analyzer')
def github_analyzer_page():
    return render_template('github_analyzer.html')


@main_bp.route('/company-research')
def company_research_page():
    return render_template('companies.html', companies=Company.query.order_by(Company.name.asc()).limit(50).all())


@main_bp.route('/analytics')
def analytics_page():
    return render_template('analytics.html')


@main_bp.route('/notifications')
def notifications_page():
    return render_template('notifications.html')


@main_bp.route('/referrals')
def referrals_page():
    return render_template('referrals.html')


@main_bp.route('/subscription')
def subscription_page():
    return render_template('subscription.html')


@main_bp.route('/integrations')
def integrations_page():
    return render_template('integrations.html')


@main_bp.route('/settings')
@main_bp.route('/privacy-settings')
def settings_page():
    return render_template('settings.html')


@main_bp.route('/community')
def community_page():
    return render_template('community.html')


@main_bp.route('/employer')
def employer_workspace():
    return render_template('employer_portal.html')


@main_bp.route('/campus')
def campus_workspace():
    return render_template('college_portal.html')


@main_bp.route('/admin')
def admin_dashboard_page():
    return render_template('admin.html')


@main_bp.route('/help')
def help_page():
    return render_template('help.html')


@main_bp.route('/offline')
def offline_page():
    return render_template('offline.html')


# --- PWA Manifest & Service Worker ---

@main_bp.route('/manifest.webmanifest')
def web_manifest():
    manifest = """{
  "name": "CareerLense AI — Your Next Career. On Autopilot.",
  "short_name": "CareerLense",
  "description": "AI Resume Builder, ATS Checker, Job Discovery, Auto Apply & Interview Coach.",
  "start_url": "/",
  "display": "standalone",
  "background_color": "#0F172A",
  "theme_color": "#4F46E5",
  "icons": [
    { "src": "/static/images/android-chrome-192x192.png", "sizes": "192x192", "type": "image/png" },
    { "src": "/static/images/android-chrome-512x512.png", "sizes": "512x512", "type": "image/png" }
  ]
}"""
    return Response(manifest, mimetype='application/manifest+json')


@main_bp.route('/sw.js')
def service_worker():
    # Caches only static shell & offline fallback; NEVER caches private resumes or API auth endpoints
    sw_js = """const CACHE_NAME = 'careerlense-shell-v2';
const PRECACHE = ['/offline', '/static/css/style.css', '/static/images/careerlense-icon.png'];
self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(CACHE_NAME).then((c) => c.addAll(PRECACHE)).catch(() => {}));
  self.skipWaiting();
});
self.addEventListener('activate', (e) => {
  e.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))));
  self.clients.claim();
});
self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== 'GET' || url.pathname.startsWith('/api/') || url.pathname.startsWith('/results') || url.pathname.startsWith('/profile')) {
    return;
  }
  e.respondWith(fetch(e.request).catch(() => caches.match(e.request).then((r) => r || caches.match('/offline'))));
});"""
    return Response(sw_js, mimetype='application/javascript')


# --- Technical SEO: robots.txt & Dynamic Sitemaps ---

@main_bp.route('/robots.txt')
def robots_txt():
    content = """User-agent: *
Allow: /
Disallow: /api/
Disallow: /results
Disallow: /preview
Disallow: /login
Disallow: /register
Disallow: /saved-resumes
Disallow: /history
Disallow: /dashboard
Disallow: /onboarding
Disallow: /agent
Disallow: /auto-apply
Disallow: /applications
Disallow: /profile
Disallow: /resume-tailor
Disallow: /interview-coach
Disallow: /analytics
Disallow: /notifications
Disallow: /referrals
Disallow: /subscription
Disallow: /integrations
Disallow: /settings
Disallow: /privacy-settings
Disallow: /admin
Disallow: /employer
Disallow: /campus
Disallow: /r/

Sitemap: https://careerlense.xyz/sitemap.xml
Sitemap: https://careerlense.xyz/sitemap-jobs.xml
Sitemap: https://careerlense.xyz/sitemap-blog.xml
"""
    return Response(content, mimetype='text/plain')


@main_bp.route('/sitemap.xml')
def sitemap_xml():
    static_urls = [
        ('/', 'daily', '1.0'),
        ('/resume-builder', 'weekly', '0.9'),
        ('/resume-analyzer', 'weekly', '0.9'),
        ('/ats-resume-checker', 'weekly', '0.9'),
        ('/ats-checker', 'weekly', '0.8'),
        ('/job-matcher', 'weekly', '0.9'),
        ('/skill-gap-analysis', 'weekly', '0.8'),
        ('/ai-resume-writer', 'weekly', '0.8'),
        ('/jobs', 'daily', '0.9'),
        ('/jobs/remote', 'daily', '0.8'),
        ('/jobs/freshers', 'daily', '0.8'),
        ('/jobs/software-engineering', 'daily', '0.8'),
        ('/jobs/artificial-intelligence', 'daily', '0.8'),
        ('/internships', 'daily', '0.9'),
        ('/internships/paid', 'daily', '0.8'),
        ('/internships/remote', 'daily', '0.8'),
        ('/companies', 'weekly', '0.7'),
        ('/resume-templates', 'weekly', '0.8'),
        ('/ai-auto-apply', 'weekly', '0.8'),
        ('/cover-letter-generator', 'weekly', '0.8'),
        ('/interview-preparation', 'weekly', '0.8'),
        ('/career-roadmap', 'weekly', '0.8'),
        ('/salary-calculator', 'weekly', '0.8'),
        ('/portfolio-builder', 'weekly', '0.8'),
        ('/tools', 'weekly', '0.8'),
        ('/blog', 'daily', '0.8'),
        ('/pricing', 'weekly', '0.8'),
        ('/features', 'monthly', '0.7'),
        ('/how-it-works', 'monthly', '0.7'),
        ('/about', 'monthly', '0.6'),
        ('/privacy', 'monthly', '0.3'),
        ('/terms', 'monthly', '0.3'),
    ]
    rows = []
    for path, freq, prio in static_urls:
        rows.append(f'  <url>\n    <loc>https://careerlense.xyz{path}</loc>\n    <changefreq>{freq}</changefreq>\n    <priority>{prio}</priority>\n  </url>')
    xml_content = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + '\n'.join(rows) + '\n</urlset>'
    return Response(xml_content, mimetype='application/xml')


@main_bp.route('/sitemap-jobs.xml')
def sitemap_jobs_xml():
    jobs = Job.query.filter_by(status='active', is_flagged=False).order_by(Job.posted_at.desc()).limit(1000).all()
    rows = []
    for j in jobs:
        lastmod = (j.updated_at or j.posted_at or datetime.now(timezone.utc)).strftime('%Y-%m-%d')
        rows.append(f'  <url>\n    <loc>https://careerlense.xyz/jobs/{j.slug}</loc>\n    <lastmod>{lastmod}</lastmod>\n    <changefreq>daily</changefreq>\n    <priority>0.8</priority>\n  </url>')
    xml_content = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + '\n'.join(rows) + '\n</urlset>'
    return Response(xml_content, mimetype='application/xml')


@main_bp.route('/sitemap-blog.xml')
def sitemap_blog_xml():
    posts = BlogPost.query.filter_by(status='published').order_by(BlogPost.published_at.desc()).limit(500).all()
    rows = []
    for p in posts:
        lastmod = (p.updated_at or p.published_at or datetime.now(timezone.utc)).strftime('%Y-%m-%d')
        rows.append(f'  <url>\n    <loc>https://careerlense.xyz/blog/{p.slug}</loc>\n    <lastmod>{lastmod}</lastmod>\n    <changefreq>weekly</changefreq>\n    <priority>0.7</priority>\n  </url>')
    xml_content = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + '\n'.join(rows) + '\n</urlset>'
    return Response(xml_content, mimetype='application/xml')
