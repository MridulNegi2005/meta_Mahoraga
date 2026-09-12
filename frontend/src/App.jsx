import { useState, useRef, useEffect, useCallback } from "react";
import BattleView from "./Encounter";

const API = "";

const MOCK_STATE = {
  enemy_hp: 856,
  enemy_hp_max: 2000,
  mahoraga_hp: 1400,
  mahoraga_hp_max: 1500,
  resistances: { Physical: 40, CE: 80, Technique: 15 },
  adaptation_stack: 3,
  heal_cooldown: 0,
  turn_number: 7,
  max_turns: 30,
  done: false,
  done_reason: null,
  turn_log: null,
  difficulty: "hard",
};

async function requestRound(difficulty) {
  try {
    const response = await fetch(`${API}/api/reset`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ difficulty }),
    });
    if (!response.ok) throw new Error("Could not start a round");
    return { data: await response.json(), isPreview: false };
  } catch {
    return { data: { ...MOCK_STATE, difficulty }, isPreview: true };
  }
}

export default function App() {
  const [state, setState] = useState(null);
  const [logs, setLogs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [flashRes, setFlashRes] = useState(null);
  const [showJudgment, setShowJudgment] = useState(false);
  const [wheelRot, setWheelRot] = useState(0);
  const [adaptFlash, setAdaptFlash] = useState(false);
  const [lastLog, setLastLog] = useState(null);
  const [difficulty, setDifficulty] = useState("hard");
  const [autoPlay, setAutoPlay] = useState(false);
  const [preview, setPreview] = useState(false);
  const [error, setError] = useState("");
  const logRef = useRef(null);
  const prevRes = useRef({ Physical: 0, CE: 0, Technique: 0 });
  const autoRef = useRef(null);

  useEffect(() => {
    if (logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight;
  }, [logs]);

  const loadRound = useCallback((diff, clearLogs = true) => {
    return requestRound(diff).then(({ data, isPreview }) => {
      setPreview(isPreview);
      setState(data);
      if (clearLogs) {
        setLogs([]);
        setLastLog(null);
      }
      setWheelRot(0);
      prevRes.current = { Physical: 0, CE: 0, Technique: 0 };
      setLoading(false);
    });
  }, []);

  function doReset(diff = difficulty, clearLogs = true) {
    setLoading(true);
    setError("");
    setAutoPlay(false);
    return loadRound(diff, clearLogs);
  }

  function processStepResult(d) {
    if (d.done) setAutoPlay(false);
    const log = d.turn_log;
    if (log) {
      setLastLog(log);
      if (log.correct_adaptation) {
        setAdaptFlash(true);
        setTimeout(() => setAdaptFlash(false), 1200);
      }
      if (log.correct_adaptation) setWheelRot((p) => p + 45);
      else if (
        log.mahoraga_action === "Judgment Strike" &&
        log.damage_dealt > 0
      )
        setWheelRot((p) => p + 180);
      if (log.mahoraga_action === "Judgment Strike" && log.damage_dealt > 200) {
        setShowJudgment(true);
        setTimeout(() => setShowJudgment(false), 2000);
      }
      setLogs((prev) => [...prev, log]);
    }
    if (d.resistances) {
      const p = prevRes.current;
      for (const k of ["Physical", "CE", "Technique"]) {
        if (d.resistances[k] > p[k]) {
          setFlashRes(k);
          setTimeout(() => setFlashRes(null), 500);
          break;
        }
      }
      prevRes.current = { ...d.resistances };
    }
    setState(d);
    setLoading(false);
  }

  async function doStep(action) {
    if (!state || state.done || loading || preview) return;
    setLoading(true);
    setError("");
    try {
      const r = await fetch(`${API}/api/step`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ player_action: action, encounter_id: state.encounter_id, revision: state.revision }),
      });
      if (!r.ok) throw new Error("Attack failed");
      const d = await r.json();
      processStepResult(d);
    } catch {
      setError(
        "The attack could not be completed. Try again or start a new round.",
      );
      setLoading(false);
    }
  }

  /* ── Auto-play timer ── */
  useEffect(() => {
    if (autoPlay && state && !state.done && !loading) {
      autoRef.current = setTimeout(async () => {
        setLoading(true);
        setError("");
        try {
          const r = await fetch(`${API}/api/step`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ player_action: null, encounter_id: state.encounter_id, revision: state.revision }),
          });
          if (!r.ok) throw new Error("Auto-play failed");
          const d = await r.json();
          processStepResult(d);
        } catch {
          setLoading(false);
          setAutoPlay(false);
          setError("Auto-play stopped. The combat service did not respond.");
        }
      }, 1200);
    }
    return () => clearTimeout(autoRef.current);
  }, [autoPlay, state, loading]);

  /* ── Stop auto-play when game ends ── */
  useEffect(() => {
    if (state?.done) {
      // Preserve the existing automatic next round and its combat history.
      const t = setTimeout(() => loadRound(difficulty, false), 3000);
      return () => clearTimeout(t);
    }
  }, [state?.done, difficulty, loadRound]);

  /* Start the first round. */
  useEffect(() => {
    loadRound("hard");
  }, [loadRound]);

  return (
    <BattleView
      state={state}
      logs={logs}
      loading={loading}
      preview={preview}
      error={error}
      wheelRot={wheelRot}
      adaptFlash={adaptFlash}
      showJudgment={showJudgment}
      flashRes={flashRes}
      lastLog={lastLog}
      difficulty={difficulty}
      autoPlay={autoPlay}
      logRef={logRef}
      onDifficulty={(level) => {
        setDifficulty(level);
        doReset(level);
      }}
      onAttack={doStep}
      onAuto={() => setAutoPlay(!autoPlay)}
      onReset={() => doReset()}
      onPreviewAdaptation={() => {
        setWheelRot((rotation) => rotation + 45);
      }}
    />
  );
}
