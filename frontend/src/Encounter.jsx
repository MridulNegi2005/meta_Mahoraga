import { motion, MotionConfig } from "framer-motion";
import AdaptationArt from "./AdaptationArt";

const moves = [
  {
    value: "PHYSICAL",
    key: "Physical",
    name: "Physical",
    description: "Strike with direct force.",
  },
  {
    value: "CE",
    key: "CE",
    name: "Cursed energy",
    description: "Channel energy into an attack.",
  },
  {
    value: "TECHNIQUE",
    key: "Technique",
    name: "Technique",
    description: "Unleash a cursed technique.",
  },
];

function Life({ name, hp = 0, max = 1, challenger }) {
  return (
    <div className={`life ${challenger ? "life-you" : ""}`}>
      <div className="life-label">
        <span>{name}</span>
        <span>
          <b>{hp.toLocaleString()}</b> / {max.toLocaleString()}
        </span>
      </div>
      <meter min="0" max={max} value={hp} aria-label={`${name} health`} />
    </div>
  );
}

export default function Encounter({
  state,
  logs,
  loading,
  preview,
  error,
  wheelRot,
  adaptFlash,
  showJudgment,
  flashRes,
  lastLog,
  difficulty,
  autoPlay,
  logRef,
  onDifficulty,
  onAttack,
  onAuto,
  onReset,
  onPreviewAdaptation,
}) {
  const locked = !state || loading || state.done || preview;
  const phase =
    difficulty === "easy" || (state?.turn_number ?? 0) <= 5
      ? "Tutorial"
      : difficulty === "medium" || state.turn_number <= 15
        ? "Pattern"
        : "Adaptive";
  const status =
    error ||
    (preview
      ? "Sample encounter. Connect the combat service to play."
      : !state
        ? "Preparing the encounter…"
        : state.done
          ? "Round complete. The next round begins shortly."
          : loading
            ? "Mahoraga is responding…"
            : autoPlay
              ? "Auto-play is choosing your attacks."
              : "Choose an attack. Watch what changes.");
  return (
    <MotionConfig reducedMotion="user">
      <div className="ritual-page">
        <header className="masthead">
          <a
            className="brand"
            href="https://github.com/MridulNegi2005/Mahoraga"
            aria-label="Mahoraga project on GitHub"
          >
            <img src="/mahoraga_wheel.svg" alt="" />
            Mahoraga
          </a>
          <span className="masthead-note">An experiment in adaptation</span>
          <a
            className="source-link"
            href="https://github.com/MridulNegi2005/Mahoraga"
          >
            View source
          </a>
        </header>
        <main className="encounter">
          <section className="summoning" aria-label="Battle arena">
            <div className="life-strip">
              <Life
                name="Mahoraga"
                hp={state?.mahoraga_hp}
                max={state?.mahoraga_hp_max}
              />
              <span className="versus" aria-hidden="true">
                vs
              </span>
              <Life
                name="You"
                hp={state?.enemy_hp}
                max={state?.enemy_hp_max}
                challenger
              />
            </div>
            <div className="character-stage">
              <div className="character-title">
                <p>Divine General</p>
                <h1>Mahoraga</h1>
              </div>
              <AdaptationArt rotation={wheelRot} />
              <div className="turn-label">
                <span>Turn</span>
                <strong>
                  {String(state?.turn_number ?? 0).padStart(2, "0")}
                </strong>
                <span>of {state?.max_turns ?? 30}</span>
              </div>
              <div className="wheel-response">
                <motion.img
                  src="/mahoraga_wheel.svg"
                  alt="Adaptation wheel"
                  animate={{ rotate: wheelRot }}
                  transition={{ duration: 0.65 }}
                />
                <span>
                  {showJudgment
                    ? "Judgment strike"
                    : adaptFlash
                      ? "Adaptation triggered"
                      : "The wheel remembers."}
                </span>
              </div>
            </div>
            <div className="resistance-strip" aria-label="Mahoraga resistances">
              <div className="resistance-intro">
                <h2>Resistance</h2>
                <p>Watch the pattern.</p>
              </div>
              {moves.map((move) => (
                <div
                  className={`resistance ${flashRes === move.key ? "resistance-updated" : ""}`}
                  key={move.value}
                >
                  <div>
                    <span>{move.name}</span>
                    <strong>
                      {state?.resistances[move.key] ?? 0}
                      <small>%</small>
                    </strong>
                  </div>
                  <meter
                    min="0"
                    max="100"
                    value={state?.resistances[move.key] ?? 0}
                    aria-label={`${move.name} resistance`}
                  />
                </div>
              ))}
            </div>
          </section>
          <aside className="command-surface" aria-label="Battle controls">
            <div className="command-top">
              <span>Encounter</span>
              <button
                className="text-button"
                onClick={onReset}
                disabled={loading}
              >
                New round
              </button>
            </div>
            <fieldset className="difficulty-select">
              <legend>Difficulty</legend>
              {["easy", "medium", "hard"].map((level) => (
                <button
                  key={level}
                  aria-pressed={difficulty === level}
                  onClick={() => onDifficulty(level)}
                  disabled={loading}
                >
                  {level}
                </button>
              ))}
            </fieldset>
            <div className="command-heading">
              <h2>Your move.</h2>
              <p
                role="status"
                className={error || preview ? "connection-warning" : ""}
              >
                {status}
              </p>
              {preview && (
                <button className="wheel-preview" onClick={onPreviewAdaptation}>
                  Preview adaptation ↻
                </button>
              )}
            </div>
            <div className="move-list">
              {moves.map((move) => (
                <button
                  className="move"
                  key={move.value}
                  onClick={() => onAttack(move.value)}
                  disabled={locked || autoPlay}
                >
                  <span>
                    <b>{move.name}</b>
                    <small>{move.description}</small>
                  </span>
                  <span className="move-action" aria-hidden="true">
                    Attack
                  </span>
                </button>
              ))}
            </div>
            <div className="autoplay-row">
              <button
                className="autoplay"
                onClick={onAuto}
                aria-pressed={autoPlay}
                disabled={
                  !state || state.done || preview || (loading && !autoPlay)
                }
              >
                <span aria-hidden="true">{autoPlay ? "Ⅱ" : "▷"}</span>
                {autoPlay ? "Pause auto-play" : "Auto-play"}
              </button>
              <span>{phase} phase</span>
            </div>
            <div className="encounter-notes">
              <span>
                Adaptation <b>{state?.adaptation_stack ?? 0}/3</b>
              </span>
              <span>
                Heal{" "}
                <b>
                  {state?.heal_cooldown
                    ? `${state.heal_cooldown} turns`
                    : "ready"}
                </b>
              </span>
            </div>
            <section className="turn-record" aria-label="Combat history">
              <div className="record-heading">
                <h2>Turn record</h2>
                <span>
                  {logs.length} {logs.length === 1 ? "turn" : "turns"}
                </span>
              </div>
              <div
                className="record-list"
                ref={logRef}
                tabIndex={0}
                aria-label="Scrollable turn history"
              >
                {!logs.length ? (
                  <p className="empty-record">
                    Every attack leaves a trace.
                    <br />
                    Your first turn will appear here.
                  </p>
                ) : (
                  logs.map((log, index) => (
                    <article className="record-entry" key={index}>
                      <span className="record-number">
                        {String(log.turn).padStart(2, "0")}
                      </span>
                      <div>
                        <p>
                          <b>
                            {moves.find(
                              (m) => m.value === log.enemy_attack_type,
                            )?.name || log.enemy_attack_type}
                          </b>
                          <span>{log.damage_taken} to boss</span>
                        </p>
                        <p>
                          {log.mahoraga_action}
                          <span>{log.damage_dealt} to you</span>
                        </p>
                        {log.correct_adaptation && (
                          <small>Adaptation triggered</small>
                        )}
                      </div>
                    </article>
                  ))
                )}
              </div>
            </section>
            <details className="play-guide">
              <summary>How does this work?</summary>
              <p>
                You choose the attack; Mahoraga chooses its response. Watch its
                resistance change and vary your next move. Auto-play chooses
                attacks for you.
              </p>
            </details>
          </aside>
        </main>
        <footer className="page-footer">
          <span>Eight-Handled Sword Divergent Sila</span>
          <span>
            {lastLog
              ? `Last response: ${lastLog.mahoraga_action}`
              : "A battle of changing patterns."}
          </span>
        </footer>
        {state?.done && (
          <div className="round-message" role="status">
            <strong>Round complete</strong>
            <span>{state.done_reason}</span>
            <button onClick={onReset} disabled={loading}>
              Play again
            </button>
          </div>
        )}
      </div>
    </MotionConfig>
  );
}
