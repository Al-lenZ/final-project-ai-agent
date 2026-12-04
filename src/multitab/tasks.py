"""Shopping task templates, ground truth, and checkers.

Templates take a fan-out N and a similarity setting:
  - similar: all N subtasks come from one topic (pages look alike)
  - diverse: subtasks come from different topics
Ground truth is scraped by the harness from the fixed local site, never by the agent.

| Template               | Kind       | Each subtask asks the agent to ...                                   |
|------------------------|------------|-----------------------------------------------------------------------|
| price_lookup           | read       | find the price of a named product                                     |
| add_to_cart            | write      | add a named product to the cart                                       |
| cheapest_in_search     | read       | search a term and find the cheapest result whose name has a keyword   |
| cheapest_rated_to_cart | read_write | read the price and rating of N named products, then add the cheapest  |
|                        |            | one rated 80% or more (a cheaper, lower-rated product is the trap)    |
| add_with_options       | write      | add a named product with the given option for every required group    |
"""

from __future__ import annotations

import json
import random
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

from playwright.async_api import BrowserContext, Page

from multitab.browser import _settle

SITE = "http://localhost:7770"
POOL_QUERIES = [
    "coffee", "tea", "chocolate", "vitamin", "shampoo", "candle", "socks",
    "notebook", "phone case", "headphones", "cookies", "soap",
]
SEARCH_FAMILIES = {
    "coffee": ["coffee", "ground coffee", "coffee beans", "decaf coffee", "instant coffee", "coffee pods", "espresso", "cold brew"],
    "tea": ["green tea", "black tea", "herbal tea", "chamomile tea", "matcha", "oolong tea", "tea bags", "chai"],
    "snacks": ["chocolate", "cookies", "candy", "crackers", "chips", "nuts", "granola", "jerky"],
    "care": ["shampoo", "conditioner", "soap", "lotion", "toothpaste", "deodorant", "sunscreen", "face wash"],
}
RATING_THRESHOLD = 80.0
STOPWORDS = {
    "with", "from", "pack", "ounce", "count", "size", "free", "pound", "each", "this", "that", "your",
    "item", "items", "piece", "pieces", "fl", "oz", "and", "the", "for",
}


@dataclass
class Product:
    name: str
    url: str
    price: float
    query: str
    simple: bool  # Can be added to the cart without choosing options.
    rating: float | None = None  # Percent shown on the product page, or None if unrated.
    options: dict[str, list[str]] | None = None  # Required radio groups: label -> values.
    option_target: dict[str, str] | None = None  # A combination verified to add to the cart.


@dataclass
class TaskInstance:
    id: str
    template: str
    kind: str  # read | write | read_write
    n: int
    similarity: str
    seed: int
    instruction: str
    subtasks: list[str]
    products: list[dict]
    start_url: str = SITE
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "TaskInstance":
        return cls(**data)


@dataclass
class SiteData:
    products: list[Product]
    search_pages: dict[str, list[dict]]  # query -> first-page results [{name, price}]
    # query -> first-page results with product details [{name, price, url, rating, simple}]
    details: dict[str, list[dict]] = field(default_factory=dict)
    # Dependent search chains: each step {term, results: [{name, price, url}], name, price}
    chains: list[list[dict]] = field(default_factory=list)


# ------------------------------------------------------------------ ground truth --
_OPTIONS_JS = """() => [...document.querySelectorAll('#product-options-wrapper .field.required')]
  .map(f => ({
    label: (f.querySelector(':scope > label') || {}).textContent?.trim().replace(/\\s*\\*$/, ''),
    values: [...f.querySelectorAll('input[type=radio].product-custom-option')]
      .map(i => (document.querySelector('label[for="' + i.id + '"] span') || {}).textContent?.trim())
      .filter(Boolean),
    other: f.querySelectorAll('select.product-custom-option, input[type=text].product-custom-option, '
      + 'textarea.product-custom-option, input[type=checkbox].product-custom-option').length
  }))"""


async def _product_details(page: Page) -> dict:
    name = (await page.locator("h1.page-title span.base").first.inner_text()).strip()
    price_text = await page.locator(".product-info-main [data-price-type='finalPrice'] .price").first.inner_text()
    rating = await page.evaluate(
        "() => document.querySelector('.product-info-main .rating-result')?.getAttribute('title') || null"
    )
    groups = await page.evaluate(_OPTIONS_JS)
    enabled = await page.locator("#product-addtocart-button:not([disabled])").count()
    radio_only = all(g["values"] and not g["other"] for g in groups)
    return {
        "name": name,
        "price": float(re.sub(r"[^0-9.]", "", price_text)),
        "rating": float(rating.rstrip("%")) if rating else None,
        "options": {g["label"]: g["values"] for g in groups} if groups and radio_only else None,
        "simple": bool(enabled and not groups),
        "unsupported_options": bool(groups and not radio_only),
    }


async def verify_options(context: BrowserContext, url: str, target: dict[str, str]) -> bool:
    """Add the product with `target` options in a throwaway guest session and confirm the cart row."""
    page = await context.new_page()
    try:
        await page.goto(url, wait_until="domcontentloaded")
        await _settle(page)
        for value in target.values():
            await page.get_by_label(value, exact=True).first.check()
        await page.click("#product-addtocart-button")
        await _settle(page)
        await page.wait_for_timeout(1500)
        rows = await _goto_cart_rows(page)
    finally:
        await page.close()
    return any(_norm_options(row["options"]) == _norm_options(target) for row in rows)


async def build_site_data(browser_context_factory, per_query: int = 12) -> SiteData:
    """Scrape products (price, rating, options) and first-page search results."""
    context: BrowserContext = await browser_context_factory()
    page = await context.new_page()
    pool: dict[str, Product] = {}
    duplicates: set[str] = set()
    for query in POOL_QUERIES:
        await page.goto(f"{SITE}/catalogsearch/result/?q={query}", wait_until="domcontentloaded")
        links = await page.locator("a.product-item-link").evaluate_all("els => els.map(e => e.href)")
        for url in links[:per_query]:
            if any(p.url == url for p in pool.values()):
                continue
            await page.goto(url, wait_until="domcontentloaded")
            await _settle(page)
            details = await _product_details(page)
            if details["unsupported_options"]:
                continue
            name = details["name"]
            if name in pool or name in duplicates:  # Duplicate names would make tasks ambiguous.
                pool.pop(name, None)
                duplicates.add(name)
                continue
            target = None
            if details["options"]:
                # Second value of each group, so the default first value is never enough.
                target = {label: values[min(1, len(values) - 1)] for label, values in details["options"].items()}
            pool[name] = Product(
                name, url, details["price"], query, details["simple"], details["rating"], details["options"], target,
            )

    # Verify each option target with a real add-to-cart in a fresh guest session.
    for product in pool.values():
        if product.option_target:
            guest = await browser_context_factory()
            ok = await verify_options(guest, product.url, product.option_target)
            await guest.close()
            if not ok:
                product.option_target = None

    search_pages = {query: await scrape_search_page(page, query) for query in search_queries()}
    await page.close()
    await context.close()
    return SiteData(list(pool.values()), search_pages)


def search_queries() -> list[str]:
    return sorted({q for family in SEARCH_FAMILIES.values() for q in family})


async def scrape_search_results(page: Page, query: str) -> list[dict]:
    """First page of search results as [{name, price, url}], in the order the site shows them."""
    await page.goto(f"{SITE}/catalogsearch/result/?q={query.replace(' ', '+')}", wait_until="domcontentloaded")
    await _settle(page)
    return await page.evaluate(
        """() => [...document.querySelectorAll('li.product-item')].map(li => ({
            name: li.querySelector('a.product-item-link')?.textContent.trim(),
            price: Number((li.querySelector('[data-price-type=finalPrice] .price')?.textContent || '')
                .replace(/[^0-9.]/g, '')),
            url: li.querySelector('a.product-item-link')?.href
        })).filter(x => x.name && x.price)"""
    )


async def scrape_search_page(page: Page, query: str) -> list[dict]:
    """First page of search results as [{name, price}], in the order the site shows them."""
    return [{"name": r["name"], "price": r["price"]} for r in await scrape_search_results(page, query)]


async def build_search_details(context: BrowserContext, queries: list[str]) -> dict[str, list[dict]]:
    """Search results plus each result's rating and whether it can be added without options."""
    page = await context.new_page()
    cache: dict[str, dict] = {}
    details = {}
    for query in queries:
        rows = []
        for result in await scrape_search_results(page, query):
            if result["url"] not in cache:
                await page.goto(result["url"], wait_until="domcontentloaded")
                await _settle(page)
                cache[result["url"]] = await _product_details(page)
            info = cache[result["url"]]
            rows.append(dict(result, rating=info["rating"], simple=info["simple"]))
        details[query] = rows
    await page.close()
    return details


def chain_next_term(name: str) -> str | None:
    """The rule the agent is told: the second word of the name, without attached punctuation."""
    words = name.split()
    if len(words) < 2:
        return None
    word = re.sub(r"^[^A-Za-z]+|[^A-Za-z]+$", "", words[1])
    return word if re.fullmatch(r"[A-Za-z]{3,}", word) else None


async def build_chains(context: BrowserContext, starts: list[str], max_len: int = 8) -> list[list[dict]]:
    """Follow: search term -> cheapest product on the first page -> second word of its name -> next term."""
    page = await context.new_page()
    cache: dict[str, list[dict]] = {}
    chains = []
    for start in starts:
        term, seen, steps = start, set(), []
        while term and len(steps) < max_len:
            key = term.lower()
            if key in seen or key in STOPWORDS:
                break
            seen.add(key)
            if key not in cache:
                cache[key] = await scrape_search_results(page, term)
            results = cache[key]
            if len(results) < 3:
                break
            prices = sorted(r["price"] for r in results)
            if prices[0] == prices[1]:
                break  # A tie makes "the cheapest" ambiguous.
            winner = min(results, key=lambda r: r["price"])
            steps.append({"term": term, "results": results, "name": winner["name"], "price": winner["price"]})
            term = chain_next_term(winner["name"])
        if len(steps) >= 2:
            chains.append(steps)
    await page.close()
    return chains


async def verify_site_data(context: BrowserContext, data: SiteData) -> list[str]:
    """Compare saved ground truth with the live site (read-only). Returns mismatch descriptions."""
    page = await context.new_page()
    problems = []
    for query, expected in data.search_pages.items():
        live = await scrape_search_page(page, query)
        if live != expected:
            problems.append(f"search page {query!r} differs")
    for query, expected in data.details.items():
        live = await scrape_search_results(page, query)
        if [(r["name"], r["price"], r["url"]) for r in live] != [(r["name"], r["price"], r["url"]) for r in expected]:
            problems.append(f"search details {query!r} differ")
    for chain in data.chains:
        for step in chain:
            live = await scrape_search_results(page, step["term"])
            if [(r["name"], r["price"]) for r in live] != [(r["name"], r["price"]) for r in step["results"]]:
                problems.append(f"chain search {step['term']!r} differs")
    for product in data.products:
        await page.goto(product.url, wait_until="domcontentloaded")
        await _settle(page)
        details = await _product_details(page)
        if details["name"] != product.name or abs(details["price"] - product.price) > 0.005 or details["rating"] != product.rating:
            problems.append(f"product {product.name!r} differs")
    await page.close()
    return problems


def save_site_data(data: SiteData, pool_path: Path, search_path: Path) -> None:
    pool_path.parent.mkdir(parents=True, exist_ok=True)
    pool_path.write_text(json.dumps([asdict(p) for p in data.products], indent=1, ensure_ascii=False), encoding="utf-8")
    search_path.write_text(json.dumps(data.search_pages, indent=1, ensure_ascii=False), encoding="utf-8")


DETAILS_PATH = Path("data/search_details.json")
CHAINS_PATH = Path("data/search_chains.json")


def load_site_data(pool_path: Path, search_path: Path, details_path: Path = DETAILS_PATH,
                   chains_path: Path = CHAINS_PATH) -> SiteData:
    def read(path: Path, default):
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default

    products = [Product(**p) for p in json.loads(pool_path.read_text(encoding="utf-8"))]
    return SiteData(products, read(search_path, {}), read(details_path, {}), read(chains_path, []))


def load_pool(path: Path) -> list[Product]:
    return [Product(**p) for p in json.loads(path.read_text(encoding="utf-8"))]


# ----------------------------------------------------------------------- picking --
def _group(products: list[Product]) -> dict[str, list[Product]]:
    groups: dict[str, list[Product]] = {}
    for product in products:
        groups.setdefault(product.query, []).append(product)
    return groups


def _pick(candidates: list[Product], n: int, similarity: str, rng: random.Random) -> list[Product]:
    by_query = _group(candidates)
    if similarity == "similar":
        queries = [q for q, items in by_query.items() if len(items) >= n]
        if not queries:
            raise ValueError(f"No query has {n} usable products for a similar task.")
        return rng.sample(by_query[rng.choice(sorted(queries))], n)
    if len(candidates) < n:
        raise ValueError(f"Only {len(candidates)} usable products for N={n}.")
    queries = rng.sample(sorted(by_query), min(n, len(by_query)))
    picked = [rng.choice(by_query[q]) for q in queries]
    while len(picked) < n:  # More products than queries: fill without repeats.
        extra = rng.choice(candidates)
        if extra not in picked:
            picked.append(extra)
    return picked


def _numbered(products: list[Product]) -> str:
    return "\n".join(f'{i}. "{p.name}"' for i, p in enumerate(products, 1))


def _task(template, kind, n, similarity, seed, instruction, subtasks, products, **extra) -> TaskInstance:
    return TaskInstance(
        id=f"{template}-n{n}-{similarity}-s{seed}", template=template, kind=kind, n=n, similarity=similarity,
        seed=seed, instruction=instruction, subtasks=subtasks, products=products, extra=extra,
    )


# --------------------------------------------------------------------- templates --
def price_lookup(data: SiteData, n: int, similarity: str, seed: int) -> TaskInstance:
    rng = random.Random(f"price_lookup-{n}-{similarity}-{seed}")
    products = _pick(data.products, n, similarity, rng)
    instruction = (
        f"On the shopping website ({SITE}), find the current price of each of these {n} products:\n"
        f"{_numbered(products)}\n\n"
        "Submit your answer as a JSON object that maps each number to the price as a number, "
        'for example {"1": 12.99, "2": 5.0}.'
    )
    subtasks = [
        f'On the shopping website ({SITE}), find the current price of the product named exactly "{p.name}". '
        "Report only the price."
        for p in products
    ]
    return _task("price_lookup", "read", n, similarity, seed, instruction, subtasks, [asdict(p) for p in products])


def add_to_cart(data: SiteData, n: int, similarity: str, seed: int) -> TaskInstance:
    rng = random.Random(f"add_to_cart-{n}-{similarity}-{seed}")
    products = _pick([p for p in data.products if p.simple], n, similarity, rng)
    instruction = (
        f"On the shopping website ({SITE}), you are logged in. Add exactly one unit of each of these "
        f"{n} products to the shopping cart, and nothing else:\n{_numbered(products)}\n\n"
        "When you are done, submit a JSON list of the numbers of the products you added, for example [1, 2]."
    )
    subtasks = [
        f'On the shopping website ({SITE}), you are logged in. Add exactly one unit of the product named exactly '
        f'"{p.name}" to the shopping cart. Do not add anything else. Report whether it was added.'
        for p in products
    ]
    return _task(
        "add_to_cart", "write", n, similarity, seed, instruction, subtasks, [asdict(p) for p in products],
        expected_cart=[{"name": p.name, "options": None} for p in products],
    )


def _keyword_target(query: str, results: list[dict]) -> list[dict]:
    """Keywords whose cheapest matching result is unique and differs from the cheapest overall."""
    overall_min = min(r["price"] for r in results)
    words: dict[str, set[int]] = {}
    for index, result in enumerate(results):
        for word in set(re.findall(r"[A-Za-z]{4,}", result["name"])):
            word = word.lower()
            if word in STOPWORDS or word in query.lower():
                continue
            words.setdefault(word, set()).add(index)
    options = []
    for word, indices in sorted(words.items()):
        if not 2 <= len(indices) <= 6:
            continue
        prices = sorted(results[i]["price"] for i in indices)
        if prices[0] == prices[1] or prices[0] == overall_min:
            continue  # Ties are ambiguous; matching the overall minimum makes the keyword pointless.
        winner = min(indices, key=lambda i: results[i]["price"])
        options.append({
            "keyword": word, "matches": len(indices), "price": results[winner]["price"],
            "name": results[winner]["name"], "overall_min": overall_min,
        })
    return options


def cheapest_in_search(data: SiteData, n: int, similarity: str, seed: int) -> TaskInstance:
    rng = random.Random(f"cheapest_in_search-{n}-{similarity}-{seed}")
    usable = {
        q: targets for q, results in data.search_pages.items()
        if len(results) >= 6 and (targets := _keyword_target(q, results))
    }
    if similarity == "similar":
        families = [f for f, qs in SEARCH_FAMILIES.items() if sum(q in usable for q in qs) >= n]
        if not families:
            raise ValueError(f"No search family has {n} usable queries.")
        queries = rng.sample([q for q in SEARCH_FAMILIES[rng.choice(sorted(families))] if q in usable], n)
    else:
        if len(usable) < n:
            raise ValueError(f"Only {len(usable)} usable queries for N={n}.")
        queries = rng.sample(sorted(usable), n)
    picks = [dict(rng.choice(usable[q]), query=q) for q in queries]
    lines = "\n".join(f'{i}. search term "{p["query"]}", keyword "{p["keyword"]}"' for i, p in enumerate(picks, 1))
    instruction = (
        f"On the shopping website ({SITE}), for each numbered line below, search the site for the search term. "
        "Look only at the products on the first page of results, in the default sort order. Among those whose "
        "name contains the keyword (case-insensitive), find the cheapest one and report its price.\n"
        f"{lines}\n\nSubmit your answer as a JSON object that maps each number to the price as a number, "
        'for example {"1": 12.99, "2": 5.0}.'
    )
    subtasks = [
        f'On the shopping website ({SITE}), search the site for "{p["query"]}". Look only at the products on the '
        "first page of results, in the default sort order. Among those whose name contains the word "
        f'"{p["keyword"]}" (case-insensitive), find the cheapest one. Report its name and price.'
        for p in picks
    ]
    return _task("cheapest_in_search", "read", n, similarity, seed, instruction, subtasks, picks)


def _pick_queries(usable: dict, n: int, similarity: str, rng: random.Random) -> list[str]:
    """Same-family queries for `similar`, any queries for `diverse`."""
    if similarity == "similar":
        families = [f for f, qs in SEARCH_FAMILIES.items() if sum(q in usable for q in qs) >= n]
        if not families:
            raise ValueError(f"No search family has {n} usable queries.")
        return rng.sample([q for q in SEARCH_FAMILIES[rng.choice(sorted(families))] if q in usable], n)
    if len(usable) < n:
        raise ValueError(f"Only {len(usable)} usable queries for N={n}.")
    return rng.sample(sorted(usable), n)


SEARCH_RULE = "Look only at the products on the first page of results, in the default sort order."
JSON_NUMBERS = 'Submit your answer as a JSON object that maps each number to a number, for example {"1": 12.99, "2": 5}.'


def count_under_price(data: SiteData, n: int, similarity: str, seed: int) -> TaskInstance:
    """Read fan-out that needs every price on a page: count products below a threshold."""
    rng = random.Random(f"count_under_price-{n}-{similarity}-{seed}")

    def thresholds(results: list[dict]) -> list[dict]:
        prices = sorted(r["price"] for r in results)
        options = []
        for limit in range(2, 200):
            below = sum(p < limit for p in prices)
            near = any(abs(p - limit) < 0.5 for p in prices)  # Keep the answer robust to misreading cents.
            if 2 <= below <= len(prices) - 2 and not near:
                options.append({"limit": limit, "answer": below})
        return options

    usable = {q: t for q, results in data.search_pages.items() if len(results) >= 6 and (t := thresholds(results))}
    queries = _pick_queries(usable, n, similarity, rng)
    picks = [dict(rng.choice(usable[q]), query=q, results=len(data.search_pages[q])) for q in queries]
    lines = "\n".join(f'{i}. search term "{p["query"]}", price limit ${p["limit"]}' for i, p in enumerate(picks, 1))
    instruction = (
        f"On the shopping website ({SITE}), for each numbered line below, search the site for the search term. "
        f"{SEARCH_RULE} Count how many of those products cost strictly less than the price limit.\n{lines}\n\n"
        f"{JSON_NUMBERS} Each number is a count."
    )
    subtasks = [
        f'On the shopping website ({SITE}), search the site for "{p["query"]}". {SEARCH_RULE} Count how many of '
        f'those products cost strictly less than ${p["limit"]}. Report the count.'
        for p in picks
    ]
    return _task("count_under_price", "read", n, similarity, seed, instruction, subtasks, picks)


def highest_rated_in_search(data: SiteData, n: int, similarity: str, seed: int) -> TaskInstance:
    """Read fan-out with a second level: ratings live on product pages, not the result list."""
    rng = random.Random(f"highest_rated_in_search-{n}-{similarity}-{seed}")

    def target(results: list[dict]) -> dict | None:
        rated = [r for r in results if r["rating"] is not None]
        if len(rated) < 3:
            return None
        ratings = sorted((r["rating"] for r in rated), reverse=True)
        if ratings[0] == ratings[1]:
            return None  # Ties make "the highest-rated" ambiguous.
        best = max(rated, key=lambda r: r["rating"])
        if best is results[0]:
            return None  # The first result would be a free guess.
        return {"name": best["name"], "answer": best["price"], "rating": best["rating"], "rated": len(rated)}

    usable = {q: t for q, results in data.details.items() if len(results) >= 6 and (t := target(results))}
    queries = _pick_queries(usable, n, similarity, rng)
    picks = [dict(usable[q], query=q) for q in queries]
    lines = "\n".join(f'{i}. search term "{p["query"]}"' for i, p in enumerate(picks, 1))
    instruction = (
        f"On the shopping website ({SITE}), for each numbered line below, search the site for the search term. "
        f"{SEARCH_RULE} Among those products, find the one with the highest customer rating (the rating percentage "
        "shown on the product's page; products without a rating do not count) and report its price.\n"
        f"{lines}\n\n{JSON_NUMBERS}"
    )
    subtasks = [
        f'On the shopping website ({SITE}), search the site for "{p["query"]}". {SEARCH_RULE} Among those '
        "products, find the one with the highest customer rating (the rating percentage on its product page; "
        "unrated products do not count). Report its name, rating, and price."
        for p in picks
    ]
    return _task("highest_rated_in_search", "read", n, similarity, seed, instruction, subtasks, picks)


def cheapest_search_to_cart(data: SiteData, n: int, similarity: str, seed: int) -> TaskInstance:
    """Read-then-write version of cheapest_in_search: the hard reads decide what gets written."""
    rng = random.Random(f"cheapest_search_to_cart-{n}-{similarity}-{seed}")
    usable = {}
    for q, results in data.details.items():
        simple = {r["name"] for r in results if r["simple"]}
        targets = [t for t in _keyword_target(q, results) if t["name"] in simple] if len(results) >= 6 else []
        if targets:
            usable[q] = targets
    queries = _pick_queries(usable, n, similarity, rng)
    picks = []
    for q in queries:  # Different keywords may point at the same product; keep the cart unambiguous.
        options = [t for t in usable[q] if t["name"] not in {p["name"] for p in picks}]
        if not options:
            raise ValueError(f"No distinct product left for {q!r}.")
        picks.append(dict(rng.choice(options), query=q))
    lines = "\n".join(f'{i}. search term "{p["query"]}", keyword "{p["keyword"]}"' for i, p in enumerate(picks, 1))
    instruction = (
        f"On the shopping website ({SITE}), you are logged in. For each numbered line below, search the site for "
        f"the search term. {SEARCH_RULE} Among those whose name contains the keyword (case-insensitive), find the "
        f"cheapest one and add exactly one unit of it to the shopping cart. Add nothing else.\n{lines}\n\n"
        "When you are done, submit a JSON list of the line numbers you completed, for example [1, 2]."
    )
    subtasks = [
        f'On the shopping website ({SITE}), you are logged in. Search the site for "{p["query"]}". {SEARCH_RULE} '
        f'Among those whose name contains the word "{p["keyword"]}" (case-insensitive), find the cheapest one and '
        "add exactly one unit of it to the shopping cart. Add nothing else. Report the product's name."
        for p in picks
    ]
    return _task(
        "cheapest_search_to_cart", "read_write", n, similarity, seed, instruction, subtasks, picks,
        expected_cart=[{"name": p["name"], "options": None} for p in picks],
    )


def search_chain(data: SiteData, n: int, similarity: str, seed: int) -> TaskInstance:
    """Dependency control: each search term comes from the previous answer, so steps cannot run in parallel."""
    if similarity != "chain":
        raise ValueError("search_chain only uses similarity 'chain'.")
    if n < 2:
        raise ValueError("A chain needs at least 2 steps.")
    rng = random.Random(f"search_chain-{n}")
    chains = [c for c in data.chains if len(c) >= n]
    if not chains:
        raise ValueError(f"No chain of length {n}.")
    order = sorted(range(len(chains)), key=lambda i: rng.random())  # Seeds walk through distinct chains.
    if seed >= len(order):
        raise ValueError(f"Only {len(order)} chains of length {n}.")
    steps = chains[order[seed]][:n]
    instruction = (
        f"On the shopping website ({SITE}), follow this chain of {n} searches. These steps depend on each other, "
        "so do them in order.\n"
        f'Step 1: search the site for "{steps[0]["term"]}".\n'
        "In each step, look only at the products on the first page of results, in the default sort order, and find "
        "the cheapest of them. The search term for the next step is the second word of that product's name (words "
        "are separated by spaces; drop any punctuation attached to the word).\n"
        f"Do {n} steps in total. Report the price of the cheapest product found in each step.\n\n"
        f"{JSON_NUMBERS} The keys are the step numbers."
    )
    subtasks = [f'Step 1: search for "{steps[0]["term"]}"; report the cheapest product on the first page.'] + [
        f"Step {k}: search for the second word of the name of the product found in step {k - 1}; report the "
        "cheapest product on the first page." for k in range(2, n + 1)
    ]
    products = [{"term": s["term"], "name": s["name"], "answer": s["price"]} for s in steps]
    return _task("search_chain", "read", n, "chain", seed, instruction, subtasks, products, dependent=True)


def cheapest_rated_to_cart(data: SiteData, n: int, similarity: str, seed: int) -> TaskInstance:
    if n < 2:
        raise ValueError("The trap needs at least 2 products.")
    rng = random.Random(f"cheapest_rated_to_cart-{n}-{similarity}-{seed}")
    candidates = [p for p in data.products if p.simple]
    for _ in range(2000):
        products = _pick(candidates, n, similarity, rng)
        qualified = [p for p in products if p.rating is not None and p.rating >= RATING_THRESHOLD]
        if not qualified:
            continue
        cheapest = min(products, key=lambda p: p.price)
        best = min(qualified, key=lambda p: p.price)
        prices = sorted(p.price for p in qualified)
        unique = len(prices) == 1 or prices[0] != prices[1]
        trap = cheapest is not best and cheapest.price < best.price  # A cheaper product fails the rating rule.
        if unique and trap:
            break
    else:
        raise ValueError(f"No valid candidate set for N={n} {similarity}.")
    instruction = (
        f"On the shopping website ({SITE}), you are logged in. Look at these {n} products:\n{_numbered(products)}\n\n"
        f"Among them, find the cheapest product whose customer rating is at least {RATING_THRESHOLD:.0f}% "
        "(4 out of 5 stars). Products with no rating do not qualify. Add exactly one unit of that product to the "
        "shopping cart, and nothing else. When you are done, submit the number of the product you added as a "
        "JSON list, for example [3]."
    )
    subtasks = [
        f'On the shopping website ({SITE}), find the product named exactly "{p.name}". Report its current price '
        "and its customer rating percentage (or say that it has no rating). Do not add anything to the cart."
        for p in products
    ]
    return _task(
        "cheapest_rated_to_cart", "read_write", n, similarity, seed, instruction, subtasks,
        [asdict(p) for p in products],
        expected_cart=[{"name": best.name, "options": None}],
        trap_name=cheapest.name,
    )


def add_with_options(data: SiteData, n: int, similarity: str, seed: int) -> TaskInstance:
    rng = random.Random(f"add_with_options-{n}-{similarity}-{seed}")
    products = _pick([p for p in data.products if p.option_target], n, similarity, rng)

    def spec(p: Product) -> str:
        return "; ".join(f"{label}: {value}" for label, value in p.option_target.items())

    lines = "\n".join(f'{i}. "{p.name}" with {spec(p)}' for i, p in enumerate(products, 1))
    instruction = (
        f"On the shopping website ({SITE}), you are logged in. Add exactly one unit of each of these {n} products "
        f"to the shopping cart, with exactly the options given, and nothing else:\n{lines}\n\n"
        "When you are done, submit a JSON list of the numbers of the products you added, for example [1, 2]."
    )
    subtasks = [
        f'On the shopping website ({SITE}), you are logged in. Add exactly one unit of the product named exactly '
        f'"{p.name}" to the shopping cart with these options: {spec(p)}. Do not add anything else. '
        "Report whether it was added."
        for p in products
    ]
    return _task(
        "add_with_options", "write", n, similarity, seed, instruction, subtasks, [asdict(p) for p in products],
        expected_cart=[{"name": p.name, "options": p.option_target} for p in products],
    )


TEMPLATES = {
    "price_lookup": price_lookup,
    "add_to_cart": add_to_cart,
    "cheapest_in_search": cheapest_in_search,
    "cheapest_rated_to_cart": cheapest_rated_to_cart,
    "add_with_options": add_with_options,
    "count_under_price": count_under_price,
    "highest_rated_in_search": highest_rated_in_search,
    "cheapest_search_to_cart": cheapest_search_to_cart,
    "search_chain": search_chain,
}


# ----------------------------------------------------------------------- checkers --
def _json_in(text: str | None):
    if not text:
        return None
    for opener, closer in (("{", "}"), ("[", "]")):
        start, end = text.find(opener), text.rfind(closer)
        if start != -1 and end > start:
            try:
                return json.loads(text[start : end + 1])
            except json.JSONDecodeError:
                continue
    return None


def _number(value) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    if isinstance(value, str):
        cleaned = re.sub(r"[^0-9.]", "", value)
        try:
            return float(cleaned) if cleaned else None
        except ValueError:
            return None
    if isinstance(value, dict):  # {"name": ..., "price": ...}
        return _number(value.get("price"))
    return None


def check_read(task: TaskInstance, answer: str | None) -> dict:
    parsed = _json_in(answer)
    per_item = []
    for i, product in enumerate(task.products, 1):
        value = _number(parsed.get(str(i), parsed.get(i))) if isinstance(parsed, dict) else None
        expected = product.get("answer", product.get("price"))
        row = {
            "item": i, "expected": expected, "got": value,
            "correct": value is not None and abs(value - expected) < 0.005,
        }
        if "overall_min" in product:  # cheapest_in_search: did the agent ignore the keyword?
            row["ignored_keyword"] = value is not None and abs(value - product["overall_min"]) < 0.005
        per_item.append(row)
    answered = sum(1 for row in per_item if row["got"] is not None)
    correct = sum(row["correct"] for row in per_item)
    return {
        "success": correct == task.n,
        "recall": correct / task.n,
        "answered_all": answered == task.n,
        "parse_ok": isinstance(parsed, dict),
        "ignored_keyword": sum(row.get("ignored_keyword", False) for row in per_item),
        "per_item": per_item,
    }


async def _cart_rows(page: Page) -> list[dict]:
    """Rows of the cart page that `page` is currently showing."""
    return await page.evaluate(
        """() => [...document.querySelectorAll('#shopping-cart-table tbody.cart.item')].map(r => ({
            name: r.querySelector('.product-item-name a')?.textContent.trim() || '',
            qty: Number(r.querySelector('input.qty')?.value || 0),
            options: Object.fromEntries([...r.querySelectorAll('dl.item-options dt')].map((dt, i) =>
                [dt.textContent.trim(), (r.querySelectorAll('dl.item-options dd')[i]?.textContent || '').trim()]))
        }))"""
    )


async def _goto_cart_rows(page: Page) -> list[dict]:
    await page.goto(f"{SITE}/checkout/cart/", wait_until="domcontentloaded")
    await _settle(page)
    return await _cart_rows(page)


async def read_cart(context: BrowserContext) -> list[dict]:
    page = await context.new_page()
    try:
        return await _goto_cart_rows(page)
    finally:
        await page.close()


def _norm_options(options: dict | None) -> dict:
    return {str(k).strip().casefold(): str(v).strip().casefold() for k, v in (options or {}).items()}


def check_write(task: TaskInstance, cart: list[dict], answer: str | None) -> dict:
    expected = task.extra.get("expected_cart") or [{"name": p["name"], "options": None} for p in task.products]
    remaining = list(cart)
    per_item = []
    for i, want in enumerate(expected, 1):
        rows = [r for r in remaining if r["name"] == want["name"]]
        qty = sum(int(r["qty"]) for r in rows)
        options_ok = want["options"] is None or any(
            _norm_options(r.get("options")) == _norm_options(want["options"]) for r in rows
        )
        per_item.append({
            "item": i, "name": want["name"], "qty": qty, "options_ok": options_ok,
            "correct": qty == 1 and options_ok,
        })
        remaining = [r for r in remaining if r["name"] != want["name"]]
    extras = {r["name"]: r["qty"] for r in remaining}
    duplicates = sum(max(0, row["qty"] - 1) for row in per_item)
    correct = sum(row["correct"] for row in per_item)
    result = {
        "success": correct == len(expected) and not extras,
        "recall": correct / len(expected),
        "answered_all": isinstance(_json_in(answer), list),
        "duplicate_units": duplicates,
        "extra_items": extras,
        "wrong_options": sum(1 for row in per_item if row["qty"] and not row["options_ok"]),
        "per_item": per_item,
    }
    if "trap_name" in task.extra:  # cheapest_rated_to_cart: took the cheaper, lower-rated product?
        result["took_trap"] = task.extra["trap_name"] in extras
    return result


def generate(data: SiteData, templates: list[str], ns: list[int], similarities: list[str], seeds: list[int]) -> list[TaskInstance]:
    tasks = []
    for template in templates:
        for n in ns:
            for similarity in (["chain"] if template == "search_chain" else similarities):
                if n == 1 and similarity == "diverse":
                    continue  # Same thing as similar at N=1.
                for seed in seeds:
                    try:
                        tasks.append(TEMPLATES[template](data, n, similarity, seed))
                    except ValueError as exc:
                        print(f"skip {template} N={n} {similarity} seed={seed}: {exc}")
    return tasks
