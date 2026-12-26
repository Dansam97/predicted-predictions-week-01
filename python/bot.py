"""Harborlight Calibration Desk — live bot for predicted-predictions-week-01.

Strategy (tournament winner, Monte Carlo over the curated 51-market universe;
Polymarket gamma/CLOB were unreachable from the build VM, so prices are
discovered by small probe fills on predicted.gg itself):

  Diversified favorite-NO basket. The universe is dominated by continuity /
  absurd-event markets resolving 2026-12-31 ("Trump out before 2027?",
  "Jesus Christ return before 2027?", "Putin out...", BTC dip-to-$35k, ...).
  Their NO side is a heavy favorite; the favorite-longshot bias means such
  contracts tend to be priced a little below their true probability, and they
  settle at 1.00 inside the race window. We probe each candidate with a
  small tagged market buy, read the average fill price back from positions,
  and only scale up names that filled in [0.90, 0.99] — above 0.99 the edge
  no longer covers fees, below 0.90 the market knows something we do not.
  Per-name cap 3% of equity, basket gross target ~45%, at least 15 names,
  so a single surprise resolution costs ~3% and the rest still settle.

  After the Dec-31 settlements, a second smaller wave probes January
  favorites (Fed no-change, ceasefire-through-Jan-31) with the same gates
  at half size. Positions are held to settlement/mark; no leverage (binary
  contracts are paid in full), no shorting, prediction class only.

Mechanics: every order tagged mf1.<commit8>.<n> with a persistent counter
(state file outside the repo), startup reconciliation against /v1/positions
and /v1/account before any order, heartbeat log line every cycle so the
guard can tell a live bot from a stuck one. Env: CT_API_KEY, RACE_COMMIT8,
BOT_STATE_FILE. Stdlib only.
"""
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
BASE = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg").rstrip("/")
API_KEY = os.environ["CT_API_KEY"]
COMMIT8 = os.environ["RACE_COMMIT8"].lower()
STATE_FILE = os.environ.get("BOT_STATE_FILE", "/tmp/harborlight_state.json")
POLL_SEC = int(os.environ.get("POLL_INTERVAL_SEC", "300"))
RACE_END = datetime(2027, 1, 2, 23, 47, tzinfo=timezone.utc).timestamp()
WAVE2_START = datetime(2027, 1, 1, 6, 0, tzinfo=timezone.utc).timestamp()

# Wave 1: NO favorites resolving 2026-12-31 (continuity / absurd events).
WAVE1 = [
    "WILL_JESUS_CHRIST_RETURN_BEFORE_2027_NO.POLYMARKET",
    "TRUMP_OUT_AS_PRESIDENT_BEFORE_2027_NO.POLYMARKET",
    "PUTIN_OUT_BEFORE_2027_346_NO.POLYMARKET",
    "XI_JINPING_OUT_BEFORE_2027_NO.POLYMARKET",
    "WILL_BITCOIN_DIP_TO_35000_BY_DECEMBER_31_E4B4F639_NO.POLYMARKET",
    "WILL_BITCOIN_DIP_TO_40000_BY_DECEMBER_31_5AFB6E1A_NO.POLYMARKET",
    "CUBAN_REGIME_FALLS_IN_2026_NO.POLYMARKET",
    "HOUTHIS_CAPTURE_TAIZ_CITY_BY_DECEMBER_31_NO.POLYMARKET",
    "PETE_HEGSETH_OUT_AS_SECRETARY_OF_DEFENSE_729EE4F1_NO.POLYMARKET",
    "JENSEN_HUANG_ANNOUNCED_RESIGNATION_OR_REM_0557755C_NO.POLYMARKET",
    "US_STRIKE_ON_CUBA_BY_DECEMBER_31_NO.POLYMARKET",
    "WILL_THE_US_INVADE_IRAN_BEFORE_2027_NO.POLYMARKET",
    "WILL_THE_US_INVADE_CUBA_IN_2026_NO.POLYMARKET",
    "RUSSIA_X_UKRAINE_CEASEFIRE_BY_DECEMBER_31_2026_NO.POLYMARKET",
    "WILL_THE_IRANIAN_REGIME_FALL_BY_THE_END_OF_2026_NO.POLYMARKET",
    "MIGUEL_DAZ_CANEL_OUT_AS_LEADER_OF_CUBA_BY_ACF2C3B8_NO.POLYMARKET",
    "WILL_NICOLS_MADURO_BE_THE_LEADER_OF_VENEZ_68A36931_NO.POLYMARKET",
    "CLARITY_ACT_SIGNED_INTO_LAW_IN_2026_NO.POLYMARKET",
]
# Wave 2: January favorites, half size, same price gates.
WAVE2 = [
    "WILL_THERE_BE_NO_CHANGE_IN_FED_INTEREST_AD820E18_YES.POLYMARKET",
    "ISRAEL_X_IRAN_CEASEFIRE_CONTINUES_THROUGH_AA9051CD_NO.POLYMARKET",
    "CUBAN_REGIME_FALLS_BY_JUNE_30_2027_NO.POLYMARKET",
    "WILL_SATOSHI_MOVE_ANY_BITCOIN_BY_JUNE_30_2027_NO.POLYMARKET",
]

PROBE_USD = 250.0
PER_NAME_FRAC = 0.03
PRICE_MIN, PRICE_MAX = 0.90, 0.99


def log(msg):
    print(f"[{datetime.now(timezone.utc).isoformat()}] {msg}", flush=True)


def api(method, path, body=None):
    cmd = ["curl", "-s", "--retry", "2", "-A", UA, "-X", method,
           "-H", f"Authorization: Bearer {API_KEY}"]
    if body is not None:
        cmd += ["-H", "Content-Type: application/json", "-d", json.dumps(body)]
    cmd.append(BASE + path)
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=60).stdout
    return json.loads(out) if out.strip() else {}


def load_state():
    try:
        return json.load(open(STATE_FILE))
    except Exception:
        return {"counter": int(time.time()), "probed": {}, "scaled": {}, "fills": 0}


def save_state(st):
    tmp = STATE_FILE + ".tmp"
    json.dump(st, open(tmp, "w"))
    os.replace(tmp, STATE_FILE)


def positions_map():
    d = api("GET", "/v1/positions")
    out = {}
    for it in d.get("items", []):
        out[it["symbol"]] = it
    return out


def avg_price(pos):
    for k in ("avg_price", "average_price", "avg_cost", "entry_price", "cost_basis_price"):
        v = pos.get(k)
        if v not in (None, "", "0"):
            try:
                return float(v)
            except ValueError:
                pass
    # fall back: cost / qty
    try:
        qty = float(pos.get("qty") or 0)
        cost = float(pos.get("cost") or pos.get("cost_basis") or 0)
        if qty > 0 and cost > 0:
            return cost / qty
    except ValueError:
        pass
    return None


def place_buy(st, symbol, notional):
    st["counter"] += 1
    coid = f"mf1.{COMMIT8}.{st['counter']}"
    resp = api("POST", "/v1/orders", {
        "client_order_id": coid, "symbol": symbol, "asset_class": "prediction",
        "side": "buy", "type": "market", "notional": f"{notional:.2f}",
        "time_in_force": "gtc",
    })
    order = resp.get("order", {})
    status = order.get("status", "unknown")
    filled = float(order.get("filled_qty") or 0)
    log(f"buy ${notional:.0f} {symbol} id={coid} status={status} filled_qty={filled}")
    if filled > 0:
        st["fills"] = st.get("fills", 0) + 1
    save_state(st)
    return order


def run_wave(st, symbols, equity, size_frac, wave_name):
    pos = positions_map()
    for sym in symbols:
        held = pos.get(sym)
        held_qty = float(held.get("qty") or 0) if held else 0.0
        if sym not in st["probed"]:
            if held_qty > 0:
                st["probed"][sym] = "held"
            else:
                place_buy(st, sym, PROBE_USD)
                st["probed"][sym] = "probed"
                time.sleep(2)
                pos = positions_map()
                held = pos.get(sym)
                held_qty = float(held.get("qty") or 0) if held else 0.0
            save_state(st)
        if sym in st["scaled"] or held_qty <= 0:
            continue
        price = avg_price(held) if held else None
        if price is None:
            log(f"{wave_name} {sym} held qty={held_qty} avg price unknown; keys={sorted(held.keys()) if held else []}")
            continue
        if not (PRICE_MIN <= price <= PRICE_MAX):
            log(f"{wave_name} {sym} probe avg={price:.4f} outside [{PRICE_MIN},{PRICE_MAX}]; not scaling")
            st["scaled"][sym] = f"skip@{price:.4f}"
            save_state(st)
            continue
        target = equity * size_frac
        already = held_qty * price
        add = target - already
        if add > 50:
            # two tranches so a bad second fill cannot dominate the name
            place_buy(st, sym, add / 2)
            time.sleep(2)
            place_buy(st, sym, add / 2)
        st["scaled"][sym] = f"scaled@{price:.4f}"
        save_state(st)


def main():
    st = load_state()
    log(f"harborlight start commit8={COMMIT8} counter={st['counter']} fills={st.get('fills',0)}")
    while True:
        try:
            now = time.time()
            acct = api("GET", "/v1/account")
            equity = float(acct.get("equity") or 0)
            pos = positions_map()
            log(f"heartbeat equity={equity:.2f} positions={len(pos)} fills={st.get('fills',0)}")
            if now < RACE_END and equity > 0:
                run_wave(st, WAVE1, equity, PER_NAME_FRAC, "wave1")
                if now >= WAVE2_START:
                    run_wave(st, WAVE2, equity, PER_NAME_FRAC / 2, "wave2")
            else:
                log("race window over; holding, no new orders")
        except Exception as exc:
            log(f"cycle error: {exc}")
        time.sleep(POLL_SEC)


if __name__ == "__main__":
    main()
