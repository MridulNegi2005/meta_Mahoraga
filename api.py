"""FastAPI combat service, served alongside the React frontend."""
import logging
import os
import re
from contextlib import asynccontextmanager
from copy import deepcopy
from pathlib import Path
from threading import Lock, Thread
from typing import Literal, Optional

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from encounters import EncounterStore
from cpu_model import CpuModel
from utils.constants import MAX_HP, ENEMY_HP, MAX_TURNS

API_VERSION = "4.1.0"


@asynccontextmanager
async def lifespan(app):
    if os.getenv("MAHORAGA_LLM_BACKEND") == "llama-cpp" and os.getenv("MAHORAGA_POLICY") != "rules":
        Thread(target=warm_cpu_model, daemon=True).start()
    yield
    cpu_model.close()


app = FastAPI(title="Mahoraga Adaptation Engine API", version=API_VERSION, lifespan=lifespan)
origins = [value.strip() for value in os.getenv("CORS_ORIGINS", "").split(",") if value.strip()]
if origins:
    app.add_middleware(CORSMiddleware, allow_origins=origins,
        allow_credentials=False, allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"])

store = EncounterStore()
model_lock = Lock()
llm_model = None
llm_tokenizer = None
llm_loaded = False
llm_error = None
cpu_model = CpuModel()
logger = logging.getLogger(__name__)
ACTION_NAMES = {0:"Adapt PHYSICAL",1:"Adapt CE",2:"Adapt TECHNIQUE",
                3:"Judgment Strike",4:"Regeneration",None:"No action"}

def load_llm():
    """Load Qwen 2.5 3B + LoRA for auto-play. Called once on first use."""
    global llm_model, llm_tokenizer, llm_loaded, llm_error

    if llm_loaded:
        return True
    if llm_error:
        return False

    if os.getenv("MAHORAGA_LLM_BACKEND") == "llama-cpp":
        try:
            llm_loaded = cpu_model.load()
            return llm_loaded
        except Exception:
            logger.exception("CPU model failed to load")
            cpu_model.close()
            llm_error = "CPU model failed to load; see server logs"
            return False

    model_path = os.path.join(os.path.dirname(__file__), "mahoraga_loral_final")

    if not os.path.exists(os.path.join(model_path, "adapter_config.json")):
        llm_error = f"LoRA weights not found at {model_path}"
        print(f"[LLM] ERROR: {llm_error}")
        return False

    try:
        print("[LLM] Loading Qwen 2.5 3B + LoRA (4-bit)... This may take 30-60s.")

        # Try unsloth first (faster), fall back to transformers+peft
        try:
            from unsloth import FastLanguageModel
            import torch

            llm_model, llm_tokenizer = FastLanguageModel.from_pretrained(
                model_name=model_path,
                max_seq_length=1024,
                dtype=None,
                load_in_4bit=True,
            )
            FastLanguageModel.for_inference(llm_model)
            print("[LLM] Model loaded via Unsloth.")

        except ImportError:
            print("[LLM] Unsloth not found, using transformers + peft...")
            import torch
            from transformers import AutoTokenizer, AutoModelForCausalLM, BitsAndBytesConfig
            from peft import PeftModel

            base_model_name = "Qwen/Qwen2.5-3B-Instruct"
            bnb_config = BitsAndBytesConfig(
                load_in_4bit=True,
                bnb_4bit_quant_type="nf4",
                bnb_4bit_compute_dtype=torch.float16,
                bnb_4bit_use_double_quant=True,
            )

            base_model = AutoModelForCausalLM.from_pretrained(
                base_model_name,
                quantization_config=bnb_config,
                device_map="auto",
                trust_remote_code=False,
            )
            llm_model = PeftModel.from_pretrained(base_model, model_path)
            llm_tokenizer = AutoTokenizer.from_pretrained(model_path)
            llm_model.eval()
            print("[LLM] Model loaded via transformers + peft.")

        llm_loaded = True
        return True

    except Exception as e:
        llm_error = str(e)
        print(f"[LLM] Failed to load model: {llm_error}")
        return False


def warm_cpu_model():
    with model_lock:
        load_llm()


def build_prompt(state_dict):
    """Build instruction prompt from environment state."""
    res = state_dict["resistances"]
    return f"""You are Mahoraga, an adaptive combat agent in a turn-based RL environment.

Available Actions:
0 = Adapt Physical Resistance (+40 Physical, -20 others)
1 = Adapt CE Resistance (+40 CE, -20 others)
2 = Adapt Technique Resistance (+40 Technique, -20 others)
3 = Judgment Strike (burst if you adapted to enemy's type, resets resistances)
4 = Regeneration (heal 300 HP, 3-turn cooldown)

WINNING STRATEGY:
1. Adapt to enemy attack type 2 times to build resistance + stacks
2. Use Judgment Strike for burst damage (350 + 50 per stack)
3. Repeat: Adapt → Adapt → Strike
4. Heal ONLY when HP is critically low

Current State:
- Your HP: {state_dict['agent_hp']}
- Enemy HP: {state_dict['enemy_hp']}
- Resistances: Physical={res['physical']}, CE={res['ce']}, Technique={res['technique']}
- Last Enemy Attack: {state_dict['last_enemy_attack_type']}
- Last Action Taken: {state_dict['last_action']}
- Turn: {state_dict['turn_number']}
- Recent enemy attacks (oldest first): {state_dict['attack_history']}
- Adaptation stack: {state_dict['adaptation_stack']}
- Last adapted category: {state_dict['last_adapted_category']}
- Heal cooldown remaining: {state_dict['heal_cooldown']}
- Turns remaining: {MAX_TURNS - state_dict['turn_number']}

Choose the best action. Return ONLY a single integer (0-4)."""


def parse_action(text):
    """Reject ambiguous output rather than guessing which digit was intended."""
    if re.fullmatch(r"[0-4]", text.strip()):
        return int(text.strip())
    raise ValueError("Model did not return one action ID")


def llm_choose_action(state_dict):
    """Use the trained LLM to pick an action given the current state."""
    if os.getenv("MAHORAGA_LLM_BACKEND") == "llama-cpp":
        raw = cpu_model.choose(build_prompt(state_dict))
        return parse_action(raw), raw
    import torch

    prompt = build_prompt(state_dict)
    messages = [
        {"role": "system", "content": "You are a combat AI. Respond with ONLY a single integer 0-4."},
        {"role": "user", "content": prompt}
    ]

    input_text = llm_tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    inputs = llm_tokenizer(input_text, return_tensors="pt").to(llm_model.device)

    with torch.no_grad():
        outputs = llm_model.generate(
            **inputs,
            max_new_tokens=8,
            do_sample=False,
            pad_token_id=llm_tokenizer.eos_token_id
        )

    response = llm_tokenizer.decode(outputs[0][inputs["input_ids"].shape[1]:], skip_special_tokens=True)
    action = parse_action(response)
    return action, response.strip()





class TurnLog(BaseModel):
    turn: int
    enemy_attack_type: str
    enemy_subtype: str
    mahoraga_action: str
    damage_taken: int
    damage_dealt: int
    correct_adaptation: bool
    reward: float
    heal_blocked: bool


class Resistances(BaseModel):
    Physical: int
    CE: int
    Technique: int


class CombatState(BaseModel):
    encounter_id: str
    revision: int
    enemy_hp: int
    enemy_hp_max: int = ENEMY_HP
    mahoraga_hp: int
    mahoraga_hp_max: int = MAX_HP
    resistances: Resistances
    adaptation_stack: int
    heal_cooldown: int
    turn_number: int
    max_turns: int = MAX_TURNS
    done: bool
    done_reason: Optional[str] = None
    turn_log: Optional[TurnLog] = None
    difficulty: str
    policy: str = "not-selected"
    llm_raw: Optional[str] = None


class StepRequest(BaseModel):
    player_action: Optional[Literal["PHYSICAL", "CE", "TECHNIQUE"]] = None
    encounter_id: Optional[str] = Field(default=None, min_length=20, max_length=100)
    revision: Optional[int] = Field(default=None, ge=0, strict=True)


class ResetRequest(BaseModel):
    difficulty: Literal["easy", "medium", "hard"] = "hard"
    seed: Optional[int] = Field(default=None, strict=True)


def make_combat_state(token, encounter, turn_log=None, policy="not-selected", llm_raw=None):
    engine = encounter.env
    state = engine._get_state()
    res = state["resistances"]
    return CombatState(
        encounter_id=token, revision=encounter.revision,
        enemy_hp=state["enemy_hp"], mahoraga_hp=state["agent_hp"],
        resistances=Resistances(Physical=res["physical"], CE=res["ce"], Technique=res["technique"]),
        adaptation_stack=engine.adaptation_stack, heal_cooldown=engine.heal_cooldown_counter,
        turn_number=state["turn_number"], done=engine.done, done_reason=engine.done_reason,
        turn_log=turn_log, difficulty=engine.difficulty, policy=policy, llm_raw=llm_raw,
    )


def _smart_agent_action(engine):
    """Existing baseline policy, now scoped to one encounter."""
    state = engine._get_state()
    if state["agent_hp"] < 300 and engine.heal_cooldown_counter == 0:
        return 4
    if engine.adaptation_stack >= 3:
        return 3
    if engine.adaptation_stack >= 2 and engine.last_adapted_category == state["last_enemy_attack_type"]:
        return 3
    adapt_map = {"PHYSICAL":0,"CE":1,"TECHNIQUE":2}
    previous = state["last_enemy_attack_type"]
    return adapt_map.get(previous, adapt_map[min(state["resistances"], key=state["resistances"].get).upper()])


def choose_action(engine):
    global llm_error
    # A slow optional model must not queue all games behind its inference lock.
    if os.getenv("MAHORAGA_POLICY", "auto") == "rules" or llm_error:
        return _smart_agent_action(engine), "rule-based", None
    if not model_lock.acquire(blocking=False):
        return _smart_agent_action(engine), "rule-based", None
    try:
        if load_llm():
            action, raw = llm_choose_action(engine._get_state())
            return action, "llm", raw
    except Exception:
        logger.exception("Optional model inference failed; using the baseline policy")
        llm_error = "Model inference unavailable"
    finally:
        model_lock.release()
    return _smart_agent_action(engine), "rule-based", None


@app.post("/api/reset", response_model=CombatState)
def reset(request: Request, response: Response, req: ResetRequest = ResetRequest()):
    try:
        token, encounter = store.create(req.difficulty, req.seed)
    except OverflowError:
        raise HTTPException(503, "Server is busy. Please try again later.")
    # Body IDs isolate browser tabs; the cookie keeps older same-origin clients working.
    response.set_cookie("mahoraga_encounter", token, httponly=True,
                        secure=request.url.scheme == "https", samesite="lax",
                        max_age=store.ttl, path="/api")
    response.headers["Cache-Control"] = "no-store"
    return make_combat_state(token, encounter)


@app.post("/api/step", response_model=CombatState)
def step(req: StepRequest, request: Request, response: Response):
    token = req.encounter_id or request.cookies.get("mahoraga_encounter")
    encounter = store.get(token) if token else None
    if encounter is None:
        raise HTTPException(409, "Encounter expired or missing. Start a new round.")
    with encounter.lock:
        if req.revision is not None and req.revision != encounter.revision:
            raise HTTPException(409, "This turn was already processed. Start a new round.")
        if encounter.env.done:
            raise HTTPException(409, "Round complete. Start a new round.")
        # Commit only after the engine and response validation both succeed.
        candidate = deepcopy(encounter.env)
        action, policy, raw = choose_action(candidate)
        state, reward, done, info = candidate.step(action, enemy_category_override=req.player_action)
        log = TurnLog(
            turn=state["turn_number"], enemy_attack_type=state["last_enemy_attack_type"] or "NONE",
            enemy_subtype=state["last_enemy_subtype"] or "NONE",
            mahoraga_action=ACTION_NAMES.get(candidate.last_action, "No action"),
            damage_taken=info["damage_taken"], damage_dealt=info["damage_dealt"],
            correct_adaptation=info["correct_adaptation"], reward=round(reward, 2),
            heal_blocked=info.get("heal_on_cooldown", False),
        )
        from encounters import Encounter
        result = make_combat_state(token, Encounter(candidate, encounter.revision+1), log, policy, raw)
        encounter.env = candidate
        encounter.revision += 1
    response.headers["Cache-Control"] = "no-store"
    return result


@app.get("/api/health")
def health():
    revision_file = Path(__file__).with_name("DEPLOY_REVISION")
    return {"status":"ok", "version":API_VERSION,
            "source_revision":revision_file.read_text().strip() if revision_file.is_file() else None}


@app.get("/api/model-status")
def model_status():
    weights = Path(__file__).with_name("mahoraga_loral_final") / "adapter_config.json"
    cpu = os.getenv("MAHORAGA_LLM_BACKEND") == "llama-cpp"
    loaded = llm_loaded and not bool(llm_error)
    if cpu:
        loaded = loaded and cpu_model.loaded and cpu_model.process.poll() is None
    enabled = os.getenv("MAHORAGA_POLICY") != "rules"
    return {"loaded":loaded,
            "weights_present":cpu_model.adapter.is_file() if cpu else weights.is_file(),
            "policy":"llm" if loaded and enabled else "rule-based",
            "backend":"llama.cpp-cpu" if cpu else "transformers",
            "model":"Qwen2.5-3B-Instruct + Mahoraga LoRA",
            "last_inference_seconds":cpu_model.last_seconds if cpu else None,
            "error":llm_error}


dist_dir = Path(__file__).parent / "frontend" / "dist"


@app.get("/{full_path:path}")
def serve_frontend(full_path: str):
    if full_path == "api" or full_path.startswith("api/"):
        raise HTTPException(404, "API endpoint not found")
    root = Path(dist_dir).resolve()
    candidate = (root / full_path).resolve()
    if not candidate.is_relative_to(root):
        raise HTTPException(404, "File not found")
    if candidate.is_file():
        return FileResponse(candidate)
    # Missing assets should be 404 rather than HTML with a successful status.
    if Path(full_path).suffix:
        raise HTTPException(404, "File not found")
    index = root / "index.html"
    if index.is_file():
        return FileResponse(index)
    raise HTTPException(503, "Frontend build is unavailable")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
