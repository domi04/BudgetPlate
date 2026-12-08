# CIS 3400 – Advanced Programming

## Project 2: Python Application Development

**Student Name:** Dominic Rueck  
**Project Title:** BudgetPlate – Budget Meal-Prep Optimizer  
**Course:** CIS 3400 – Advanced Programming  
**Final Presentation:** December 8, 2026  

**GitHub Repository:** https://github.com/domi04/BudgetPlate  

BudgetPlate is a **locally hosted** Flask web application (not deployed to a public URL). Run it on your machine with API keys in `.env` as described in [Section 6](#6-installation-and-running-the-application). Screenshots in [Section 10](#10-application-screenshots) demonstrate the interface and results.

---

## Final submission summary (Deliverable 3)

| Item | Status |
|------|--------|
| Working application (USDA + Kroger + optimizer + SQLite) | Complete |
| HTML/CSS/JavaScript UI with plan builder | Complete |
| Opt-in staple allowlist and parallel API merge | Complete |
| Per-food weekly caps for plan variety | Complete |
| Saved plans (save, list, load, delete) | Complete |
| README (install, architecture, testing, AI disclosure) | Complete in this file |
| Stretch goals (runtime LLM parser, pantry, ChromaDB) | **Not implemented** (out of scope for final submission) |

---

## 1. Project Overview

**Application Name:** BudgetPlate  

**Project Option:** API-integrated web application with a SQLite database. **Generative AI was used during development** (see [Section 8](#8-ai-assisted-development-disclosure)); the shipped app does **not** call an LLM at runtime.

### Problem Statement

Students and young athletes often need to hit calorie and protein targets on a tight grocery budget, but it is hard to know which foods meet those targets for the least money. Calorie trackers mostly record what someone has already eaten, and recipe sites rarely account for real grocery prices. BudgetPlate works backwards: the user sets weekly nutrition and budget goals, selects which staples to consider, and the app builds a low-cost grocery list using USDA nutrition data and Kroger/Harris Teeter prices near a ZIP code.

### Intended Users

College students, student-athletes, and anyone meal-prepping on a limited budget. They enter goals, choose staples and exclusions, and receive a grocery list with quantities, macro totals, total cost, and store name.

### Key Features

- **Two live APIs** (USDA FoodData Central + Kroger) merged into a single catalog with cost per 100 g.
- **Cost-minimizing optimization** (SciPy `linprog`) under calorie, protein, and budget constraints—not just displaying API data.
- **Infeasible-target handling** with a minimum weekly budget estimate when targets cannot be met.
- **Opt-in staple allowlist** so users control which foods are priced and optimized (faster builds with fewer selections).
- **SQLite** for API response cache and **saved meal plans**.
- **Per-food weekly gram cap** so plans are less likely to be a single bulk item.

*BudgetPlate is an educational planning tool and does not provide medical or dietary advice.*

---

## 2. Application Features

- **Goal input:** Weekly calories, protein (g), budget (USD), ZIP code, and comma-separated dietary exclusions.
- **Foods to include:** Searchable checklist of ~90 curated staples (only checked items are merged and optimized).
- **Live data:** Nearest Kroger-family store for the ZIP; USDA nutrients and Kroger prices per staple; results cached in SQLite.
- **Optimized plan:** Itemized list with grams, cost, calories, and protein; store line; totals cards.
- **Saved plans:** Name and save a feasible plan; load goals + results later; delete from the sidebar list.

**Typical flow:** Select staples → enter goals → **Build my plan** → review list → optionally **Save plan**.

### API Routes (summary)

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/` | Main UI |
| `GET` | `/api/health` | Health check |
| `GET` | `/api/staples` | Staple names/metadata (no external APIs) |
| `GET` | `/api/catalog` | Merged catalog for a ZIP (optional `allowed_foods`, `exclusions`) |
| `POST` | `/api/plan` | Build optimized plan (JSON body → `PlanConstraints`) |
| `GET` | `/api/saved-plans` | List saved plans |
| `POST` | `/api/saved-plans` | Save feasible plan + constraints |
| `GET` | `/api/saved-plans/<id>` | Load one saved plan |
| `DELETE` | `/api/saved-plans/<id>` | Delete saved plan |

---

## 3. Technologies Used

| Technology | Purpose |
|---|---|
| Python 3 | Application language |
| Flask | Web server and JSON API |
| HTML / CSS / JavaScript | Browser UI |
| requests | USDA and Kroger HTTP clients |
| python-dotenv | Load settings from `.env` |
| pandas | Read `staples.csv` |
| NumPy / SciPy (`linprog`, HiGHS) | Linear program for lowest-cost plan |
| SQLite (`sqlite3`) | API cache (`api_cache`) and saved plans (`saved_plans`) |

**External services:** [USDA FoodData Central API](https://fdc.nal.usda.gov/api-guide.html), [Kroger Public API](https://developer.kroger.com/) (includes Harris Teeter locations).

---

## 4. Application Architecture

```mermaid
flowchart TD
    U[User browser] <--> UI[static/index.html + app.js + main.css]
    UI <--> APP[Flask app.py]
    APP --> C[PlanConstraints constraints.py]
    APP --> FC[FoodCatalog catalog.py + units.py]
    FC --> UC[usda_client.py / kroger_client.py]
    UDA[(USDA API)] <--> UC
    KAPI[(Kroger API)] <--> UC
    UC --> DB[(SQLite database.py)]
    C --> O[MealPlanOptimizer optimizer.py]
    FC --> O
    O --> APP
    APP --> SP[(saved_plans table)]
```

### Pipeline (how components work together)

1. The browser loads staple names from `GET /api/staples` and renders the allowlist.
2. On **Build my plan**, JavaScript sends JSON to `POST /api/plan` (goals + `allowed_foods` + exclusions).
3. `PlanConstraints` validates input (positive budget/calories, at least one food, etc.).
4. `FoodCatalog` loads `data/staples.csv`, resolves the store for the ZIP, and merges USDA/Kroger data for **selected** staples only. Workers fetch staples in parallel (`CATALOG_MERGE_MAX_WORKERS`); responses are cached in SQLite.
5. `MealPlanOptimizer` minimizes total cost subject to minimum calories and protein, maximum budget, and per-food gram caps (`MAX_GRAMS_PER_FOOD_PER_WEEK`).
6. JSON results render in the plan panel; feasible plans can be saved via `POST /api/saved-plans` and reloaded later without re-calling the APIs.

---

## 5. Project Structure

```text
BudgetPlate/
├── app.py                 # Flask routes
├── config.py              # Environment settings
├── logging_config.py      # App logging
├── constraints.py         # PlanConstraints validation
├── catalog.py             # Staple merge + parallel API fetch
├── optimizer.py           # SciPy meal-plan optimizer
├── usda_client.py         # USDA client + cache
├── kroger_client.py       # Kroger OAuth, locations, products
├── units.py               # Package sizes → grams, cost per 100 g
├── database.py            # SQLite cache + saved plans
├── static/                # index.html, css/, js/
├── data/staples.csv       # Curated staples (~90 rows)
├── scripts/build_staples.py
├── docs/                  # Screenshots + Powerpoint presentation
├── nl_parser.py           # Unused stub (stretch; not in final app)
├── vector_search.py       # Unused stub (stretch; not in final app)
├── .env.example
├── requirements.txt
└── README.md
```

---

## 6. Installation and Running the Application

### Prerequisites

- Python 3.10+ recommended  
- USDA FoodData Central API key ([free signup](https://fdc.nal.usda.gov/api-key-signup))  
- Kroger developer application (client ID + secret)  

### Setup

```bash
git clone https://github.com/domi04/BudgetPlate.git
cd BudgetPlate
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` and set:

- `USDA_API_KEY`
- `KROGER_CLIENT_ID`
- `KROGER_CLIENT_SECRET`

Optional tuning (see `.env.example`):

- `MAX_GRAMS_PER_FOOD_PER_WEEK` — variety cap per staple (default `700`)
- `CATALOG_MERGE_MAX_WORKERS` — parallel merge threads (default `8`)

### Run

```bash
flask --app app run
# or: python app.py
```

Open **http://127.0.0.1:5000**

**First plan build** for a ZIP may take tens of seconds while USDA/Kroger data is fetched; repeat builds use SQLite cache and are much faster. Using fewer checked staples also reduces wait time.

---

## 7. Testing and Validation

Manual and API-level tests performed during development. Edge cases below satisfy the requirement to document at least one error or failure path.

| Test | Expected Result | Actual Result |
|------|-----------------|---------------|
| Normal feasible goal | Plan within budget; protein/calorie totals meet or exceed targets; store name shown | **Pass** — e.g. weekly 15,400 cal, 400 g protein, $50, ZIP `28677`, multiple staples selected; table + totals render (see screenshots) |
| No staples selected | Error before optimization | **Pass** — UI: “Select at least one food…”; API `400`: `Select at least one food to include in your plan.` |
| Negative weekly budget | Validation error | **Pass** — API `400`: `Weekly budget must be greater than zero.` |
| Protein (g) > calories | Validation error | **Pass** — API `400`: `Protein (grams) cannot exceed total calories.` |
| Budget too low for targets | Infeasible message + minimum budget hint | **Pass** — optimizer returns `feasible: false` and `min_budget_message` such as “This target needs at least $X per week…” (rebuild with very low budget to reproduce; screenshot recommended in §10) |
| Kroger/USDA unavailable | Stale SQLite cache or skipped items with merge notes | **Pass** — clients use `cache_get_stale` on HTTP errors; catalog marks missing items unavailable |
| Save / load / delete plan | Persisted in SQLite; load restores form + table | **Pass** — feasible plan saves via UI; **Load** restores constraints and list; **Delete** removes entry |
| Dietary exclusions | Excluded staples not in optimization | **Pass** — e.g. exclusion `dairy` skips dairy-tagged rows in merge report |

**Optional API checks (with Flask running or test client):**

```bash
curl -s http://127.0.0.1:5000/api/health
curl -s "http://127.0.0.1:5000/api/staples" | head
```

---

## 8. AI-Assisted Development Disclosure

**AI tools used:** VSCode (AI-assisted IDE), Claude, and GitHub Copilot (in VSCode).

### How AI was used

- Drafting and refactoring Python modules (Flask routes, API clients, catalog merge, optimizer, SQLite helpers).
- Front-end layout and JavaScript for forms, allowlist, and saved plans.
- Debugging Kroger OAuth, linear-program infeasibility, and package-size parsing.
- README structure, wording, and test-case suggestions.

**Not AI-driven at runtime:** The submitted application does **not** send user goals to an LLM. Goal input is form-based and validated by `PlanConstraints`. Files `nl_parser.py` and `vector_search.py` remain unused stubs from an earlier stretch plan.

### Student contributions

I defined the project problem, feature set, and architecture; curated `staples.csv` and merge rules; reviewed, ran, and modified all generated code; configured API credentials and local testing; implemented saved plans and performance-related catalog changes; and prepared this documentation and demonstration.

**Statement:** I reviewed, tested, and can explain the application, including code written with AI assistance. I can walk through the pipeline, demonstrate the app live, and discuss at least one non-trivial Python module (for example `optimizer.py` or `kroger_client.py`).

---

## 9. Technical Challenges and Lessons Learned

**Integrating Kroger OAuth and caching.** Tokens expire; the client caches `kroger:token`, refreshes before expiry, and retries once on `401`. Lesson: treat third-party auth as state you must persist and refresh, not a one-time setup step.

**Joining USDA nutrition to Kroger prices.** There is no shared product ID; Kroger sizes are text. A curated `staples.csv` plus `units.py` (grams per package, cost per 100 g) bridges the gap. Lesson: real-world APIs rarely align cleanly—explicit mapping data is part of the design.

**Infeasible linear programs.** Tight budget with high protein can have no solution. The optimizer re-solves without the budget cap to estimate a minimum feasible weekly cost and returns a clear message instead of failing silently.

**Unrealistic “one food” optima.** Pure cost minimization favored a single cheap staple. A configurable per-food weekly gram cap and the user allowlist improved realism and speed.

**Plan build latency.** Many staples mean many HTTP calls. Parallel merge workers, SQLite caching, and pricing only selected staples made cold and warm paths acceptable for a local demo.

**Scope control.** Stretch features (runtime LLM, vector search, pantry) were deferred so core integration, optimization, and saved plans could be finished and documented for the final deliverable.

---

## 10. Application Screenshots

**Main interface (goals + staple allowlist):**

![BudgetPlate goals and staple allowlist](docs/1.png)

**Generated weekly plan:**

![BudgetPlate generated plan with totals and item table](docs/2.png)

**Saved plans:**

![BudgetPlate saved plans list and save workflow](docs/3.png)

**Infeasible target or validation error (edge case):**

![BudgetPlate infeasible plan or error message](docs/4.png)

---

## 11. Project Links

| Resource | URL |
|----------|-----|
| **GitHub repository** | https://github.com/domi04/BudgetPlate |
| **Live public deployment** | Not used — run locally per Section 6 |
| **Presentation** | In-class December 8, 2026 (course template) |

---

## 12. Future Improvements (out of scope for this course submission)

- Stronger variety rules (category minimums, minimum number of distinct foods).
- Optional cache warm-up when ZIP or staple selection changes.
- Additional retailers or price comparison across chains.
- Recipe ideas from the optimized list.
- Stretch ideas from the original proposal: free-text goals via LLM, pantry inventory, semantic food search (ChromaDB).

---

*CIS 3400 Project 2 — Dominic Rueck — December 2026*