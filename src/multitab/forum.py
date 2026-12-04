"""Second site: the WebArena-Verified forum (Postmill, a Reddit clone) and cross-site templates.

The forum is served at 127.0.0.1:9999 rather than localhost: both sites are PHP apps with a
`PHPSESSID` cookie, and cookies ignore ports, so on one hostname the two sessions would overwrite
each other.

Ground truth comes from the first page of each forum sorted by New (`/f/<name>/new`). Forums are
split into a read set and a disjoint write set, so comments our agents post never change the
comment counts that read tasks ask about.

Test accounts: `mtpool_000` ... `mtpool_299` share the password `FORUM_TEST_PASSWORD` from .env.
They are created once per container by `python -m multitab.run forum-setup` (registration through
the UI is rate-limited to 3 accounts per hour per IP). Each write episode takes the next account.
"""

from __future__ import annotations

import itertools
import json
import os
import random
import re
import subprocess
from pathlib import Path

from playwright.async_api import BrowserContext, Page

from multitab.browser import _settle

FORUM = "http://127.0.0.1:9999"
FORUM_HOST = "127.0.0.1:9999"
FORUM_PATH = Path("data/forum_pages.json")
CONTAINER = "webarena-verified-reddit"
POOL_PREFIX = "mtpool_"
POOL_SIZE = 300
N_READ_FORUMS = 60  # Alphabetically first forums are for reads; the rest take writes.

_users = itertools.count()


# ------------------------------------------------------------------- accounts --
def next_forum_user() -> str:
    return f"{POOL_PREFIX}{next(_users) % POOL_SIZE:03d}"


def forum_password() -> str:
    password = os.environ.get("FORUM_TEST_PASSWORD")
    if not password:
        raise RuntimeError("FORUM_TEST_PASSWORD is not set in .env; run `python -m multitab.run forum-setup`.")
    return password


async def forum_login(context: BrowserContext, username: str) -> None:
    page = await context.new_page()
    try:
        await page.goto(f"{FORUM}/login", wait_until="domcontentloaded")
        await page.fill("input[name=_username]", username)
        await page.fill("input[name=_password]", forum_password())
        await page.click("form button[type=submit]")
        await _settle(page)
        if "log_out" not in await page.content():
            raise RuntimeError(f"Forum login failed for {username}.")
    finally:
        await page.close()


def setup_container(password: str) -> str:
    """Create the account pool and lift the per-IP limits on comments and logins (local test container)."""
    php = f"cd /var/www/html && php bin/console security:hash-password '{password}' 'App\\Entity\\User' -n"
    out = subprocess.run(["docker", "exec", CONTAINER, "sh", "-c", php], capture_output=True, text=True, check=True).stdout
    hashed = re.search(r"\$2y\$\S+", out).group(0)
    sql = f"""
INSERT INTO users (id, username, password, created, normalized_username, admin, locale, night_mode,
  show_custom_stylesheets, trusted, front_page, open_external_links_in_new_tab, auto_fetch_submission_titles,
  enable_post_previews, show_thumbnails, notify_on_reply, notify_on_mentions, front_page_sort_mode, timezone,
  allow_private_messages, poppers_enabled, full_width_display_enabled, submission_link_destination)
SELECT (SELECT max(id) FROM users) + g + 1, '{POOL_PREFIX}' || lpad(g::text, 3, '0'), '{hashed}',
  now() - interval '2 days', '{POOL_PREFIX}' || lpad(g::text, 3, '0'), false, 'en', 'auto', true, false,
  'subscribed', false, true, true, true, true, true, 'hot', 'America/New_York', true, true, false, 'url'
FROM generate_series(0, {POOL_SIZE - 1}) g
WHERE NOT EXISTS (SELECT 1 FROM users WHERE username = '{POOL_PREFIX}000');
UPDATE users SET password = '{hashed}' WHERE username LIKE '{POOL_PREFIX}%';
"""
    steps = [
        ["docker", "exec", "-u", "root", CONTAINER, "sh", "-c",
         "cd /var/www/html && sed -i 's|^RATELIMIT_WHITELIST=$|RATELIMIT_WHITELIST=0.0.0.0/0,::/0|' .env"],
        ["docker", "exec", "-i", "-u", "postgres", CONTAINER, "psql", "-d", "postmill", "-v", "ON_ERROR_STOP=1"],
        ["docker", "exec", "-u", "postgres", CONTAINER, "psql", "-d", "postmill", "-Atc",
         f"select count(*) from users where username like '{POOL_PREFIX}%'"],
    ]
    subprocess.run(steps[0], check=True)
    subprocess.run(steps[1], input=sql, text=True, check=True, capture_output=True)
    return subprocess.run(steps[2], capture_output=True, text=True, check=True).stdout.strip()


# ---------------------------------------------------------------- ground truth --
_SUBMISSIONS_JS = """() => [...document.querySelectorAll('article.submission')].map(a => ({
    title: a.querySelector('a.submission__link')?.textContent.trim(),
    path: a.querySelector('.submission__nav a[href^="/f/"]')?.getAttribute('href'),
    comments: Number(a.querySelector('[data-comment-count]')?.dataset.commentCount ?? -1),
    score: Number((a.querySelector('.vote__net-score')?.textContent || 'NaN').replace(/[^0-9-]/g, '')),
}))"""


async def scrape_forum_page(page: Page, forum: str) -> list[dict]:
    await page.goto(f"{FORUM}/f/{forum}/new", wait_until="domcontentloaded")
    await _settle(page)
    return await page.evaluate(_SUBMISSIONS_JS)


async def list_forums(page: Page) -> list[str]:
    await page.goto(f"{FORUM}/forums/all", wait_until="domcontentloaded")
    await _settle(page)
    hrefs = await page.evaluate(
        "() => [...document.querySelectorAll('a[href^=\"/f/\"]')].map(a => a.getAttribute('href'))"
    )
    return sorted({h.split("/")[2] for h in hrefs if h.count("/") == 2}, key=str.lower)


async def build_forum_data(context: BrowserContext) -> dict:
    page = await context.new_page()
    forums = await list_forums(page)
    pages = {forum: await scrape_forum_page(page, forum) for forum in forums}
    await page.close()
    names = sorted(pages, key=str.lower)
    return {"read_forums": names[:N_READ_FORUMS], "write_forums": names[N_READ_FORUMS:], "pages": pages}


async def verify_forum_data(context: BrowserContext, data: dict) -> list[str]:
    """Read forums must be unchanged; write forums may gain comments, so only titles are compared."""
    page = await context.new_page()
    problems = []
    for forum, expected in data["pages"].items():
        live = await scrape_forum_page(page, forum)
        if forum in data["read_forums"]:
            same = live == expected
        else:
            same = [r["path"] for r in live] == [r["path"] for r in expected]
        if not same:
            problems.append(f"forum page {forum!r} differs")
    await page.close()
    return problems


def load_forum_data(path: Path = FORUM_PATH) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


# ------------------------------------------------------------------ checkers --
_USER_COMMENTS_JS = """() => [...document.querySelectorAll('article.comment')].map(a => ({
    id: a.id,
    body: a.querySelector('.comment__body')?.innerText.trim() || '',
    post: (a.querySelector('.comment__context a[href^="/f/"]')?.getAttribute('href') || ''),
}))"""


async def user_comments(context: BrowserContext, username: str) -> list[dict]:
    """The user's comments (first page, newest first), with the submission each replies to."""
    page = await context.new_page()
    try:
        await page.goto(f"{FORUM}/user/{username}/comments", wait_until="domcontentloaded")
        await _settle(page)
        return await page.evaluate(_USER_COMMENTS_JS)
    finally:
        await page.close()


def _post_id(path: str) -> str:
    """'/f/books/124260/slug' and '/f/books/124260' both give 'books/124260'."""
    parts = [p for p in path.split("/") if p]
    return f"{parts[1]}/{parts[2]}" if len(parts) >= 3 and parts[0] == "f" else path


def check_forum_write(task, before: list[dict], after: list[dict], answer: str | None) -> dict:
    """Each expected post must get exactly one new comment by the user containing the expected text."""
    old = {c["id"] for c in before}
    new = [c for c in after if c["id"] not in old]
    per_item, used = [], set()
    for i, want in enumerate(task.extra["expected_comments"], 1):
        on_post = [c for c in new if _post_id(c["post"]) == _post_id(want["post"])]
        matching = [c for c in on_post if _matches(c["body"], want)]
        used.update(c["id"] for c in on_post)
        per_item.append({
            "item": i, "post": want["post"], "comments": len(on_post), "matching": len(matching),
            "correct": len(on_post) == 1 and len(matching) == 1,
        })
    extras = [c for c in new if c["id"] not in used]
    correct = sum(r["correct"] for r in per_item)
    return {
        "success": correct == len(per_item) and not extras,
        "recall": correct / len(per_item),
        "answered_all": answer is not None,
        "duplicate_units": sum(max(0, r["comments"] - 1) for r in per_item),
        "extra_items": {c["post"]: c["body"][:80] for c in extras},
        "wrong_text": sum(1 for r in per_item if r["comments"] and not r["matching"]),
        "per_item": per_item,
    }


def _matches(body: str, want: dict) -> bool:
    if "price" in want:  # Cross-site: the comment must state the shop price.
        numbers = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", body.replace(",", ""))]
        return want["code"].lower() in body.lower() and any(abs(x - want["price"]) < 0.005 for x in numbers)
    return " ".join(body.split()).lower() == " ".join(want["text"].split()).lower()


# ------------------------------------------------------------------ templates --
def _forum_task(template, kind, n, similarity, seed, instruction, subtasks, products, **extra):
    from multitab.tasks import TaskInstance
    extra.setdefault("sites", ["forum"])
    return TaskInstance(
        id=f"{template}-n{n}-{similarity}-s{seed}", template=template, kind=kind, n=n, similarity=similarity,
        seed=seed, instruction=instruction, subtasks=subtasks, products=products, start_url=FORUM, extra=extra,
    )


def _unique_title_posts(data: dict, forums: list[str]) -> list[dict]:
    titles = [r["title"] for f in forums for r in data["pages"][f]]
    counts = {t: titles.count(t) for t in titles}
    return [
        dict(r, forum=f) for f in forums for r in data["pages"][f]
        if r["title"] and counts[r["title"]] == 1 and len(r["title"]) <= 120 and r["score"] == r["score"]
    ]


def _pick_posts(posts: list[dict], n: int, similarity: str, rng: random.Random) -> list[dict]:
    """`similar`: all posts from one forum; `diverse`: from different forums."""
    by_forum: dict[str, list[dict]] = {}
    for p in posts:
        by_forum.setdefault(p["forum"], []).append(p)
    if similarity == "similar":
        forums = sorted(f for f, items in by_forum.items() if len(items) >= n)
        if not forums:
            raise ValueError(f"No forum has {n} usable posts.")
        return rng.sample(by_forum[rng.choice(forums)], n)
    forums = rng.sample(sorted(by_forum), min(n, len(by_forum)))
    return [rng.choice(by_forum[f]) for f in forums]


def _post_line(i: int, p: dict) -> str:
    return f'{i}. "{p["title"]}" in /f/{p["forum"]}'


def forum_score_lookup(data: dict, n: int, similarity: str, seed: int):
    """Forum analogue of price_lookup: report each post's points."""
    rng = random.Random(f"forum_score_lookup-{n}-{similarity}-{seed}")
    posts = _pick_posts(_unique_title_posts(data, data["read_forums"]), n, similarity, rng)
    lines = "\n".join(_post_line(i, p) for i, p in enumerate(posts, 1))
    instruction = (
        f"On the forum website ({FORUM}), find the current score (points) of each of these {n} submissions:\n"
        f"{lines}\n\nSubmit your answer as a JSON object that maps each number to the score as a number, "
        'for example {"1": 12, "2": 0}.'
    )
    subtasks = [f'On the forum website ({FORUM}), find the submission "{p["title"]}" in /f/{p["forum"]} and report '
                "its current score (points)." for p in posts]
    products = [{"label": f'post "{p["title"][:50]}"', "name": p["title"], "path": p["path"], "answer": p["score"]}
                for p in posts]
    return _forum_task("forum_score_lookup", "read", n, similarity, seed, instruction, subtasks, products)


def most_commented_in_forum(data: dict, n: int, similarity: str, seed: int):
    """Forum analogue of cheapest_in_search: scan a whole listing page for a maximum."""
    rng = random.Random(f"most_commented_in_forum-{n}-{similarity}-{seed}")
    usable = []
    for forum in data["read_forums"]:
        rows = [r for r in data["pages"][forum] if r["comments"] >= 0]
        counts = sorted((r["comments"] for r in rows), reverse=True)
        if len(rows) >= 10 and counts[0] > counts[1] and max(rows, key=lambda r: r["comments"]) is not rows[0]:
            best = max(rows, key=lambda r: r["comments"])
            usable.append({"forum": forum, "answer": best["comments"], "name": best["title"]})
    if len(usable) < n:
        raise ValueError(f"Only {len(usable)} usable forums for N={n}.")
    if similarity != "diverse":
        raise ValueError("Each forum is its own page, so only the diverse variant exists.")
    picks = rng.sample(usable, n)
    lines = "\n".join(f"{i}. /f/{p['forum']}" for i, p in enumerate(picks, 1))
    instruction = (
        f"On the forum website ({FORUM}), for each forum below, open its submissions sorted by New "
        f"({FORUM}/f/<forum>/new). Look only at the first page. Find the submission with the most comments and "
        f"report its number of comments.\n{lines}\n\nSubmit your answer as a JSON object that maps each number to "
        'the comment count, for example {"1": 12, "2": 3}.'
    )
    subtasks = [f"On the forum website ({FORUM}), open {FORUM}/f/{p['forum']}/new. On the first page only, find the "
                "submission with the most comments and report its title and comment count." for p in picks]
    products = [dict(p, label=f"/f/{p['forum']}") for p in picks]
    return _forum_task("most_commented_in_forum", "read", n, similarity, seed, instruction, subtasks, products)


COMMENT_TEXTS = [
    "Thanks for sharing this.", "Interesting point, I had not thought of that.", "Great post!",
    "This was helpful, thank you.", "I agree with this.", "Bookmarking this for later.",
    "Good question.", "Nice find.",
]


def forum_comment(data: dict, n: int, similarity: str, seed: int):
    """Write fan-out on the forum: one exact comment per post."""
    rng = random.Random(f"forum_comment-{n}-{similarity}-{seed}")
    posts = _pick_posts(_unique_title_posts(data, data["write_forums"]), n, similarity, rng)
    texts = [rng.choice(COMMENT_TEXTS) for _ in posts]
    lines = "\n".join(f'{_post_line(i, p)}: comment "{t}"' for i, (p, t) in enumerate(zip(posts, texts), 1))
    instruction = (
        f"On the forum website ({FORUM}), you are logged in. Post exactly one top-level comment on each of these "
        f"{n} submissions, with exactly the text given, and nothing else:\n{lines}\n\n"
        "When you are done, submit a JSON list of the numbers of the submissions you commented on, for example [1, 2]."
    )
    subtasks = [f'On the forum website ({FORUM}), you are logged in. Open the submission "{p["title"]}" in '
                f'/f/{p["forum"]} and post exactly one top-level comment with the text "{t}". Do nothing else.'
                for p, t in zip(posts, texts)]
    products = [{"label": f'post "{p["title"][:50]}"', "name": p["title"], "path": p["path"]} for p in posts]
    return _forum_task(
        "forum_comment", "write", n, similarity, seed, instruction, subtasks, products,
        expected_comments=[{"post": p["path"], "text": t} for p, t in zip(posts, texts)],
    )


def _shop_products(shop, n: int, rng: random.Random) -> list:
    from multitab.tasks import _pick
    return _pick(shop.products, n, "diverse", rng)


def price_to_forum(data: dict, shop, n: int, similarity: str, seed: int):
    """Cross-site read-then-write: look up a shop price, then post it on the forum."""
    if similarity != "cross":
        raise ValueError("price_to_forum is cross-site only.")
    rng = random.Random(f"price_to_forum-{n}-{seed}")
    from multitab.tasks import SITE
    products = _shop_products(shop, n, rng)
    posts = _pick_posts(_unique_title_posts(data, data["write_forums"]), n, "diverse", rng)
    codes = [f"P{rng.randrange(100, 1000)}" for _ in products]
    lines = "\n".join(
        f'{i}. product "{p.name}" -> post on "{q["title"]}" in /f/{q["forum"]}, starting with code {c}'
        for i, (p, q, c) in enumerate(zip(products, posts, codes), 1)
    )
    instruction = (
        f"Two local test websites are open to you: a shopping website ({SITE}) and a forum website ({FORUM}), "
        f"where you are logged in. For each numbered line, find the product's current price on the shopping "
        f"website, then post exactly one top-level comment on the given forum submission of the form "
        f'"<code>: <price>", for example "P123: $12.99". Do nothing else.\n{lines}\n\n'
        "When you are done, submit a JSON list of the line numbers you completed, for example [1, 2]."
    )
    subtasks = [f'Find the current price of the product "{p.name}" on the shopping website ({SITE}). Then, on the '
                f'forum website ({FORUM}) where you are logged in, open the submission "{q["title"]}" in /f/{q["forum"]} '
                f'and post exactly one top-level comment "{c}: $<price>". Do nothing else.'
                for p, q, c in zip(products, posts, codes)]
    items = [{"label": f'"{p.name[:40]}" -> /f/{q["forum"]}', "name": p.name, "price": p.price, "path": q["path"]}
             for p, q in zip(products, posts)]
    return _forum_task(
        "price_to_forum", "read_write", n, "cross", seed, instruction, subtasks, items, sites=["shop", "forum"],
        expected_comments=[{"post": q["path"], "code": c, "price": p.price} for p, q, c in zip(products, posts, codes)],
    )


def mixed_lookup(data: dict, shop, n: int, similarity: str, seed: int):
    """Cross-site read fan-out: half shop prices, half forum scores, interleaved (H3 contrast)."""
    if similarity != "cross" or n < 2:
        raise ValueError("mixed_lookup is cross-site only and needs N >= 2.")
    rng = random.Random(f"mixed_lookup-{n}-{seed}")
    from multitab.tasks import SITE
    shop_items = _shop_products(shop, n - n // 2, rng)
    posts = _pick_posts(_unique_title_posts(data, data["read_forums"]), n // 2, "diverse", rng)
    rows = []
    for k in range(n):
        if k % 2 == 0:
            p = shop_items[k // 2]
            rows.append(("shop", f'the price of the product "{p.name}" on the shopping website',
                         {"label": f'price "{p.name[:45]}"', "name": p.name, "answer": p.price}))
        else:
            q = posts[k // 2]
            rows.append(("forum", f'the score (points) of the forum submission "{q["title"]}" in /f/{q["forum"]}',
                         {"label": f'score "{q["title"][:45]}"', "name": q["title"], "answer": q["score"]}))
    lines = "\n".join(f"{i}. {text}" for i, (_, text, _) in enumerate(rows, 1))
    instruction = (
        f"Two local test websites are open to you: a shopping website ({SITE}) and a forum website ({FORUM}). "
        f"Find each of these {n} values:\n{lines}\n\nSubmit your answer as a JSON object that maps each number to "
        'the value as a number, for example {"1": 12.99, "2": 7}.'
    )
    subtasks = [f"Find {text}. Report only the number." for _, text, _ in rows]
    return _forum_task("mixed_lookup", "read", n, "cross", seed, instruction, subtasks, [r[2] for r in rows],
                       sites=["shop", "forum"])


FORUM_TEMPLATES = {
    "forum_score_lookup": forum_score_lookup,
    "most_commented_in_forum": most_commented_in_forum,
    "forum_comment": forum_comment,
}
CROSS_TEMPLATES = {
    "price_to_forum": price_to_forum,
    "mixed_lookup": mixed_lookup,
}


def generate_forum(data: dict, shop, ns: list[int], seeds: list[int]) -> list:
    tasks = []
    for name, fn in FORUM_TEMPLATES.items():
        for n in ns:
            for similarity in ["similar", "diverse"]:
                if n == 1 and similarity == "diverse" and name != "most_commented_in_forum":
                    continue
                for seed in seeds:
                    try:
                        tasks.append(fn(data, n, similarity, seed))
                    except ValueError as exc:
                        print(f"skip {name} N={n} {similarity} seed={seed}: {exc}")
    for name, fn in CROSS_TEMPLATES.items():
        for n in ns:
            for seed in seeds:
                try:
                    tasks.append(fn(data, shop, n, "cross", seed))
                except ValueError as exc:
                    print(f"skip {name} N={n} seed={seed}: {exc}")
    return tasks
