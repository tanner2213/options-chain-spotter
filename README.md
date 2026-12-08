# Options Chain Spotter

Options Chain Spotter watches the options chain on your Webull screen. Every second it highlights the contract that is **moving the fastest**, and above the chain it shows **how many contracts to buy** along with what your **stop loss** and **take profit** are worth in dollars.

It reads your screen with the text recognition built into Windows. It doesn't log into Webull, connect to any account or place any orders. It only looks at what's visible on screen.

---

## Download

1. Go to the **Releases** section on the right side of this GitHub page and open the latest release.
2. Download **OptionsChainSpotter.exe**.
3. Put it in its own folder, for example `Desktop\Options Chain Spotter`. Your settings are saved next to it.
4. Double-click it to run. There's nothing to install.

**"Windows protected your PC" message:** the app isn't code-signed (that costs money), so Windows SmartScreen warns about it the first time. Click **More info → Run anyway**.

**Requirements:** Windows 10 or 11 with an OCR language pack, which English Windows already has. If the app says OCR isn't available, go to **Settings → Time & language → Language & region → English → Language options** and install it.

---

## Quick start

1. Open **OptionsChainSpotter.exe** (or the desktop shortcut).
2. Open your options chain in Webull.
3. Click **1. Select chain area** and drag a box around the chain:
   - Start the box **just below the dark strip** above the chain. The SL/TP line appears in that strip.
   - Include the **header row** (Strike, Bid, Ask...).
   - Include the red **"SPY: 721.14"** ITM line.
4. Click **2. Start**.
5. Move this panel so it **doesn't cover the chain**.

You only need to select the area again if you move or resize Webull.

---

## What you'll see

| On screen | Meaning |
|---|---|
| **Green box** on a row | The best contract right now, with no warnings |
| **Yellow box** on a row | The best contract right now, but it has warnings (see "!" below) |
| **Orange boxes** | The 2nd and 3rd best contracts |
| Text above the chain: **`5 contracts   SL -$198   TP +$330`** | How many contracts to buy (white), what you lose if the stop is hit (red), what you make if the target is hit (green) |
| **`! lagging +4% vs +25% exp`** in yellow | Why the pick has a warning |
| **Grey text** above the chain | Nothing qualifies right now, and why |

The boxes and text don't block your clicks and don't appear in screenshots.

---

## How it picks "best moving"

### Step 1: filter to contracts you'd actually trade
| Filter | Default | Why |
|---|---|---|
| Delta between | 0.15 – 0.60 | ATM and OTM only. About 0.50 is at the money, lower is further out of the money |
| Minimum price | $0.10 | Skips $0.01–$0.05 lottery tickets |
| Minimum volume | 100 | Skips contracts nobody is trading |
| Max spread | 15% | Skips contracts where the bid/ask gap is too wide |

### Step 2: score by speed
Each remaining contract gets a score from 0 to 100, ranked against the others on screen:

| Signal | Weight | What it measures |
|---|---|---|
| **Live % speed** | **100** | How much the contract's price moved in % over the **last 15 seconds**. This is the main signal |
| % per $1 stock move | 25 | How much the contract should gain if the stock moves $1 (delta ÷ price). Higher reacts harder |
| Volume | 10 | More volume is better |
| Tight spread | 10 | A smaller bid/ask gap is better |
| Day % change | 5 | Today's change vs. yesterday's close |

**Speed direction:** set to **up** to rank only contracts that are rising (you're buying), or **either** to rank the biggest move in either direction.

### Step 3: the "!" warnings
The app flags contracts that look likely to drift into your stop instead of reaching your target. Each warning also takes 10 points off the score, so a clean contract beats a flagged one that's only slightly faster.

| Warning | Meaning |
|---|---|
| **lagging +4% vs +25% exp** | The stock moved in your favour, but the contract gained less than half of what its delta says it should have. Example: QQQ goes up $1, the call should be about +25%, but it's only +4% |
| **needs $1.60 move for TP** | The stock would have to move more than $1 for this contract to reach your take profit. Too slow for in-and-out trades |
| **not moving up** | Its price isn't rising right now |
| **low volume** | Fewer than 1,000 contracts traded |
| **IV high** | Implied volatility is more than 1.5× the chain's middle value, so you're overpaying and it reacts less |
| **wide spread** | The bid/ask gap uses a third or more of your stop the moment you buy (a market sell fills at the bid) |

---

## Sizing, stop loss and take profit

You only set three numbers, in the **Today's sizing** section:

| Setting | Example | Meaning |
|---|---|---|
| **Sizing $** | 1500 | Total dollars you put into each trade |
| **Stop loss %** | 15 | You exit if the contract falls this % from your entry |
| **Take profit %** | 25 | You exit if the contract rises this % from your entry |

**The math (market orders):**
- A market buy fills at the **ask**, so entry = ask.
- **Contracts** = Sizing $ ÷ (ask × 100), rounded down.
- **SL $** = what you lose if price falls Stop loss % from entry.
- **TP $** = what you make if price rises Take profit % from entry.

**Example:** ask $2.64, Sizing $1,500
- One contract costs $264, so 1,500 ÷ 264 = **5 contracts** ($1,320)
- SL 15%: $2.64 → $2.24, so **-$200** on 5 contracts
- TP 25%: $2.64 → $3.30, so **+$330** on 5 contracts

If one contract costs more than your Sizing $, it shows 0 contracts and drops to the bottom of the ranking.

On the first launch each day, the app asks you to confirm that day's sizing. Click **Apply settings** after changing anything. Settings are saved automatically in `settings.json` next to the app.

---

## The panel

- **Today's sizing:** Sizing $, Stop loss %, Take profit %
- **"Best moving" = weights & filters:** the scoring weights and filters from the tables above, and **Side** (both / calls / puts). Calls or Puts are also detected automatically from the Webull chain.
- **"!" warnings:** the thresholds for each warning, and **OCR zoom** (how much the screen is enlarged before reading; raise to 2.5–3 if numbers get misread)
- **Top contracts:** the top 5 with quantity, entry, stop, target, risk $, reward $, score, live move, % per $1 move, warnings and sizing math
- **Status line:** how many contracts were read, the stock price, and any columns you should add in Webull

---

## Webull columns to show

In Webull, open **Customize Columns** and turn on:

**Strike, Bid, Ask, Last, Volume, Open Int, % Change, Delta, Impl Vol**

If one is missing, the status line says "add columns for better picks: …".

---

## Tips & limits

- **Keep the chain visible.** The app can only read what's on screen, so nothing can cover it, including this panel.
- **Give it 15 seconds** after pressing Start. Live speed needs a little history first.
- **After hours, nothing moves.** Expect grey "none pass your filters" text, or yellow boxes with "not moving up". On a 0DTE expiry after the close, every delta is about 0 or 1, so nothing passes the ATM/OTM filter.
- **Misread numbers:** rows whose prices don't add up (ask below bid, last far outside bid/ask) are skipped for that second. Raising OCR zoom helps.
- **Multiple monitors** are supported.
- **Turning it off:** click **Stop**, or close the panel window.

---

## Important

This is a calculator that applies **your** rules to the numbers on **your** screen. It doesn't predict the market and it isn't financial advice. Fills, slippage and fast markets can make real results differ from the SL/TP numbers shown. Always confirm the contract and price in Webull before you buy.

---

## Files

| File | What it is |
|---|---|
| `OptionsChainSpotter.exe` | The app. Double-click to run; no install needed |
| `settings.json` | Your saved settings and chain area (created automatically) |
| `README.md` | This guide |
| `app.py`, `chain_parser.py`, `scoring.py`, `ocr_engine.py` | The source code the .exe was built from |
| `demo_chain.py`, `run.bat` | For developers: `run.bat demo` runs the source version with a fake moving chain for practice (needs Python) |
| `build.bat`, `requirements.txt` | For developers: rebuilds `OptionsChainSpotter.exe` from the source (needs Python 3.10+) |
| `app_icon.ico` | The app icon |
