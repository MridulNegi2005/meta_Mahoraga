# Backend service repair

The existing Hugging Face Space is `MridulNegi2005/Project-Mahoraga`, using Docker on CPU basic.
It is separate from the GitHub repository. Its inspected source contained no model checkpoint.

## Changes

- Isolated, bounded encounters with one-hour idle expiry.
- Per-encounter locks and revision checks prevent a duplicate request from taking two turns.
- API enums and engine validation reject bad attacks before state changes.
- A turn runs on a copy and commits only after response validation succeeds.
- Completed episodes reject more steps; fatal incoming attacks no longer claim the boss acted.
- Optional model loading/inference is serialized; invalid output and inference errors fall back to rules.
- Observations expose adaptation stack, last adapted category, cooldown and attack history.
- Each environment owns its RNG; seeded resets replay consistently.
- Static paths must stay inside the frontend build directory. Missing assets return 404.
- CPU requirements are separate from optional model packages. Docker uses npm ci.
- The approved frontend sends encounter IDs and revisions and retains the locked wheel design.

## Validation

15 API regression tests pass, covering client/tab isolation, concurrent duplicates, rollback,
expired/finished encounters, strict parsing, inference failure, safe paths and seeded replay.
The existing environment scripts pass 112 and 33 checks. The frontend production build passes.

## Limits

The service uses one process and in-memory encounters; restart clears games.
Optional GPU inference was not tested because no checkpoint/GPU is available locally.
The existing fallback strategy and combat balance are preserved. Training reward definitions,
dataset sampling issues, and a broader policy redesign from the earlier audit remain separate work.
The legacy Gradio app.py is not the Docker entrypoint; Docker runs api:app.
