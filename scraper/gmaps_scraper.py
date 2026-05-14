from __future__ import annotations

import asyncio
import inspect
import random
import re
from datetime import datetime, timezone
from typing import Any

from playwright.async_api import Browser, BrowserContext, Page, async_playwright

from scraper.dedupe import extract_place_id
from scraper.models import Lead
from scraper.normalizers import normalize_phone_morocco
from scraper.stealth import apply_stealth_if_available


RATING_RE = re.compile(r"([0-9]+[\.,]?[0-9]*)")
REVIEWS_RE = re.compile(r"([0-9\s.,]+)")
COORDS_RE = re.compile(r"@(-?[0-9]+\.[0-9]+),(-?[0-9]+\.[0-9]+)")
THERAPISTS_RE = re.compile(r"(equipe|therapeutes|kinesitherapeutes).{0,40}?([0-9]{1,2})", re.IGNORECASE)


class GMapsScraper:
    @staticmethod
    def _clean_address(text: str) -> str:
        # Remove known unwanted special characters (e.g., '', non-printable, etc.)
        if not text:
            return ""
        # Remove PUA chars, geometric shape icons and symbol dingbats used by Google Maps icon fonts
        cleaned = re.sub(r'[\uE000-\uF8FF\u2580-\u27FF]', '', text)
        # Remove any leading/trailing whitespace and redundant spaces
        cleaned = re.sub(r'\s+', ' ', cleaned).strip()
        return cleaned
    def __init__(
        self,
        headless: bool = True,
        min_delay_seconds: float = 1.5,
        max_delay_seconds: float = 4.0,
        max_retries: int = 3,
        page_timeout: int = 30,
    ) -> None:
        self.headless = headless
        self.min_delay_seconds = min_delay_seconds
        self.max_delay_seconds = max_delay_seconds
        self.max_retries = max_retries
        self.page_timeout = page_timeout * 1000  # convert to ms for Playwright
        self._playwright = None
        self._browser: Browser | None = None

    async def __aenter__(self) -> "GMapsScraper":
        self._playwright = await async_playwright().start()
        self._browser = await self._playwright.chromium.launch(headless=self.headless)
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        if self._browser:
            await self._browser.close()
        if self._playwright:
            await self._playwright.stop()

    async def _random_sleep(self) -> None:
        await asyncio.sleep(random.uniform(self.min_delay_seconds, self.max_delay_seconds))

    async def _new_context(self) -> BrowserContext:
        if not self._browser:
            raise RuntimeError("Browser is not initialized")

        user_agents = [
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 13_6) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
        ]
        viewport = random.choice(
            [
                {"width": 1280, "height": 800},
                {"width": 1366, "height": 768},
                {"width": 1440, "height": 900},
            ]
        )

        return await self._browser.new_context(
            user_agent=random.choice(user_agents),
            viewport=viewport,
            locale="fr-FR",
            timezone_id="Africa/Casablanca",
        )

    async def _run_with_retry(self, op):
        last_error: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                return await op()
            except Exception as exc:
                last_error = exc
                if attempt >= self.max_retries:
                    raise
                await asyncio.sleep(min(6.0, attempt * 1.5))
        raise RuntimeError("retry failed") from last_error

    async def search_and_collect_place_urls(
        self,
        query: str,
        lat: float,
        lng: float,
        max_scrolls: int = 250,
        max_results: int = 20,
        progress_callback=None,
    ) -> list[str]:
        async def _emit_progress(event: dict[str, Any]) -> None:
            if not progress_callback:
                return
            result = progress_callback(event)
            if inspect.isawaitable(result):
                await result

        async def _op() -> list[str]:
            context = await self._new_context()
            page = await context.new_page()
            await apply_stealth_if_available(page)

            bias_url = f"https://www.google.com/maps/search/{query.replace(' ', '+')}/@{lat},{lng},13z"
            await _emit_progress({"type": "search_stage", "stage": "goto_start", "query": query})
            await page.goto(bias_url, wait_until="domcontentloaded", timeout=self.page_timeout)
            await _emit_progress({"type": "search_stage", "stage": "goto_done", "query": query, "url": page.url})
            await self._random_sleep()

            await self._scroll_results(page, max_scrolls=max_scrolls, progress_callback=_emit_progress, query=query)

            anchors = page.locator('a[href*="/maps/place/"]')
            count = await anchors.count()
            urls: set[str] = set()
            for idx in range(count):
                href = await anchors.nth(idx).get_attribute("href")
                if href and "/maps/place/" in href:
                    urls.add(href)

            await _emit_progress(
                {
                    "type": "search_stage",
                    "stage": "collect_done",
                    "query": query,
                    "anchors": count,
                    "unique_urls": len(urls),
                }
            )
            await context.close()
            result = sorted(urls)
            return result[:max_results] if max_results else result

        return await self._run_with_retry(_op)

    async def _scroll_results(self, page: Page, max_scrolls: int, progress_callback=None, query: str = "") -> None:
        panel = page.locator('div[role="feed"]').first
        if await panel.count() == 0:
            if progress_callback:
                await progress_callback({"type": "search_stage", "stage": "feed_missing", "query": query})
            return

        stable = 0
        previous_height = -1
        for idx in range(max_scrolls):
            current_height = await panel.evaluate("node => node.scrollHeight")
            await panel.evaluate("node => node.scrollBy(0, node.scrollHeight)")
            await self._random_sleep()

            anchors_now = await page.locator('a[href*="/maps/place/"]').count()
            if progress_callback:
                await progress_callback(
                    {
                        "type": "search_stage",
                        "stage": "scroll_tick",
                        "query": query,
                        "tick": idx + 1,
                        "max_scrolls": max_scrolls,
                        "anchors": anchors_now,
                    }
                )

            content = await page.content()
            if "Vous avez atteint la fin de la liste" in content or "You have reached the end of the list" in content:
                if progress_callback:
                    await progress_callback(
                        {
                            "type": "search_stage",
                            "stage": "scroll_end_of_list",
                            "query": query,
                            "tick": idx + 1,
                            "anchors": anchors_now,
                        }
                    )
                break

            if current_height == previous_height:
                stable += 1
                if stable >= 5:
                    if progress_callback:
                        await progress_callback(
                            {
                                "type": "search_stage",
                                "stage": "scroll_stable_break",
                                "query": query,
                                "tick": idx + 1,
                                "anchors": anchors_now,
                            }
                        )
                    break
            else:
                stable = 0
            previous_height = current_height

    async def extract_place_details(self, place_url: str, source_query: str, max_reviews: int = 10) -> dict[str, Any]:
        async def _op() -> dict[str, Any]:
            context = await self._new_context()
            page = await context.new_page()
            await apply_stealth_if_available(page)

            # Warm up: load Google Maps first so the SPA framework initializes
            try:
                await page.goto("https://www.google.com/maps", wait_until="domcontentloaded", timeout=self.page_timeout)
                await asyncio.sleep(1.5)
                # Handle cookie consent if present
                consent_btn = page.locator('button:has-text("Tout accepter"), button:has-text("Accept all"), button:has-text("Accepter"), form[action*="consent"] button').first
                if await consent_btn.count() > 0:
                    await consent_btn.click()
                    await asyncio.sleep(1)
            except Exception:
                pass

            # Now navigate to the actual place
            await page.goto(place_url, wait_until="domcontentloaded", timeout=self.page_timeout)
            await self._random_sleep()

            # Wait for the place panel to fully load (rating/name are JS-rendered)
            try:
                await page.wait_for_selector('h1, div.fontDisplayLarge, span.fontDisplayLarge', timeout=10000)
                await asyncio.sleep(2)  # Extra wait for all elements to render
            except Exception:
                await asyncio.sleep(3)

            name = await self._safe_text(page, "h1")
            address = (await self._safe_text(page, 'button[data-item-id="address"]')).lstrip('\n\r\t ')
            address = self._clean_address(address)
            phone_raw = await self._safe_text(page, 'button[data-item-id^="phone"]')
            website = await self._safe_attr(page, 'a[data-item-id="authority"]', "href")
            status_text = await self._safe_text(page, 'span[aria-label*="Ouvert"], span[aria-label*="Open"]')

            # Rating: stored in aria-label like "4,5 etoiles" or "4.5 stars"
            rating_label = await self._safe_attr(page, 'div.fontDisplayLarge, span.fontDisplayLarge, div[role="img"][aria-label*="toile"], div[role="img"][aria-label*="star"]', "aria-label")
            if not rating_label:
                # Fallback: sometimes shown as text in a large font span
                rating_label = await self._safe_text(page, 'div.fontDisplayLarge, span.fontDisplayLarge')
            rating = self._extract_float(rating_label)

            # Reviews count: try multiple selectors
            reviews_text = await self._safe_text(page, 'button[jsaction*="pane.reviewChart.moreReviews"], button[jsaction*="review"], span[aria-label*="avis"], a[href*="reviews"]')
            if not reviews_text:
                # Fallback: look for aria-label with count pattern
                reviews_label = await self._safe_attr(page, 'button[jsaction*="review"], a[href*="reviews"]', "aria-label")
                reviews_text = reviews_label
            reviews = self._extract_int(reviews_text)

            current_url = page.url
            lat, lng = self._extract_coords(current_url)

            # Fallback for coordinates: extract from page JS or meta tags
            if lat is None or lng is None:
                try:
                    coords_js = await page.evaluate("""() => {
                        const m = document.body.innerHTML.match(/@(-?[0-9]+\\.[0-9]+),(-?[0-9]+\\.[0-9]+)/);
                        if (m) return [parseFloat(m[1]), parseFloat(m[2])];
                        const m2 = document.body.innerHTML.match(/\\[null,null,(-?[0-9]+\\.[0-9]+),(-?[0-9]+\\.[0-9]+)\\]/);
                        if (m2) return [parseFloat(m2[1]), parseFloat(m2[2])];
                        return null;
                    }""")
                    if coords_js:
                        lat, lng = coords_js[0], coords_js[1]
                except Exception:
                    pass

            content = (await page.content()).lower()
            has_online_booking = "reserver" in content or "prendre rdv" in content or "book" in content
            owner_replies_reviews = "reponse du proprietaire" in content or "owner response" in content

            # Extract opening hours
            horaires = await self._extract_horaires(page)

            description = await self._safe_text(page, 'div[jslog*="metadata"]')
            nb_therapeutes_brut = self._extract_therapists_hint(description)

            # Category (type of business)
            categorie = await self._safe_text(page, 'button[jsaction*="category"], span.DkEaL')
            if not categorie:
                categorie = await self._safe_text(page, 'button[jsaction*="pane.rating.category"]')

            # Date added to Google Maps: look for "Sur Google depuis" text or extract from page
            date_ajout_gmaps = ""
            try:
                date_el = page.locator('span:has-text("Sur Google"), span:has-text("On Google"), div:has-text("Sur Google Maps depuis")').first
                if await date_el.count() > 0:
                    date_ajout_gmaps = await date_el.inner_text()
            except Exception:
                pass
            # Fallback: try to extract from page content
            if not date_ajout_gmaps:
                try:
                    date_match = re.search(r"[Ss]ur Google.*?depuis.*?(\d{4}|\w+ \d{4})", await page.content())
                    if date_match:
                        date_ajout_gmaps = date_match.group(0).strip()
                except Exception:
                    pass

            # Extract full "À propos" / About section
            a_propos = await self._extract_about_section(page)

            # Extract reviews
            extracted_reviews = await self._extract_reviews(page, max_reviews=max_reviews)

            # Extract photos (up to 8)
            # Navigate back to main place page if reviews changed the view
            await page.goto(place_url, wait_until="domcontentloaded", timeout=self.page_timeout)
            await self._random_sleep()
            extracted_photos = await self._extract_photo_urls(page, max_photos=8)

            # has_photo based on actual photos found
            has_photo = bool(extracted_photos)

            lead = Lead(
                nom_cabinet=name,
                adresse=address,
                latitude=lat,
                longitude=lng,
                place_id=extract_place_id(current_url),
                url_gmaps=current_url,
                telephone=normalize_phone_morocco(phone_raw),
                site_web=website,
                note_google=rating,
                nb_avis=reviews,
                horaires=horaires,
                has_photo=has_photo,
                statut_ouverture=status_text,
                has_online_booking=has_online_booking,
                owner_replies_reviews=owner_replies_reviews,
                nb_therapeutes_brut=nb_therapeutes_brut,
                categorie=categorie,
                date_ajout_gmaps=date_ajout_gmaps,
                a_propos=a_propos or None,
                source_query=source_query,
                date_scraping=datetime.now(timezone.utc).isoformat(),
                reviews=extracted_reviews or None,
                photo_urls=extracted_photos or None,
            )

            await context.close()
            return lead.to_dict()

        return await self._run_with_retry(_op)

    async def _extract_about_section(self, page: Page) -> dict[str, Any]:
        """Click the 'À propos' / 'About' tab and extract all info."""
        about: dict[str, Any] = {}
        try:
            # Try to click the About tab
            about_selectors = [
                'button[aria-label*="propos"]',
                'button[aria-label*="About"]',
                'button:has-text("À propos")',
                'button:has-text("About")',
                'a[href*="about"]',
            ]
            clicked = False
            for sel in about_selectors:
                btn = page.locator(sel).first
                if await btn.count() > 0:
                    try:
                        await btn.click()
                        clicked = True
                        break
                    except Exception:
                        continue
            if not clicked:
                return about

            await asyncio.sleep(2)

            # Extract all sections from the About page
            # Each section typically has a heading (h2/h3) followed by list items
            sections = page.locator('div.iP2t7d, div.LTs0Rc, div[class*="section"]')
            section_count = await sections.count()

            # Try structured approach: look for attribute groups
            # Google Maps About uses aria-label groups like "Services", "Accessibilité", etc.
            groups = page.locator('div[aria-label]:has(ul), div[aria-label]:has(li)')
            group_count = await groups.count()

            for i in range(min(group_count, 15)):
                group = groups.nth(i)
                label = await group.get_attribute("aria-label") or ""
                if not label:
                    continue
                items = group.locator('li, span.RcTBi')
                item_count = await items.count()
                values: list[str] = []
                seen: set[str] = set()
                for j in range(min(item_count, 20)):
                    txt = await items.nth(j).inner_text()
                    if txt and txt.strip():
                        cleaned_item = GMapsScraper._clean_address(txt.strip())
                        key = cleaned_item.lower()
                        if cleaned_item and key not in seen:
                            seen.add(key)
                            values.append(cleaned_item)
                if values:
                    about[label.strip()] = values

            # If structured approach didn't work, try getting all text blocks
            if not about:
                all_items = page.locator('div.iP2t7d li, div.LTs0Rc span, li.hpLkke')
                item_count = await all_items.count()
                misc_items: list[str] = []
                seen_misc: set[str] = set()
                for i in range(min(item_count, 30)):
                    txt = await all_items.nth(i).inner_text()
                    if txt and txt.strip() and len(txt.strip()) > 1:
                        cleaned_item = GMapsScraper._clean_address(txt.strip())
                        key = cleaned_item.lower()
                        if cleaned_item and key not in seen_misc:
                            seen_misc.add(key)
                            misc_items.append(cleaned_item)
                if misc_items:
                    about["details"] = misc_items

            # Also try to get the "type" or category from the about page
            cat_el = page.locator('span.mgr77e, span[class*="fontBodyMedium"]').first
            if await cat_el.count() > 0:
                cat_text = await cat_el.inner_text()
                if cat_text and len(cat_text) < 100:
                    about["type_etablissement"] = cat_text.strip()

        except Exception:
            pass
        return about

    @staticmethod
    def _extract_coords(url: str) -> tuple[float | None, float | None]:
        match = COORDS_RE.search(url)
        if not match:
            return None, None
        return float(match.group(1)), float(match.group(2))

    @staticmethod
    def _extract_float(value: str) -> float | None:
        if not value:
            return None
        match = RATING_RE.search(value.replace(",", "."))
        if not match:
            return None
        try:
            return float(match.group(1))
        except ValueError:
            return None

    @staticmethod
    def _extract_int(value: str) -> int | None:
        if not value:
            return None
        match = REVIEWS_RE.search(value)
        if not match:
            return None
        digits = re.sub(r"\D+", "", match.group(1))
        if not digits:
            return None
        return int(digits)

    @staticmethod
    def _extract_therapists_hint(value: str) -> str:
        if not value:
            return ""
        match = THERAPISTS_RE.search(value)
        if not match:
            return ""
        return match.group(0).strip()

    async def _safe_text(self, page: Page, selector: str) -> str:
        element = page.locator(selector).first
        if await element.count() == 0:
            return ""
        text = await element.inner_text()
        return (text or "").strip()

    async def _safe_attr(self, page: Page, selector: str, attr: str) -> str:
        element = page.locator(selector).first
        if await element.count() == 0:
            return ""
        value = await element.get_attribute(attr)
        return (value or "").strip()

    async def _extract_horaires(self, page: Page) -> str:
        """Extract opening hours with proper day formatting."""
        # First try: get aria-label which is often pre-formatted
        horaires_attr = await self._safe_attr(
            page,
            'div[aria-label*="horaires"], div[aria-label*="heure"], button[data-item-id="oh"]',
            "aria-label",
        )
        if horaires_attr:
            return self._clean_horaires(horaires_attr)

        # Second try: extract individual rows from the hours table
        try:
            rows = page.locator('table.eK4R0e tr, div.t39EBf table tr')
            row_count = await rows.count()
            if row_count > 0:
                parts = []
                for i in range(row_count):
                    row_text = (await rows.nth(i).inner_text()).strip()
                    if row_text:
                        # Normalize whitespace within row
                        row_text = re.sub(r'\s+', ' ', row_text)
                        parts.append(row_text)
                if parts:
                    return self._clean_horaires(" | ".join(parts))
        except Exception:
            pass

        # Third try: raw text from the container, then parse it
        raw = await self._safe_text(
            page,
            'div[aria-label*="horaires"], div[aria-label*="Hours"], table.eK4R0e, div.t39EBf',
        )
        if raw:
            return self._clean_horaires(raw)
        return ""

    @staticmethod
    def _clean_horaires(text: str) -> str:
        """Clean and format raw horaires text."""
        # Remove Google Maps UI elements
        for noise in [
            "Suggérer de nouveaux horaires",
            "Suggest new hours",
            "Voir plus d'horaires",
            "See more hours",
            "Masquer les horaires d'ouverture de la semaine",
            "Hide open hours for the week",
        ]:
            text = text.replace(noise, "")

        # Insert separator before day names that are glued to times/closures
        days_pattern = r'(?:lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche|monday|tuesday|wednesday|thursday|friday|saturday|sunday)'
        status_pattern = r'(?:Ferm[ée]e?|Closed|Ouvert[e]?|24h/24|24\s*h)'
        # Case 1: time/status followed by a day name  e.g. "13:00Lundi" or "FerméLundi"
        text = re.sub(
            rf'([0-9:–\-]|{status_pattern})({days_pattern})',
            r'\1 | \2',
            text,
            flags=re.IGNORECASE,
        )
        # Case 2: day name followed directly by a status  e.g. "DimancheFermé"
        text = re.sub(
            rf'({days_pattern})({status_pattern})',
            r'\1 \2',
            text,
            flags=re.IGNORECASE,
        )

        # Capitalize first letter of each day segment
        parts = [p.strip() for p in text.split('|') if p.strip()]
        formatted = []
        for part in parts:
            # Add space between day name and time if missing (e.g. "lundi09:00" → "lundi 09:00")
            part = re.sub(rf'({days_pattern})\s*(\d{{1,2}}[:h])', r'\1 \2', part, flags=re.IGNORECASE)
            # Capitalize day name
            part = part[0].upper() + part[1:] if part else part
            formatted.append(part)

        return " | ".join(formatted).strip()

    async def _extract_reviews(self, page: Page, max_reviews: int = 10) -> list[dict[str, Any]]:
        """Click the reviews tab and scrape individual reviews."""
        reviews: list[dict[str, Any]] = []
        try:
            # Try multiple selectors to click into reviews
            review_selectors = [
                'button[jsaction*="reviewChart"]',
                'button[jsaction*="pane.reviewChart.moreReviews"]',
                'button[aria-label*="avis"]',
                'button[aria-label*="review"]',
                'a[href*="reviews"]',
                'button:has-text("avis")',
                'button:has-text("review")',
            ]
            clicked = False
            for sel in review_selectors:
                btn = page.locator(sel).first
                if await btn.count() > 0:
                    try:
                        await btn.click()
                        clicked = True
                        break
                    except Exception:
                        continue
            if not clicked:
                return reviews

            await self._random_sleep()

            # Wait for reviews to appear
            try:
                await page.wait_for_selector('div[data-review-id], div.jftiEf, div[class*="review"]', timeout=8000)
            except Exception:
                return reviews
            await asyncio.sleep(1.5)

            # Scroll to load more reviews (scale scrolls with max_reviews)
            scroll_count = max(3, max_reviews // 3)
            scrollable = page.locator('div.m6QErb.DxyBCb, div[role="main"] div[tabindex="-1"]').first
            if await scrollable.count() > 0:
                for _ in range(scroll_count):
                    await scrollable.evaluate("node => node.scrollBy(0, 1500)")
                    await asyncio.sleep(0.8)

            # Try multiple review container selectors (prefer data-review-id)
            review_elements = page.locator('div[data-review-id]')
            if await review_elements.count() == 0:
                review_elements = page.locator('div.jftiEf')
            count = min(await review_elements.count(), max_reviews)
            seen_reviews = set()

            for i in range(count):
                el = review_elements.nth(i)
                # Expand truncated review text
                more_btn = el.locator('button[aria-label*="Plus"], button[aria-label*="More"], button[aria-expanded="false"], button.w8nwRe').first
                if await more_btn.count() > 0:
                    try:
                        await more_btn.click()
                        await asyncio.sleep(0.4)
                    except Exception:
                        pass

                # Author name
                author = ""
                for auth_sel in ['div.d4r55', 'a[class*="reviewer"]', 'button.WEBjve div', 'a.WEBjve']:
                    auth_el = el.locator(auth_sel).first
                    if await auth_el.count() > 0:
                        author = await auth_el.inner_text()
                        if author:
                            break

                # Review text
                text = ""
                for txt_sel in ['span.wiI7pd', 'div.MyEned span', 'span[class*="review-full-text"]', 'div.review-content span']:
                    txt_el = el.locator(txt_sel).first
                    if await txt_el.count() > 0:
                        text = await txt_el.inner_text()
                        if text:
                            break

                # Date
                date_str = ""
                for date_sel in ['span.rsqaWe', 'span.dehysf', 'span[class*="publish"]']:
                    date_el = el.locator(date_sel).first
                    if await date_el.count() > 0:
                        date_str = await date_el.inner_text()
                        if date_str:
                            break

                # Star rating from aria-label
                stars_el = el.locator('span[role="img"][aria-label]').first
                stars_text = await stars_el.get_attribute("aria-label") if await stars_el.count() > 0 else ""
                star_rating = self._extract_float(stars_text)

                # Owner reply
                owner_reply = ""
                for reply_sel in ['div.CDe7pd', 'span.CDe7pd', 'div[class*="owner-response"]']:
                    reply_el = el.locator(reply_sel).first
                    if await reply_el.count() > 0:
                        owner_reply = await reply_el.inner_text()
                        if owner_reply:
                            break

                if author or text:
                    key = (author or "").strip() + "|" + (text or "").strip()[:80]
                    if key not in seen_reviews:
                        seen_reviews.add(key)
                        reviews.append({
                            "author": (author or "").strip(),
                            "text": (text or "").strip(),
                            "rating": star_rating,
                            "date": (date_str or "").strip(),
                            "owner_reply": (owner_reply or "").strip(),
                        })
        except Exception:
            pass
        return reviews

    async def _extract_photo_urls(self, page: Page, max_photos: int = 8) -> list[str]:
        """Collect photo URLs from the place's photo section."""
        photos: list[str] = []
        try:
            # Try multiple selectors to enter photo view
            photo_selectors = [
                'button[aria-label*="Photo"]',
                'button[aria-label*="photo"]',
                'a[href*="/photos"]',
                'button[jsaction*="heroHeaderImage"]',
                'img.RZ66Rb',
            ]
            clicked = False
            for sel in photo_selectors:
                btn = page.locator(sel).first
                if await btn.count() > 0:
                    try:
                        await btn.click()
                        clicked = True
                        break
                    except Exception:
                        continue
            if not clicked:
                return photos

            await self._random_sleep()
            await asyncio.sleep(1.5)

            # Collect from img tags with google user content
            img_els = page.locator('img[src*="googleusercontent"], img[src*="gstatic"]')
            count = await img_els.count()
            for i in range(min(count, max_photos * 3)):
                src = await img_els.nth(i).get_attribute("src")
                if not src:
                    continue
                # Skip avatar/profile thumbnails (small circular reviewer pics)
                if "-rp-mo-" in src or "/a/ACg8" in src or "=s" in src and "=s4" in src:
                    continue
                if "googleusercontent" not in src and "gstatic" not in src:
                    continue
                # Upgrade to large resolution: replace any size params at end
                src = re.sub(r'=w\d+[-‐]h\d+[^"\']*', '=w800-h600-k-no', src)
                src = re.sub(r'=s\d+[^"\']*', '=s800-k-no', src)
                if src not in photos:
                    photos.append(src)
                if len(photos) >= max_photos:
                    break

            # Fallback: background-image style
            if not photos:
                bg_els = page.locator('div[style*="background-image"]')
                bg_count = min(await bg_els.count(), max_photos)
                for i in range(bg_count):
                    style = await bg_els.nth(i).get_attribute("style") or ""
                    url_match = re.search(r'url\(["\']?(https://[^"\')\s]+)', style)
                    if url_match:
                        url = url_match.group(1)
                        if "-rp-mo-" in url:
                            continue
                        url = re.sub(r'=w\d+[-‐]h\d+[^"\']*', '=w800-h600-k-no', url)
                        photos.append(url)
        except Exception:
            pass
        return photos
