# CIS 3400 – Advanced Programming

## Project 2: Python Application Development

**Student Name:** Dominic Rueck
**Project Title:** BudgetPlate – Budget Meal-Prep Optimizer
**Course:** CIS 3400 – Advanced Programming
**Final Presentation:** December 8, 2026

---

## Deliverable 2 Submission (November 23, 2026, I will take this section out once the final deliverable is submitted)

This submission includes a **working local prototype**, an **initialized README** (this file), evidence of **core interaction and API integration**, and the **status summary** below.

### GitHub repository

**https://github.com/domi04/BudgetPlate**

### Run the prototype (demonstration)

From the repository root, with a local `.env` configured from `.env.example` (USDA and Kroger API keys):

```bash
pip install -r requirements.txt
flask --app app run
```

Open **http://127.0.0.1:5000**, enter nutrition goals, weekly budget, ZIP code, and optional dietary exclusions, then click **Build my plan**. The browser calls `POST /api/plan`; Flask loads merged USDA nutrition and Kroger prices via `FoodCatalog`, runs `MealPlanOptimizer`, and displays the store, totals, and itemized grocery list (or an infeasibility message with minimum-budget guidance when targets cannot be met).

`GET /api/health` and `GET /api/catalog?zip=...` are available for health checks and inspecting merged catalog data.

### Status summary

| Area | Status |
|------|--------|
| **Completed** | Flask backend and static HTML/CSS/JS UI; `PlanConstraints` validation; USDA FoodData Central client with SQLite cache; Kroger OAuth, store lookup, and product search with cache; staple catalog merge and unit/cost normalization; SciPy linear program optimizer with infeasible-target handling; curated `data/staples.csv` (~90 staples). |
| **Working now** | End-to-end **Build my plan** flow: user goal → live or cached API data → optimized weekly list with cost, calories, protein, and Harris Teeter (Kroger) store name for the given ZIP (see screenshots below). |
| **Remaining (core)** | Saved plans API and UI (SQLite table exists, not wired); fuller manual test results (Section 7); meal variety, opt-in foods, and faster plan generation (details below); README final polish and deployment video if required for the final deliverable. |
| **Remaining (stretch)** | LLM free-text goal parsing (`nl_parser.py`), pantry, and ChromaDB semantic search (`vector_search.py`) — stubs only, not integrated. |

**Remaining work (core fixes)**

- **Meal variety:** The cost-minimizing optimizer often returns a plan dominated by a single cheap food (for example, several kilograms of pasta only), because that is the cheapest way to hit macros. Add stronger variety constraints (per-item caps, category limits, minimum number of distinct foods, and/or penalty terms) so weekly lists look like realistic grocery baskets.
- **Opt-in food allowlist:** Let the user choose which staples from the catalog may be included in the optimization (checkbox or multi-select on known foods), instead of always searching the full `staples.csv` set—useful for preferences, allergies beyond simple exclusion tags, and narrowing the catalog.
- **Plan generation speed:** Merging the catalog currently issues many USDA/Kroger lookups per request. Improve perceived and actual latency via better SQLite cache use, batching or parallel fetches where appropriate, limiting live API calls on repeat ZIPs, and optionally pre-warming cache for common staples.

---

## 1. Project Overview

**Application Name:** BudgetPlate

**Project Option:** API-Integrated Web Application (with a database and an AI component)

### Problem Statement

Students and young athletes often need to hit calorie and protein targets on a tight grocery budget, but it is hard to know which foods meet those targets for the least money. Calorie trackers mostly record what someone has already eaten, and recipe sites rarely account for real grocery prices. BudgetPlate works backwards: the user describes a goal (for example, "2,200 calories, 150 g protein, $50 a week, no dairy") and the app builds the cheapest weekly grocery list that meets it, using real nutrition data and real store prices.

### Intended Users

College students, student-athletes, and anyone meal-prepping on a limited budget. They enter a goal, choose a nearby store, and receive a grocery list with quantities, macro totals, and total cost.

### Unique Features

- Combines two external APIs (nutrition and prices) into a decision using a cost-minimizing optimization, rather than just displaying API data.
- Uses an LLM (**stretch goal**) to turn a free-text goal into validated, structured constraints.
- Reports when targets are impossible within the budget and shows the minimum budget that would work.
- Stores saved plans, a pantry, and cached API data in SQLite (**vector-database semantic search is a stretch goal**).

*BudgetPlate is an educational planning tool and does not provide medical or dietary advice.*

## 2. Application Features

- **Feature 1 – Goal input (core):** Enter calorie, protein, and weekly budget targets plus dietary exclusions through a form. **Free text via LLM (stretch).**
- **Feature 2 – Live data:** Look up nearby stores and pull nutrition (USDA FoodData Central) and prices (Kroger Public API, which includes Harris Teeter) for a curated list of staple foods.
- **Feature 3 – Optimized plan:** Generate the lowest-cost weekly grocery list that meets the targets, with calorie, macro, and cost totals.
- **Feature 4 – Saved plans (core) and pantry (stretch):** Save and reload plans; treat pantry items as free (stretch).
- **Feature 5 (planned core) – Varied plans and food choice:** Enforce more than one food in typical plans; UI to opt in to which catalog foods the optimizer may use (**in progress**).
- **Feature 6 (stretch) – Semantic search:** Search foods with queries such as "cheap high-protein breakfast".

Users type or select a goal, press **Build my plan**, and receive a grocery list with totals. If the targets cannot be met, they see a clear message and the minimum feasible budget.

### Development Phases

**Core:** Flask backend, HTML/CSS/JS interface, USDA and Kroger API integration, FoodCatalog, SciPy optimizer with infeasible-target handling, and SQLite (API cache and saved plans).

**Stretch (only after the core works):** LLM free-text goal parsing, pantry list, and ChromaDB semantic food search.

## 3. Technologies Used

| Technology | Purpose |
|---|---|
| Python | Main programming language |
| Flask | Web server and API routes |
| HTML / CSS / JavaScript | Browser UI (forms, plan display, client-side interaction) |
| requests | Calls to the USDA and Kroger REST APIs |
| python-dotenv | Load API keys from a local `.env` file |
| pandas / NumPy | Clean and merge nutrition and price data |
| SciPy (`linprog` / `milp`) | Cost-minimizing optimization under nutrition constraints |
| SQLite (`sqlite3`) | Cache API responses; store plans and pantry |
| ChromaDB **(stretch)** | Vector database for semantic food search |
| anthropic (Claude API) **(stretch)** | Convert free-text goals into structured JSON constraints |

## 4. Application Architecture

```mermaid
flowchart TD
    U[User: browser] <--> UI[Flask + static/index.html<br/>HTML/CSS/JS]
    UI <--> APP[Flask app<br/>app.py]
    APP --> P[Goal parser<br/>nl_parser.py]
    P <--> LLM[(LLM API<br/>external)]
    P --> C[PlanConstraints<br/>constraints.py]
    UDA[(USDA API<br/>external)] <--> UC[API clients<br/>usda_client.py / kroger_client.py]
    KAPI[(Kroger API<br/>external)] <--> UC
    UC --> FC[FoodCatalog<br/>catalog.py / units.py]
    FC --> O[MealPlanOptimizer<br/>optimizer.py]
    C --> O
    O <--> DB[(SQLite<br/>database.py)]
    O --> R[Plan results<br/>list, macros, cost]
    R --> APP
    APP <--> V[(ChromaDB<br/>vector_search.py)]
    classDef stretch stroke-dasharray: 5 5
    class P,LLM,V stretch
```

*Dashed components are stretch goals.*

### How the Application Works

1. The user enters a goal through a form (core) or, in the stretch build, as free text.
2. The browser sends the goal to Flask via JSON API calls; JavaScript updates the page without a full reload where useful.
3. Form input goes straight to `PlanConstraints` for validation. The LLM parser (`LLMConstraintParser`) is an optional stretch step that converts free text to JSON before validation.
4. `FoodCatalog` merges nutrition data (USDA) and prices (Kroger) fetched by the API clients, using cached values from SQLite when available.
5. `MealPlanOptimizer` finds the lowest-cost list that meets the constraints, or reports that none exists.
6. Flask serves `static/index.html` and JSON API responses; results are shown in the browser, and plans can be saved to SQLite.

## 5. Project Structure

```text
budgetplate/
├── app.py                # Flask application factory / routes
├── config.py             # Loads environment variables and settings
├── static/
│   ├── index.html        # Main UI (served by Flask static or root route)
│   ├── css/
│   │   └── main.css
│   └── js/
│       └── app.js
├── constraints.py        # PlanConstraints: input model and validation
├── nl_parser.py          # (stretch) LLMConstraintParser: free text -> JSON constraints
├── usda_client.py        # USDAClient: nutrition lookups
├── kroger_client.py      # KrogerClient: OAuth, stores, prices
├── units.py              # Package-size parsing and cost per 100 g
├── catalog.py            # FoodCatalog / FoodItem: merged food data
├── optimizer.py          # MealPlanOptimizer (SciPy)
├── database.py           # SQLite access: cache, plans, pantry
├── vector_search.py      # (stretch) FoodSearchIndex (ChromaDB)
├── data/
│   └── staples.csv       # Curated staple foods: name, USDA ID, Kroger search term, tags
├── docs/
│   ├── 1.png             # Screenshot: goal input form
│   ├── 2.png             # Screenshot: generated plan
│   └── IMPLEMENTATION_PLAN.md
├── .env.example          # Placeholder variable names only (no real keys)
├── .gitignore            # Excludes .env and local database files
├── requirements.txt
└── README.md
```

## 6. Installation and Running the Application

```bash
git clone https://github.com/domi04/BudgetPlate.git
cd BudgetPlate
pip install -r requirements.txt
cp .env.example .env      # then add your own API keys
export FLASK_APP=app.py   # or: flask --app app run
flask run                 # default http://127.0.0.1:5000
```

Required keys (stored only in your local `.env`, **never committed**): a USDA FoodData Central API key and Kroger developer client ID and secret. An LLM API key is needed only for the stretch free-text goal parser.

## 7. Testing and Validation

*Formal pass/fail table to be completed for the final deliverable. As of Deliverable 2, the prototype has been exercised manually through the browser: valid goals produce a plan table and store line; invalid JSON and constraint errors return API error messages; infeasible cases are handled in the optimizer response (see `optimizer.py`).*

| Test | Expected Result | Actual Result |
|---|---|---|
| Normal goal input | A plan within budget that meets the targets | Works in prototype (e.g. 2,200 cal, 150 g protein, $50, ZIP 28677 — see screenshot) |
| Invalid or missing input (negative budget, empty goal) | Helpful error message | Partially verified via API validation; UI error display — continue testing |
| Impossible targets (for example, very high protein on a very low budget) | Clear message with the minimum feasible budget | Implemented in optimizer; document results at final deliverable |
| API failure or missing price | Fallback to cached data or a clear message | Stale-cache fallback implemented; document edge cases at final deliverable |
| Malformed LLM output **(stretch)** | Rejected by validation; user asked to rephrase | Not applicable (stretch not implemented) |

## 8. AI-Assisted Development Disclosure

**AI Tools Used:** Claude, GitHub Copilot *(update at submission)*

### How AI Was Used

*Planned:* first drafts of the API client classes, Flask routes and HTML/CSS/JS layout, and SQLite operations; troubleshooting OAuth and optimization errors; suggested test cases and README wording. Runtime LLM calls to parse goals are a **stretch** feature; the core app uses form input and `PlanConstraints` validation only.

### Student Contributions

*Planned:* I designed the problem, features, architecture, and constraint rules; reviewed, ran, and modified all generated code; wrote and ran tests; and integrated the APIs, optimizer, and database.

**Student statement:** I reviewed, tested, and can explain the code and technologies used in my application, including code developed with AI assistance.

## 9. Anticipated Challenges and Lessons Learned

**Challenge 1 – API authentication and availability.** The Kroger API uses OAuth 2.0 and its access tokens expire, and both the USDA and Kroger APIs have rate limits and can fail or return incomplete data.
*Plan:* `KrogerClient` will request and cache a token and refresh it when it expires. API keys stay in `.env`. All API responses are cached in SQLite, requests use timeouts and error handling, and the app falls back to cached data (and a small sample dataset for demos) with a clear message when an API is unavailable.

**Challenge 2 – Matching grocery prices with nutrition data.** USDA and Kroger do not share a common product ID, and Kroger returns package sizes as text (for example, "16 oz" or "12 ct"), so nutrition per 100 g and price per 100 g cannot be joined directly.
*Plan:* A curated `data/staples.csv` links each food to a USDA food ID and a Kroger search term. `units.py` converts package sizes into grams and computes cost per 100 g, skipping items with a missing price or unparseable size. Manual checks cover typical and malformed size strings.

**Challenge 3 – Nutritional goals that cannot be met within the budget.** A user may request more protein or calories than the budget allows, which makes the optimization infeasible.
*Plan:* `MealPlanOptimizer` detects infeasible results instead of crashing, re-solves without the budget cap to find the minimum feasible budget, and returns a clear message such as "This target needs at least $X per week." Input validation rejects impossible values; manual validation (Section 7) covers this case.

**Challenge 4 – Unrealistic optimizer results.** A pure cost minimizer can recommend extreme plans (for example, a week of pasta only, as in the current prototype screenshots).
*Plan:* Tighten per-food maximum quantities and add category/variety limits (minimum distinct items, caps per category). Combine with an **opt-in allowlist** so users restrict which staples enter the model. Re-test sample goals for realistic variety while still meeting macros and budget.

**Challenge 5 – Slow plan generation.** Building a plan can take a long time while USDA and Kroger data are merged for many staples.
*Plan:* Rely on fresh and stale SQLite cache aggressively, reduce redundant API calls per request, batch or parallelize safe client calls, and consider background pre-fetch for the active ZIP or selected foods.

**Challenge 6 – Project scope and time.** The project includes several advanced components and a short timeline.
*Plan:* Build the core application first (Flask, HTML/CSS/JS, API integration, SQLite, optimizer) and add the LLM parser and vector search only if the core is complete and tested (see Section 2). Any LLM output will be validated before use.

**Lessons learned:** *To be completed as the project progresses.*

## 10. Application Screenshots

**Goal input (main interface)** — weekly calories, protein, budget, ZIP, and exclusions:

![BudgetPlate goal input form](docs/1.png)

**Generated plan** — store location, cost/calorie/protein totals, and itemized list after **Build my plan**:

![BudgetPlate generated weekly plan](docs/2.png)

## 11. Project Links

**GitHub Repository:** https://github.com/domi04/BudgetPlate  
**Deployed Application:** *Local prototype only for now (`flask --app app run`)  

## 12. Future Improvements

1. **Variety-aware optimization** so plans include multiple foods, not one bulk item.
2. **User-selected staple allowlist** before running the optimizer.
3. **Faster plan builds** through caching and fewer sequential API round-trips.
4. Support additional stores and compare prices across them.
5. Add recipe suggestions built from the optimized grocery list.

---

### Documentation Timeline

- **Deliverable 1 – November 16:** Overview, features, technologies, architecture diagram, and planned structure.
- **Deliverable 2 – November 23:** Working prototype, GitHub link, run instructions, status summary, screenshots (`docs/1.png`, `docs/2.png`), and initial testing notes (Section 7).
- **Final Deliverable – December 8:** All sections complete, setup verified, full test table, and demonstration assets as required.