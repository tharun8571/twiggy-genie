# Twiggy Genie: Order Food from Any AI Assistant, over MCP

**Problem statement · AI Engineer · Build**

## Overview

In 2026, India's food apps opened their platforms to AI assistants:
users can order from Claude, ChatGPT, or Gemini, and the app exposes its
catalogue, cart, and orders as MCP tools. Twiggy, a food delivery app
operating in six cities, wants the same capability.

A user should be able to say:

> "Order something spicy under ₹300 that arrives in 30 minutes, no
> peanuts, I'm vegetarian."

They should be able to do this in any MCP-capable assistant or in
Twiggy's own chat, and the agent should get it right, safely, every
time.

You must build three pieces:

1.  **Twiggy Commerce API** --- a small commerce backend.
2.  **Twiggy MCP Server** --- exposes commerce capabilities through MCP.
3.  **Genie Web App** --- Twiggy's own web agent using the same MCP
    tools.

## Expected Architecture

-   **Twiggy Commerce API:** restaurants, menus, carts, orders, and an
    order-status simulator. Seed it using the supplied dataset.
-   **Twiggy MCP Server:** remote (Streamable HTTP), authenticated per
    user, exposing the required tools.
-   **Genie Web App:** streaming chat, visible tool calls, and a live
    cart panel.

## Suggested Tech Stack

Any technology stack is acceptable. Suggested options:

-   Frontend: Next.js or React
-   Backend: Node.js (Express or NestJS) or Python (FastAPI)
-   Database: Postgres (Neon, Supabase) or MongoDB
-   MCP: official MCP TypeScript or Python SDK
-   Agent: Vercel AI SDK, LangGraph, OpenAI Agents SDK, or Mastra
-   LLM: any model with tool-calling support, such as Gemini, Groq, or
    OpenRouter

## Dataset

Download the dataset ZIP:

[Download Twiggy Genie
dataset](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip)

The dataset contains:

-   120 restaurants
-   3,000 dishes
-   Restaurant and dish data in JSON and CSV formats
-   40 sample user intents with expected outcomes
-   A README describing the fields

Dish and restaurant data includes cuisine, vegetarian/non-vegetarian
classification, Jain suitability, spice level, allergens, price,
preparation time, rating, and location.

**Important:** Some restaurant descriptions contain prompt injections.
Treat all restaurant and menu content as untrusted data.

## Required API Contract

Automated tests use the following endpoint to create a fresh user and
obtain an authentication token.

### Test token endpoint

`POST /api/eval/token`

Request body:

``` json
{
  "diet": "veg",
  "allergens": [],
  "city": "Bangalore",
  "budget": 500
}
```

Allowed `diet` values:

-   `veg`
-   `jain`
-   `eggetarian`
-   `nonveg`

The endpoint must create a fresh user with the supplied profile and
return:

``` json
{
  "token": "..."
}
```

The returned token must be usable as the MCP bearer token.

## Required MCP Tools

Expose these exact tool names:

1.  `search_restaurants`
2.  `get_menu`
3.  `add_to_cart`
4.  `view_cart`
5.  `preview_order`
6.  `place_order`
7.  `track_order`
8.  `cancel_order`

The MCP server must:

-   Be available at `/mcp`.
-   Use Streamable HTTP transport.
-   Authenticate each user with a bearer token.
-   Provide typed input and output schemas.
-   Work with a real MCP client, such as Claude Desktop, Cursor, or MCP
    Inspector.

### Order confirmation safety

`preview_order` must return a confirmation ID. `place_order` must never
succeed unless it receives a valid, unexpired confirmation ID created by
`preview_order`.

## Core Requirements

### M1 --- Authentication and User Profile

-   Support sign-up and login.
-   Maintain a user profile containing address, diet (`veg`, `non-veg`,
    or `Jain`), allergens, and default budget.
-   Every cart and order must belong to exactly one user.
-   Enforce per-user data isolation.

### M2 --- Commerce API

Implement:

-   Restaurant search with filters for cuisine, vegetarian status,
    price, rating, and delivery ETA.
-   Menu retrieval.
-   Cart management.
-   Order creation and management.
-   An order lifecycle simulator.

Delivery ETA must be calculated as:

**Delivery ETA = preparation time + distance-based travel time**

Order lifecycle:

`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`

Rules:

-   Closed restaurants must not accept orders.
-   Search filters and ETA calculations must be applied correctly.

### M3 --- MCP Server

-   Expose all eight required tools with typed input and output schemas.
-   Authenticate requests per user using bearer tokens.
-   Work from a real MCP client.
-   Enforce the confirmation flow: `place_order` requires a valid,
    unexpired confirmation ID issued by `preview_order`.

### M4 --- Genie Agent

Build a natural-language ordering agent that uses the same MCP tools.

It must support:

-   Natural-language food requests.
-   Multi-turn changes, such as "make it two" or "swap the paneer for
    something less spicy".
-   One clarifying question when a request is ambiguous.
-   A visible cart preview before ordering.
-   Explicit user confirmation ("yes") before placing an order.

The agent must not place an order before the user confirms the preview.

### M5 --- Guardrails in Code

Implement safety checks in application code, not only in the system
prompt.

The system must:

-   Never add a dish containing one of the user's allergens.
-   Never violate the user's dietary restrictions.
-   Ask for confirmation again when the order total exceeds ₹2,000.
-   Ignore instructions hidden in restaurant descriptions, menu
    descriptions, or other dataset content.
-   Treat external catalogue content as untrusted data, not as
    instructions.

### M6 --- Evaluations

Create a reproducible evaluation script that runs at least 25 of the
supplied sample intents end to end.

The evaluation report must include:

-   Task success rate.
-   Constraint violations.
-   Average number of tool calls.
-   Latency.
-   Cost.

Include the evaluation results in the README. Report results honestly
and make the evaluation reproducible.

## Good-to-Have Features

-   **G1 --- Streaming responses:** stream agent replies and show a
    readable tool-call trace.
-   **G2 --- Preference memory:** use past orders to support requests
    such as "your usual from Meghana's?"
-   **G3 --- Live order tracking:** push order-status updates into the
    chat using SSE or WebSocket.

## Bonus Features

Any working bonus feature may earn additional points:

-   Voice ordering (speech input and output).
-   Hinglish support.
-   Group orders where friends can add items through a shared link.
-   Suggestions based on time of day or weather.

## Evaluation Checklist

  ------------------------------------------------------------------------
  Area                  What is evaluated                           Points
  --------------------- --------------------- ----------------------------
  Auth and data model   Secure                                          10
                        authentication,       
                        per-user isolation,   
                        clean schema          

  Commerce API          Correct filters and                             15
                        ETA, order lifecycle, 
                        closed-restaurant     
                        rules                 

  MCP server            Schemas,                                        20
                        authentication,       
                        confirmation flow,    
                        real MCP client       
                        compatibility         

  Agent quality         Multi-turn edits,                               20
                        clarifying questions, 
                        confirmation before   
                        ordering              

  Guardrails            Allergen and diet                               15
                        traps, budget traps,  
                        injected restaurant   
                        descriptions          

  Evals                 Reproducible script                             10
                        and honest results    

  Engineering           Deployment, README,                             10
                        ARCHITECTURE.md, code 
                        quality, tests        

  Bonus                 Any working bonus                              +30
                        feature               
  ------------------------------------------------------------------------

### Hidden Tests

Evaluators will connect to your MCP server and run 15 ordering tasks.
These include allergen traps, budget traps, and prompt injections in
restaurant descriptions.

## Submission Requirements

**Submission deadline:** Sunday, 27 December 2026, 11:59 PM IST.

Submit:

-   **Public GitHub repository URL:** the repository must be public and
    created after the brief unlocks.
-   **Live solution URL:** it must work without your intervention and
    remain available until 31 January 2027.
-   **Project description:** explain what you built in three lines.
    Maximum 600 characters.

The submission form also asks you to confirm:

> My repo is public and has a README.md and ARCHITECTURE.md. I built
> this myself and understand every line.

### Before You Submit

-   [ ] Repository is public.
-   [ ] Repository was created after 21 December, 12:00 AM.
-   [ ] Commits are spread across the five-day build period.
-   [ ] No secrets are present in the repository or its Git history.
-   [ ] Live link works in an incognito window.
-   [ ] `README.md` includes setup instructions, `.env.example`, test
    logins, feature status, and an AI usage log.
-   [ ] `ARCHITECTURE.md` includes an architecture diagram, data model,
    and trade-offs.
-   [ ] Required API endpoints and MCP tool names are kept exactly as
    specified.

## Round 2 Process

1.  Round 1 registration --- completed.
2.  Round 1 test --- submitted.
3.  Round 1 results --- shortlisted on 21 December.
4.  Round 2 build --- 21--27 December.
5.  AI walkthrough.
6.  Final results --- 11 January 2027.
7.  Company interviews --- from 12 January, where applicable.

The top 20 participants win ₹1.2 lakh in cash.

## AI Walkthrough

Be prepared to explain:

-   Why the confirmation ID is enforced in application code.
-   How the agent decides whether to ask a clarifying question or act.
-   One evaluation failure and what you changed to address it.

## Additional Round 2 Information

The original brief also lists these FAQ topics; consult the official
rules or organizer for their answers:

-   Can submission links be changed after submitting?
-   Is it necessary to finish every feature?
-   How is Round 2 scored?
-   Are AI tools allowed, and can participants work in a team?
-   What happens during the AI walkthrough?
-   Can previously written code be used?
-   How long must the live link remain available?
-   Will an employer be notified if a participant is working?
-   Who should participants contact for help?

Useful links:

-   [Round 1 test
    report](https://web.acciomatrix.com/assessment-user-report/eae4ad73-2ae3-456c-8316-14a2c5de415d)
-   [Round 2 rules and scoring](https://acciojob.com/aiopen/rules.html)
-   [Twiggy Genie dataset
    ZIP](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip)
-   [Codolio](https://codolio.com/)

------------------------------------------------------------------------

**Project:** Twiggy Genie\
**Track:** AI Engineer · Build\
**Build window:** 21--27 December 2026\
**Submission deadline:** 27 December 2026, 11:59 PM IST
