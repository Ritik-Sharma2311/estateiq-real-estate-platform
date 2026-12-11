# Demo script (about 5 minutes)

**Before the interview:** `cp .env.example .env` (set JWT_SECRET, POSTGRES_PASSWORD, S3_SECRET_KEY, optional XAI_API_KEY), then `docker compose up --build` and wait for <http://localhost:8080>. Password for all demo accounts: `Demo@12345`.

1. **Home and filters.** Browse, filter by BHK, price and locality, switch to the map.
2. **Smart Search.** Type "3 BHK apartment in Gurugram under 2 crore". The model turns it into filters.
3. **Detail and compare.** Open a listing, add two to Compare.
4. **Consumer flow.** Register, favourite a listing, send an enquiry.
5. **Agent flow.** Sign in as `agent1@estateiq.demo` and handle the enquiry. The consumer sees the status change and a notification (events over NATS).
6. **Admin.** Sign in as `admin@estateiq.demo`, then create a listing and open the LLM usage panel.
7. **Under the hood.** Open `docs/PERFORMANCE.md` (index before and after numbers), `docs/ARCHITECTURE.md` and the Postman collection.

Without an `XAI_API_KEY`, Smart Search uses the rules fallback and the usage panel stays empty.
