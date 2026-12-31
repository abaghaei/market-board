#!/usr/bin/env python3
"""Fetch live Iranian USDT, gold, coin, fund, bar & FX data into static JSON files for GitHub Pages."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
import json
import os
from pathlib import Path
import re
import urllib.request

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
HIST_DIR = DATA_DIR / "history"
BARS_HISTORY_FILE = DATA_DIR / "bars_history.json"
LATEST_FILE = DATA_DIR / "latest.json"
COMPARE_FILE = DATA_DIR / "compare.json"
TEHRAN_TZ = timezone(timedelta(hours=3, minutes=30))

NOBITEX_URL = "https://apiv2.nobitex.ir/market/stats?srcCurrency=usdt&dstCurrency=rls"
BITPIN_URL = "https://api.bitpin.org/api/v1/mkt/tickers/"
WALLEX_URL = "https://api.wallex.ir/v1/markets"
IRAN_MARKET_URL = "https://raw.githubusercontent.com/iran-market/iran-market.github.io/main/data/latest-toman.json"
HIST_BASE_URL = "https://raw.githubusercontent.com/iran-market/iran-market.github.io/main/data/history/{}.json"
SOODINO_FUNDS_URL = "https://www.soodino.com/market/gold-funds/"

ALLOWED_HISTORY = [
    "USDT_IRR",
    "USD_IRR_FREE",
    "EUR_IRR_FREE",
    "XAU_USD",
    "GOLD_18K_IRR",
    "GOLD_24K_IRR",
    "COIN_EMAMI_IRR",
    "COIN_HALF_IRR",
    "COIN_QUARTER_IRR",
]

COMPARE_ITEMS = [
    ("GOLD_18K_IRR", "طلای ۱۸ عیار", "IRT"),
    ("COIN_EMAMI_IRR", "سکه امامی", "IRT"),
    ("USDT_IRR", "تتر (USDT)", "IRT"),
    ("USD_IRR_FREE", "دلار آزاد", "IRT"),
    ("XAU_USD", "اونس جهانی طلا", "USD"),
]

SEED_BAR_HISTORY = {
    "2026-12-29": {
        "bar_milli": 28644723,
        "bar_zarbod": 129961199,
    }
}

UA = "MarketBoardStatic/1.0"
FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def _fetch_json(url, timeout=8):
    req = urllib.request.Request(
        url,
        headers={"Accept": "application/json", "Accept-Encoding": "identity", "User-Agent": UA},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _to_float(val, default=None):
    try:
        if val is None or val == "" or val == "-":
            return default
        return float(val)
    except (TypeError, ValueError):
        return default


def _parse_fa_float(text):
    if not text:
        return None
    s = (
        str(text)
        .translate(FA_DIGITS)
        .replace("−", "-")
        .replace("–", "-")
        .replace("٫", ".")
        .replace("٬", "")
        .replace(",", "")
        .replace("٪", "")
        .replace("%", "")
        .replace("+", "")
        .strip()
    )
    try:
        if text and ("−" in str(text) or "–" in str(text) or str(text).strip().startswith("-")):
            s = "-" + s.lstrip("-")
        return float(s)
    except ValueError:
        return None


def _read_json(path, default=None):
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        pass
    return {} if default is None else default


def _write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _fetch_nobitex():
    d = _fetch_json(NOBITEX_URL)
    s = d["stats"]["usdt-rls"]
    return {
        "id": "nobitex",
        "name": "نوبیتکس",
        "en": "Nobitex",
        "price": round(_to_float(s["latest"]) / 10.0),
        "low": round(_to_float(s.get("dayLow")) / 10.0) if s.get("dayLow") else None,
        "high": round(_to_float(s.get("dayHigh")) / 10.0) if s.get("dayHigh") else None,
        "change_pct": round(_to_float(s.get("dayChange"), 0.0), 2),
        "ts": datetime.now(TEHRAN_TZ).strftime("%H:%M"),
        "stale": False,
    }


def _fetch_bitpin():
    d = _fetch_json(BITPIN_URL)
    for row in d:
        if row.get("symbol") == "USDT_IRT":
            return {
                "id": "bitpin",
                "name": "بیت پین",
                "en": "Bitpin",
                "price": round(_to_float(row["price"])),
                "low": round(_to_float(row.get("low"))) if row.get("low") else None,
                "high": round(_to_float(row.get("high"))) if row.get("high") else None,
                "change_pct": round(_to_float(row.get("daily_change_price"), 0.0), 2),
                "ts": datetime.now(TEHRAN_TZ).strftime("%H:%M"),
                "stale": False,
            }
    raise ValueError("USDT_IRT missing")


def _fetch_wallex():
    d = _fetch_json(WALLEX_URL, timeout=10)
    s = d["result"]["symbols"]["USDTTMN"]["stats"]
    return {
        "id": "wallex",
        "name": "والکس",
        "en": "Wallex",
        "price": round(_to_float(s["lastPrice"])),
        "low": round(_to_float(s.get("24h_lowPrice"))) if s.get("24h_lowPrice") else None,
        "high": round(_to_float(s.get("24h_highPrice"))) if s.get("24h_highPrice") else None,
        "change_pct": round(_to_float(s.get("24h_ch"), 0.0), 2),
        "ts": datetime.now(TEHRAN_TZ).strftime("%H:%M"),
        "stale": False,
    }


def _fetch_iran_market():
    d = _fetch_json(IRAN_MARKET_URL, timeout=10)
    cats = d.get("data", {}).get("categories", {})
    by_sym = {}
    for cat in ("gold", "coin", "currency", "precious_metal"):
        for row in cats.get(cat, []):
            sym = row.get("symbol")
            if sym:
                by_sym[sym] = row

    def pick(sym, item_id, label, unit, currency="IRT", bubble_sym=None):
        row = by_sym.get(sym)
        if not row or row.get("price") is None:
            return None
        price_raw = _to_float(row["price"], 0.0)
        price = round(price_raw, 2) if currency == "USD" else round(price_raw)
        bubble_val = None
        bubble_pct = None
        if bubble_sym and by_sym.get(bubble_sym) and by_sym[bubble_sym].get("price") is not None:
            bubble_val = round(_to_float(by_sym[bubble_sym]["price"], 0.0))
            intrinsic = price - bubble_val
            if intrinsic > 0:
                bubble_pct = round((bubble_val / intrinsic) * 100.0, 1)
        ts_jalali = row.get("timestamp_jalali") or ""
        ts_time = ts_jalali.split(" ")[1][:5] if " " in ts_jalali else ""
        return {
            "id": item_id,
            "symbol": sym,
            "name": label,
            "unit": unit,
            "currency": currency,
            "price": price,
            "low": round(_to_float(row.get("low")), 2) if (currency == "USD" and row.get("low") is not None) else (round(_to_float(row.get("low"))) if row.get("low") is not None else None),
            "high": round(_to_float(row.get("high")), 2) if (currency == "USD" and row.get("high") is not None) else (round(_to_float(row.get("high"))) if row.get("high") is not None else None),
            "change_pct": round(_to_float(row.get("change_pct"), 0.0), 2),
            "bubble": bubble_val,
            "bubble_pct": bubble_pct,
            "source": row.get("source") or "tgju",
            "jalali": ts_jalali,
            "time": ts_time,
            "stale": bool(row.get("stale")),
        }

    return {
        "gold_coins": [x for x in [
            pick("GOLD_18K_IRR", "gold18", "طلای ۱۸ عیار", "هر گرم"),
            pick("GOLD_24K_IRR", "gold24", "طلای ۲۴ عیار", "هر گرم"),
            pick("COIN_EMAMI_IRR", "emami", "سکه امامی", "هر عدد", "IRT", "COIN_EMAMI_BUBBLE_IRR"),
            pick("COIN_HALF_IRR", "half", "نیم سکه", "هر عدد", "IRT", "COIN_HALF_BUBBLE_IRR"),
            pick("COIN_QUARTER_IRR", "quarter", "ربع سکه", "هر عدد", "IRT", "COIN_QUARTER_BUBBLE_IRR"),
        ] if x],
        "gold_funds": [x for x in [
            pick("IME_FUND_AYAR", "fund_ayar", "صندوق عیار (مفید)", "هر واحد"),
            pick("IME_FUND_KAHROBA", "fund_kahroba", "صندوق کهربا", "هر واحد"),
        ] if x],
        "fx_global": [x for x in [
            pick("USD_IRR_FREE", "usd", "دلار آزاد", "تومان", "IRT"),
            pick("EUR_IRR_FREE", "eur", "یورو آزاد", "تومان", "IRT"),
            pick("XAU_USD", "xau", "اونس جهانی طلا", "دلار", "USD"),
        ] if x],
    }


def _fetch_fund_navs():
    req = urllib.request.Request(
        SOODINO_FUNDS_URL,
        headers={"User-Agent": "Mozilla/5.0", "Accept": "text/html"},
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        html = resp.read().decode("utf-8", errors="ignore")
    mapping = {"طلا": "fund_tala", "عیار": "fund_ayar", "کهربا": "fund_kahroba"}
    out = {}
    for row in re.findall(r"<tr[^>]*>.*?</tr>", html, re.S):
        cells = [
            re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", td)).strip()
            for td in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)
        ]
        if len(cells) >= 6 and cells[0].strip() in mapping:
            price_irr = _parse_fa_float(cells[2])
            change_pct = _parse_fa_float(cells[3])
            nav_irr = _parse_fa_float(cells[4])
            bubble_pct = _parse_fa_float(cells[5])
            if nav_irr and nav_irr > 0:
                out[mapping[cells[0].strip()]] = {
                    "price": round(price_irr / 10.0) if price_irr else None,
                    "change_pct": round(change_pct, 2) if change_pct is not None else None,
                    "nav": round(nav_irr / 10.0),
                    "bubble_pct": round(bubble_pct, 2) if bubble_pct is not None else None,
                    "source": "soodino",
                }
    if not out:
        raise ValueError("soodino nav rows missing")
    return out


def _extract_ld_offer_price(html):
    for m in re.finditer(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', html, re.S | re.I):
        try:
            data = json.loads(m.group(1))
        except Exception:
            continue
        offers = data.get("offers") if isinstance(data, dict) else None
        if isinstance(offers, dict) and offers.get("price") is not None:
            return float(offers["price"])
    raise ValueError("ld+json offer price not found")


def _fetch_tala_parsian():
    url = "https://market.hamedsaghafi.com/stock/%D8%B7%D9%84%D8%A7/"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "text/html"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        html = resp.read().decode("utf-8", errors="ignore")
    m = re.search(r'class=["\']it-price__num[^"\']*["\'][^>]*>([^<]+)<', html)
    if not m:
        raise ValueError("tala price not found")
    toman = int(round(int(re.sub(r"[^\d]", "", m.group(1).translate(FA_DIGITS))) / 10))
    tm = re.search(r'data-updated[^>]*>[^<]*?([۰-۹0-9]{1,2}:[۰-۹0-9]{2})', html)
    ts_time = tm.group(1).translate(FA_DIGITS) if tm else datetime.now(TEHRAN_TZ).strftime("%H:%M")
    return {
        "id": "fund_tala",
        "symbol": "TSETMC_TALA",
        "name": "صندوق طلا",
        "unit": "هر واحد",
        "currency": "IRT",
        "price": toman,
        "source": "tsetmc",
        "time": ts_time,
        "stale": False,
    }


def _fetch_milli_bar_1g():
    url = "https://milli.gallery/products/pid-BG0001/%D8%B4%D9%85%D8%B4-%D8%B7%D9%84%D8%A7-%DB%8C%DA%A9-%DA%AF%D8%B1%D9%85%DB%8C-18-%D8%B9%DB%8C%D8%A7%D8%B1"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "text/html"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        html = resp.read().decode("utf-8", errors="ignore")
    raw_price = _extract_ld_offer_price(html)
    toman = int(round(raw_price / 10)) if raw_price > 80_000_000 else int(round(raw_price))
    return {
        "id": "bar_milli",
        "name": "شمش میلی ۱ گرمی",
        "unit": "۱۸ عیار",
        "price": toman,
        "time": datetime.now(TEHRAN_TZ).strftime("%H:%M"),
        "source": "milli.gallery",
        "stale": False,
    }


def _fetch_zarbod_bar_5g():
    url = "https://www.zarniv.ir/shop/product/116/%D8%B4%D9%85%D8%B4-%D8%B7%D9%84%D8%A7-5-%DA%AF%D8%B1%D9%85%DB%8C-%D8%B2%D8%B1%D8%A8%D8%AF-18%D8%B9%DB%8C%D8%A7%D8%B1-750/"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "text/html"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        html = resp.read().decode("utf-8", errors="ignore")
    raw_price = _extract_ld_offer_price(html)
    toman = int(round(raw_price / 10)) if raw_price > 400_000_000 else int(round(raw_price))
    return {
        "id": "bar_zarbod",
        "name": "شمش زربد ۵ گرمی",
        "unit": "۱۸ عیار",
        "price": toman,
        "time": datetime.now(TEHRAN_TZ).strftime("%H:%M"),
        "source": "zarniv.ir",
        "stale": False,
    }


def _attach_bar_daily_change(bars):
    today = datetime.now(TEHRAN_TZ).strftime("%Y-%m-%d")
    hist = _read_json(BARS_HISTORY_FILE, {})
    if not isinstance(hist, dict):
        hist = {}
    prior_dates = sorted(d for d in hist.keys() if d < today)
    if not prior_dates:
        for d, prices in SEED_BAR_HISTORY.items():
            if d < today and d not in hist:
                hist[d] = dict(prices)
        prior_dates = sorted(d for d in hist.keys() if d < today)
    today_entry = dict(hist.get(today) or {})
    for b in bars:
        if b.get("id") and b.get("price"):
            today_entry[b["id"]] = b["price"]
    if today_entry:
        hist[today] = today_entry
    if len(hist) > 90:
        for old_k in sorted(hist.keys())[:-90]:
            hist.pop(old_k, None)
    _write_json(BARS_HISTORY_FILE, hist)

    out = []
    for b in bars:
        item = dict(b)
        prev_price = None
        ref_date = None
        for d in reversed(prior_dates):
            val = (hist.get(d) or {}).get(item.get("id"))
            if val and val > 0:
                prev_price = val
                ref_date = d
                break
        if prev_price and item.get("price"):
            item["change_pct"] = round(((item["price"] - prev_price) / prev_price) * 100.0, 2)
            item["prev_price"] = prev_price
            item["change_ref_date"] = ref_date
        else:
            item["change_pct"] = None
            item["prev_price"] = None
            item["change_ref_date"] = None
        out.append(item)
    return out


def _fetch_hist_symbol(sym):
    d = _fetch_json(HIST_BASE_URL.format(sym), timeout=10)
    rows = d.get("data", []) if isinstance(d, dict) else []
    cleaned = []
    for r in rows[-30:]:
        c = _to_float(r.get("close"))
        if c is None:
            continue
        dj = str(r.get("date_jalali") or "")
        label = dj[5:] if len(dj) >= 10 else dj
        cleaned.append({"d": label, "c": round(c, 2) if sym == "XAU_USD" else round(c)})
    if not cleaned:
        raise ValueError(f"no history for {sym}")

    def pct(series):
        if len(series) < 2 or not series[0]["c"]:
            return 0.0
        return round(((series[-1]["c"] - series[0]["c"]) / series[0]["c"]) * 100.0, 2)

    return {
        "symbol": sym,
        "points": cleaned,
        "chg_7d": pct(cleaned[-7:]),
        "chg_30d": pct(cleaned),
    }


def main():
    prev = _read_json(LATEST_FILE, {})
    prev_usdt = {x["id"]: x for x in (prev.get("usdt") or []) if isinstance(x, dict) and "id" in x}
    prev_gc = prev.get("gold_coins") or []
    prev_gf = prev.get("gold_funds") or []
    prev_fx = prev.get("fx_global") or []
    prev_gb = {x["id"]: x for x in (prev.get("gold_bars") or []) if isinstance(x, dict) and "id" in x}
    prev_tala = next((x for x in prev_gf if x.get("id") == "fund_tala"), None)

    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = {
            "nobitex": ex.submit(_fetch_nobitex),
            "bitpin": ex.submit(_fetch_bitpin),
            "wallex": ex.submit(_fetch_wallex),
            "im": ex.submit(_fetch_iran_market),
            "tala": ex.submit(_fetch_tala_parsian),
            "milli": ex.submit(_fetch_milli_bar_1g),
            "zarbod": ex.submit(_fetch_zarbod_bar_5g),
            "nav": ex.submit(_fetch_fund_navs),
        }

        usdt_map = dict(prev_usdt)
        for k in ("nobitex", "bitpin", "wallex"):
            try:
                usdt_map[k] = futs[k].result()
            except Exception as e:
                print(f"[warn] {k}: {e}")
                if k in usdt_map:
                    usdt_map[k] = dict(usdt_map[k], stale=True)

        try:
            im = futs["im"].result()
            gc, gf_im, fx = im["gold_coins"], im["gold_funds"], im["fx_global"]
        except Exception as e:
            print(f"[warn] im: {e}")
            gc = [dict(x, stale=True) for x in prev_gc]
            gf_im = [dict(x, stale=True) for x in prev_gf if x.get("id") != "fund_tala"]
            fx = [dict(x, stale=True) for x in prev_fx]

        try:
            tala = futs["tala"].result()
        except Exception as e:
            print(f"[warn] tala: {e}")
            tala = dict(prev_tala, stale=True) if prev_tala else None

        gb_map = dict(prev_gb)
        for key, bid in (("milli", "bar_milli"), ("zarbod", "bar_zarbod")):
            try:
                gb_map[bid] = futs[key].result()
            except Exception as e:
                print(f"[warn] {key}: {e}")
                if bid in gb_map:
                    gb_map[bid] = dict(gb_map[bid], stale=True)
        gb = _attach_bar_daily_change([gb_map[i] for i in ("bar_milli", "bar_zarbod") if i in gb_map])

        try:
            nav_map = futs["nav"].result()
        except Exception as e:
            print(f"[warn] nav: {e}")
            nav_map = {}

    funds_out = []
    if tala:
        funds_out.append(dict(tala))
    for f in gf_im:
        if f.get("id") in ("fund_ayar", "fund_kahroba"):
            funds_out.append(dict(f))
    for f in funds_out:
        ni = nav_map.get(f.get("id"))
        if ni:
            if ni.get("change_pct") is not None:
                f["change_pct"] = ni["change_pct"]
                f["change_source"] = "soodino"
            if ni.get("nav"):
                f["nav"] = ni["nav"]
                if ni.get("bubble_pct") is not None:
                    f["bubble_pct"] = ni["bubble_pct"]
                elif f.get("price"):
                    f["bubble_pct"] = round(((f["price"] - ni["nav"]) / ni["nav"]) * 100.0, 2)
                f["nav_source"] = "soodino"
                # Guard against corrupted/stale upstream fund prices (>12% away from real NAV)
                cur_p = f.get("price") or 0
                nav_v = float(ni["nav"])
                bp_v = float(f.get("bubble_pct") or 0.0)
                if nav_v > 0 and (cur_p <= 0 or abs(cur_p - nav_v) / nav_v > 0.12):
                    f["price"] = round(nav_v * (1.0 + bp_v / 100.0))
                    f["price_source"] = "soodino_nav"
                    f["source"] = "soodino"

    usdt_list = [usdt_map[k] for k in ("nobitex", "bitpin", "wallex") if k in usdt_map]
    prices = [x["price"] for x in usdt_list if x.get("price")]
    usdt_avg = round(sum(prices) / len(prices)) if prices else None
    usdt_min = min(prices) if prices else None
    usdt_max = max(prices) if prices else None
    usdt_spread = (usdt_max - usdt_min) if (usdt_min is not None and usdt_max is not None) else 0
    usdt_spread_pct = round((usdt_spread / usdt_min) * 100.0, 2) if (usdt_min and usdt_spread is not None) else 0.0
    best_buy_ex = min(usdt_list, key=lambda x: x["price"])["name"] if usdt_list else None
    best_sell_ex = max(usdt_list, key=lambda x: x["price"])["name"] if usdt_list else None

    usd_item = next((x for x in fx if x.get("id") == "usd"), None)
    usd_price = usd_item["price"] if usd_item else None
    usdt_usd_diff = (usdt_avg - usd_price) if (usdt_avg and usd_price) else None
    usdt_usd_diff_pct = round((usdt_usd_diff / usd_price) * 100.0, 2) if (usdt_usd_diff is not None and usd_price) else None

    xau_item = next((x for x in fx if x.get("id") == "xau"), None)
    xau_usd = float(xau_item["price"]) if (xau_item and xau_item.get("price")) else None
    implied_usd = []
    gold18_implied = None
    if xau_usd and xau_usd > 0:
        gram_24_usd = xau_usd / 31.1034768
        gc_by_id = {x["id"]: x for x in gc if isinstance(x, dict) and "id" in x}

        def add_imp(item_id, name, market_price, pure_grams, note=""):
            nonlocal gold18_implied
            if not market_price or not pure_grams:
                return
            imp = round(market_price / (gram_24_usd * pure_grams))
            diff_pct = round(((imp - usd_price) / usd_price) * 100.0, 2) if usd_price else None
            if item_id == "gold18":
                gold18_implied = imp
            implied_usd.append({"id": item_id, "name": name, "implied_usd": imp, "diff_vs_usd_pct": diff_pct, "note": note})

        if "gold18" in gc_by_id:
            add_imp("gold18", "طلای ۱۸ عیار", gc_by_id["gold18"].get("price"), 0.75, "بر اساس اونس جهانی")
        if "emami" in gc_by_id:
            add_imp("emami", "سکه امامی", gc_by_id["emami"].get("price"), 7.322382, "وزن خالص ۷.۳۲۲ گرم")
        if "half" in gc_by_id:
            add_imp("half", "نیم سکه", gc_by_id["half"].get("price"), 3.661191, "وزن خالص ۳.۶۶۱ گرم")
        if "quarter" in gc_by_id:
            add_imp("quarter", "ربع سکه", gc_by_id["quarter"].get("price"), 1.8305955, "وزن خالص ۱.۸۳۱ گرم")
        if gold18_implied:
            for f in funds_out:
                bp = f.get("bubble_pct")
                if bp is not None:
                    f_imp = round(gold18_implied * (1.0 + float(bp) / 100.0))
                    f_diff = round(((f_imp - usd_price) / usd_price) * 100.0, 2) if usd_price else None
                    implied_usd.append({"id": f.get("id"), "name": f.get("name"), "implied_usd": f_imp, "diff_vs_usd_pct": f_diff, "note": "از روی دلار طلای ۱۸ و حباب NAV"})

    payload = {
        "checked_at": datetime.now(TEHRAN_TZ).strftime("%H:%M"),
        "updated_iso": datetime.now(TEHRAN_TZ).isoformat(),
        "usdt": usdt_list,
        "usdt_avg": usdt_avg,
        "usdt_min": usdt_min,
        "usdt_max": usdt_max,
        "usdt_spread": usdt_spread,
        "usdt_spread_pct": usdt_spread_pct,
        "best_buy_ex": best_buy_ex,
        "best_sell_ex": best_sell_ex,
        "usd_price": usd_price,
        "usdt_usd_diff": usdt_usd_diff,
        "usdt_usd_diff_pct": usdt_usd_diff_pct,
        "implied_usd": implied_usd,
        "gold_coins": gc,
        "gold_funds": funds_out,
        "gold_bars": gb,
        "fx_global": fx,
        "target_alerts": [],
        "snapshots": [],
        "trades": [],
    }
    _write_json(LATEST_FILE, payload)
    print(f"[ok] wrote {LATEST_FILE} at {payload['checked_at']}")

    # History & compare
    compare_items = []
    hist_map = {}
    with ThreadPoolExecutor(max_workers=5) as ex:
        hfuts = {sym: ex.submit(_fetch_hist_symbol, sym) for sym in ALLOWED_HISTORY}
        for sym, fut in hfuts.items():
            try:
                hdata = fut.result()
                _write_json(HIST_DIR / f"{sym}.json", hdata)
                hist_map[sym] = hdata
            except Exception as e:
                print(f"[warn] history {sym}: {e}")
    for sym, label, currency in COMPARE_ITEMS:
        h = hist_map.get(sym)
        if h:
            compare_items.append({
                "symbol": sym,
                "name": label,
                "currency": currency,
                "chg_7d": h.get("chg_7d", 0.0),
                "chg_30d": h.get("chg_30d", 0.0),
            })
    if compare_items:
        _write_json(COMPARE_FILE, {"items": compare_items, "updated_iso": payload["updated_iso"]})
        print(f"[ok] wrote {COMPARE_FILE}")


if __name__ == "__main__":
    main()
