import os
import requests
from bs4 import BeautifulSoup
import pandas as pd
import re
import time
from urllib.parse import urljoin

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
}

SOURCES = [
    {
        "store": "Dream 2000",
        "type": "mobile",
        "base_urls": ["https://dream2000.com/en/mobiles.html?p={}"],
        "pages": 8,
        "parser": "magento",
    },
    {
        "store": "Dream 2000",
        "type": "accessory",
        "base_urls": ["https://dream2000.com/en/accessories.html?p={}"],
        "pages": 8,
        "parser": "magento",
    },
    {
        "store": "Dubai Phone",
        "type": "mobile",
        "base_urls": ["https://www.dubaiphone.net/category/all/mobiles-all-2/page/{}/"],
        "pages": 10,
        "parser": "dubaiphone",
    },
    {
        "store": "Dubai Phone",
        "type": "accessory",
        "base_urls": ["https://www.dubaiphone.net/category/all/mobile-accessories-all/page/{}/"],
        "pages": 10,
        "parser": "dubaiphone",
    },
    {
        "store": "2B",
        "type": "mobile",
        "base_urls": ["https://2b.com.eg/en/smartphones.html?p={}"],
        "pages": 8,
        "parser": "magento",
    },
    {
        "store": "2B",
        "type": "accessory",
        "base_urls": [
            "https://2b.com.eg/en/accessories/mobile-accessories.html?p={}",
            "https://2b.com.eg/en/accessories.html?p={}",
        ],
        "pages": 8,
        "parser": "magento",
    },
    {
        "store": "Miami Center",
        "type": "mobile",
        "base_urls": ["https://miamicenters.com/product-category/mobile/page/{}/"],
        "pages": 13,
        "parser": "woocommerce",
    },
    {
        "store": "Miami Center",
        "type": "accessory",
        "base_urls": [
            "https://miamicenters.com/product-category/accessories/page/{}/",
            "https://miamicenters.com/product-category/accessories-en/charger-adapter/page/{}/",
        ],
        "pages": 12,
        "parser": "woocommerce",
    },
]

# Optional: reduce pages when running on GitHub to avoid blocks
IS_GITHUB = os.getenv("GITHUB_ACTIONS") == "true"
if IS_GITHUB:
    print("⚠️ Running on GitHub Actions → limiting pages")
    for s in SOURCES:
        s["pages"] = min(s["pages"], 2)

COLOR_WORDS = [
    "midnight black", "jade green", "mint green", "moonlight blue",
    "twilight orange", "lake green", "ocean blue", "sandy gold",
    "sandy purple", "titan gray", "forest green", "glacier blue",
    "mist purple", "mocha brown", "frost blue", "aurora purple",
    "sand gold", "storm gray", "starry black", "sky blue",
    "light blue", "dark blue", "obsidan edge", "arctic glow",
    "forest owl", "white swan", "opal white", "opal blue",
    "luminous green", "burgundy red", "marine blue", "dark flare",
    "pantone zephyr", "coral pink", "pantone amazonite",
    "marrs green", "velvet black", "desert gold", "meteor silver",
    "coral tides", "sapphire blue", "sleek black", "caramel glow",
    "meadow green", "voyage black", "summit platinum", "silk pink",
    "awesome lightgray", "awesome olive", "flowing silver",
    "tidal blue", "emerald lake green", "cool black",
    "black", "gray", "grey", "green", "blue", "purple", "gold",
    "silver", "white", "orange", "titanium", "red", "pink",
    "charcoal", "stone", "teal", "beige", "baige",
]

REMOVE_WORDS = [
    "apple", "galaxy", "with", "facetime", "dual", "sim",
    "mobile", "phone", "smartphone", "egypt", "warranty",
    "international", "official", "version", "new",
    "pre", "order", "years", "year",
]


def normalize_spaces(text):
    return re.sub(r"\s+", " ", str(text or "")).strip()


def clean_price(text):
    text = str(text or "")
    text = text.replace(",", "")
    match = re.search(r"\d+(?:\.\d+)?", text)
    if not match:
        return None
    return int(float(match.group(0)))


def extract_all_prices(text):
    text = normalize_spaces(str(text or ""))

    patterns = [
        r"(?:EGP|ج\.م|جنيه|LE|L\.E)\s*\d[\d,]*(?:\.\d+)?",
        r"\d[\d,]*(?:\.\d+)?\s*(?:EGP|ج\.م|جنيه|LE|L\.E)",
    ]

    prices = []

    for pattern in patterns:
        for m in re.findall(pattern, text, flags=re.I):
            price = clean_price(m)
            if price and price >= 50:
                prices.append((price, normalize_spaces(m)))

    return prices

def extract_price_from_card(card):
    """
    Smarter price extraction:
    1. Prefer current/final/special price selectors.
    2. Remove old/before/del prices.
    3. Extract all valid prices.
    4. Choose the lowest valid price after removing old prices.
    """

    priority_selectors = [
        ".special-price .price",
        ".price-final_price .price",
        ".price-final_price",
        ".normal-price .price",
        ".regular-price .price",
        "ins .woocommerce-Price-amount",
        "ins .amount",
        ".price ins",
        ".sale-price",
        ".current-price",
        ".product-price .price",
    ]

    for selector in priority_selectors:
        tag = card.select_one(selector)
        if tag:
            text = tag.get_text(" ", strip=True)
            prices = extract_all_prices(text)
            if prices:
                price, price_text = prices[0]
                return price, price_text, [p[0] for p in prices]

    card_copy = BeautifulSoup(str(card), "html.parser")

    old_price_selectors = [
        ".old-price",
        ".was-price",
        ".price-old",
        ".before-price",
        ".regular-price.old-price",
        "del",
        ".price del",
    ]

    for selector in old_price_selectors:
        for tag in card_copy.select(selector):
            tag.decompose()

    text = card_copy.get_text(" ", strip=True)
    prices = extract_all_prices(text)

    if not prices:
        return None, "", []

    selected_price, selected_text = min(prices, key=lambda x: x[0])

    return selected_price, selected_text, [p[0] for p in prices]


def make_mobile_key(name):
    text = str(name).lower()
    text = text.replace("pro+", "pro plus")
    text = text.replace("gb", " gb")
    text = text.replace("tb", " tb")
    text = re.sub(r"[^\w\s]", " ", text)
    text = normalize_spaces(text)

    for color in sorted(COLOR_WORDS, key=len, reverse=True):
        text = re.sub(rf"\b{re.escape(color)}\b", " ", text)

    text = normalize_spaces(text)

    ram = None
    ram_spans = []

    for m in re.finditer(r"(\d+)\s*gb\s*ram", text):
        ram = f"{m.group(1)}gb_ram"
        ram_spans.append((m.start(1), m.end(0)))

    memories = []

    for m in re.finditer(r"(\d+)\s*(gb|tb)", text):
        is_ram_memory = any(m.start() >= a and m.start() < b for a, b in ram_spans)
        if is_ram_memory:
            continue

        value = int(m.group(1))
        if m.group(2) == "tb":
            value *= 1024
        memories.append(value)

    storage = f"{max(memories)}gb" if memories else None

    base = re.sub(r"\d+\s*(gb|tb)\s*ram", " ", text)
    base = re.sub(r"\d+\s*(gb|tb)", " ", base)
    base = re.sub(r"\b(4g|5g)\b", " ", base)

    for word in REMOVE_WORDS:
        base = re.sub(rf"\b{word}\b", " ", base)

    base = normalize_spaces(base)

    parts = [base]
    if ram:
        parts.append(ram)
    if storage:
        parts.append(storage)

    return normalize_spaces(" ".join(parts))


def make_accessory_key(name):
    text = str(name).lower()

    text = text.replace("usb-c", "usbc")
    text = text.replace("usb c", "usbc")
    text = text.replace("type-c", "usbc")
    text = text.replace("type c", "usbc")
    text = text.replace("lightening", "lightning")
    text = text.replace("power adapter", "charger")
    text = text.replace("wall charger", "charger")
    text = text.replace("travel adapter", "charger")
    text = text.replace("power bank", "powerbank")
    text = text.replace("power-bank", "powerbank")

    text = re.sub(r"[^\w\s]", " ", text)
    text = normalize_spaces(text)

    brands = [
        "apple", "samsung", "xiaomi", "redmi", "oppo", "realme",
        "anker", "baseus", "joyroom", "hoco", "wiwu", "green lion",
        "ravpower", "ugreen", "belkin", "oraimo", "mcdodo", "yesido",
        "energizer", "promate", "ldnio", "lenovo", "sony", "jbl",
    ]

    brand = None
    for b in brands:
        if re.search(rf"\b{re.escape(b)}\b", text):
            brand = b.replace(" ", "_")
            break

    watt = None
    watt_match = re.search(r"(\d+)\s*w", text)
    if watt_match:
        watt = f"{watt_match.group(1)}w"

    mah = None
    mah_match = re.search(r"(\d{4,6})\s*mah", text)
    if mah_match:
        mah = f"{mah_match.group(1)}mah"

    length = None
    length_match = re.search(r"(\d+(?:\.\d+)?)\s*m\b", text)
    if length_match:
        length = f"{length_match.group(1)}m"

    connector_parts = []

    if "usbc" in text:
        connector_parts.append("usbc")
    if "lightning" in text:
        connector_parts.append("lightning")
    if re.search(r"\bmicro\b", text):
        connector_parts.append("micro")
    if re.search(r"\baux\b|\b3 5mm\b", text):
        connector_parts.append("aux")

    connectors = "_".join(sorted(set(connector_parts))) if connector_parts else None

    iphone_model = None
    iphone_match = re.search(r"iphone\s*(\d{1,2})(?:\s*(pro|max|plus|promax))?", text)
    if iphone_match:
        iphone_model = "iphone_" + iphone_match.group(1)
        if iphone_match.group(2):
            iphone_model += "_" + iphone_match.group(2).replace("promax", "pro_max")

    samsung_model = None
    samsung_match = re.search(
        r"\b(?:samsung\s*)?(a\d{2}|s\d{2}|note\s*\d{2}|z\s*flip\s*\d|z\s*fold\s*\d)\b",
        text
    )
    if samsung_match:
        samsung_model = samsung_match.group(1).replace(" ", "_")

    if "screen protector" in text or "screen" in text or "glass" in text or "protector" in text:
        category = "screen_protector"
    elif "case" in text or "cover" in text:
        category = "case"
    elif "cable" in text:
        category = "cable"
    elif "powerbank" in text or mah:
        category = "powerbank"
    elif "charger" in text or watt:
        category = "charger"
    elif "airpods" in text or "earbuds" in text or "earphone" in text or "headphone" in text or "headset" in text:
        category = "audio"
    elif "watch" in text or "band" in text:
        category = "watch_accessory"
    else:
        category = "accessory"

    parts = [category]

    if brand:
        parts.append(brand)

    if category in ["case", "screen_protector"]:
        if iphone_model:
            parts.append(iphone_model)
        elif samsung_model:
            parts.append(samsung_model)
        else:
            base = text
            for word in ["case", "cover", "screen", "protector", "glass", "for"]:
                base = re.sub(rf"\b{word}\b", " ", base)
            parts.append(normalize_spaces(base))

    elif category == "charger":
        if watt:
            parts.append(watt)
        if connectors:
            parts.append(connectors)

    elif category == "cable":
        if connectors:
            parts.append(connectors)
        if watt:
            parts.append(watt)
        if length:
            parts.append(length)

    elif category == "powerbank":
        if mah:
            parts.append(mah)
        if watt:
            parts.append(watt)

    else:
        base = text
        for word in ["original", "wireless", "bluetooth", "with", "for"]:
            base = re.sub(rf"\b{word}\b", " ", base)
        parts.append(normalize_spaces(base))

    return normalize_spaces(" ".join(parts))


def make_match_key(name, product_type):
    if product_type == "mobile":
        return make_mobile_key(name)
    return make_accessory_key(name)


def fetch(url):
    for attempt in range(1, 4):
        try:
            print(f"➡️ Fetching: {url} | Attempt {attempt}")
            response = requests.get(url, headers=HEADERS, timeout=45)
            print(f"   Status: {response.status_code}")
            response.raise_for_status()
            return response.text
        except Exception as e:
            print(f"⚠️ Failed: {e}")
            time.sleep(3)
    return None


def parse_magento(html, source, page):
    soup = BeautifulSoup(html, "html.parser")
    products = []
    seen = set()

    cards = soup.select(
        ".product-item, "
        "li.item.product, "
        ".item.product.product-item, "
        ".products-grid .item, "
        "[data-product-id]"
    )

    for card in cards:
        name_tag = card.select_one(
            ".product-item-name a.product-item-link, "
            "strong.product-item-name a, "
            ".product.name.product-item-name a, "
            "a.product-item-link"
        )

        if not name_tag:
            continue

        name = name_tag.get_text(" ", strip=True) or name_tag.get("title", "")

        if not name or "add to wish list" in name.lower():
            continue
        url = name_tag.get("href", "")
        if not url or url == "#":
            continue

        price, price_text, all_prices_found = extract_price_from_card(card)

        if not name or not price:
            continue

        match_key = make_match_key(name, source["type"])

        key = (name, price, url)
        if key in seen:
            continue
        seen.add(key)

        products.append({
            "type": source["type"],
            "store": source["store"],
            "product": name,
            "match_key": match_key,
            "price_egp": price,
            "price_text": price_text,
            "all_prices_found": str(all_prices_found),
            "page": page,
            "url": url,
        })

    return products


def parse_dubaiphone(html, source, page):
    soup = BeautifulSoup(html, "html.parser")
    products = []
    seen = set()

    cards = soup.select("li, article, .product, .product-card, .product-item")

    for card in cards:
        text = card.get_text("\n", strip=True)

        if "EGP" not in text and "ج.م" not in text:
            continue

        links = card.find_all("a", href=True)

        best_name = None
        best_url = ""

        for link in links:
            candidate = link.get_text(" ", strip=True)
            href = link.get("href", "")

            if len(candidate) < 8:
                continue

            low = candidate.lower()

            if any(x in low for x in ["cart", "account", "home", "category", "shop", "login"]):
                continue

            best_name = candidate
            best_url = urljoin("https://www.dubaiphone.net", href)
            break

        if not best_name:
            continue

        card_copy = BeautifulSoup(str(card), "html.parser")

        for selector in [
            "del",
            ".old-price",
            ".was-price",
            ".price-old",
            ".before-price",
            ".installment",
            ".monthly",
        ]:
            for tag in card_copy.select(selector):
                tag.decompose()

        clean_text = card_copy.get_text(" ", strip=True)
        prices = extract_all_prices(clean_text)

        if not prices:
            continue

        # For Dubai Phone, real product price is usually the largest currency price.
        # Small values like 510 / 417 are installments.
        price, price_text = max(prices, key=lambda x: x[0])
        all_prices_found = [p[0] for p in prices]

        match_key = make_match_key(best_name, source["type"])

        key = (best_name, price, best_url)
        if key in seen:
            continue
        seen.add(key)

        products.append({
            "type": source["type"],
            "store": source["store"],
            "product": best_name,
            "match_key": match_key,
            "price_egp": price,
            "price_text": price_text,
            "all_prices_found": str(all_prices_found),
            "page": page,
            "url": best_url,
        })

    return products


def parse_woocommerce(html, source, page):
    soup = BeautifulSoup(html, "html.parser")
    products = []
    seen = set()

    cards = soup.select("li.product, .product-grid-item, .product")

    for card in cards:
        name_tag = card.select_one(
            "h2.woocommerce-loop-product__title, "
            ".woocommerce-loop-product__title, "
            ".product-title, "
            "h3"
        )

        if not name_tag:
            continue

        name = name_tag.get_text(" ", strip=True)

        price, price_text, all_prices_found = extract_price_from_card(card)

        link_tag = card.select_one("a[href]")
        url = link_tag.get("href", "") if link_tag else ""
        url = urljoin("https://miamicenters.com", url)
        if "/product-category/" in url:
            continue
        if not name or not price:
            continue

        match_key = make_match_key(name, source["type"])

        key = (name, price, url)
        if key in seen:
            continue
        seen.add(key)

        products.append({
            "type": source["type"],
            "store": source["store"],
            "product": name,
            "match_key": match_key,
            "price_egp": price,
            "price_text": price_text,
            "all_prices_found": str(all_prices_found),
            "page": page,
            "url": url,
        })

    return products


all_products = []

for source in SOURCES:
    print(f"\n🚀 Starting {source['store']} | {source['type']}")
    print("=" * 90)

    for base_url in source["base_urls"]:
        before_url = len(all_products)

        for page in range(1, source["pages"] + 1):
            url = base_url.format(page)
            html = fetch(url)

            if not html:
                print(f"❌ Skipped {source['store']} | {source['type']} | page {page}")
                continue

            if source["parser"] == "magento":
                page_products = parse_magento(html, source, page)
            elif source["parser"] == "dubaiphone":
                page_products = parse_dubaiphone(html, source, page)
            elif source["parser"] == "woocommerce":
                page_products = parse_woocommerce(html, source, page)
            else:
                page_products = []

            print(
                f"✅ {source['store']} | {source['type']} | page {page} "
                f"→ {len(page_products)} products"
            )

            for item in page_products:
                print(
                    f"   📦 {item['product']} → {item['price_egp']} "
                    f"| all prices: {item['all_prices_found']} "
                    f"| key: {item['match_key']}"
                )

            print("-" * 90)

            all_products.extend(page_products)
            time.sleep(2)

        added = len(all_products) - before_url
        if added > 0:
            print(f"✅ URL worked for {source['store']} | {source['type']} → {added} products")
            break
        else:
            print("⚠️ URL gave 0 products, trying next URL...")


df = pd.DataFrame(all_products)

if df.empty:
    print("❌ No products found")
    exit()

df = df.drop_duplicates(
    subset=["type", "store", "match_key", "price_egp", "url"]
)

df.to_excel("all_stores_products_raw.xlsx", index=False)
df.to_csv("all_stores_products_raw.csv", index=False, encoding="utf-8-sig")


comparison = df.pivot_table(
    index=["type", "match_key"],
    columns="store",
    values="price_egp",
    aggfunc="min"
).reset_index()

comparison = comparison.rename(columns={"match_key": "product"})

store_columns = ["Dubai Phone", "Dream 2000", "2B", "Miami Center"]

for col in store_columns:
    if col not in comparison.columns:
        comparison[col] = "NG"

comparison = comparison[["type", "product"] + store_columns]
comparison = comparison.fillna("NG")

comparison.to_excel("final_price_comparison.xlsx", index=False)
comparison.to_csv("final_price_comparison.csv", index=False, encoding="utf-8-sig")

both_stores = comparison[
    (comparison["Dubai Phone"] != "NG") &
    (comparison["Dream 2000"] != "NG") &
    (comparison["2B"] != "NG") &
    (comparison["Miami Center"] != "NG")
]

print("🎉 Finished")
print(f"📦 Total raw products: {len(df)}")
print(f"📊 Total comparison rows: {len(comparison)}")
print(f"✅ Products found in all 4 stores: {len(both_stores)}")
print("📁 Saved files:")
print("   all_stores_products_raw.xlsx")
print("   all_stores_products_raw.csv")
print("   final_price_comparison.xlsx")
print("   final_price_comparison.csv")
